"""采集任务的调度：Redis 轻量队列 + 进程内消费者

**为什么不用 RabbitMQ**：采集是**单人手工触发、量级小、单个任务几分钟**的活，
不需要复杂路由 / 多消费者 / 优先级 / 死信重试那一套。Redis List 就够：

- 任务在队列里**持久化**：后端重启后任务不丢；
- 消费者就在 API 进程内（一个后台线程）→ 零额外部署；
- 想多机执行时，才用可选的独立 worker（python -m app.modules.collect_task.worker）。

没有 Redis 时退回进程内线程直接跑（功能不受影响，只是重启会丢正在跑的任务）。
"""
from __future__ import annotations

import logging
import threading

from app.common import infra
from app.config import settings

logger = logging.getLogger("app.collect_task.queue")

_consumer: threading.Thread | None = None
_stop_flag = threading.Event()


def _queue_name() -> str:
    return settings.REDIS_TASK_QUEUE


def dispatch(task_id: str) -> str:
    """投递任务；返回 queued（进 Redis 队列）或 inline（进程内直接跑）"""
    if infra.push_queue(_queue_name(), task_id):
        logger.info("[collect_task] 任务 %s 已入队 %s", task_id, _queue_name())
        return "queued"

    from app.modules.collect_task import runner

    threading.Thread(
        target=runner.run_task, args=(task_id,), name=f"collect-{task_id}", daemon=True
    ).start()
    logger.info("[collect_task] 队列不可用，任务 %s 改为进程内执行", task_id)
    return "inline"


def stop_inline(task_id: str) -> None:
    """（进程内执行的终止仍靠状态表标记，采集器每一步检查）"""
    return None


def _consumer_loop() -> None:
    """消费者线程：从 Redis 队列取任务并执行"""
    from app.modules.collect_task import runner

    logger.info("[collect_task] 消费者已启动，监听队列 %s", _queue_name())
    while not _stop_flag.is_set():
        try:
            task_id = infra.pop_queue(_queue_name(), timeout=1)
        except Exception:  # noqa: BLE001
            _stop_flag.wait(1)
            continue
        if not task_id:
            _stop_flag.wait(0.2)
            continue
        try:
            runner.run_task(task_id)
        except Exception:  # noqa: BLE001
            logger.exception("[collect_task] 消费者执行任务 %s 失败", task_id)


def start_consumer() -> None:
    """启动进程内消费者（幂等）"""
    global _consumer
    if not settings.REDIS_URL:
        return
    if _consumer is not None and _consumer.is_alive():
        return
    _stop_flag.clear()
    _consumer = threading.Thread(
        target=_consumer_loop, name="collect-consumer", daemon=True
    )
    _consumer.start()


def stop_consumer() -> None:
    """停消费者（进程退出时用）"""
    _stop_flag.set()


def queue_length() -> int:
    """队列里还剩几个任务"""
    return infra.queue_length(_queue_name())

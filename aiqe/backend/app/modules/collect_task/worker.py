"""采集任务 worker（可选的独立部署）

用途：默认情况下消费者跑在 API 进程内（零额外部署）。
需要**多机并行采**时，在另一台机器上跑这个 worker，
它从同一个 Redis 队列取任务 —— 多个 worker 天然并行。

启动：python -m app.modules.collect_task.worker
"""
from __future__ import annotations

import logging
import sys

from app.common import infra
from app.modules.collect_task import queue as task_queue

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
)
logger = logging.getLogger("app.collect_task.worker")


def main() -> int:
    health = infra.health()
    logger.info(
        "[worker] 基础设施：redis=%s rabbitmq=%s minio=%s",
        health["redis"], health["rabbitmq"], health["minio"],
    )
    if not health["redis"]:
        logger.error("[worker] Redis 不可用，worker 无法取任务（请先启动 Redis）")
        return 2
    logger.info("[worker] 监听队列 %s", task_queue._queue_name())
    task_queue.start_consumer()
    try:
        while True:
            import time

            time.sleep(5)
    except KeyboardInterrupt:
        logger.info("[worker] 收到中断，退出")
    finally:
        task_queue.stop_consumer()
    return 0


if __name__ == "__main__":
    sys.exit(main())

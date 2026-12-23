"""automation_plan 的 RabbitMQ worker：消费 PLAN_RUN_QUEUE，执行一次计划运行

启动（独立进程，与 API 进程解耦）：
    cd aiqe/backend
    ..\..\.venv\Scripts\python.exe -m app.modules.automation_plan.worker

行为：
- 手动 ack：等这次 run 真的跑完（meta.yaml 里 status 变成终态）才 ack；
- 执行失败 / 执行异常 → 消息进死信队列 PLAN_RUN_DLQ，然后 ack 原消息
  （共享的 infra 客户端声明队列时没有带死信交换机参数，所以这里用
   「重新投递到 DLQ」实现等价的死信语义；人工把 DLQ 消息投回主队列即可重跑）；
- 取消：API 侧写 meta.cancelRequested=true，执行侧轮询到就终止子进程；
- 部署约束：worker 必须能访问到 run 的工作目录（同一台机器多进程没问题，
  跨机需要共享目录，见 SPEC.md）。
"""
from __future__ import annotations

import json
import logging
import sys
from typing import Any

from app.config import settings
from app.modules.automation_plan import _runner, broker

logger = logging.getLogger("app.modules.automation_plan.worker")

# 单次执行最长等待时间（秒）——与 _runner 的执行超时保持一致
RUN_TIMEOUT_SECONDS = 3600

def handle_message(message: dict) -> dict:
    """处理一条 plan_run 消息（独立成函数，方便测试打桩）

    返回 {"runId", "status", "deadLettered"}
    """
    if not isinstance(message, dict) or message.get("type") != broker.MESSAGE_TYPE:
        raise ValueError(f"无法识别的消息类型：{(message or {}).get('type')!r}")

    workspace_path = str(message.get("workspacePath") or "")
    plan_id = str(message.get("planId") or "")
    run_id = str(message.get("runId") or "")
    skills_dir = str(message.get("skillsDir") or "")
    system_prompt = str(message.get("systemPrompt") or "")
    if not (workspace_path and plan_id and run_id):
        raise ValueError("消息缺少必要字段（workspacePath / planId / runId）")

    _runner.execute_run(
        workspace_path,
        plan_id,
        run_id,
        skills_dir,
        system_prompt,
        dispatch=broker.DISPATCH_BROKER,
    )
    meta = _runner.wait_run_finished(
        workspace_path, plan_id, run_id, timeout=RUN_TIMEOUT_SECONDS
    )
    status = str(meta.get("status") or "")

    if status == "failed":
        # 执行失败 → 进死信队列，等人工捞起重跑
        broker.publish_to_dlq(message, str(meta.get("error") or "执行失败"))
        return {"runId": run_id, "status": status, "deadLettered": True}

    return {"runId": run_id, "status": status or "unknown", "deadLettered": False}


def _on_message(channel: Any, method: Any, properties: Any, body: bytes) -> None:
    """RabbitMQ 回调：处理一条消息并 ack / 死信"""
    delivery_tag = getattr(method, "delivery_tag", None)
    try:
        message = json.loads(body.decode("utf-8"))
    except Exception as exc:  # noqa: BLE001 - 坏消息直接丢弃（不重投）
        logger.error("消息不是合法 JSON，丢弃：%s", exc)
        channel.basic_nack(delivery_tag=delivery_tag, requeue=False)
        return

    try:
        result = handle_message(message)
        logger.info(
            "run=%s 处理完成：status=%s deadLettered=%s",
            result.get("runId"), result.get("status"), result.get("deadLettered"),
        )
    except Exception as exc:  # noqa: BLE001 - 执行异常 → 死信
        logger.exception("run 执行异常，消息进死信队列：%s", exc)
        broker.publish_to_dlq(message, str(exc))

    channel.basic_ack(delivery_tag=delivery_tag)


def main() -> int:
    """worker 主循环"""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    try:
        import pika
    except ImportError:
        logger.error("缺少 pika 依赖，无法启动 worker")
        return 2

    try:
        conn = pika.BlockingConnection(pika.URLParameters(settings.RABBITMQ_URL))
    except Exception as exc:  # noqa: BLE001
        logger.error("RabbitMQ 连接失败：%s", exc)
        return 3

    channel = conn.channel()
    channel.queue_declare(queue=settings.PLAN_RUN_QUEUE, durable=True)
    channel.queue_declare(queue=settings.PLAN_RUN_DLQ, durable=True)
    channel.basic_qos(prefetch_count=1)
    channel.basic_consume(
        queue=settings.PLAN_RUN_QUEUE,
        on_message_callback=_on_message,
    )
    logger.info(
        "worker 已启动：监听队列 %s（死信队列 %s）",
        settings.PLAN_RUN_QUEUE, settings.PLAN_RUN_DLQ,
    )
    try:
        channel.start_consuming()
    except KeyboardInterrupt:
        logger.info("worker 收到中断信号，退出")
    finally:
        try:
            conn.close()
        except Exception:  # noqa: BLE001
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main())

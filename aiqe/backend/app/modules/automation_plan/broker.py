"""automation_plan 的消息分发层：把「一次 run 的执行」投递给 RabbitMQ worker

为什么单独一层：
- API 进程只负责「准备 run 记录 + 投递消息」，请求线程不占住；
- 真正跑用例的进程交给 worker（可以多开、可以部署在别的机器上）；
- RabbitMQ 不可用 / 投递失败 → 立刻降级成本机执行，平台照常可用。

队列（配置见 app/config.py）：
- 主队列 PLAN_RUN_QUEUE（默认 aiqe.plan.run）：一次 run 一条消息
- 死信队列 PLAN_RUN_DLQ（默认 aiqe.plan.run.dlq）：执行失败 / 执行异常的消息，人工捞起重跑

消息格式（JSON）：
{
  "type": "plan_run",
  "workspacePath": "<项目工作空间绝对路径>",
  "planId": "<计划 id>",
  "runId": "<执行 id>",
  "skillsDir": "<skills 目录>",
  "systemPrompt": "<追加到 Agent 的系统提示词>",
  "dispatch": "broker",
  "enqueuedAt": 1730000000000
}
"""
from __future__ import annotations

import logging
import time
from typing import Any

from app.common import infra
from app.config import settings
from app.modules.automation_plan import _runner

logger = logging.getLogger("app.modules.automation_plan.broker")

# 消息类型（DLQ 里的消息沿用同一类型，只是多带 deadLetter / error 字段，
# 这样人工把 DLQ 消息重新投回主队列就能直接被 worker 处理）
MESSAGE_TYPE = "plan_run"

# 分发方式：交给队列 / 退回本机执行
DISPATCH_BROKER = "broker"
DISPATCH_LOCAL = "local"


def plan_queue_name() -> str:
    """主队列名"""
    return settings.PLAN_RUN_QUEUE


def plan_dlq_name() -> str:
    """死信队列名"""
    return settings.PLAN_RUN_DLQ


def build_run_message(
    workspace_path: str,
    plan_id: str,
    run_id: str,
    skills_dir: str,
    system_prompt: str,
) -> dict:
    """构造一次 run 的队列消息"""
    return {
        "type": MESSAGE_TYPE,
        "workspacePath": workspace_path,
        "planId": plan_id,
        "runId": run_id,
        "skillsDir": skills_dir,
        "systemPrompt": system_prompt,
        "dispatch": DISPATCH_BROKER,
        "enqueuedAt": int(time.time() * 1000),
    }


def publish_run_message(message: dict) -> bool:
    """投递到主队列；失败返回 False（调用方降级成本机执行）"""
    return bool(infra.publish(settings.PLAN_RUN_QUEUE, message))


def publish_to_dlq(message: dict, error: str) -> bool:
    """把失败的消息投到死信队列（人工捞起重跑用）"""
    payload: dict[str, Any] = dict(message)
    payload["type"] = MESSAGE_TYPE
    payload["deadLetter"] = True
    payload["error"] = error
    payload["failedAt"] = int(time.time() * 1000)
    return bool(infra.publish(settings.PLAN_RUN_DLQ, payload))


def dispatch_run(
    workspace_path: str,
    plan_id: str,
    run_id: str,
    skills_dir: str,
    system_prompt: str,
) -> dict:
    """把一次 run 交给队列消费；投递失败 → 退回本机执行

    返回 {"dispatch": "broker"|"local", "queue": 队列名, "message": 消息体}
    """
    message = build_run_message(workspace_path, plan_id, run_id, skills_dir, system_prompt)
    if publish_run_message(message):
        logger.info(
            "[plan-broker] run=%s 已投递到队列 %s", run_id, settings.PLAN_RUN_QUEUE
        )
        return {
            "dispatch": DISPATCH_BROKER,
            "queue": settings.PLAN_RUN_QUEUE,
            "message": message,
        }

    # 降级：RabbitMQ 不可用 → 就在当前进程起子进程执行（与改造前行为一致）
    logger.warning(
        "[plan-broker] 投递失败，run=%s 退回本机执行", run_id
    )
    _runner.execute_run(
        workspace_path,
        plan_id,
        run_id,
        skills_dir,
        system_prompt,
        dispatch=DISPATCH_LOCAL,
    )
    return {
        "dispatch": DISPATCH_LOCAL,
        "queue": "",
        "message": message,
    }

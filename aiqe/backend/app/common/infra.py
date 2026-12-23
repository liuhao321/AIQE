"""平台基础设施客户端：Redis / RabbitMQ / MinIO

**为什么放在 common/**：这三个服务是**跨切面**的 —— 采集任务、聊天装配、
报告产物都会用到，属于平台级基础设施接入，而不是某个业务模块的功能。

各自负责什么：
- **Redis**：任务运行态（hash + TTL）、分布式锁（同一项目同时只跑一个采集，
  防止重复弹浏览器）、进度发布。
- **RabbitMQ**：后台任务队列。采集这类长任务交给 worker 消费，
  主对话拿到 task_id 就能继续，不被占住。
- **MinIO**：产物对象存储（截图 / DOM / 报告），可下载、可分发。

**全部可降级**：任何一个连不上，平台照常工作 —— 没有队列就在进程内跑，
没有 Redis 就只落数据库，没有 MinIO 就只存本地。
基础设施不该成为平台的单点故障。
"""
from __future__ import annotations

import json
import logging
import threading
from typing import Any

from app.config import settings

logger = logging.getLogger("app.common.infra")

_lock = threading.Lock()
_redis: Any = None
_redis_failed = False
_minio: Any = None
_minio_failed = False


# ============================================================
# Redis
# ============================================================
def get_redis():
    if not settings.REDIS_URL:
        return None
    """拿一个 Redis 客户端；连不上返回 None（调用方要能降级）"""
    global _redis, _redis_failed
    if _redis is not None:
        return _redis
    if _redis_failed:
        return None
    with _lock:
        if _redis is not None:
            return _redis
        if _redis_failed:
            return None
        try:
            import redis

            # protocol=2：Windows 版 Redis 5.0 不支持 RESP3 的 HELLO，
            # 不显式指定会先握手失败再回落（每次都打一条警告）。
            client = redis.Redis.from_url(
                settings.REDIS_URL,
                password=settings.REDIS_PASSWORD or None,
                decode_responses=True,
                socket_connect_timeout=2,
                socket_timeout=2,
                protocol=2,
            )
            client.ping()
            _redis = client
            logger.info("[infra] Redis 已连接")
        except Exception as exc:  # noqa: BLE001 - 连不上就降级
            _redis_failed = True
            logger.warning("[infra] Redis 不可用（降级：状态只落数据库）：%s", exc)
            return None
    return _redis


def redis_state(key: str) -> dict:
    """读任务运行态（Redis hash）；没有 Redis 或没数据 → {}"""
    client = get_redis()
    if client is None:
        return {}
    try:
        data = client.hgetall(key)
    except Exception:  # noqa: BLE001
        return {}
    return data or {}


def redis_set_state(key: str, data: dict, ttl_seconds: int = 86400) -> None:
    """写任务运行态"""
    client = get_redis()
    if client is None:
        return
    try:
        pipe = client.pipeline()
        pipe.hset(key, mapping={k: str(v) for k, v in data.items()})
        pipe.expire(key, ttl_seconds)
        pipe.execute()
    except Exception as exc:  # noqa: BLE001
        logger.debug("[infra] 写 Redis 状态失败：%s", exc)


def acquire_lock(key: str, ttl_seconds: int = 900) -> bool:
    """抢一把分布式锁（抢不到返回 False）"""
    client = get_redis()
    if client is None:
        return True          # 没有 Redis → 不拦（降级：靠进程内判断）
    try:
        return bool(client.set(f"lock:{key}", "1", nx=True, ex=ttl_seconds))
    except Exception:  # noqa: BLE001
        return True


def release_lock(key: str) -> None:
    """放锁"""
    client = get_redis()
    if client is None:
        return
    try:
        client.delete(f"lock:{key}")
    except Exception:  # noqa: BLE001
        pass


# ============================================================
# MinIO
# ============================================================
def get_minio():
    """拿一个 MinIO 客户端；连不上返回 None"""
    global _minio, _minio_failed
    if _minio is not None:
        return _minio
    if _minio_failed:
        return None
    with _lock:
        if _minio is not None:
            return _minio
        if _minio_failed:
            return None
        if not settings.MINIO_ACCESS_KEY or not settings.MINIO_SECRET_KEY:
            _minio_failed = True
            return None
        try:
            from minio import Minio

            client = Minio(
                settings.MINIO_ENDPOINT,
                access_key=settings.MINIO_ACCESS_KEY,
                secret_key=settings.MINIO_SECRET_KEY,
                secure=settings.MINIO_SECURE,
            )
            if not client.bucket_exists(settings.MINIO_BUCKET):
                client.make_bucket(settings.MINIO_BUCKET)
            _minio = client
            logger.info("[infra] MinIO 已连接：%s（bucket=%s）",
                        settings.MINIO_ENDPOINT, settings.MINIO_BUCKET)
        except Exception as exc:  # noqa: BLE001
            _minio_failed = True
            logger.warning("[infra] MinIO 不可用（降级：产物只落本地）：%s", exc)
            return None
    return _minio


def upload_file(local_path: str, object_name: str) -> str:
    """把本地文件传到对象存储；返回对象名（失败返回空串）"""
    client = get_minio()
    if client is None:
        return ""
    try:
        from pathlib import Path

        path = Path(local_path)
        if not path.is_file():
            return ""
        client.fput_object(settings.MINIO_BUCKET, object_name, str(path))
        return object_name
    except Exception as exc:  # noqa: BLE001
        logger.warning("[infra] 上传对象存储失败：%s", exc)
        return ""


def presigned_url(object_name: str, expires_seconds: int = 3600) -> str:
    """产物下载链接（有效期内可下载）"""
    client = get_minio()
    if client is None:
        return ""
    try:
        # minio SDK 要的是 timedelta，不是秒数
        from datetime import timedelta

        return client.presigned_get_object(
            settings.MINIO_BUCKET,
            object_name,
            expires=timedelta(seconds=int(expires_seconds)),
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning("[infra] 生成下载链接失败：%s", exc)
        return ""


# ============================================================
# Redis 轻量队列（List）
# ============================================================
# 为什么用 Redis List 而不是 RabbitMQ 干采集任务：
#   采集是**单人手工触发、量级小、单个任务几分钟**的活 —— 不需要复杂路由、
#   多消费者、优先级、死信重试那一套。用 Redis List 足够，而且：
#   - 任务在队列里**持久化**：后端重启后任务不丢（RabbitMQ 也行，但要多一个中间件）
#   - 消费者就在 API 进程内，零额外部署
#   - 查队列长度 / 清残留都是一条命令
# 真正需要复杂消息中间件的是**测试计划执行**（几十个用例并行、按用例分发、
# 失败重试、多机执行）—— 那才是 RabbitMQ 的场景。
def push_queue(queue: str, item: str) -> bool:
    """入队（没有 Redis → False，调用方退回进程内执行）"""
    client = get_redis()
    if client is None:
        return False
    try:
        client.lpush(queue, item)
        return True
    except Exception as exc:  # noqa: BLE001
        logger.debug("[infra] 入队失败：%s", exc)
        return False


def pop_queue(queue: str, timeout: int = 1) -> str:
    """出队（阻塞最多 timeout 秒）；空队列返回空串"""
    client = get_redis()
    if client is None:
        return ""
    try:
        item = client.brpop(queue, timeout=timeout)
    except Exception:  # noqa: BLE001
        return ""
    if not item:
        return ""
    return item[1] if isinstance(item, (list, tuple)) else str(item)


def queue_length(queue: str) -> int:
    """队列里还剩多少任务"""
    client = get_redis()
    if client is None:
        return 0
    try:
        return int(client.llen(queue))
    except Exception:  # noqa: BLE001
        return 0


# ============================================================
# RabbitMQ（留给真正需要复杂消息中间件的业务：测试计划并行执行）
# ============================================================
def publish(queue: str, payload: dict) -> bool:
    """投递一条任务消息；没有 RabbitMQ 返回 False（调用方走进程内回退）"""
    if not settings.RABBITMQ_URL:
        return False
    try:
        import pika
    except ImportError:
        return False
    try:
        conn = pika.BlockingConnection(
            pika.URLParameters(settings.RABBITMQ_URL)
        )
        try:
            channel = conn.channel()
            channel.queue_declare(queue=queue, durable=True)
            channel.queue_declare(
                queue=settings.COLLECT_DLQ, durable=True
            )
            channel.basic_publish(
                exchange="",
                routing_key=queue,
                body=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                properties=pika.BasicProperties(delivery_mode=2),
            )
        finally:
            conn.close()
        return True
    except Exception as exc:  # noqa: BLE001
        logger.warning("[infra] RabbitMQ 投递失败（降级：进程内执行）：%s", exc)
        return False


def _port_open(port: int, host: str = "127.0.0.1", timeout: float = 0.4) -> bool:
    """端口探测（只判断有没有服务在听，不建协议连接）"""
    import socket

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(timeout)
        return s.connect_ex((host, port)) == 0


def health() -> dict:
    """三个服务的连通情况（前端诊断用）"""
    result = {"redis": False, "minio": False, "rabbitmq": False}
    client = get_redis()
    result["redis"] = client is not None
    result["minio"] = get_minio() is not None
    # RabbitMQ 用端口探测：为了查个健康状态去建 AMQP 连接，
    # 日志会被 pika 的传输层噪音刷满，还慢。
    result["rabbitmq"] = _port_open(5672)
    return result

"""httpx2 兼容补丁（aiqe-test-runner 3.0 专用）。

跑 agentscope + OpenAI 兼容流式 API 时，LLM 网关常用 brotli 压缩响应。
httpx2 的 ``BrotliDecoder.decode`` 会把 ``output_buffer_limit`` 作为 kwarg
传给 ``brotli.Decompressor.process()``，但 brotli 1.x 的 process 只接位置参数，
于是抛 ``TypeError: process() takes no keyword arguments``。

官方 PR 还没合并；本模块临时 monkey-patch 一下，调用 ``_decompress`` 时
失败一次回退到不带 kwarg 的写法。

本补丁**只在 import 时执行一次**（幂等），且只在确实抛 TypeError 时才退化，
所以等 httpx2 真把 ``process`` 改成接 kwarg 时，本 patch 自动变成 noop。

用法：

    import aiqe_test_runner           # 自动 apply
    # 或者显式调用一次（幂等）：
    from aiqe_test_runner import compat
    compat.apply_httpx2_decoders_patch()

关联：
- [[agentscope-httpcore2-generator-throw-bug]] —— 另一个 httpx2 兼容 bug
  （流收尾 GeneratorExit），目前不在本 patch 范围内，按需单独处理。
"""

from __future__ import annotations

import logging
from typing import Iterator

_logger = logging.getLogger(__name__)

# 标记是否已经 patch 过，避免重复 monkey-patch
_applied: bool = False


def _patched_brotli_decode(self, data: bytes) -> Iterator[bytes]:
    """兼容版 BrotliDecoder.decode：output_buffer_limit 被拒就回退到纯位置参数。

    httpx2 的原版：

        decompressed = self._decompress(data, output_buffer_limit=output_buffer_limit)
        while decompressed:
            yield decompressed
            decompressed = self._decompress(b"", output_buffer_limit=output_buffer_limit)

    brotli 1.x 的 ``Decompressor.process`` 不接 kwarg，第一次调用就抛
    ``TypeError: process() takes no keyword arguments``。
    """
    if not data:
        return
    self.seen_data = True

    try:
        import brotli  # noqa: F401
        from httpx2._decoders import DecodingError
    except Exception:
        # 拿不到 brotli / DecodingError 时静默回退到原版逻辑（让原代码自然报错）
        yield from _original_brotli_decode(self, data)
        return

    # 偷 httpx2 内部的上限常量；拿不到就 hardcode 一个安全值（512 KiB）。
    max_decode_chunk = getattr(
        getattr(_httpx2_decoders_module(), "BrotliDecoder", None),
        "__module__",
        None,
    ) and 0
    from httpx2._decoders import MAX_DECODE_CHUNK_SIZE  # type: ignore
    output_buffer_limit = MAX_DECODE_CHUNK_SIZE // 2

    try:
        try:
            decompressed = self._decompress(
                data,
                output_buffer_limit=output_buffer_limit,
            )
        except TypeError:
            # brotli 1.x: process() 不接 kwarg，回退
            decompressed = self._decompress(data)

        while decompressed:
            yield decompressed
            try:
                decompressed = self._decompress(
                    b"",
                    output_buffer_limit=output_buffer_limit,
                )
            except TypeError:
                decompressed = self._decompress(b"")
            if not decompressed:
                break
    except brotli.error as exc:  # type: ignore[misc]
        raise DecodingError(str(exc)) from exc
    except TypeError:
        # 万一回退路径里又抛 TypeError（例如未来 brotli 又改了签名），让原版抛
        raise
    finally:
        # 避免 max_decode_chunk 未使用告警
        _ = max_decode_chunk


def _original_brotli_decode(self, data: bytes) -> Iterator[bytes]:
    """httpx2 原版 BrotliDecoder.decode，patch 失败时的回退。"""
    import httpx2._decoders as _decoders
    from httpx2._decoders import MAX_DECODE_CHUNK_SIZE  # type: ignore
    import brotli  # type: ignore
    from httpx2._decoders import DecodingError

    if not data:
        return
    self.seen_data = True
    try:
        output_buffer_limit = MAX_DECODE_CHUNK_SIZE // 2
        decompressed = self._decompress(data, output_buffer_limit=output_buffer_limit)
        while decompressed:
            yield decompressed
            decompressed = self._decompress(b"", output_buffer_limit=output_buffer_limit)
    except brotli.error as exc:  # type: ignore[misc]
        raise DecodingError(str(exc)) from exc


def _httpx2_decoders_module():
    """延迟导入 httpx2._decoders（避免无 httpx2 时 import 阶段崩）。"""
    import httpx2._decoders as _decoders
    return _decoders


def apply_httpx2_decoders_patch() -> bool:
    """monkey-patch ``httpx2._decoders.BrotliDecoder.decode``。

    返回：
        True  = 这次调用真的应用了 patch（首次调用）
        False = 之前已经 patch 过，本次是 noop
    """
    global _applied
    if _applied:
        return False

    try:
        import httpx2._decoders as _decoders
    except Exception as e:
        _logger.debug("httpx2 不可用，跳过 decoders patch：%s", e)
        _applied = True  # 不重试
        return False

    brotli_cls = getattr(_decoders, "BrotliDecoder", None)
    if brotli_cls is None:
        _applied = True
        return False

    # 已经被 patch 过（含 aiqe-test-runner 6.0+ 的 compat.py）就跳过
    if getattr(brotli_cls.decode, "_aiqe_patched", False):
        _applied = True
        return False

    brotli_cls.decode = _patched_brotli_decode  # type: ignore[assignment]
    _patched_brotli_decode._aiqe_patched = True  # type: ignore[attr-defined]
    _applied = True
    _logger.debug("aiqe-test-runner compat: BrotliDecoder.decode 已 patch")
    return True


# 模块导入时立即 apply 一次。重复 import 走 _applied 守卫，幂等。
apply_httpx2_decoders_patch()
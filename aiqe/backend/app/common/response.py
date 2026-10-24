"""统一响应包装（与前端 {ok, message, data} 格式一致）"""
from typing import Any

from fastapi.responses import JSONResponse


def ok(data: Any = None, message: str = "操作成功") -> dict:
    return {"ok": True, "message": message, "data": data}


def fail(message: str = "操作失败", data: Any = None, http_code: int = 400) -> JSONResponse:
    return JSONResponse(
        status_code=http_code,
        content={"ok": False, "message": message, "data": data},
    )

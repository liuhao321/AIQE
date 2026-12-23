"""统一异常处理：把异常转换为 {ok:false, message:...}"""
import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.common.response import fail
from app.core.exceptions import BizException

logger = logging.getLogger("app.error")


# 常见字段名中文映射
_FIELD_NAMES = {
    "username": "账号",
    "password": "密码",
    "confirm": "确认密码",
    "name": "姓名",
    "phone": "手机号",
    "email": "邮箱",
    "captcha": "验证码",
    "oldPassword": "旧密码",
    "newPassword": "新密码",
}


def _field_label(loc_parts) -> str:
    """从 loc 中提取字段中文名，无法识别时返回原始字段名（去掉 body 前缀）"""
    parts = [str(p) for p in loc_parts if p != "body"]
    if not parts:
        return ""
    raw = parts[-1]
    return _FIELD_NAMES.get(raw, raw)


def _translate_error(err: dict) -> str:
    """把单条 Pydantic 校验错误翻译成中文"""
    etype = err.get("type", "")
    ctx = err.get("ctx") or {}

    if etype == "missing":
        return "为必填项，不能为空"
    if etype == "string_too_short":
        return f"长度不能少于 {ctx.get('min_length')} 个字符"
    if etype == "string_too_long":
        return f"长度不能超过 {ctx.get('max_length')} 个字符"
    if etype == "string_type":
        return "必须是字符串"
    if etype in ("int_type", "int_parsing", "float_type"):
        return "必须是数字"
    if etype == "bool_type":
        return "必须是布尔值"
    if etype == "json_invalid":
        return "请求体 JSON 格式错误"
    if etype == "string_pattern_mismatch":
        return "格式不正确"
    if etype.startswith("greater_than"):
        return f"不能小于 {ctx.get('ge', ctx.get('gt'))}"
    if etype.startswith("less_than"):
        return f"不能大于 {ctx.get('le', ctx.get('lt'))}"
    # 未识别的类型，回退原始 msg
    return err.get("msg", "参数错误")


def _parse_validation_error(exc: RequestValidationError) -> str:
    """把 Pydantic 校验错误翻译成第一条中文消息"""
    try:
        errs = exc.errors()
        if not errs:
            return "请求参数错误"
        first = errs[0]
        label = _field_label(first.get("loc", []))
        reason = _translate_error(first)
        if not label:
            return reason or "请求参数错误"
        return f"{label}{reason}"
    except Exception:
        return "请求参数错误"


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(BizException)
    async def biz_handler(_: Request, exc: BizException):
        return fail(exc.message, data=exc.data, http_code=exc.code)

    @app.exception_handler(RequestValidationError)
    async def validation_handler(_: Request, exc: RequestValidationError):
        return fail(_parse_validation_error(exc), http_code=422)

    @app.exception_handler(StarletteHTTPException)
    async def http_handler(request: Request, exc: StarletteHTTPException):
        # 静态资源路径（/static/...）由 StaticFiles 自己处理 404
        if request.url.path.startswith("/static/"):
            # 直接抛回原 HTTPException，让 StaticFiles 处理
            from fastapi.exception_handlers import http_exception_handler
            return await http_exception_handler(request, exc)
        return fail(exc.detail if isinstance(exc.detail, str) else "请求失败", http_code=exc.status_code)

    @app.exception_handler(Exception)
    async def unhandled_handler(_: Request, exc: Exception):
        logger.exception("Unhandled exception: %s", exc)
        return fail("服务器内部错误", http_code=500)

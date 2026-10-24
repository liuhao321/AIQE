"""业务异常类（统一由 error_handler 转换为 {ok:false, message}）"""


class BizException(Exception):
    """业务异常基类"""
    code: int = 400

    def __init__(self, message: str, code: int | None = None, data: dict | None = None):
        super().__init__(message)
        self.message = message
        if code is not None:
            self.code = code
        self.data = data


class Unauthorized(BizException):
    code = 401


class Forbidden(BizException):
    code = 403


class NotFound(BizException):
    code = 404


class Conflict(BizException):
    code = 409

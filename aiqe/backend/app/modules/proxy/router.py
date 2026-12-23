"""proxy 模块路由：/api/proxy — 接口文档在线调试的请求转发（服务端发出，绕过浏览器 CORS）"""
from fastapi import APIRouter, Depends

from app.common.response import ok
from app.core.deps import get_current_user
from app.modules.proxy import service
from app.modules.proxy.schemas import ProxyRequest

router = APIRouter(prefix="/proxy", tags=["proxy"])


@router.post("/request")
def forward(req: ProxyRequest, _user: dict = Depends(get_current_user)):
    """转发任意 HTTP 请求（需登录），返回状态码/响应头/响应体/耗时"""
    return ok(service.forward_request(
        method=req.method,
        url=req.url,
        headers=req.headers,
        params=req.params,
        body=req.body,
        body_type=req.bodyType or "raw",
        timeout=req.timeout,
    ))

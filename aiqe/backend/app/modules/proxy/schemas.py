"""proxy 模块 schemas：接口在线调试的请求转发"""
from typing import Optional

from pydantic import BaseModel, Field


class ProxyRequest(BaseModel):
    """转发请求体：method + url + headers + params + body"""
    method: str = Field("GET", description="HTTP 方法")
    url: str = Field(..., min_length=1, description="完整 URL")
    headers: Optional[dict] = Field(None, description="请求头 dict")
    params: Optional[dict] = Field(None, description="URL 查询参数 dict")
    body: Optional[str] = Field(None, description="请求体文本（json/raw/form 字符串）")
    bodyType: Optional[str] = Field("raw", description="json | raw | form")
    timeout: float = Field(30.0, gt=0, le=120, description="超时秒数")

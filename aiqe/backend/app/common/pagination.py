"""分页参数解析"""
from fastapi import Query


class Pagination:
    """FastAPI Depends：从 query string 解析 page / pageSize"""

    def __init__(
        self,
        page: int = Query(1, ge=1, description="页码，从 1 开始"),
        pageSize: int = Query(10, ge=1, le=200, description="每页条数，最大 200"),
    ):
        self.page = page
        self.pageSize = pageSize

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.pageSize

    @property
    def limit(self) -> int:
        return self.pageSize

    def to_meta(self, total: int) -> dict:
        return {"page": self.page, "pageSize": self.pageSize, "total": total}

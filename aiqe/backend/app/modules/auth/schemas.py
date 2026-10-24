"""auth 模块的 Pydantic schemas（请求/响应模型）"""
from pydantic import BaseModel, Field


class LoginReq(BaseModel):
    username: str = Field(..., min_length=1, max_length=20)
    password: str = Field(..., min_length=6, max_length=30)


class RegisterReq(BaseModel):
    username: str = Field(..., min_length=3, max_length=20, pattern=r"^[a-zA-Z0-9_]+$")
    password: str = Field(..., min_length=6, max_length=30)
    confirm: str = Field(..., min_length=6, max_length=30)
    name: str = Field(..., min_length=1, max_length=20)
    phone: str = Field(default="", max_length=11)


class UserOut(BaseModel):
    id: str
    username: str
    name: str
    phone: str = ""
    role: str
    status: str
    createdAt: int

    @classmethod
    def from_row(cls, row: dict) -> "UserOut":
        return cls(
            id=row["id"],
            username=row["username"],
            name=row["name"],
            phone=row.get("phone") or "",
            role=row["role"],
            status=row["status"],
            createdAt=int(row["created_at"]),
        )


class LoginResp(BaseModel):
    token: str
    user: UserOut

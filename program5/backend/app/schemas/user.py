from pydantic import BaseModel, Field


class UserUpdateRequest(BaseModel):
    """API-USER-01 更新资料：字段均可选，只改传入项。"""

    nickname: str | None = Field(default=None, min_length=2, max_length=16)
    avatar_url: str | None = Field(default=None, max_length=255)
    college: str | None = Field(default=None, min_length=2, max_length=50)
    grade: str | None = Field(default=None, min_length=2, max_length=20)
    campus_id: int | None = Field(default=None, ge=1)
    phone: str | None = Field(default=None, pattern=r"^1[3-9]\d{9}$")
    password: str | None = Field(default=None, max_length=64, description="修改手机号时的二次验证")

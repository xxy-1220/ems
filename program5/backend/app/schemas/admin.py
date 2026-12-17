from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class ItemReviewRequest(BaseModel):
    """API-ADMIN-02：通过或驳回，驳回必须给原因模板编码。"""

    action: Literal["approve", "reject"]
    reason_code: str | None = None
    note: str | None = Field(default=None, max_length=200)


class UserCreateRequest(BaseModel):
    """API-ADMIN-03：管理员开户，返回一次性初始密码。"""

    student_no: str = Field(min_length=4, max_length=20)
    nickname: str = Field(min_length=1, max_length=32)
    college: str = Field(min_length=1, max_length=50)
    grade: str = Field(min_length=1, max_length=20)
    campus_id: int
    phone: str
    role: Literal["USER", "AUDITOR", "ADMIN"] | None = None


class UserBanRequest(BaseModel):
    """封禁必须填写理由与期限（FR-08-01）。"""

    reason: str = Field(default="")
    until: datetime


class UserUnbanRequest(BaseModel):
    reason: str = Field(default="")


class ReportHandleRequest(BaseModel):
    """API-ADMIN-04：处置动作与结论说明均必填。"""

    action_taken: Literal["DISMISS", "REMOVE", "WARN", "LIMIT", "BAN"]
    note: str = Field(default="")
    days: int | None = None


class DictCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    sort_order: int | None = None
    is_active: bool | None = None
    level: str | None = None
    scope: str | None = None


class DictUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=64)
    sort_order: int | None = None
    is_active: bool | None = None
    level: str | None = None
    scope: str | None = None

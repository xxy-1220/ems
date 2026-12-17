from pydantic import BaseModel, Field

from app.core.crypto import mask_phone_tail
from app.models.user import User, UserRole, UserStatus


class UserProfile(BaseModel):
    id: int
    student_no: str
    nickname: str
    avatar_url: str | None = None
    college: str
    grade: str
    campus_id: int
    phone_masked: str
    role: UserRole
    status: UserStatus
    must_change_pwd: bool
    violation_count: int

    @classmethod
    def from_user(cls, user: User) -> "UserProfile":
        return cls(
            id=user.id,
            student_no=user.student_no,
            nickname=user.nickname,
            avatar_url=user.avatar_url,
            college=user.college,
            grade=user.grade,
            campus_id=user.campus_id,
            phone_masked=mask_phone_tail(user.phone_tail),
            role=user.role,
            status=user.status,
            must_change_pwd=user.must_change_pwd,
            violation_count=user.violation_count,
        )


class LoginRequest(BaseModel):
    student_no: str = Field(min_length=4, max_length=20, pattern=r"^[A-Za-z0-9]+$", examples=["20230001"])
    password: str = Field(min_length=6, max_length=64)


class LoginResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "Bearer"
    expires_in: int
    must_change_pwd: bool
    user: UserProfile


class ChangePasswordRequest(BaseModel):
    old_password: str = Field(min_length=1, max_length=64)
    new_password: str = Field(min_length=6, max_length=64)


class RefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=10)


class RefreshResponse(BaseModel):
    access_token: str
    token_type: str = "Bearer"
    expires_in: int

from typing import Literal

from pydantic import BaseModel, Field

ReportTargetTypeLiteral = Literal["ITEM", "USER"]
ReportReasonLiteral = Literal["FAKE", "BANNED_GOODS", "FRAUD", "HARASS", "INFRINGE", "OTHER"]


class ReportCreateRequest(BaseModel):
    """API-REPORT-01：说明长度与证据数量在 service 校验，便于返回具体提示。"""

    target_type: ReportTargetTypeLiteral
    target_id: int
    reason_type: ReportReasonLiteral
    description: str = Field(default="", max_length=500)
    evidence: list[str] = Field(default_factory=list, max_length=3)

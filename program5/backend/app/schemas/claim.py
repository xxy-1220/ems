from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class ClaimCreateRequest(BaseModel):
    """API-CLAIM-01：认领说明 ≥ 20 字，凭证 ≤ 3 张，有验证问题时必须作答。"""

    description: str = Field(min_length=20, max_length=500)
    features: str = Field(min_length=1, max_length=300)
    evidence_images: list[str] = Field(default_factory=list, max_length=3)
    answer: str | None = Field(default=None, max_length=50)


class ClaimRejectRequest(BaseModel):
    """FR-04-02：驳回必须填写理由。"""

    reason: str = Field(min_length=1, max_length=200)


class ClaimHandoverRequest(BaseModel):
    """API-CLAIM-04：交接双方分别确认交付与收到。"""

    action: Literal["DELIVER", "RECEIVE"]
    place: str | None = Field(default=None, max_length=100)
    time: datetime | None = None

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field


class BidSubmitRequest(BaseModel):
    """API-BID-01：金额区间与议价规则在 service 校验，便于返回中文提示。"""

    bid_price: Decimal = Field(gt=0)
    message: str = Field(min_length=5, max_length=300)
    trade_place: str = Field(min_length=1, max_length=100)
    trade_at: datetime


class BidAcceptRequest(BaseModel):
    """API-BID-03：选择非最高价成交时理由必填（BR-23）。"""

    reason: str | None = Field(default=None, max_length=200)

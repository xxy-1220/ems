from typing import Literal

from pydantic import BaseModel, Field


class OrderConfirmRequest(BaseModel):
    """API-ORDER-03：买家 RECEIVE、卖家 DELIVER，双方各自确认一次。"""

    action: Literal["RECEIVE", "DELIVER"]


class OrderCancelRequest(BaseModel):
    """API-ORDER-04：买家免理由，卖家必填（service 校验角色后判断）。"""

    reason: str | None = Field(default=None, max_length=200)

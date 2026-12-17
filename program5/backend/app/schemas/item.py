from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field

from app.models.item import ItemCondition, ItemType


class ItemImageInput(BaseModel):
    url: str = Field(min_length=1, max_length=255)
    width: int | None = Field(default=None, ge=1, le=20000)
    height: int | None = Field(default=None, ge=1, le=20000)


class ItemUpsertRequest(BaseModel):
    """API-ITEM-01 / API-ITEM-03：创建与编辑共用同一套字段（接口表：编辑入参同创建）。"""

    type: ItemType
    title: str = Field(min_length=4, max_length=40)
    category_id: int = Field(ge=1)
    campus_id: int = Field(ge=1)
    location_text: str = Field(min_length=1, max_length=50)
    happened_at: datetime | None = None
    description: str = Field(min_length=10, max_length=1000)
    price: Decimal | None = Field(default=None, gt=0, max_digits=10, decimal_places=2)
    original_price: Decimal | None = Field(default=None, gt=0, max_digits=10, decimal_places=2)
    item_condition: ItemCondition | None = None
    negotiable: bool = False
    verify_question: str | None = Field(default=None, max_length=30)
    verify_answer: str | None = Field(default=None, max_length=50)
    images: list[ItemImageInput] = Field(default_factory=list, max_length=9)
    submit: bool = Field(default=False, description="true 直接提交审核，false 保存草稿")
    confirm_high_price: bool = Field(default=False, description="标价高于原价 3 倍时的二次确认")


class ItemActionRequest(BaseModel):
    """API-ITEM-05：下架与关闭必须填写原因（PRD FR-02-04）。"""

    reason: str | None = Field(default=None, max_length=100)

from pydantic import BaseModel, Field


class ReviewCreateRequest(BaseModel):
    """API-ORDER-05：1—5 星，内容选填。"""

    score: int
    content: str | None = Field(default=None, max_length=500)

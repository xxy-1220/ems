from pydantic import BaseModel, Field


class NotificationReadRequest(BaseModel):
    """API-MSG-02：批量标记已读。"""

    ids: list[int] = Field(default_factory=list, max_length=100)

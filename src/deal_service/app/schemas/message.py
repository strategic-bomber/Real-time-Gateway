from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.attachment import AttachmentResponse


class MessageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    sender_id: str
    text: str | None
    created_at: datetime
    attachments: list[AttachmentResponse]

class MessageCreate(BaseModel):
    text: str
    attachment_ids: list[int] = Field(default_factory=list)

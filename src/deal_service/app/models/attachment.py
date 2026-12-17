from sqlalchemy import ForeignKey, String, Integer
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

# needed so linter knows other fields exist. sqlite will resolve string names
from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from app.models.deal import Deal    
    from app.models.message import Message
    


class Attachment(Base):
    __tablename__ = "attachments"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)

    # fk to deals
    deal_id: Mapped[str] = mapped_column(
        ForeignKey("deals.id"),
        nullable=False
    )

    # fk to messages
    # it will be null while building the message
    message_id: Mapped[int | None] = mapped_column(
        ForeignKey("messages.id"),
        nullable=True,
    )

    sender_id: Mapped[str] = mapped_column(String, nullable=False)

    # back ORM relationship between Message and attachment
    message: Mapped["Message"] = relationship(back_populates="attachments")
    # back ORM relationship between Deal and attachment
    deal: Mapped["Deal"] = relationship(back_populates="attachments")

    filename: Mapped[str] = mapped_column(String, nullable=False)
    storage_path: Mapped[str] = mapped_column(String, nullable=False)
    content_type: Mapped[str] = mapped_column(String, nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)

    status: Mapped[str] = mapped_column(
        String,
        nullable=False,
        default="uploaded"
    )

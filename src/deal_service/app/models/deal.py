from datetime import datetime, timezone

from sqlalchemy import DateTime, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

# needed so linter knows other fields exist. sqlite will resolve string names
from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from app.models.deal_field import DealField
    from app.models.participant import Participant
    from app.models.message import Message
    from app.models.attachment import Attachment


class Deal(Base):
    __tablename__ = "deals"

    id: Mapped[str] = mapped_column(String, primary_key=True)

    # private status so we can't override it from outside
    _status = mapped_column("status", String, nullable=False)

    ALLOWED_TRANSITIONS = {
        None: {"in_progress"},
        "in_progress" : {"completed"},
        "completed": {"received"},
        "received": set(),
    }

    @property
    def status(self) -> str:
        return self._status

    def change_status(self, new_status: str):
        allowed = self.ALLOWED_TRANSITIONS.get(self._status, set())

        if new_status not in allowed:
            raise ValueError(
                f"Invalid status transition: {self._status} -> {new_status}"
            )

        self._status = new_status

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    # ORM relationship between Deal and DealField
    fields: Mapped[list["DealField"]] = relationship(
        back_populates="deal",
        cascade="all, delete-orphan",
    )

    # ORM relationship between Deal and Participant
    participants: Mapped[list["Participant"]] = relationship(
        back_populates="deal",
        cascade="all, delete-orphan",
    )

    # ORM relationship between Deal and Message
    messages: Mapped[list["Message"]] = relationship(
        back_populates="deal",
        order_by="(Message.created_at, Message.id)",
        cascade="all, delete-orphan",
    )

    # ORM relationship between Deal and Attachments
    attachments: Mapped[list["Attachment"]] = relationship(
        back_populates="deal",
        cascade="all, delete-orphan",
    )

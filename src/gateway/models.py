import json
from datetime import UTC, datetime
from typing import Annotated, Literal, Self

from pydantic import (
    AliasChoices, BaseModel, ConfigDict, Field, JsonValue, StringConstraints,
    field_validator, model_validator,
)

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class EventInput(BaseModel):
    # Опечатка в ключе room не должна превращать событие в общую рассылку.
    model_config = ConfigDict(extra="forbid")

    room: Name | None = None
    event: Name = Field(validation_alias=AliasChoices("event", "event_type"))
    payload: JsonValue

    @field_validator("room")
    @classmethod
    def reject_null(cls, value: str | None) -> str:
        # При отсутствии ключа Pydantic использует значение по умолчанию.
        if value is None:
            raise ValueError("Omit room for broadcast")
        return value

    @field_validator("event")
    @classmethod
    def reject_control_events(cls, value: str) -> str:
        if value in {"ready", "resync_required", "pong"}:
            raise ValueError("Reserved event name")
        return value

    @field_validator("payload")
    @classmethod
    def validate_json(cls, value: JsonValue) -> JsonValue:
        # Отсекаем NaN, бесконечность и битый Unicode до попадания в историю.
        json.dumps(value, allow_nan=False, ensure_ascii=False).encode("utf-8")
        return value


class Event(BaseModel):
    id: str
    timestamp: datetime = Field(default_factory=lambda: datetime.now(UTC))
    room: str
    event: str
    payload: JsonValue


class RoomCommand(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: Literal["subscribe", "unsubscribe", "ping"]
    room: Name | None = None
    last_event_id: str | None = None

    @model_validator(mode="after")
    def require_room(self) -> Self:
        if self.action != "ping" and self.room is None:
            raise ValueError("A room is required")
        return self

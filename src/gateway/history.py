from collections import deque
from time import monotonic
from uuid import uuid4

from .models import Event, EventInput


class History:
    def __init__(self, room: str, limit: int, ttl_seconds: float) -> None:
        self.room = room
        self.limit = limit
        self.ttl_seconds = ttl_seconds
        self._entries: deque[tuple[float, Event]] = deque()
        # После перезапуска старый курсор не совпадёт с ID новой истории.
        self._generation = uuid4().hex[:12]
        self._number = 0
        self._last_removed = self.cursor

    @property
    def cursor(self) -> str:
        return f"{self._generation}:{self.room}:{self._number}"

    def append(self, data: EventInput) -> Event:
        self._number += 1
        event = Event(
            id=self.cursor, room=self.room, event=data.event, payload=data.payload
        )
        # TTL не зависит от перевода системных часов.
        self._entries.append((monotonic() + self.ttl_seconds, event))
        self.prune()
        return event

    def prune(self) -> None:
        now = monotonic()
        while self._entries:
            expires_at, _ = self._entries[0]
            if len(self._entries) <= self.limit and expires_at > now:
                break
            _, removed = self._entries.popleft()
            self._last_removed = removed.id

    def after(self, cursor: str) -> list[Event] | None:
        """None означает, что часть пропуска уже нельзя восстановить."""
        self.prune()
        # Если клиент видел последнюю удалённую запись, всё после неё ещё здесь.
        found = cursor == self._last_removed
        result = []
        for _, event in self._entries:
            if found:
                result.append(event)
            elif event.id == cursor:
                found = True
        return result if found else None

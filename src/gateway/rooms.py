from asyncio import Queue

from .history import History
from .models import Event, EventInput


class EventQueue(Queue[Event | None]):
    """Одна очередь на соединение. None сообщает отправителю о переполнении."""

    def __init__(self, maxsize: int = 128) -> None:
        super().__init__(maxsize)
        self.closed = False

    def push(self, event: Event) -> None:
        if self.closed:
            return
        if self.full():
            # Клиент переподключится с последнего полученного ID.
            self.closed = True
            while not self.empty():
                self.get_nowait()
                self.task_done()
            self.put_nowait(None)
            return
        self.put_nowait(event)

    def discard_room(self, room: str) -> None:
        # Один WS может слушать несколько комнат. Сохраняем порядок в остальных.
        for _ in range(self.qsize()):
            event = self.get_nowait()
            if event is None or event.room != room:
                self.put_nowait(event)
            self.task_done()


class Room:
    def __init__(self, name: str, history_limit: int = 100, ttl_seconds: float = 600) -> None:
        self.name = name
        self.history = History(name, history_limit, ttl_seconds)
        self._subscribers: set[EventQueue] = set()

    def subscribe(self, queue: EventQueue, last_event_id: str | None = None) -> None:
        if queue in self._subscribers:
            return

        # Без await новая публикация не вклинится между историей и подпиской.
        missed = self.history.after(last_event_id) if last_event_id is not None else []
        for event in missed or []:
            queue.push(event)
        queue.push(Event(
            id=self.history.cursor,
            room=self.name,
            event="resync_required" if missed is None else "ready",
            payload=None,
        ))
        self._subscribers.add(queue)

    def unsubscribe(self, queue: EventQueue) -> None:
        self._subscribers.discard(queue)
        queue.discard_room(self.name)

    def publish(self, data: EventInput) -> Event:
        event = self.history.append(data)
        for queue in self._subscribers:
            queue.push(event)
        return event

from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.sse import EventSourceResponse, ServerSentEvent

from .auth import can_read
from .config import QUEUE_SIZE
from .rooms import EventQueue

router = APIRouter()


async def subscribe_to_room(
    request: Request, room: str, token: str = "", last_event_id: str | None = None,
) -> AsyncIterator[EventQueue]:
    if not can_read(token, room):
        raise HTTPException(403, "Subscription forbidden")

    current_room = request.app.state.rooms[room]
    queue = EventQueue(maxsize=QUEUE_SIZE)
    # EventSource передаёт заголовок сам, при ручном открытии используем query.
    cursor = request.headers.get("last-event-id") or last_event_id
    current_room.subscribe(queue, cursor)
    try:
        yield queue
    finally:
        current_room.unsubscribe(queue)


@router.get("/sse", response_class=EventSourceResponse)
async def sse_endpoint(
    queue: Annotated[EventQueue, Depends(subscribe_to_room)],
) -> AsyncIterator[ServerSentEvent]:
    while (event := await queue.get()) is not None:
        yield ServerSentEvent(id=event.id, data=event.model_dump(mode="json"))

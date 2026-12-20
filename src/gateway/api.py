import logging

from fastapi import APIRouter, HTTPException, Request

from .auth import bearer, can_publish
from .models import Event, EventInput
from .rooms import Room

router = APIRouter()
logger = logging.getLogger("uvicorn.error")


@router.get("/ping")
async def ping() -> dict[str, str]:
    return {"message": "pong"}


@router.post("/api/v1/events")
async def publish_event(request: Request, event: EventInput) -> Event | list[Event]:
    rooms: dict[str, Room] = request.app.state.rooms
    token = bearer(request.headers.get("authorization"))
    if not can_publish(token, event.room):
        raise HTTPException(403, "Publication forbidden")

    if event.room is not None and event.room not in rooms:
        raise HTTPException(400, "Unknown room")

    logger.info("Publishing %r to %s", event.event, event.room or "all rooms")
    if event.room is None:
        return [room.publish(event) for room in rooms.values()]
    return rooms[event.room].publish(event)

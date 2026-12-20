import asyncio

from fastapi import APIRouter, WebSocket, WebSocketDisconnect, WebSocketException
from pydantic import ValidationError

from .auth import READ_ROOMS, bearer, can_read
from .config import QUEUE_SIZE
from .models import Event, RoomCommand
from .rooms import EventQueue, Room

router = APIRouter()


@router.websocket("/ws")
async def websocket_endpoint(socket: WebSocket) -> None:
    # Браузер открывает WS с сайта сделки или с нашей страницы GitHub Pages.
    # Консольные клиенты могут передать Authorization вместо query.
    origin = socket.headers.get("origin")
    token = bearer(socket.headers.get("authorization")) or socket.query_params.get("token", "")
    host = socket.headers["host"]
    allowed = {f"http://{host}", f"https://{host}", "https://strategic-bomber.github.io"}
    if token not in READ_ROOMS or (origin and origin not in allowed):
        await socket.close()  # Отказ до accept даст HTTP 403.
        return

    await socket.accept()
    rooms: dict[str, Room] = socket.app.state.rooms
    queue = EventQueue(maxsize=QUEUE_SIZE)
    subscriptions: set[Room] = set()

    async def receive_commands() -> None:
        while True:
            raw = await socket.receive_text()
            try:
                command = RoomCommand.model_validate_json(raw)
            except ValidationError as exc:
                raise WebSocketException(1008, "Invalid command") from exc

            if command.action == "ping":
                queue.push(Event(id="", room="", event="pong", payload=None))
                continue

            if not command.room or not can_read(token, command.room):
                raise WebSocketException(1008, "Subscription forbidden")

            room = rooms[command.room]
            if command.action == "subscribe":
                room.subscribe(queue, command.last_event_id)
                subscriptions.add(room)
            else:
                room.unsubscribe(queue)
                subscriptions.discard(room)

    async def send_events() -> None:
        while (event := await queue.get()) is not None:
            await socket.send_json(event.model_dump(mode="json"))
        raise WebSocketException(1013, "Reconnect with last_event_id")

    # Команды и доставка идут параллельно. При разрыве завершаем обе задачи.
    tasks = (
        asyncio.create_task(receive_commands()),
        asyncio.create_task(send_events()),
    )
    try:
        done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        for task in done:
            task.result()
    except WebSocketDisconnect:
        pass
    finally:
        for task in tasks:
            task.cancel()
        for room in subscriptions:
            room.unsubscribe(queue)
        await asyncio.gather(*tasks, return_exceptions=True)

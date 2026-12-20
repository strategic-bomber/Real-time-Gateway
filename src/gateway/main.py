import asyncio
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from . import api, config, sse, ws
from .rooms import Room


@asynccontextmanager
async def lifespan(app: FastAPI):
    rooms = {
        name: Room(name, config.HISTORY_LIMIT, config.HISTORY_TTL_SECONDS)
        for name in config.ROOMS
    }
    app.state.rooms = rooms

    async def cleanup():
        # Старые записи нужно удалять и в комнатах, где сейчас нет сообщений.
        while True:
            await asyncio.sleep(min(30, config.HISTORY_TTL_SECONDS))
            for room in rooms.values():
                room.history.prune()

    task = asyncio.create_task(cleanup())
    try:
        yield
    finally:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task


app = FastAPI(title="Real-time Gateway", lifespan=lifespan)


@app.exception_handler(RequestValidationError)
async def invalid_request(request: Request, exc: RequestValidationError):
    # Не возвращаем введённые токены и тело запроса вместе с ошибкой.
    error = exc.errors()[0]
    return JSONResponse(status_code=400, content={
        "detail": error["msg"],
        "location": error["loc"],
    })


app.include_router(api.router)
app.include_router(ws.router)
app.include_router(sse.router)

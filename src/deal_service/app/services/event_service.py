import logging

import httpx

from fastapi.encoders import jsonable_encoder

logger = logging.getLogger(__name__)

GATEWAY_URL = "http://localhost:8080"


def publish_event(event: str, room: str, payload: dict):
    body = {
        "event": event,
        "room": room,
        "payload": payload,
    }

    try:
        response = httpx.post(
            f"{GATEWAY_URL}/api/v1/events",
            json=jsonable_encoder(body),
            timeout=5.0,
        )
        response.raise_for_status()

    except httpx.HTTPError:
        logger.exception("Failed to publish event: %s", event)
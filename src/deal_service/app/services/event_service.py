import logging

import httpx
from fastapi.encoders import jsonable_encoder

from app.core.config import GATEWAY_TOKEN, GATEWAY_URL

logger = logging.getLogger(__name__)


def publish_event(event: str, room: str, payload: dict):
    body = {
        "event": event,
        "room": room,
        "payload": payload,
    }

    try:
        response = httpx.post(
            f"{GATEWAY_URL}/api/v1/events",
            headers={"Authorization": f"Bearer {GATEWAY_TOKEN}"},
            json=jsonable_encoder(body),
            timeout=5.0,
            trust_env=False,
        )
        response.raise_for_status()

    except httpx.HTTPError:
        # Сделка уже сохранена. Повторять бизнес-операцию из-за сбоя доставки нельзя.
        logger.exception("Failed to publish event: %s", event)

from .config import GATEWAY_TOKEN, ROOMS

# Учебные токены повторяют участников сделки в seed Яна.
# demo нужен для проверки публикации в отдельной комнате без изменения сделки.
READ_ROOMS = {
    "client-001": {"deal-001"},
    "manager-001": {"deal-001"},
    "demo": {"orders"},
    "observer": set(ROOMS),
}

if not GATEWAY_TOKEN.strip() or GATEWAY_TOKEN in READ_ROOMS:
    raise ValueError("GATEWAY_TOKEN must be a separate, non-empty service token")


def bearer(header: str | None) -> str:
    scheme, _, token = (header or "").partition(" ")
    return token if scheme.lower() == "bearer" else ""


def can_read(token: str, room: str) -> bool:
    return room in READ_ROOMS.get(token, set())


def can_publish(token: str, room: str | None) -> bool:
    # Только внутренний отправитель может публиковать сразу во все комнаты.
    return token == GATEWAY_TOKEN or (token == "demo" and room == "orders")

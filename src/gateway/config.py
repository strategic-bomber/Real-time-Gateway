import os


def positive_int(name: str, default: int) -> int:
    value = int(os.getenv(name, str(default)))
    if value < 1:
        raise ValueError(f"{name} must be positive")
    return value


HISTORY_TTL_SECONDS = positive_int("HISTORY_TTL_SECONDS", 600)
HISTORY_LIMIT = positive_int("HISTORY_LIMIT", 100)
GATEWAY_TOKEN = os.getenv("GATEWAY_TOKEN", "local-publisher")
ROOMS = ("deal-001", "orders")

# На одном WS может идти восстановление сразу по всем комнатам, включая ready.
QUEUE_SIZE = max(128, len(ROOMS) * (HISTORY_LIMIT + 1))

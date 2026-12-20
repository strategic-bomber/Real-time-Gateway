import json
import os
import unittest
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient
from websockets.sync.client import connect

from src.gateway.config import GATEWAY_TOKEN
from src.gateway.main import app
from src.gateway.models import EventInput
from src.gateway.rooms import EventQueue, Room


class GatewayTests(unittest.TestCase):
    def test_fifo_and_replay(self):
        room = Room("orders")
        first, second = EventQueue(), EventQueue()
        room.subscribe(first)
        room.subscribe(second)
        start = second.get_nowait().id
        room.unsubscribe(second)
        first.get_nowait()  # ready
        for number in range(3):
            room.publish(EventInput(event="update", payload=number))
        room.subscribe(second, start)
        for number in range(3):
            event = first.get_nowait()
            self.assertEqual(event.payload, number)
            self.assertEqual(second.get_nowait(), event)

    def test_history_limit_and_ttl(self):
        room = Room("orders", history_limit=2, ttl_seconds=10)
        history = room.history
        start = history.cursor
        with patch("src.gateway.history.monotonic", return_value=0):
            events = [room.publish(EventInput(event="update", payload=n)) for n in range(3)]
            self.assertIsNone(history.after(start))
            self.assertEqual(history.after(events[0].id), events[1:])
        with patch("src.gateway.history.monotonic", return_value=10):
            self.assertIsNone(history.after(events[0].id))
            self.assertEqual(history.after(events[-1].id), [])

    def test_permissions_and_broadcast(self):
        with TestClient(app) as client:
            url = "/api/v1/events"
            event = {"event_type": "update", "payload": 42}
            self.assertEqual(client.get("/sse?room=deal-001&token=demo").status_code, 403)
            client.headers["Authorization"] = "Bearer demo"
            self.assertEqual(client.post(url, json=event).status_code, 403)
            client.headers["Authorization"] = f"Bearer {GATEWAY_TOKEN}"
            self.assertEqual(client.post(url, json={**event, "room": None}).status_code, 400)
            result = client.post(url, json=event)
            self.assertEqual({e["room"] for e in result.json()}, {"orders", "deal-001"})

    @unittest.skipUnless(os.getenv("DEMO_URL"), "Требуется свежий тестовый стенд Compose")
    def test_deal_update_reaches_both_transports(self):
        # Только для отдельной тестовой сделки. Проверяем всю цепочку через Nginx.
        base = os.environ["DEMO_URL"]
        room = "deal-001"
        with httpx.Client(base_url=base, timeout=5, trust_env=False) as client, connect(
            base.replace("http", "ws", 1) + "/ws?token=manager-001", proxy=None,
        ) as ws, client.stream("GET", f"/sse?room={room}&token=manager-001") as sse:
            ws.send(json.dumps({"action": "subscribe", "room": room}))
            self.assertEqual(json.loads(ws.recv(timeout=5))["event"], "ready")
            events = (json.loads(line[5:]) for line in sse.iter_lines() if line.startswith("data:"))
            self.assertEqual(next(events)["event"], "ready")

            response = client.patch(
                f"/deals/{room}/fields/brand",
                headers={"X-User-ID": "client-001"},
                json={"value": "Volvo"},
            )
            response.raise_for_status()
            event = json.loads(ws.recv(timeout=5))
            self.assertEqual(event, next(events))
            self.assertEqual(event["event"], "field.updated")
            self.assertEqual(event["payload"]["value"], "Volvo")

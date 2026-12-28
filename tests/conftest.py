"""Общие заготовки: чистая база в памяти и поддельные серверы Telegram и Claude."""
import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))

import config  # noqa: E402
import db  # noqa: E402
import telegram_api  # noqa: E402


@pytest.fixture(autouse=True)
def safe_settings(monkeypatch):
    """Тесты никогда не используют настоящие ключи и адреса из .env."""
    monkeypatch.setattr(config, "TELEGRAM_BOT_TOKEN", "test-token")
    monkeypatch.setattr(config, "TELEGRAM_CHAT_ID", "100")
    monkeypatch.setattr(config, "ANTHROPIC_API_KEY", "")
    monkeypatch.setattr(config, "AI_MODEL", "claude-opus-5-6")
    monkeypatch.setattr(config, "AI_DAILY_LIMIT_USD", 0.50)
    monkeypatch.setattr(config, "ORDERS_CSV_URL", "")
    monkeypatch.setattr(config, "WATCH_TASKS", ["expenses"])
    monkeypatch.setattr(config, "WATCH_BOT", False)
    monkeypatch.setattr(telegram_api, "API_URL", "http://127.0.0.1:9")  # никуда не ведёт


@pytest.fixture
def conn():
    connection = db.connect(":memory:")
    yield connection
    connection.close()


class FakeServer:
    """Настоящий HTTP-сервер на этом компьютере, который отвечает заготовленным ответом."""

    def __init__(self):
        self.requests = []          # что нам прислали: (адрес, данные)
        self.reply = lambda path, data: (200, {})
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                body = self.rfile.read(int(self.headers["Content-Length"]))
                data = json.loads(body)
                outer.requests.append((self.path, data))
                status, answer = outer.reply(self.path, data)
                payload = json.dumps(answer).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, *args):
                pass

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


@pytest.fixture
def telegram(monkeypatch):
    """Поддельный Telegram. Отправленные тексты лежат в telegram.sent()."""
    server = FakeServer()
    server.updates = []
    server.reply = lambda path, data: (
        200, {"ok": True, "result": server.updates if path.endswith("getUpdates") else {}})
    server.sent = lambda: [d["text"] for p, d in server.requests if p.endswith("sendMessage")]
    monkeypatch.setattr(telegram_api, "API_URL", server.url)
    yield server
    server.close()


@pytest.fixture
def claude(monkeypatch):
    """Поддельный Claude. Ответ задаётся через claude.say(...)."""
    server = FakeServer()

    def say(text, stop_reason="end_turn"):
        server.reply = lambda path, data: (200, {
            "id": "msg_test", "type": "message", "role": "assistant", "model": data["model"],
            "content": [{"type": "text", "text": text}],
            "stop_reason": stop_reason, "stop_sequence": None,
            "usage": {"input_tokens": 1000, "output_tokens": 200},
        })

    server.say = say
    monkeypatch.setattr(config, "ANTHROPIC_API_KEY", "test-key")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    monkeypatch.setenv("ANTHROPIC_BASE_URL", server.url)
    yield server
    server.close()

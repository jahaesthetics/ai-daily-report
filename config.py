"""Все настройки в одном месте. Секреты читаются из файла .env."""
import os
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from dotenv import load_dotenv

# Чтобы русские буквы и значки печатались и в журнал на Windows
for stream in (sys.stdout, sys.stderr):
    if hasattr(stream, "reconfigure"):
        stream.reconfigure(encoding="utf-8")

BASE_DIR = Path(__file__).parent
load_dotenv(BASE_DIR / ".env")

TIMEZONE = ZoneInfo("Asia/Tashkent")
DB_PATH = os.getenv("DB_PATH") or str(BASE_DIR / "data" / "report.db")

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "").strip()

ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "").strip()
AI_MODEL = os.getenv("AI_MODEL", "").strip() or "claude-opus-5-6"
AI_DAILY_LIMIT_USD = float(os.getenv("AI_DAILY_LIMIT_USD") or 0.50)

# Цена за 1 миллион токенов в долларах: (вход, выход).
# Проверено 28.12.2026: https://platform.claude.com/docs/en/about-claude/pricing
AI_PRICES = {
    "claude-opus-5-6": (4.00, 20.00),
    "claude-sonnet-5-6": (2.00, 10.00),
    "claude-haiku-5-5": (0.10, 0.50),
}

ORDERS_CSV_URL = os.getenv("ORDERS_CSV_URL", "").strip()

WATCH_TASKS = [t.strip() for t in os.getenv("WATCH_TASKS", "expenses").split(",") if t.strip()]
WATCH_BOT = os.getenv("WATCH_BOT", "yes").strip().lower() == "yes"
HEALTHCHECK_URL = os.getenv("HEALTHCHECK_URL", "").strip()

# Отчёты: за какой день (0 = сегодня, 1 = вчера) и к какому времени должны прийти.
TASKS = {
    "expenses": {"title": "Мои расходы", "days_ago": 0, "deadline": "21:30"},
    "shop": {"title": "Продажи магазина", "days_ago": 1, "deadline": "09:30"},
}


def now():
    """Текущее время в Ташкенте."""
    return datetime.now(TIMEZONE)

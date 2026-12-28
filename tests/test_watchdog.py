from datetime import datetime, timedelta

import pytest

import config
import daily_report
import db
import telegram_api
import watchdog

EVENING = datetime(2026, 12, 28, 22, 0, tzinfo=config.TIMEZONE)


def test_missed_report_gives_one_alert_then_recovery(conn, telegram):
    watchdog.check_all(conn, EVENING - timedelta(hours=1))
    assert telegram.sent() == []                    # срок ещё не вышел
    watchdog.check_all(conn, EVENING)
    watchdog.check_all(conn, EVENING + timedelta(minutes=5))
    assert len(telegram.sent()) == 1                # второй раз не повторяем
    assert "не запускался" in telegram.sent()[0]

    daily_report.run(conn, "expenses", EVENING.date())
    watchdog.check_all(conn, EVENING + timedelta(minutes=10))
    assert "✅ Исправлено" in telegram.sent()[-1]


def test_new_day_is_not_called_fixed(conn, telegram):
    watchdog.check_all(conn, EVENING)
    watchdog.check_all(conn, EVENING + timedelta(hours=3))
    assert len(telegram.sent()) == 1


def add_run(conn, status, started, cost=0.0):
    conn.execute(
        "INSERT INTO runs (task, report_day, started_at, status, cost_usd, error) "
        "VALUES ('expenses', '2026-12-28', ?, ?, ?, 'причина')",
        (started.isoformat(timespec="seconds"), status, cost))


def test_failed_and_stuck_reports(conn, telegram):
    add_run(conn, "failed", EVENING)
    assert "причина" in str(watchdog.check_all(conn, EVENING))
    add_run(conn, "running", EVENING)
    assert watchdog.check_all(conn, EVENING + timedelta(minutes=5)) == {}
    assert "завис" in str(watchdog.check_all(conn, EVENING + timedelta(minutes=11)))


def test_silent_bot(conn, telegram, monkeypatch):
    monkeypatch.setattr(config, "WATCH_BOT", True)
    monkeypatch.setattr(config, "WATCH_TASKS", [])
    db.set_state(conn, "bot_heartbeat", EVENING.isoformat())
    assert watchdog.check_all(conn, EVENING + timedelta(minutes=4)) == {}
    assert "Бот молчит" in str(watchdog.check_all(conn, EVENING + timedelta(minutes=6)))


def test_cost_limit(conn, telegram):
    add_run(conn, "ok", EVENING, cost=0.60)
    assert "$0.60" in str(watchdog.check_all(conn, EVENING))


def test_alert_is_repeated_if_telegram_was_down(conn, telegram, monkeypatch):
    working_url = telegram_api.API_URL
    monkeypatch.setattr(telegram_api, "API_URL", "http://127.0.0.1:9")
    with pytest.raises(telegram_api.TelegramError):
        watchdog.check_all(conn, EVENING)
    monkeypatch.setattr(telegram_api, "API_URL", working_url)
    watchdog.check_all(conn, EVENING)
    assert len(telegram.sent()) == 1

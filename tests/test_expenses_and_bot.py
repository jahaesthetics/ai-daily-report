import pytest

import bot
import config
import telegram_api
from expenses import ExpenseError, parse_expense


@pytest.mark.parametrize("text, amount, category", [
    ("обед 45000", 45_000, "Еда"),
    ("45 000 обед", 45_000, "Еда"),
    ("45.000 продукты", 45_000, "Еда"),
    ("такси 20 тысяч", 20_000, "Транспорт"),
    ("taksi 20 ming", 20_000, "Транспорт"),
    ("кофе 25к", 25_000, "Еда"),
    ("аренда 1,5 млн", 1_500_000, "Дом"),
    ("подарок 100 000 сум", 100_000, "Другое"),
])
def test_understands_expense(text, amount, category):
    assert parse_expense(text)[:2] == (amount, category)


@pytest.mark.parametrize("text", ["привет", "2 кофе 50000", "такси 20", "обед 0"])
def test_asks_again_instead_of_guessing(text):
    with pytest.raises(ExpenseError):
        parse_expense(text)


def message(update_id, chat_id, text):
    return {"update_id": update_id, "message": {"chat": {"id": chat_id}, "text": text}}


def test_bot_saves_expense_and_answers(conn, telegram):
    telegram.updates = [message(7, 100, "обед 45000")]
    bot.step(conn)
    assert conn.execute("SELECT amount FROM expenses").fetchone()["amount"] == 45_000
    assert "45 000 сум" in telegram.sent()[0]
    # Следующий запрос идёт уже после сообщения 7, значит оно не запишется дважды
    telegram.updates = []
    bot.step(conn)
    assert telegram.requests[-1][1]["offset"] == 8


def test_expense_is_not_lost_when_answer_fails(conn, telegram):
    telegram.updates = [message(1, 100, "обед 45000")]
    normal = telegram.reply
    telegram.reply = lambda path, data: (
        (200, {"ok": False, "description": "сбой"}) if path.endswith("sendMessage")
        else normal(path, data))
    bot.step(conn)
    assert conn.execute("SELECT COUNT(*) AS n FROM expenses").fetchone()["n"] == 1


def test_bot_ignores_strangers(conn, telegram):
    telegram.updates = [message(1, 999, "/today"), message(2, 999, "обед 45000")]
    bot.step(conn)
    assert telegram.sent() == []
    assert conn.execute("SELECT COUNT(*) AS n FROM expenses").fetchone()["n"] == 0


def test_bot_tells_chat_id_during_setup(conn, telegram, monkeypatch):
    monkeypatch.setattr(config, "TELEGRAM_CHAT_ID", "")
    telegram.updates = [message(1, 555, "/start")]
    bot.step(conn)
    assert "555" in telegram.sent()[0]


def test_undo_removes_last_expense(conn):
    bot.make_answer(conn, "обед 45000")
    bot.make_answer(conn, "такси 20000")
    assert "такси" in bot.make_answer(conn, "/undo")
    assert [r["note"] for r in conn.execute("SELECT note FROM expenses")] == ["обед"]


def test_secret_token_is_not_in_error_text():
    with pytest.raises(telegram_api.TelegramError) as error:
        telegram_api.send_message("привет")
    assert "test-token" not in str(error.value)

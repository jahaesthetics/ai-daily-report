"""Telegram-бот для записи расходов. Работает постоянно и отвечает только владельцу."""
import time

import config
import costs
import db
import report
import telegram_api
from expenses import ExpenseError, parse_expense

HELP = """Пиши расходы обычными словами:
обед 45000
такси 20 тысяч
аренда 1,5 млн

/today — расходы за сегодня
/undo — удалить последнюю запись
/cost — запуски и стоимость ИИ
/help — эта подсказка"""


def undo_last(conn):
    row = conn.execute("SELECT * FROM expenses ORDER BY id DESC LIMIT 1").fetchone()
    if row is None:
        return "Удалять нечего: записей нет."
    conn.execute("DELETE FROM expenses WHERE id = ?", (row["id"],))
    return f"Удалил: {row['note']}, {report.money(row['amount'])} ({row['day']})"


def make_answer(conn, text):
    """Получает текст сообщения, возвращает ответ бота."""
    today = config.now().date()
    command = text.split()[0].split("@")[0].lower() if text.strip() else ""
    if command in ("/start", "/help"):
        return HELP
    if command == "/today":
        return report.expenses_report(conn, today)
    if command == "/undo":
        return undo_last(conn)
    if command == "/cost":
        return costs.costs_report(conn)
    if command.startswith("/"):
        return "Такой команды нет. Список команд: /help"

    try:
        amount, category, note = parse_expense(text)
    except ExpenseError as error:
        return str(error)
    conn.execute(
        "INSERT INTO expenses (day, amount, category, note) VALUES (?, ?, ?, ?)",
        (today.isoformat(), amount, category, note),
    )
    return f"✅ Записал: {note}, {report.money(amount)} ({category})\nОшибка? /undo"


def handle_update(conn, update):
    """Обрабатывает одно сообщение."""
    message = update.get("message") or {}
    chat_id = str(message.get("chat", {}).get("id", ""))
    text = message.get("text", "")

    if not config.TELEGRAM_CHAT_ID and chat_id:
        answer = f"Твой chat id: {chat_id}\nВпиши его в .env (TELEGRAM_CHAT_ID) и перезапусти бота."
    elif chat_id != config.TELEGRAM_CHAT_ID:
        answer = None               # чужим не отвечаем: здесь личные расходы
    elif not text:
        answer = "Пока понимаю только текст. Подсказка: /help"
    else:
        answer = make_answer(conn, text)

    # Запись расхода и номер сообщения сохраняются вместе. Если бот упадёт,
    # после запуска он не запишет один и тот же расход дважды.
    db.set_state(conn, "telegram_offset", update["update_id"] + 1)
    conn.commit()
    if answer:
        telegram_api.send_message(answer, chat_id)


def step(conn, wait_seconds=30):
    """Один круг работы: отметить пульс, забрать сообщения, ответить."""
    offset = int(db.get_state(conn, "telegram_offset") or 0)
    updates = telegram_api.get_updates(offset, wait_seconds)
    # Пульс ставим после удачной связи: так сторож заметит и потерю связи с Telegram
    db.set_state(conn, "bot_heartbeat", config.now().isoformat(timespec="seconds"))
    conn.commit()
    for update in updates:
        try:
            handle_update(conn, update)
        except telegram_api.TelegramError as error:
            print(f"Ответ не отправлен: {error}")


def main():
    if not config.TELEGRAM_BOT_TOKEN:
        print("Нет TELEGRAM_BOT_TOKEN. Получи токен у @BotFather и впиши его в файл .env")
        return
    conn = db.connect()
    print("Бот запущен. Остановить: Ctrl+C")
    while True:
        try:
            step(conn)
        except telegram_api.TelegramError as error:
            print(f"{error}. Повторю через 5 секунд")
            time.sleep(5)
        except KeyboardInterrupt:
            print("Бот остановлен")
            return


if __name__ == "__main__":
    main()

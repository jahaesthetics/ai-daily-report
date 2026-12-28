"""Подключает бота: проверяет токен, сам узнаёт твой chat id и записывает всё в .env.

Токен нигде не печатается и хранится только в файле .env на этом компьютере.
"""
import getpass
import re
import secrets
import shutil
import time

import config
import telegram_api

ENV_FILE = config.BASE_DIR / ".env"
EXAMPLE_FILE = config.BASE_DIR / ".env.example"
WAIT_SECONDS = 300


def save_setting(name, value):
    """Меняет одну строку в .env, остальные настройки и подсказки не трогает."""
    if not ENV_FILE.exists():
        shutil.copy(EXAMPLE_FILE, ENV_FILE)
    text = ENV_FILE.read_text(encoding="utf-8")
    line = f"{name}={value}"
    if re.search(rf"^{name}=.*$", text, flags=re.MULTILINE):
        text = re.sub(rf"^{name}=.*$", lambda _: line, text, flags=re.MULTILINE)
    else:
        text = text.rstrip("\n") + f"\n{line}\n"
    ENV_FILE.write_text(text, encoding="utf-8", newline="\n")


def find_chat_id(code, wait_seconds=WAIT_SECONDS):
    """Ждёт сообщение «/start код». Код случайный, поэтому владельцем не станет чужой человек."""
    offset = 0
    stop_at = time.monotonic() + wait_seconds
    while time.monotonic() < stop_at:
        for update in telegram_api.get_updates(offset, wait_seconds=10):
            offset = update["update_id"] + 1
            message = update.get("message") or {}
            if message.get("text") == f"/start {code}":
                telegram_api.get_updates(offset, wait_seconds=0)    # отметить как прочитанное
                return str(message["chat"]["id"])
    return None


def main():
    print("Вставь токен от @BotFather и нажми Enter. Символы на экране не появятся, это нормально.")
    token = getpass.getpass("Токен: ").strip()
    config.TELEGRAM_BOT_TOKEN = token
    try:
        name = telegram_api.call("getMe", {})["username"]
        code = secrets.token_hex(4)
        print(f"\nТокен подошёл, бот @{name}.")
        print(f"Открой ссылку и нажми «Запустить» (Start):\nhttps://t.me/{name}?start={code}")
        chat_id = find_chat_id(code)
        if chat_id is None:
            print("Не дождался сообщения. Запусти программу ещё раз.")
            return
        telegram_api.send_message("✅ Бот подключён. Скоро можно будет записывать расходы.", chat_id)
    except telegram_api.TelegramError as error:
        print(f"{error}. Проверь токен и запусти программу ещё раз.")
        return
    save_setting("TELEGRAM_CHAT_ID", chat_id)
    save_setting("TELEGRAM_BOT_TOKEN", token)
    print("Готово: настройки записаны в .env")


if __name__ == "__main__":
    main()

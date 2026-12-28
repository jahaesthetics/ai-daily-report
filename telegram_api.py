"""Отправка и получение сообщений Telegram."""
import requests

import config

API_URL = "https://api.telegram.org"
MAX_LENGTH = 4000       # Telegram принимает до 4096 символов в одном сообщении


class TelegramError(Exception):
    pass


def call(method, params, wait=30):
    """Один запрос к Telegram Bot API. wait: сколько секунд ждать ответа."""
    url = f"{API_URL}/bot{config.TELEGRAM_BOT_TOKEN}/{method}"
    try:
        data = requests.post(url, json=params, timeout=wait).json()
    except (requests.RequestException, ValueError) as error:
        # Адрес содержит секретный токен, поэтому в журнал пишем только тип ошибки
        raise TelegramError(f"Нет связи с Telegram: {type(error).__name__}") from None
    if not data.get("ok"):
        raise TelegramError(f"Telegram отказал: {data.get('description', 'без объяснения')}")
    return data["result"]


def send_message(text, chat_id=None):
    chat_id = chat_id or config.TELEGRAM_CHAT_ID
    if not config.TELEGRAM_BOT_TOKEN or not chat_id:
        print("--- Telegram не настроен, печатаю на экран ---")
        print(text)
        return
    for start in range(0, len(text), MAX_LENGTH):
        call("sendMessage", {"chat_id": chat_id, "text": text[start:start + MAX_LENGTH]})


def get_updates(offset, wait_seconds=30):
    """Ждёт новые сообщения до wait_seconds секунд."""
    params = {"offset": offset, "timeout": wait_seconds, "allowed_updates": ["message"]}
    return call("getUpdates", params, wait=wait_seconds + 15)

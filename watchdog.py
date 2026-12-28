"""Сторож: проверяет, что отчёты уходят, бот жив, а ИИ не тратит лишнего.

Запускается каждые 5 минут. О проблеме пишет один раз, потом один раз о восстановлении.
"""
import sys
from datetime import datetime, timedelta

import requests

import config
import db
import telegram_api

BOT_SILENCE = timedelta(minutes=5)      # бот отмечается примерно раз в 30 секунд
MAX_RUN_TIME = timedelta(minutes=10)    # дольше отчёт готовиться не должен
PROBLEM = "problem:"                    # так в базе помечены открытые проблемы


def check_reports(conn, now):
    """Ищет отчёты, которые упали, зависли, не вышли вовремя или ушли без вывода ИИ."""
    problems = {}
    for task in config.WATCH_TASKS:
        settings = config.TASKS[task]
        day = (now.date() - timedelta(days=settings["days_ago"])).isoformat()
        title = f"Отчёт «{settings['title']}» за {day}"
        last = conn.execute(
            "SELECT * FROM runs WHERE task = ? AND report_day = ? ORDER BY id DESC LIMIT 1",
            (task, day),
        ).fetchone()
        key = f"{task}:{day}"

        if last is None:
            if now.strftime("%H:%M") >= settings["deadline"]:
                problems[key] = f"{title} не запускался, а ждали до {settings['deadline']}"
        elif last["status"] == "failed":
            problems[key] = f"{title} не отправлен. {last['error']}"
        elif last["status"] == "running":
            if now - datetime.fromisoformat(last["started_at"]) > MAX_RUN_TIME:
                problems[key] = f"{title} завис: начат в {last['started_at'][11:16]}"
        elif last["status"] == "no_ai" and config.ANTHROPIC_API_KEY:
            problems[f"{key}:ai"] = f"{title} ушёл без вывода ИИ: {last['error']}"
    return problems


def check_bot(conn, now):
    if not config.WATCH_BOT:
        return {}
    heartbeat = db.get_state(conn, "bot_heartbeat")
    if heartbeat is None:
        return {"bot": "Бот ещё ни разу не вышел на связь"}
    if now - datetime.fromisoformat(heartbeat) > BOT_SILENCE:
        return {"bot": f"Бот молчит с {heartbeat[:16].replace('T', ' ')}"}
    return {}


def check_costs(conn, now):
    today = now.date().isoformat()
    spent = conn.execute(
        "SELECT COALESCE(SUM(cost_usd), 0) AS total FROM runs WHERE started_at >= ?", (today,)
    ).fetchone()["total"]
    if spent > config.AI_DAILY_LIMIT_USD:
        return {f"cost:{today}": f"ИИ потратил за день ${spent:.2f}, "
                                 f"лимит ${config.AI_DAILY_LIMIT_USD:.2f}"}
    return {}


def check_all(conn, now=None):
    now = now or config.now()
    problems = {**check_reports(conn, now), **check_bot(conn, now), **check_costs(conn, now)}
    known = {
        row["key"].removeprefix(PROBLEM): row["value"]
        for row in conn.execute("SELECT * FROM state WHERE key LIKE ?", (PROBLEM + "%",))
    }

    # Сначала отправляем, потом запоминаем: если Telegram недоступен, попробуем ещё раз
    for key, text in problems.items():
        if key not in known:
            telegram_api.send_message(f"🚨 {text}")
            db.set_state(conn, PROBLEM + key, text)
            conn.commit()
    for key, text in known.items():
        if key not in problems:
            if is_fixed(conn, key):
                telegram_api.send_message(f"✅ Исправлено: {text}")
            db.delete_state(conn, PROBLEM + key)
            conn.commit()
    return problems


def is_fixed(conn, key):
    """Правда починилось или просто сменился день? Во втором случае не радуемся."""
    if key == "bot":
        return True
    task, _, day = key.removesuffix(":ai").partition(":")
    good = ("ok",) if key.endswith(":ai") else ("ok", "no_ai")
    last = conn.execute(
        "SELECT status FROM runs WHERE task = ? AND report_day = ? ORDER BY id DESC LIMIT 1",
        (task, day),
    ).fetchone()
    return last is not None and last["status"] in good


def main():
    problems = check_all(db.connect())
    for text in problems.values():
        print(text, file=sys.stderr)
    if config.HEALTHCHECK_URL:
        # Внешний сервис поднимет тревогу, если перестанет работать сам сторож или весь сервер
        requests.get(config.HEALTHCHECK_URL, timeout=10)
    print(f"{config.now():%H:%M} проверка завершена, проблем: {len(problems)}")


if __name__ == "__main__":
    main()

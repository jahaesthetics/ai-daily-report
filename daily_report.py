"""Готовит и отправляет один отчёт. Эту программу по расписанию запускает cron.

Примеры:
    python daily_report.py shop
    python daily_report.py expenses --day 2026-12-28 --force
"""
import argparse
import sys
from datetime import date, timedelta

import ai
import config
import db
import orders
import report
import telegram_api


def already_sent(conn, task, day):
    return conn.execute(
        "SELECT 1 FROM runs WHERE task = ? AND report_day = ? AND status IN ('ok', 'no_ai')",
        (task, day.isoformat()),
    ).fetchone() is not None


def run(conn, task, day=None, force=False):
    """Считает, дополняет выводом ИИ, отправляет и записывает запуск в журнал."""
    day = day or config.now().date() - timedelta(days=config.TASKS[task]["days_ago"])
    if already_sent(conn, task, day) and not force:
        print(f"Отчёт «{task}» за {day} уже отправлен. Повторить: --force")
        return "skipped"

    run_id = conn.execute(
        "INSERT INTO runs (task, report_day, started_at, status) VALUES (?, ?, ?, 'running')",
        (task, day.isoformat(), config.now().isoformat(timespec="seconds")),
    ).lastrowid
    conn.commit()       # запись нужна сразу: если программа зависнет, сторож это увидит

    result = ai.AiResult()
    try:
        if task == "shop" and config.ORDERS_CSV_URL:
            orders.download_orders(conn, config.ORDERS_CSV_URL)
        text = report.REPORTS[task](conn, day)
        result = ai.write_summary(text)
        if result.text:
            text += f"\n\n💡 Вывод ИИ: {result.text}"
        telegram_api.send_message(text)
        status, error = ("ok", None) if result.text else ("no_ai", result.problem)
    except Exception as problem:        # любой сбой должен попасть в журнал
        conn.rollback()
        status, error = "failed", f"{type(problem).__name__}: {problem}"

    conn.execute(
        "UPDATE runs SET finished_at = ?, status = ?, model = ?, input_tokens = ?, "
        "output_tokens = ?, cost_usd = ?, error = ? WHERE id = ?",
        (config.now().isoformat(timespec="seconds"), status, result.model,
         result.input_tokens, result.output_tokens, result.cost_usd, error, run_id),
    )
    conn.commit()
    if error:
        print(f"{status}: {error}", file=sys.stderr)
    return status


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Отправить ежедневный отчёт")
    parser.add_argument("task", choices=list(config.TASKS))
    parser.add_argument("--day", type=date.fromisoformat, help="день в виде 2026-12-28")
    parser.add_argument("--force", action="store_true", help="отправить повторно")
    args = parser.parse_args()
    if run(db.connect(), args.task, args.day, args.force) == "failed":
        sys.exit(1)

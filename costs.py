"""Показывает, сколько было запусков, сбоев и сколько стоил ИИ."""
from datetime import timedelta

import config
import db


def costs_report(conn, days=30):
    first_day = (config.now() - timedelta(days=days - 1)).date().isoformat()
    rows = conn.execute(
        "SELECT task, COUNT(*) AS total, SUM(status = 'failed') AS failed, "
        "SUM(input_tokens) AS tokens_in, SUM(output_tokens) AS tokens_out, "
        "COALESCE(SUM(cost_usd), 0) AS cost, SUM(input_tokens > 0) AS ai_runs, "
        "SUM(input_tokens > 0 AND cost_usd IS NULL) AS no_price "
        "FROM runs WHERE started_at >= ? GROUP BY task ORDER BY task", (first_day,)
    ).fetchall()
    if not rows:
        return "Запусков ещё не было."
    lines = [f"💵 Работа и стоимость ИИ за {days} дней"]
    for row in rows:
        lines += ["", config.TASKS[row["task"]]["title"],
                  f"• запусков: {row['total']}, со сбоем: {row['failed']}",
                  f"• токены: вход {row['tokens_in']}, выход {row['tokens_out']}",
                  f"• стоимость ИИ: ${row['cost']:.4f}"]
        if row["ai_runs"]:
            lines.append(f"• в среднем за запуск с ИИ: ${row['cost'] / row['ai_runs']:.4f}")
        if row["no_price"]:
            lines.append(f"• у {row['no_price']} запусков цена модели неизвестна, в сумму не вошли")
    return "\n".join(lines)


if __name__ == "__main__":
    print(costs_report(db.connect()))

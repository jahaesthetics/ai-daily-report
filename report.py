"""Считает цифры отчёта. Здесь нет ИИ: сложение и проценты надёжнее и дешевле делать кодом."""
from datetime import timedelta


def money(amount):
    """1250000 -> '1 250 000 сум'"""
    return f"{round(amount):,}".replace(",", " ") + " сум"


def change(new, old):
    """Сравнение с прошлым значением: '+12%', '-5%'."""
    if not old:
        return "сравнить не с чем"
    percent = round((new - old) / old * 100)
    return f"{percent:+d}%"


def sum_by_day(conn, table, first_day, last_day, where="1=1"):
    """Сумма за каждый день периода. Дни без записей считаются нулём."""
    rows = conn.execute(
        f"SELECT day, SUM(amount) AS total FROM {table} "
        f"WHERE day BETWEEN ? AND ? AND {where} GROUP BY day",
        (first_day.isoformat(), last_day.isoformat()),
    ).fetchall()
    found = {row["day"]: row["total"] for row in rows}
    days = (last_day - first_day).days + 1
    return [found.get((first_day + timedelta(days=i)).isoformat(), 0) for i in range(days)]


def week_average(conn, table, day, where="1=1"):
    """Среднее за 7 дней до отчётного дня. None, если записей тогда ещё не было."""
    first_day, last_day = day - timedelta(days=7), day - timedelta(days=1)
    earliest = conn.execute(f"SELECT MIN(day) AS d FROM {table}").fetchone()["d"]
    if earliest is None or earliest > first_day.isoformat():
        return None         # полной недели ещё нет, среднее было бы обманом
    return sum(sum_by_day(conn, table, first_day, last_day, where)) / 7


def expenses_report(conn, day):
    rows = conn.execute(
        "SELECT category, SUM(amount) AS total, COUNT(*) AS count FROM expenses "
        "WHERE day = ? GROUP BY category ORDER BY total DESC", (day.isoformat(),)
    ).fetchall()
    lines = [f"📒 Расходы за {day:%d.%m.%Y}", ""]
    if not rows:
        return "\n".join(lines + ["Сегодня записей нет."])

    total = sum(row["total"] for row in rows)
    month_total = sum(sum_by_day(conn, "expenses", day.replace(day=1), day))
    lines.append(f"Всего: {money(total)}")
    lines += [f"• {row['category']}: {money(row['total'])}" for row in rows]
    lines += ["", f"С начала месяца: {money(month_total)}"]
    average = week_average(conn, "expenses", day)
    if average:
        lines.append(f"Среднее за прошлые 7 дней: {money(average)} ({change(total, average)})")
    return "\n".join(lines)


def shop_report(conn, day):
    day_text = day.isoformat()
    totals = conn.execute(
        "SELECT COUNT(*) AS count, "
        "COALESCE(SUM(status = 'done'), 0) AS done, "
        "COALESCE(SUM(CASE WHEN status = 'done' THEN amount END), 0) AS revenue, "
        "COALESCE(SUM(status = 'cancelled'), 0) AS cancelled, "
        "COALESCE(SUM(CASE WHEN status = 'cancelled' THEN amount END), 0) AS lost "
        "FROM orders WHERE day = ?", (day_text,)
    ).fetchone()
    is_demo = conn.execute(
        "SELECT 1 FROM orders WHERE day = ? AND id LIKE 'DEMO-%' LIMIT 1", (day_text,)
    ).fetchone()

    lines = [f"🍓 Продажи за {day:%d.%m.%Y}"]
    if is_demo:
        lines.append("(демонстрационные данные)")
    lines.append("")
    if totals["count"] == 0:
        return "\n".join(lines + ["Заказов за этот день нет."])

    lines.append(f"Выручка: {money(totals['revenue'])}")
    average = week_average(conn, "orders", day, "status = 'done'")
    if average:
        lines.append(f"Среднее за прошлые 7 дней: {money(average)} "
                     f"({change(totals['revenue'], average)})")
    lines.append(f"Выполнено заказов: {totals['done']}")
    if totals["done"]:
        lines.append(f"Средний чек: {money(totals['revenue'] / totals['done'])}")
    share = round(totals["cancelled"] / totals["count"] * 100)
    lines.append(f"Отменено: {totals['cancelled']} ({share}% заказов) "
                 f"на {money(totals['lost'])}")

    for title, column in (("Товары", "product"), ("Откуда заказы", "channel")):
        rows = conn.execute(
            f"SELECT {column} AS name, SUM(amount) AS total FROM orders "
            f"WHERE day = ? AND status = 'done' GROUP BY {column} ORDER BY total DESC",
            (day_text,),
        ).fetchall()
        if rows:
            lines += ["", f"{title}:"]
            lines += [f"• {row['name']}: {money(row['total'])}" for row in rows]
    return "\n".join(lines)


REPORTS = {"expenses": expenses_report, "shop": shop_report}

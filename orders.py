"""Заказы магазина: демо-данные или загрузка из Google Таблицы (CSV)."""
import argparse
import csv
import io
import random
from datetime import date, timedelta

import requests

import config
import db

COLUMNS = ["id", "day", "product", "qty", "amount", "channel", "status"]

# Товары и цены ВЫДУМАНЫ для демонстрации, это не данные реального магазина.
DEMO_PRODUCTS = {
    "Набор «9 ягод»": 120_000,
    "Набор «16 ягод»": 200_000,
    "Клубничный букет": 350_000,
    "Замороженный десерт": 45_000,
}


def save_orders(conn, rows):
    """Сохраняет заказы. Если номер заказа уже есть, запись обновляется, а не дублируется."""
    conn.executemany(
        "INSERT INTO orders (id, day, product, qty, amount, channel, status) "
        "VALUES (:id, :day, :product, :qty, :amount, :channel, :status) "
        "ON CONFLICT(id) DO UPDATE SET day = excluded.day, product = excluded.product, "
        "qty = excluded.qty, amount = excluded.amount, channel = excluded.channel, "
        "status = excluded.status",
        rows,
    )
    conn.commit()


def make_demo_orders(last_day, days=30):
    """Придумывает заказы. Числа случайные, но при каждом запуске одинаковые (seed)."""
    rnd = random.Random(42)
    rows = []
    for days_ago in range(days, -1, -1):
        day = last_day - timedelta(days=days_ago)
        count = rnd.randint(14, 22) + (6 if day.weekday() >= 5 else 0)
        for number in range(1, count + 1):
            product = rnd.choices(list(DEMO_PRODUCTS), weights=[4, 3, 2, 3])[0]
            qty = rnd.choices([1, 2, 3], weights=[7, 2, 1])[0]
            # Вчера отмен специально больше: отчёт должен это показать
            cancel_chance = 0.30 if days_ago == 1 else 0.05
            rows.append({
                "id": f"DEMO-{day:%Y%m%d}-{number:03}",
                "day": day.isoformat(),
                "product": product,
                "qty": qty,
                "amount": DEMO_PRODUCTS[product] * qty,
                "channel": rnd.choices(["Instagram", "Telegram", "Сайт"], weights=[5, 3, 2])[0],
                "status": "cancelled" if rnd.random() < cancel_chance else "done",
            })
    return rows


def parse_csv(text):
    """Превращает CSV в список заказов. Ошибка сразу называет строку таблицы."""
    reader = csv.DictReader(io.StringIO(text.lstrip("\ufeff")))
    missing = [c for c in COLUMNS if c not in (reader.fieldnames or [])]
    if missing:
        raise ValueError(f"В таблице нет колонок: {', '.join(missing)}. Проверь ссылку и доступ.")
    rows = []
    for line, raw in enumerate(reader, start=2):
        try:
            row = {c: (raw[c] or "").strip() for c in COLUMNS}
            row["day"] = date.fromisoformat(row["day"]).isoformat()
            row["qty"] = int(row["qty"])
            row["amount"] = int(row["amount"].replace(" ", "").replace("\u00a0", ""))
            if not row["id"]:
                raise ValueError("пустой номер заказа")
            if row["status"] not in ("done", "cancelled"):
                raise ValueError("статус должен быть done или cancelled")
        except ValueError as error:
            raise ValueError(f"Строка {line} таблицы: {error}") from error
        rows.append(row)
    return rows


def download_orders(conn, url):
    response = requests.get(url, timeout=30)
    response.raise_for_status()
    response.encoding = "utf-8"
    rows = parse_csv(response.text)
    save_orders(conn, rows)
    return len(rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Загрузить заказы магазина")
    parser.add_argument("--demo", action="store_true", help="создать демонстрационные заказы")
    args = parser.parse_args()

    conn = db.connect()
    if args.demo:
        conn.execute("DELETE FROM orders WHERE id LIKE 'DEMO-%'")     # старое демо убираем
        demo = make_demo_orders(config.now().date())
        save_orders(conn, demo)
        print(f"Создано демонстрационных заказов: {len(demo)}")
    elif config.ORDERS_CSV_URL:
        print(f"Загружено заказов: {download_orders(conn, config.ORDERS_CSV_URL)}")
    else:
        print("Укажи --demo или заполни ORDERS_CSV_URL в файле .env")

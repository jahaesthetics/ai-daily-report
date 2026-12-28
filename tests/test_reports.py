from datetime import date

import pytest

import ai
import daily_report
import orders
import report

DAY = date(2026, 12, 27)


def add_order(conn, number, day, amount, status="done"):
    orders.save_orders(conn, [{"id": str(number), "day": day, "product": "Набор", "qty": 1,
                               "amount": amount, "channel": "Сайт", "status": status}])


def test_shop_numbers(conn):
    for i in range(7):                                  # семь дней по 100 000
        add_order(conn, i, f"2026-12-{20 + i}", 100_000)
    add_order(conn, 10, "2026-12-27", 200_000)
    add_order(conn, 11, "2026-12-27", 100_000)
    add_order(conn, 12, "2026-12-27", 500_000, "cancelled")
    text = report.shop_report(conn, DAY)
    assert "Выручка: 300 000 сум" in text               # отменённый заказ не выручка
    assert "100 000 сум (+200%)" in text
    assert "Средний чек: 150 000 сум" in text
    assert "Отменено: 1 (33% заказов) на 500 000 сум" in text


def test_no_average_without_full_week(conn):
    add_order(conn, 1, "2026-12-26", 100_000)
    add_order(conn, 2, "2026-12-27", 100_000)
    assert "Среднее" not in report.shop_report(conn, DAY)


def test_demo_is_marked_as_demo(conn):
    orders.save_orders(conn, orders.make_demo_orders(DAY))
    assert "демонстрационные данные" in report.shop_report(conn, DAY)


def test_same_order_is_not_counted_twice(conn):
    add_order(conn, 1, "2026-12-27", 100_000)
    add_order(conn, 1, "2026-12-27", 100_000)
    assert "Выручка: 100 000 сум" in report.shop_report(conn, DAY)


def test_csv_errors_are_clear():
    with pytest.raises(ValueError, match="нет колонок"):
        orders.parse_csv("<html>Войдите в аккаунт</html>")
    header = ",".join(orders.COLUMNS)
    with pytest.raises(ValueError, match="Строка 3"):
        orders.parse_csv(f"{header}\n1,2026-12-27,Набор,1,120 000,Сайт,done\n2,вчера,Набор,1,5,Сайт,done")


def test_ai_text_is_added_and_cost_saved(conn, telegram, claude):
    add_order(conn, 1, "2026-12-27", 100_000)
    claude.say("Выручка 100 000 сум, отмен нет.")
    assert daily_report.run(conn, "shop", DAY) == "ok"
    assert "Вывод ИИ: Выручка 100 000 сум" in telegram.sent()[0]
    run = conn.execute("SELECT * FROM runs").fetchone()
    # 1000 × $4 + 200 × $20 за миллион = $0.008
    assert run["cost_usd"] == pytest.approx(0.008)


def test_invented_number_is_blocked(conn, telegram, claude):
    add_order(conn, 1, "2026-12-27", 100_000)
    claude.say("Выручка выросла до 999 000 сум.")
    assert daily_report.run(conn, "shop", DAY) == "no_ai"
    assert "999 000" not in telegram.sent()[0]
    assert "Выручка: 100 000 сум" in telegram.sent()[0]     # сам отчёт всё равно ушёл


def test_cut_answer_is_not_shown(claude):
    claude.say("Выручка", stop_reason="max_tokens")
    result = ai.write_summary("Выручка: 100 000 сум")
    assert result.text == "" and result.cost_usd > 0        # заплатили, но не показали


def test_report_is_sent_when_ai_is_broken(conn, telegram, claude):
    add_order(conn, 1, "2026-12-27", 100_000)
    claude.reply = lambda path, data: (401, {
        "type": "error", "error": {"type": "authentication_error", "message": "bad key"}})
    assert daily_report.run(conn, "shop", DAY) == "no_ai"
    assert "Выручка: 100 000 сум" in telegram.sent()[0]


def test_report_is_sent_only_once(conn, telegram):
    daily_report.run(conn, "shop", DAY)
    assert daily_report.run(conn, "shop", DAY) == "skipped"
    assert len(telegram.sent()) == 1


def test_failure_is_written_to_journal(conn):
    assert daily_report.run(conn, "shop", DAY) == "failed"      # Telegram недоступен
    assert "TelegramError" in conn.execute("SELECT error FROM runs").fetchone()["error"]
    # После сбоя можно запустить снова, отчёт не считается отправленным
    assert daily_report.run(conn, "shop", DAY) == "failed"

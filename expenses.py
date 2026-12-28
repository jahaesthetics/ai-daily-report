"""Понимает сообщения вроде «обед 45000» и «такси 20 тысяч». ИИ здесь не нужен."""
import re

# По каким началам слов узнаём категорию (русский и узбекский)
CATEGORIES = {
    "Еда": ["обед", "ужин", "завтрак", "кофе", "чай", "продукт", "кафе", "еда", "вода",
            "ovqat", "tushlik", "nonushta", "choy", "qahva"],
    "Транспорт": ["такси", "метро", "автобус", "бензин", "проезд",
                  "taksi", "benzin", "avtobus"],
    "Связь": ["интернет", "телефон", "связь", "симкарт", "internet", "telefon"],
    "Дом": ["аренд", "квартир", "коммунал", "свет", "ijara", "kvartira"],
    "Здоровье": ["аптек", "лекарств", "врач", "спортзал", "dorixona", "dori", "shifokor"],
    "Учёба": ["курс", "книг", "учеб", "kurs", "kitob"],
}
OTHER = "Другое"

UNITS = {"тыс": 1_000, "к": 1_000, "k": 1_000, "ming": 1_000, "млн": 1_000_000, "mln": 1_000_000}
# Число: «45 000», «45.000», «45000» или «1,5»; после него может стоять «тыс», «к», «млн»
AMOUNT = re.compile(
    r"(?<!\w)(?P<number>\d{1,3}(?:[ .,\u00a0]\d{3})+|\d+(?:[.,]\d{1,2})?)"
    r"\s*(?P<unit>тысяч[аи]?|тыс|к|k|ming|миллион(?:а|ов)?|млн|mln)?\.?(?!\w)",
    re.IGNORECASE,
)
MIN_AMOUNT, MAX_AMOUNT = 100, 1_000_000_000


class ExpenseError(Exception):
    """Сообщение не удалось понять. Текст ошибки показываем пользователю."""


def find_category(note):
    for word in re.findall(r"\w+", note.lower()):
        for category, starts in CATEGORIES.items():
            if any(word.startswith(start) for start in starts):
                return category
    return OTHER


def parse_expense(text):
    """«такси 20 тысяч» -> (20000, 'Транспорт', 'такси')"""
    found = list(AMOUNT.finditer(text))
    if not found:
        raise ExpenseError("Не вижу сумму. Напиши, например: обед 45000")
    if len(found) > 1:
        raise ExpenseError("Вижу несколько чисел и боюсь ошибиться. "
                           "Напиши одну сумму, например: кофе 50000")

    number, unit = found[0]["number"], (found[0]["unit"] or "").lower()
    if re.fullmatch(r"\d{1,3}(?:[ .,\u00a0]\d{3})+", number):
        value = int(re.sub(r"\D", "", number))          # «45 000» -> 45000
    else:
        value = float(number.replace(",", "."))         # «1,5» -> 1.5
    unit = {"тыся": "тыс", "милл": "млн"}.get(unit[:4], unit)
    amount = round(value * UNITS.get(unit, 1))

    if not MIN_AMOUNT <= amount <= MAX_AMOUNT:
        raise ExpenseError("Сумма выглядит странно, не записал. "
                           "Если это тысячи, напиши так: такси 20 тысяч")
    note = text[:found[0].start()] + " " + text[found[0].end():]
    note = re.sub(r"(?<!\w)(сум|so'm|sum)(?!\w)", " ", note, flags=re.IGNORECASE)
    note = " ".join(note.split()) or "без описания"
    return amount, find_category(note), note

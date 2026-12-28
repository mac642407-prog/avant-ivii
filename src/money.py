"""Финансовая логика. Все хранимые суммы в целых копейках."""

from datetime import date, timedelta
from calendar import monthrange
from decimal import Decimal
from collections import Counter
import re
from model import EXAMPLES, EXTRA_GROUPS, label_key
from services import service_key
from labels import VERBS, short_title, tidy


from slang import INTEGER, InputError, Ambiguous, normalize, number


def check(ok, hint):
    if not ok:
        raise InputError(hint)


def rub(n):
    whole, cents = divmod(abs(n), 100)
    return (
        ("−" if n < 0 else "")
        + f"{whole:,}".replace(",", " ")
        + (f",{cents:02}" if cents else "")
        + " ₽"
    )


NUM = re.compile(
    rf"(?<!\d)({INTEGER})"
    r"([.,]\d{1,2}(?!\d))?(?:\s*(тыс(?:яч[аиу]?)?\.?|[кk])\b)?(?:\s*(?:₽|руб(?:л(?:ей|я|ь))?\.?\b|р\.?\b))?",
    re.I,
)


def safe(s):
    check(0 < len(s.strip()) <= 1000, "Напиши от 1 до 1000 символов.")
    check(
        not re.search(r"(?:\d[ \-()]*){10,}|@|https?://|(?:номер карты|паспорт|счёт №)", s, re.I),
        "Убери реквизиты и контакты. Нужны только категории и суммы.",
    )


def value(m):
    n = Decimal("".join(m[1].split()) + (m[2] or "").replace(",", ".")) * (100000 if m[3] else 100)
    check(n <= 9999999999, "Проверь сумму, она слишком большая.")
    return int(n)


def amounts(s):
    safe(s)
    check(
        not re.search(r"(?:[-−]|\bминус)\s*\d", s, re.I),
        "Сумма не может быть отрицательной. Введи её без минуса.",
    )
    check(
        not re.search(r"[.,]\d{3,}|\d\s*(?:евро|доллар|\$|€|млн|миллион|usd|eur|юан|£)", s, re.I),
        "Введи неотрицательную сумму в рублях, до двух знаков после запятой.",
    )
    # Цифра в названии X5 Пакет не является суммой покупки.
    masked = re.sub(r"\b([xх])5\b", r"\1_", s, flags=re.I)
    return list(NUM.finditer(masked))


def amount(s, zero=False):
    s = normalize(s)
    ms = amounts(s)
    check(len(ms) == 1, "Нужна одна сумма цифрами, например 1 250,50 ₽.")
    n = value(ms[0])
    check(zero or n > 0, "Сумма должна быть больше нуля.")
    return n


def clean(s):
    s = re.sub(rf"\b{VERBS}\b", " ", s, flags=re.I)
    # Сохранить сокращённое название до удаления местоимений.
    s = re.sub(r"\bя(?=\s*(?:\+|плюс\b))", "яндекс", s, flags=re.I)
    s = re.sub(
        r"\b(сегодня|вчера|утром|потратил[аи]?|отдал[аи]?|купил[аи]?|заплатил[аи]?|ещ[её]|на|(?<!штраф )за|и|а|я|в|мне|добавь|поменяй|хочу|купить|себе|новую|стоил[ао]?)\b",
        " ",
        s.lower(),
    )
    return " ".join(s.strip(" -—–:,.!?\n").split())


def transport_context(s):
    # При явной покупке сумма не важна. Для дорогого варианта без
    # контекста запросим уточнение, сохранив остальные строки.
    pattern = r"\b(самокат|электросамокат|авто|машин[уа]|автомобиль)\b"

    def replace(m):
        key = m[1].casefold()
        prefix = s[: m.start()]
        scooter = key.endswith("самокат")
        item = key + "а" if scooter else "автомобиля"
        purchase = "покупка " + item
        rent = "прокат " + item if scooter else "каршеринг"
        if re.search(r"\b(?:купил[аи]?|приобр[её]л|купить)\s+$", prefix, re.I):
            return purchase
        if not re.search(r"(?:^|[,;]|\n|\sи|\bна|\d)\s*$", prefix, re.I):
            return m[0]
        price = re.match(r"\s+(?:за\s+)?(?=\d)", s[m.end() :], re.I)
        n = NUM.match(s, m.end() + price.end()) if price else None
        if not n:
            before = list(NUM.finditer(prefix))
            if before and re.fullmatch(r"\s*(?:на\s+)?", prefix[before[-1].end() :], re.I):
                n = before[-1]
        if not n:
            return m[0]
        if value(n) <= 200000:
            return rent
        options = {
            button: prefix + label + s[m.end() :]
            for button, label in [
                ("Покупка транспорта", purchase),
                ("Прокат" if scooter else "Каршеринг", rent),
            ]
        }
        raise Ambiguous(f"«{m[0]}» за {rub(value(n))} — это покупка или аренда?", options)

    return re.sub(pattern, replace, s, flags=re.I)


def _rows(s, model):
    s = tidy(s)
    safe(s)
    s = normalize(s)
    # Цифра внутри PS5 или M5 не является ценой.
    masked = re.sub(
        r"\b(?:(?:ps|пс|playstation)\s*\d|[мm]\d+|(?:gtx|rtx)\s*\d{3,4}|(?:iphone|айфон)\s*\d{1,2})\b",
        lambda m: "_" * len(m[0]),
        s,
        flags=re.I,
    )
    ms = amounts(masked)
    check(
        0 < len(ms) <= 20,
        "Укажи название и сумму каждой покупки. Например, «кофе 180, такси 350». До 20 за раз.",
    )
    if len(ms) == 1 and ms[0].span() == (0, len(s)):
        raise InputError(f"Вижу сумму {rub(value(ms[0]))}. Добавь название, например «такси 350».")
    # Не делим список по запятой, которую NUM уже распознал как начало копеек.
    decimal_commas = {m.start(2) for m in ms if m[2] and m[2].startswith(",")}
    parts, start = [], 0
    for sep in re.finditer(r"[,;\n]|\s+[иа]\s+", s, re.I):
        if sep.start() not in decimal_commas:
            parts.append(s[start : sep.start()])
            start = sep.end()
    parts.append(s[start:])
    if len(parts) > 1 and all(NUM.search(p) for p in parts):
        return [r for p in parts for r in _rows(p, model)]
    if re.search(r"\bодолжил[аи]?\b", s, re.I):
        check(
            not re.search(r"\b(?:мне|нам|у|ему одолжили|ей одолжили)\b", s, re.I),
            "Если деньги получил ты, выбери «Добавить доход». Здесь можно записать выданный заём.",
        )
        check(len(ms) == 1 and value(ms[0]) > 0, "Укажи сумму выданного займа отдельно.")
        return [("Выданный заём", value(ms[0]))]
    if (
        len(ms) > 1
        and re.search(
            r"\b(?:bmw|iphone|айфон|rtx|playstation|ps|galaxy|redmi|pixel|xiaomi|samsung)\b",
            s,
            re.I,
        )
        and not re.search(r"[,;]\s", s)
        and (ms[0].start() > 0 and clean(s[: ms[0].start()]))
    ):
        ms = ms[-1:]
    first = bool(clean(s[: ms[0].start()]))
    labels = []
    for i, m in enumerate(ms):
        left = ms[i - 1].end() if i else 0
        right = ms[i + 1].start() if i + 1 < len(ms) else len(s)
        word = clean(s[left : m.start()] if first else s[m.end() : right])
        check(
            0 < len(word) <= 60 and re.search(r"[а-яёa-z]", word),
            "Не распознал покупку. Напиши «обед 350, проезд 60».",
        )
        check(value(m) > 0, "У каждой покупки должна быть положительная сумма.")
        raw = s[left : m.start()] if first else s[m.end() : right]
        original = raw.strip(" -—–:,.!?\n")
        index = original.casefold().find(word.casefold())
        if index < 0:
            # Сохраняем внутренние предлоги, названия моделей и оригинальный регистр.
            original = re.sub(
                r"^(?:(?:сегодня|потратил[аи]?|купил[аи]?|заплатил[аи]?|на|за|и|а)\s+)+",
                "",
                original,
                flags=re.I,
            )
            original = re.sub(r"\s+за$", "", original, flags=re.I)
            labels.append(original if original and clean(original) == word else word)
        else:
            labels.append(original[index : index + len(word)])
        labels[-1] = short_title(labels[-1])
        check(labels[-1], "Укажи название покупки.")
    if first:
        check(not clean(s[ms[-1].end() :]), "Проверь конец списка. Попробуй «кофе 180, такси 350».")
    return list(zip(labels, [value(m) for m in ms]))


def parse(s, model):
    from local_qwen import classify

    rows = _rows(transport_context(normalize(tidy(s))), model)
    if any(
        re.search(
            r"\b(?:бенз|бензин|шиномонтаж|незамерзающая жидкость|замена масла|автомойка|автосервис|азс)\b",
            name,
            re.I,
        )
        for name, _ in rows
    ):
        car = {"мойка": "автомойка", "переобувка": "переобувка шин"}
        rows = [(car.get(label_key(name), name), n) for name, n in rows]
    decisions = classify(model, [name for name, n in rows])
    return [dict(name=name, cat=cat, n=n) for (name, cat), (_, n) in zip(decisions, rows)]


def due(d, day):
    return d.replace(day=min(day, monthrange(d.year, d.month)[1]))


def nextday(d, day):
    if due(d, day) > d:
        return due(d, day)
    return due(d.replace(day=28) + timedelta(days=4), day)


def bill_input(s, model):
    t = re.sub(r"\b\d{1,2}\s+числа\b|\b(?:заплатить|оплатить)\b", "", s.lower()).strip()
    return {} if t in ("нет", "0", "ничего") else parse(t, model)


def schedule(s, total):
    items = []
    for row in re.split(r"[,;\n](?=\s*\d{1,2}(?:\s|$))", s):
        match = re.match(r"^\s*(\d{1,2})\b", row)
        ms = (
            amounts(normalize(row[match.end() :].strip()))
            if match and row[match.end() :].strip()
            else []
        )
        check(
            match and len(ms) <= 1,
            "Сначала день месяца, затем сумма. Например, 5 числа 25к, 20 числа 15к.",
        )
        day = int(match[1])
        check(1 <= day <= 31, "Укажи день месяца от 1 до 31.")
        n = value(ms[0]) if ms else total
        check(n > 0, "Укажи положительную сумму.")
        items.append([day, n])
    check(
        sum(n for _, n in items) == total,
        "Суммы должны совпадать с доходом " + rub(total) + ". Например, 5 числа 25к, 20 числа 15к.",
    )
    return sorted(items)


# Запятая без пробела между цифрами остаётся десятичным разделителем.
ONBOARD_SEP = r"\s*(?:[;\n]|(?<!\d),|,(?!\d)|\bи\b)\s*"
MONTH_NAMES = "января февраля марта апреля мая июня июля августа сентября октября ноября декабря".split()
ONBOARD_NEGATION = re.compile(r"\b(?:не|нет|ни|без|никаких|отмен[а-яё]*)\b", re.I)
UNKNOWN_INCOME_AMOUNT = re.compile(r"\b(?:сумм[ау]\s+(?:пока\s+)?(?:не\s+знаю|неизвестна)|не\s+знаю\s+сумму)\b", re.I)
INCOME_DATE = re.compile(
    r"(?<![\w-])(?:"
    r"(?P<iso>\d{4}-\d{2}-\d{2})(?![\d.])|"
    r"(?P<dotted>\d{1,2}\.\d{1,2}\.\d{4})(?![\d.])|"
    rf"(?P<calendar_day>\d{{1,2}})\s+(?P<calendar_month>{'|'.join(MONTH_NAMES)})\b|"
    r"(?P<dom>\d{1,2})\s*(?:числа|-го)\b|"
    r"(?P<relative>послезавтра|завтра|сегодня|через\s+(?:неделю|"
    r"(?:\d{1,4}|один|два|три|четыре|пять|шесть|семь|восемь|девять|десять)"
    r"\s+(?:день|дня|дней|неделю|недели|недель)))\b)",
    re.I,
)
INCOME_HINT = "Когда придут деньги? Например, «5-го 20к» или «через неделю»."
RECURRING = r"\b(?:каждого месяца|каждый месяц|ежемесячно)\b"


class IncomeWording(InputError):
    """Фраза требует уточнения или разбиения на отдельные поступления."""


_ORDINAL_STEMS = (
    "перв втор трет четверт пят шест седьм восьм девят десят одиннадцат двенадцат "
    "тринадцат четырнадцат пятнадцат шестнадцат семнадцат восемнадцат девятнадцат двадцат"
).split()
_ORDINALS = {}
for _day in range(1, 32):
    _prefix = "" if _day <= 20 or _day == 30 else "двадцать " if _day < 30 else "тридцать "
    _stem = "тридцат" if _day == 30 else _ORDINAL_STEMS[(_day if _day <= 20 else _day % 10) - 1]
    _endings = "ье ьего ьему ьем ьим ий ья ью ьей" if _stem == "трет" else "ое ого ому ом ым ый ой ая ую"
    for _ending in _endings.split():
        _ORDINALS[_prefix + _stem + _ending] = _day
_ORDINAL_PATTERN = re.compile(r"\b(" + "|".join(sorted(_ORDINALS, key=len, reverse=True)).replace(" ", r"\s+") +
                              r")\b(?:\s+числ(?:о|а|у|е|ом))?", re.I)


def word_dates(text):
    def replace(m):
        key = " ".join(m[1].casefold().replace("ё", "е").split())
        if re.search(r"\b(?:двадцать|тридцать|сорок|пятьдесят)\s+$", text[:m.start()], re.I):
            raise InputError("Укажи число месяца от 1 до 31.")
        tail = text[m.end():].lstrip().casefold()
        if re.match(r"(?:плат[её]ж|взнос|раз|оплат|подписк|покупк|перевод|зарплат|стипенд|списан)", tail):
            return m[0]
        if tail.startswith(tuple(MONTH_NAMES)):
            return str(_ORDINALS[key])
        return f"{_ORDINALS[key]}-го"
    return _ORDINAL_PATTERN.sub(replace, re.sub("четвёрт", "четверт", text, flags=re.I))


def upcoming_income(s, d, chunks=None):
    s = word_dates(s)
    if chunks:
        chunks = [word_dates(chunk) for chunk in chunks]
    safe(s)
    # Не передаём отрицания в резервный разбор и не делим их на отдельные операции.
    check(not ONBOARD_NEGATION.search(UNKNOWN_INCOME_AMOUNT.sub("", s)),
          "Когда точно ожидается поступление? Если не знаешь, нажми «Пропустить».")
    shared_recurring = bool(re.match(rf"\s*{RECURRING}", s, re.I))
    rows = chunks if chunks is not None else re.split(ONBOARD_SEP, s)
    entries = []
    for i, row in enumerate(rows):
        dates = list(INCOME_DATE.finditer(row))
        if len(dates) > 1:
            raise IncomeWording("Раздели поступления запятой и укажи дату каждого.")
        match = dates[0] if dates else None
        if not match and i and not NUM.fullmatch(row.strip()):
            match = re.match(r"\s*(\d{1,2})(?=\s+\d)", row)
        if not match:
            raise IncomeWording(INCOME_HINT)
        recurring = bool(re.search(RECURRING, row, re.I))
        if dates and (match["iso"] or match["dotted"]):
            try:
                if match["iso"]:
                    when = date.fromisoformat(match["iso"])
                else:
                    dd, mm, yyyy = map(int, match["dotted"].split("."))
                    when = date(yyyy, mm, dd)
            except ValueError:
                raise InputError("Проверь календарную дату.")
            check(when >= d, "Укажи сегодняшнюю или будущую дату.")
            day = None
        elif dates and match["calendar_month"]:
            day = None
            dd = int(match["calendar_day"])
            mm = MONTH_NAMES.index(match["calendar_month"].lower()) + 1
            check(1 <= dd <= monthrange(2000, mm)[1], "Проверь календарную дату.")
            for year in range(d.year, min(d.year + 9, 10000)):
                if dd <= monthrange(year, mm)[1] and date(year, mm, dd) >= d:
                    when = date(year, mm, dd)
                    break
            else:
                raise InputError("Проверь календарную дату.")
        elif not dates or match["dom"]:
            recurring = recurring or (
                shared_recurring and not re.search(r"\b(?:разово|однократно)\b", row, re.I)
            )
            day = int(match[1] if not dates else match["dom"])
            check(1 <= day <= 31, "Укажи число от 1 до 31.")
            when = due(d, day)
            if when < d or when.day != day:
                when = nextday(d, day)
                # Разовое поступление 31-го не переносим на 30-е.
                while when.day != day:
                    when = nextday(when, day)
        else:
            day = None
            words = match["relative"].lower().split()
            if len(words) == 1:
                delta = {"сегодня": 0, "завтра": 1, "послезавтра": 2}[words[0]]
            elif len(words) == 2:
                delta = 7
            else:
                delta = int(number(words[1])) * (7 if words[2].startswith("недел") else 1)
                check(1 <= delta <= 3660, "Проверь срок поступления.")
            when = d + timedelta(days=delta)
        check(not recurring or day is not None, "Какого числа деньги приходят каждый месяц?")
        tail = row[:match.start()] + " " + row[match.end():]
        tail = re.sub(RECURRING, "", tail, flags=re.I)
        # Не принимаем альтернативы, приблизительные суммы и обещания под условием.
        check(not re.search(r"\b(?:или|либо|если|примерно|около|может|возможно|от|до)\b", tail, re.I),
              "Какая дата и сумма уже известны точно?")
        norm = normalize(tail, onboarding=True)
        matches = amounts(norm) if norm.strip(" .!—\t") else []
        check(len(matches) <= 1 and not (matches and UNKNOWN_INCOME_AMOUNT.search(tail)),
              "Укажи одну сумму на каждую дату, если она известна.")
        if not matches:
            norm = UNKNOWN_INCOME_AMOUNT.sub("", norm)
        if not matches and norm.strip(" .!—\t") and not re.fullmatch(
            r"(?:[\s.!—]*(?:мне|деньги|зарплата|стипендия|поступление|прид[её]т|поступит|получу|переведут|будет|сумма|неизвестна|не знаю))+[\s.!—]*",
            norm, re.I,
        ):
            raise IncomeWording("Укажи дату и сумму, если она известна.")
        n = value(matches[0]) if matches else None
        check(n is None or n > 0, "Укажи положительную сумму поступления.")
        entries.append({"date": when.isoformat(), "n": n, "monthly_day": day if recurring else None})
    return sorted(entries, key=lambda entry: entry["date"])


def onboarding_bills(s):
    safe(s)
    if s.casefold().strip(" .!") in ("нет", "ничего", "платежей нет", "ничего не нужно", "0"):
        return []
    check(not ONBOARD_NEGATION.search(s), "Что точно нужно оплатить? Если платежей нет, ответь «Нет».")
    check(not re.search(r"\b(?:или|либо|если|примерно|около|может|возможно|от|до)\b", s, re.I),
          "Что точно нужно оплатить и сколько?")
    bills = []
    for row in re.split(ONBOARD_SEP, s):
        row = re.sub(r"^(?:(?:мне|надо|нужно|оплатить|заплатить|за)\s+)+", "", row.strip(), flags=re.I)
        norm = normalize(row, onboarding=True)
        matches = amounts(norm)
        check(len(matches) == 1, "Укажи одну сумму для каждого платежа, например «связь 500».")
        m = matches[0]
        name = (norm[:m.start()] + " " + norm[m.end():]).strip(" .!—:-")
        name = re.sub(r"^за\s+", "", name, flags=re.I)
        n = value(m)
        check(0 < n and 0 < len(name) <= 80 and re.search(r"[а-яёa-z]", name, re.I),
              "Укажи название и сумму платежа.")
        bills.append({"name": name, "n": n})
    return bills


def checked_interval(step):
    check(type(step) is int and 1 <= step <= 366, "Укажи интервал от 1 до 366 дней.")
    return step


def plan_date(e, d):
    when = date.fromisoformat(e["date"])
    if "interval" in e:
        checked_interval(e["interval"])
    if when < d:
        if e.get("monthly_day"):
            return nextday(d - timedelta(days=1), e["monthly_day"])
        if e.get("interval"):
            return d + timedelta(days=(when - d).days % e["interval"])
    return when


def future_rows(p, d):
    rows = [(plan_date(e, d), i, e) for i, e in enumerate(p.get("upcoming") or [])]
    return sorted(row for row in rows if row[0] >= d)


def plan_label(e):
    cycle = f"каждые {e['interval']} дн." if e.get("interval") else "ежемесячно" if e["monthly_day"] else "разово"
    return (rub(e["n"]) if e["n"] else "сумма пока неизвестна") + " · " + cycle


def income_overview(p, d):
    lines = [f"С начала месяца поступило {rub(stats(p, d)['inc'])}.",
             "Месячный доход не указан." if p["income"] is None else f"Регулярные поступления — {rub(p['income'])} в месяц."]
    rows = future_rows(p, d)
    for day, n in p["schedule"]:
        lines.append(f"Каждое {day}-е — {rub(n) if n else 'сумма пока неизвестна'}")
    for when, i, e in rows[:3]:
        lines.append(f"Ожидается {when:%d.%m.%Y} — " + plan_label(e))
    if len(rows) > 3:
        lines.append("Все даты — Бюджет → Поступления.")
    if not rows and not p["schedule"]:
        lines.append("Будущие поступления не указаны.")
    return "\n".join(lines)


def legacy_dates(p, d):
    linked = {(r.get("schedule_index"), r.get("schedule_date")) for r in p["log"] if r["kind"] == "in"}
    for i, (day, n) in enumerate(p["schedule"]):
        when = nextday(d, day)
        while (i, when.isoformat()) in linked:
            when = nextday(when, day)
        yield i, day, n, when


def next_income(p, d):
    dates = [when for _, _, _, when in legacy_dates(p, d)]
    dates.extend(row[0] for row in future_rows(p, d))
    return min(dates, default=None)


def free_text(a):
    if not a["reserve_known"]:
        return "Обязательные платежи не указаны."
    if a["free"] < 0:
        return f"Не хватает на обязательные платежи {rub(-a['free'])}."
    return f"Свободно — {rub(a['free'])}"


def period_budget(p, d, end):
    a = stats(p, d, until=end)
    events = []
    for i, day, n, when in legacy_dates(p, d):
        while when < end:
            events.append((when, n))
            when = nextday(when, day)
    for when, i, e in future_rows(p, d):
        while when < end:
            events.append((when, e["n"]))
            if e.get("monthly_day"):
                when = nextday(when, e["monthly_day"])
            elif e.get("interval"):
                when += timedelta(days=e["interval"])
            else:
                break
    return a, sorted(events, key=lambda x: x[0])


def pending_bills(p, d):
    paid_by_name = Counter()
    for row in p["log"]:
        if row["kind"] == "out" and p.get("onboard_date", "") <= row["date"] <= d.isoformat():
            paid_by_name[label_key(row["name"])] += row["n"]
    for bill in p.get("first_bills") or []:
        key = label_key(bill["name"])
        paid = min(bill["n"], paid_by_name[key])
        paid_by_name[key] -= paid
        if paid < bill["n"]:
            yield bill["name"], bill["n"] - paid


def month(d):
    return d.isoformat()[:7]


def current(p, d):
    return [r for r in p["log"] if r["date"].startswith(month(d))]


def group(p, c):
    return p["groups"].get(c, EXTRA_GROUPS.get(c, EXAMPLES.get(c, (4, ""))[0]))


def limits(p, d):
    return {**p["limits"], **p.get("changes", {}).get(month(d), {})}


def sub_dates(p, sub, d, end):
    if sub.get("interval"):
        day = plan_date(sub, d)
        settled = {r.get("cycle_date") for r in p["log"] if r.get("sub") == sub["id"]}
        while day < end:
            if day.isoformat() not in settled:
                yield day
            day += timedelta(days=sub["interval"])
        return
    cursor = d
    while cursor < end:
        day = due(cursor, sub["day"])
        if month(cursor) >= sub["from"] and day < end and not paid(p, cursor, sub):
            yield day
        cursor = (cursor.replace(day=28) + timedelta(days=4)).replace(day=1)


def paid(p, d, sub):
    if sub.get("interval"):
        return any(r.get("sub") == sub["id"] and r.get("cycle_date") == plan_date(sub, d).isoformat() for r in p["log"])
    if sub.get("date"):
        cycle = due(d, sub["day"]).isoformat()
        return any(r.get("sub") == sub["id"] and not r.get("initial") and
                   (r.get("cycle_date") == cycle or
                    not r.get("cycle_date") and r["date"] >= sub["date"] and r["date"].startswith(month(d)))
                   for r in p["log"])
    return any(
        r.get("sub") == sub["id"]
        or (
            r.get("cat") == "Подписки"
            and r["kind"] == "out"
            and r["n"] == sub["n"]
            and service_key(r["name"]) == service_key(sub["name"])
        )
        for r in current(p, d)
    )


def windfall(label):
    return bool(
        re.search(
            r"подар|вы[ий]\w*гр|выигр|продал|продаж|наш[её]л|приз|лотере|бонус|преми[яю]|разов",
            label,
            re.I,
        )
    )


def extra_balance(p):
    """Неиспользованные разовые поступления, включая старые записи без флага."""
    pool, cash = 0, p["opening"]
    saved = Counter()
    for r in p["log"]:
        if r["kind"] == "save" and r.get("link"):
            saved[r["link"]] += r["n"]
    incomes = {r.get("link") for r in p["log"] if r["kind"] == "in" and r.get("link")}
    for r in p["log"]:
        n = r["n"]
        if r["kind"] == "daily":
            # Переклассификация внутри свободного остатка. Резерв не входит в него.
            pool = max(0, min(pool, cash - r["reserve"]) - n)
        elif r["kind"] == "release":
            cash += n
            pool += n
        elif r["kind"] == "in":
            cash += n
            if r.get("extra", windfall(r["name"])) and not r.get("budgeted"):
                pool += max(0, n - saved[r.get("link")])
        else:
            cash -= n
            if (r["kind"] == "save" and r.get("link") not in incomes) or r.get("from_extra"):
                pool = max(0, pool - n)
        pool = min(pool, max(0, cash))
    return pool


def stats(p, d, *, until=None):
    rows = current(p, d)
    inc = sum(r["n"] for r in rows if r["kind"] == "in")
    spent = Counter()
    for r in rows:
        if r["kind"] == "out":
            spent[r["cat"]] += r["n"]
    saved = sum(r["n"] for r in rows if r["kind"] == "save") - sum(
        r["n"] for r in rows if r["kind"] == "release"
    )
    cash = p["opening"] + sum(
        r["n"] * (1 if r["kind"] in ("in", "release") else -1)
        for r in p["log"]
        if r["kind"] != "daily"
    )
    payday = next_income(p, d)
    days = (payday - d).days if payday else None
    # Резервируем все указанные оставшиеся платежи текущего месяца.
    baseline = (
        p["bills"]
        if p["start"] == month(d)
        else {c: n for c, n in p["limits"].items() if group(p, c) == 1 and c != "Подписки"}
    )
    reserve = sum(max(0, n - spent[c]) for c, n in baseline.items())
    reserve += sum(n for _, n in pending_bills(p, d))
    reserve_known = "first_bills" not in p or p["first_bills"] is not None
    horizon = until or payday or (d.replace(day=28) + timedelta(days=4)).replace(day=1)
    for sub in p["subs"]:
        reserve += sum(sub["n"] for _ in sub_dates(p, sub, d, horizon))
    free = cash - reserve
    extra = min(extra_balance(p), max(0, free))
    return dict(
        inc=inc,
        spent=spent,
        saved=saved,
        cash=cash,
        reserve=reserve,
        reserve_known=reserve_known,
        free=free,
        payday=payday,
        days=days,
        extra=extra,
        daily=max(0, free - extra) // days if days and reserve_known else None,
    )


def remaining(p, d):
    a = stats(p, d)
    return {c: n - a["spent"][c] for c, n in limits(p, d).items()}


def cuts(p, d, n, reverse=False):
    left = remaining(p, d)
    cats = sorted(
        [
            c
            for c in left
            if group(p, c) >= 3
            and c != "Подписки"
            and left[c] > 0
            and c not in p["locked"]
            and c != "Покупки"
        ],
        key=left.get,
        reverse=not reverse,
    )
    changes = {}
    for c in cats:
        if n <= 0:
            break
        changes[c] = min(n, left[c])
        n -= changes[c]
    return changes, n


def display_name(name):
    if name.casefold() == "пк":
        return "ПК"
    return name if any(c.isupper() for c in name) else name[:1].upper() + name[1:]


def purchase(s):
    """Сумма после «за» или в конце. Числа внутри названия сохраняются."""
    s = tidy(s)
    safe(s)
    s = normalize(s)
    match = re.search(r"\s+за\s+(?=\d)", s, re.I)
    if match:
        name = s[: match.start()]
        check(not re.search(r"[,;]|\bи\b", name, re.I), "Проверяй по одной покупке за раз.")
        tail = s[match.end() :].strip()
        check(NUM.fullmatch(tail), "Уточни стоимость покупки в рублях.")
        n = amount(tail)
    else:
        ms = amounts(s)
        check(ms and ms[-1].end() == len(s), "Укажи цену в конце, например «BMW M5 за 12 000 000».")
        price = ms[-1]
        name = s[: price.start()].strip()
        check(not name or s[price.start() - 1].isspace(), "Напиши цену отдельно от модели.")
        check(not re.search(r"[,;]|\bи\b.*\d", name, re.I), "Проверяй по одной покупке за раз.")
        check(
            not (
                re.search(r"(?:iphone|айфон|playstation|ps|rtx|galaxy)$", name, re.I)
                and not price[3]
                and price[0].isdigit()
                and int(price[0]) < 10000
            ),
            "Укажи цену отдельно, например «iPhone 17 за 120000».",
        )
        n = amount(price[0])
    name = re.sub(r"^(?:(?:хочу|купить|себе|на|я|новую|могу|ли)\s+)+", "", name, flags=re.I)
    return short_title(name.strip(' «»"—-')), n


def split_deadline(s, d):
    end = None
    names = (
        "января февраля марта апреля мая июня июля августа сентября октября ноября декабря".split()
    )
    written = re.search(r"\b(\d{1,2})\s+(" + "|".join(names) + r")(?:\s+(\d{4}))?\s*$", s, re.I)
    if written:
        day = int(written[1])
        mo = names.index(written[2].lower()) + 1
        year = int(written[3]) if written[3] else d.year + ((mo, day) <= (d.month, d.day))
        s = s[: written.start()] + f"{day:02}.{mo:02}.{year:04}"
    m = re.search(r"(?<!\d)(\d{1,2})\.(\d{1,2})\.(\d{4})\s*$", s)
    if m:
        try:
            end = date(*map(int, reversed(m.groups())))
        except ValueError:
            raise InputError("Такой даты нет.")
        s = re.sub(r"\b(?:к|до)\s*$", "", s[: m.start()], flags=re.I)
    else:
        names = "январ феврал март апрел ма июн июл август сентябр октябр ноябр декабр".split()
        match = re.search(r"\b(?:к|до)\s+([а-яё]+)\s*$", s.lower())
        if match:
            mo = next((i for i, w in enumerate(names, 1) if match[1].startswith(w)), 0)
            check(mo, "Не понял месяц. Укажи дату в формате ДД.ММ.ГГГГ.")
            end = date(d.year + (mo <= d.month), mo, 1)
            s = s[: match.start()]
        else:
            s = re.sub(r"\s+без срока\s*$", "", s, flags=re.I)
    check(end is None or end > d, "Нужна будущая дата.")
    return s.strip(), end.isoformat() if end else None


def goal(s, d):
    # Дата может находиться перед ценой или названием.
    written = re.search(r"\b(?:(?:к|до|в)\s+)?(?:\d{1,2}\.\d{1,2}\.\d{4}|\d{1,2}\s+(?:" + "|".join(MONTH_NAMES) + r")(?:\s+\d{4}\b)?)", s, re.I)
    if written:
        s = s[:written.start()] + " " + s[written.end():] + " " + re.sub(r"^(?:к|до|в)\s+", "", written[0], flags=re.I)
    s, end = split_deadline(s, d)
    title, n = purchase(s)
    check(
        0 < len(title) <= 60 and re.search(r"[а-яёa-z]", title, re.I),
        "Укажи короткое название цели.",
    )
    return dict(name=title, n=n, end=end)


def monthly_fee(sub):
    # Среднемесячный расход за 365 дней с округлением вверх до копейки.
    if "interval" not in sub:
        return sub["n"]
    divisor = 12 * checked_interval(sub["interval"])
    return (365 * sub["n"] + divisor - 1) // divisor


def monthly_room(p):
    """Остаток обычного месяца до взносов, без двойного учёта подписок."""
    extra = max(0, sum(monthly_fee(s) for s in p["subs"]) - p["limits"].get("Подписки", 0))
    return None if p["income"] is None else p["income"] - sum(p["limits"].values()) - extra


def goaltext(p, g, d):
    done = accrued(p, g)
    left = g["n"] - done
    end = date.fromisoformat(g["end"]) if g.get("end") else None
    name = display_name(g["name"])
    deadline = f"до {end:%d.%m.%Y}" if end else "без срока"
    head = f"🎯 {name} · {done * 100 // g['n']}%\n{rub(done)} из {rub(g['n'])} · {deadline}"
    if left <= 0:
        return head + "\nЦель достигнута!"
    margin = monthly_room(p)
    if margin is None:
        return head + "\nДобавь месячный доход в настройках для прогноза."
    if not end:
        if margin <= 0:
            return head + "\nПока в месячном плане нет остатка на взносы."
        months = (left + margin - 1) // margin
        return (
            head
            + f"\nЕсли откладывать весь остаток плана ({rub(margin)} в месяц), потребуется {months} мес."
        )
    if end <= d:
        return head + "\nСрок прошёл. Осталось " + rub(left)
    # Считаем календарные взносы от сегодняшнего дня до срока, срок не включён.
    count = (end.year - d.year) * 12 + end.month - d.month + (end.day > d.day)
    rate = (left + count - 1) // count
    msg = (
        f"\nОсталось {(end - d).days} дн. • {count} взн. по {rub(rate)} в месяц с сегодняшнего дня."
    )
    if rate > p["income"]:
        return (
            head
            + msg
            + "\nТребуемый взнос выше месячного дохода. Для этой суммы нужен более поздний срок или другой источник денег."
        )
    if margin >= rate:
        return head + msg + "\nПо обычному месячному плану на эту цель хватает."
    delta = rate - margin
    opts = {
        c: v
        for c, v in p["limits"].items()
        if group(p, c) > 2 and c not in p["locked"] and c != "Подписки"
    }
    out = []
    for c, v in sorted(opts.items(), key=lambda x: -x[1]):
        if delta <= 0:
            break
        out.append(f"{c} −{rub(min(delta, v))}")
        delta -= v
    return (
        head
        + msg
        + ("\nВариант сокращений за месяц\n" + ", ".join(out) if out else "")
        + ("\nПонадобится больше времени или дополнительный доход." if delta > 0 else "")
    )


def protected(p, d):
    return sum(
        max(0, v)
        for c, v in remaining(p, d).items()
        if group(p, c) == 2 or (c in p["locked"] and group(p, c) > 2 and c != "Подписки")
    )


def fundable(p, d):
    a = stats(p, d)
    return max(0, a["free"] - protected(p, d)) if a["reserve_known"] else 0


def accrued(p, g):
    return sum(
        (-1 if r["kind"] == "release" else 1) * r["n"] for r in p["log"] if r.get("goal") == g["id"]
    )


def deadline_text(end, d):
    days = (end - d).days
    if days <= 0:
        return "срок сегодня" if not days else f"срок истёк {end:%d.%m.%Y}"
    return f"до {end:%d.%m.%Y} · осталось {days} дн."


def goal_schedule(p, d, room=None):
    """Общий расчёт для экрана целей и консультаций."""
    schedule = []
    for g in p["goals"]:
        if g.get("dream"):
            continue
        left = g["n"] - accrued(p, g)
        if left <= 0:
            continue
        end = date.fromisoformat(g["end"]) if g.get("end") else None
        count = (
            max(1, (end.year - d.year) * 12 + end.month - d.month + (end.day > d.day)) if end else 0
        )
        rate = (left + count - 1) // count if count else 0
        schedule.append(dict(goal=g, left=left, end=end, count=count, rate=rate))
    rest = max(0, (monthly_room(p) or 0) if room is None else room)
    for row in sorted(schedule, key=lambda r: (r["goal"].get("priority", 1), r["end"] or date.max)):
        row["share"] = min(rest, row["rate"] or row["left"])
        rest -= row["share"]
    return schedule


def goal_plan(p, d):
    """Общий ежемесячный ресурс. Сначала приоритет, затем срок, остаток целям без даты."""
    room = max(0, monthly_room(p) or 0)
    available = fundable(p, d)
    active = goal_schedule(p, d)
    lines = []
    total = required = 0
    for i, row in enumerate(active, 1):
        g, left = row["goal"], row["left"]
        done = g["n"] - left
        title = display_name(g.get("full_name", g["name"]))
        priority = g.get("priority", 1)
        end, count, rate = row["end"], row["count"], row["rate"]
        text = f"{i}. {title} · {rub(done)} из {rub(g['n'])}"
        total += left
        required += rate
        text += "\n" + ["Высокий", "Средний", "Низкий"][priority] + " приоритет"
        if end:
            text += " · " + deadline_text(end, d)
            text += f" · {count} × {rub(rate)}"
        else:
            text += " · без срока"
        lines.append(text)
    if not active:
        return "\n\n".join(lines) or "Добавь цель, чтобы увидеть план накоплений."
    for i, row in enumerate(active, 1):
        share, left, rate = row["share"], row["left"], row["rate"]
        if p["income"] is not None:
            lines[i - 1] += f"\nИз месячного плана — {rub(share)}"
        if not rate and share:
            lines[i - 1] += f" · при таком взносе {(left + share - 1) // share} мес."
    info = f"На все активные цели осталось {rub(total)}.\nПо обычному плану доступно {rub(room)} в месяц."
    if p["income"] is None:
        info = f"На все активные цели осталось {rub(total)}. Для прогноза добавь месячный доход."
    if any(s.get("interval") for s in p["subs"]):
        info += " Подписки по дням учтены в среднем за месяц (365 дней в году)."
    if required and available < total and p["income"] is not None:
        info += f" По срокам нужно {rub(required)} в месяц."
        if required > room:
            info += f" Не хватает {rub(required - room)} в месяц без разовых денег."
    if not stats(p, d)["reserve_known"]:
        info += "\nДобавь обязательные платежи, чтобы узнать, сколько сейчас можно направить на цели."
    else:
        a = stats(p, d)
        info += f"\nТехнический максимум — {rub(min(total, available))} после платежей и защиты."
        if available <= total:
            info += " При таком взносе на другие траты ничего не останется."
        if not a["days"] or not p["limits"]:
            info += " Уточни расходы на жизнь и дату дохода, чтобы выбрать взнос."
        else:
            life = sum(max(0, v) for c, v in remaining(p, d).items() if group(p, c) > 1 and c != "Подписки")
            info += f" Если сохранить остальные лимиты до поступления, на цели останется до {rub(min(total, max(0, a['free'] - life)))}."
    return "\n\n".join(lines + [info])


def allocation(p, d, budget):
    result = {}
    order = sorted(
        (g for g in p["goals"] if not g.get("dream")),
        key=lambda g: (g.get("priority", 1), g.get("end") or "9999"),
    )
    for g in order:
        n = min(budget, g["n"] - accrued(p, g))
        if n > 0:
            result[g["id"]] = n
            budget -= n
    return result

"""Списки операций, подписок и подсказки. Номера операций остаются при фильтрации."""

from datetime import date, datetime, timedelta
import re
from money import check, rub, due, month, paid, display_name, amount, InputError
from services import service_key, service_title, subscription_conflict, PLUS_SERVICES

UNDO = "↩️ Отменить действие"
HELP = "❓ Как пользоваться"
ALL = "📋 Все операции"
FILTERS = {"💸 Расходы": "out", "💵 Доходы": "in", "🎯 Накопления": "save", ALL: ""}
OLDER = "Следующая →"
NEWER = "← Предыдущая"
FIRST = "В конец ⏭"
LAST = "⏮ В начало"
PERIOD = "📅 Период"
SEARCH = "🔎 Поиск"
CASH = "💰 Всё в бюджет"
FULL = "🎯 Всё на цель"
PART = "⚖️ Разделить сумму"
LOCK = "Защита трат"
GROUP = "Группы расходов"
SAVE = "Внести на цель"
PRIORITIES = ["Высокий", "Средний", "Низкий"]


def pair(items, n=2):
    return [items[i : i + n] for i in range(0, len(items), n)]


def ids(p):
    """Добавить постоянные номера старым записям, объединяя связанные переводы."""
    number = p.get("serial", 0)
    known = {}
    for r in p["log"]:
        key = r.get("link")
        if "op" not in r:
            if key and key in known:
                r["op"] = known[key]
            else:
                number += 1
                r["op"] = number
        number = max(number, r["op"])
        if key:
            known[key] = r["op"]
    p["serial"] = number


def groups(p):
    out = {}
    for i, r in enumerate(p["log"]):
        out.setdefault(r["op"], []).append(i)
    return out


def line(p, ix, full=False):
    records = [p["log"][i] for i in ix]
    r = records[0]
    dt = date.fromisoformat(r["date"])
    name = display_name(r["name"])
    color, sign = {
        "out": ("🔴", "−"),
        "in": ("🟢", "+"),
        "save": ("🔵", "−"),
        "release": ("🔵", "+"),
        "daily": ("🔵", ""),
    }[r["kind"]]
    if r["kind"] == "save":
        name = "Взнос · " + name
    if r["kind"] == "release":
        name = "Возврат · " + name
    text = f"№{r['op']} {color} {name}: {sign}{rub(r['n'])} · {dt:%d-%m-%y}"
    if r["kind"] == "in" and len(ix) > 1:
        saved = sum(x["n"] for x in records[1:])
        detail = (
            ", ".join(f"{display_name(x['name'])} {rub(x['n'])}" for x in records[1:])
            if full or len(ix) == 2
            else "на цели " + rub(saved)
        )
        text += f"\n    ↳ {detail} · в бюджет {rub(r['n'] - saved)}"
    return text


def period(s):
    dates = re.findall(r"\d{1,2}[.-]\d{1,2}[.-](?:\d{4}|\d{2})", s)
    check(len(dates) in (1, 2), "Укажи дату или две даты.")
    try:
        values = [
            datetime.strptime(
                v.replace(".", "-"),
                "%d-%m-%Y" if len(v.split("-")[-1].split(".")[-1]) == 4 else "%d-%m-%y",
            )
            .date()
            .isoformat()
            for v in dates
        ]
    except ValueError:
        raise InputError("Проверь дату.")
    check(values[0] <= values[-1], "Сначала укажи начало периода.")
    return [values[0], values[-1]]


def history(p):
    found = []
    key = p.get("filter", ALL)
    what = FILTERS[key]
    q = p.get("search", "").casefold()
    dates = p.get("period")
    specific = re.fullmatch(r"[#№]\s*(\d+)", q)
    plain = int(q) if q.isdecimal() else None
    day = None
    price = None
    if re.fullmatch(r"\d{1,2}[.-]\d{1,2}[.-](?:\d{2}|\d{4})", q):
        day = period(q)[0]
    elif q and not specific:
        from slang import normalize
        from money import NUM

        try:
            price = amount(q, True) if NUM.fullmatch(normalize(q)) else None
        except InputError:
            pass
    for number, ix in reversed(list(groups(p).items())):
        records = [p["log"][i] for i in ix]
        if what and not any(
            x["kind"] == what or (what == "save" and x["kind"] == "release") for x in records
        ):
            continue
        if dates and not dates[0] <= records[0]["date"] <= dates[-1]:
            continue
        if specific:
            if number != int(specific[1]):
                continue
        elif day:
            if records[0]["date"] != day:
                continue
        elif q:
            if plain == number:
                found.insert(0, (number, ix))
                continue
            if not any(
                price == r["n"]
                or (
                    (price is None or plain is not None)
                    and q in (r["name"] + " " + r.get("cat", "")).casefold()
                )
                for r in records
            ):
                continue
        found.append((number, ix))
    return found


def history_view(p):
    allrows = history(p)
    size = len(allrows)
    page = p["page"]
    data = allrows[page : page + 8]
    title = p.get("filter", ALL)
    if p.get("search"):
        title += " · " + p["search"]
    if p.get("period"):
        title += " · " + " — ".join(
            date.fromisoformat(x).strftime("%d-%m-%y") for x in dict.fromkeys(p["period"])
        )
    text = title
    if size > 8:
        text += f" · страница {page // 8 + 1} из {(size + 7) // 8} · всего {size}"
    if not data:
        text += "\nНет подходящих записей."
    last_day = None
    choices = []
    for num, ix in data:
        row = p["log"][ix[0]]
        if last_day != row["date"]:
            last_day = row["date"]
            text += "\n\n" + date.fromisoformat(last_day).strftime("%d-%m-%y")
        text += "\n" + line(p, ix).replace(" · " + date.fromisoformat(last_day).strftime("%d-%m-%y"), "", 1)
        choices.append(f"{num}. {display_name(row['name'])[:12]}" if len(data) <= 4 else str(num))
    b = pair(choices, 2 if len(data) <= 4 else 4)
    if size > 8:
        if page and page + 8 < size:
            b += [[NEWER, OLDER], [LAST, FIRST]]
        elif page:
            b += [[LAST, NEWER]]
        else:
            b += [[OLDER, FIRST]]
    b += [["Фильтры", SEARCH]]
    if p.get("search") or p.get("period") or p.get("filter", ALL) != ALL:
        b += [[ALL]]
    return text, b


def history_action(p, s):
    data = history(p)
    st = p["state"]
    if st == "hist" and re.match(r"^\d+\. ", s):
        check(any(s in row for row in history_view(p)[1]), "Открой актуальную страницу истории.")
        s = s.split(".")[0]
    if st == "hist_search":
        check(len(s) <= 60, "До 60 символов.")
        if re.fullmatch(r"\d{1,2}[.-]\d{1,2}[.-](?:\d{2}|\d{4})", s):
            period(s)
        p.update(search=s, page=0, state="hist")
    elif st == "hist_period":
        p.update(period=period(s), page=0, state="hist")
    elif s == SEARCH:
        p["state"] = "hist_search"
    elif s == PERIOD:
        p["state"] = "hist_period"
    elif s == "Фильтры":
        p["state"] = "filters"
    elif s in FILTERS:
        p.update(filter=s, state="hist", page=0)
        if s == ALL:
            p.update(search="", period=None)
    elif s in (OLDER, NEWER, FIRST, LAST):
        last = max(0, (len(data) - 1) // 8 * 8)
        p["page"] = max(
            0, min(last, {OLDER: p["page"] + 8, NEWER: p["page"] - 8, FIRST: last, LAST: 0}[s])
        )
    else:
        number = s.lstrip("№#")
        options = dict(data)
        check(number.isdigit() and int(number) in options, "Выбери номер операции из списка.")
        p.update(idx=options[int(number)][0], state="entry")


def next_month(d):
    return (d.replace(day=28) + timedelta(days=4)).replace(day=1)


def matches(p, d, sub):
    return next(
        (
            r
            for r in reversed(p["log"])
            if r["date"].startswith(month(d))
            and r["kind"] == "out"
            and r["cat"] == "Подписки"
            and r["n"] == sub["n"]
            and service_key(r["name"]) == service_key(sub["name"])
        ),
        None,
    )


def suggestions(p):
    known = {service_key(r["name"]) for r in p["subs"]}
    found = []
    for r in reversed(p["log"]):
        if r["kind"] == "out" and r.get("cat") == "Подписки":
            key = service_key(r["name"])
            if key not in known and not subscription_conflict(p["subs"], key):
                known.add(key)
                found.append(r)
    return found


def subs_view(p, d):
    rows = p["subs"]
    start = p.get("subpage", 0)
    lines = ["🔔 Подписки"]
    for i, r in enumerate(rows[start : start + 8], start + 1):
        if r.get("interval"):
            from money import plan_date
            dt = plan_date(r, d)
            if paid(p, d, r):
                dt += timedelta(days=r["interval"])
            lines.append(f"{i}. {r['name']} — {rub(r['n'])} · каждые {r['interval']} дн. · далее {dt:%d.%m.%y}")
            continue
        dt = due(d, r["day"])
        if paid(p, d, r):
            hit = next(
                (x for x in p["log"] if x.get("sub") == r["id"] and x["date"].startswith(month(d))),
                None,
            ) or matches(p, d, r)
            dt = date.fromisoformat(hit["date"]) if hit else dt
            status = "✓ оплачено · далее " + due(next_month(d), r["day"]).strftime("%d.%m.%y")
        elif r["from"] > month(d):
            dt = due(date.fromisoformat(r["from"] + "-01"), r["day"])
            status = "первое списание"
        else:
            status = "деньги зарезервированы"
        lines.append(f"{i}. {r['name']} — {rub(r['n'])} · {dt:%d.%m.%y} · {status}")
    n = sum(r["n"] for r in rows)
    if rows:
        registered = {service_key(r["name"]) for r in rows}
        if "Яндекс Плюс" in registered and registered & PLUS_SERVICES:
            extra = ", ".join(sorted(registered & PLUS_SERVICES))
            lines.append(
                f"Возможный двойной учёт. В Яндекс Плюс уже входит {extra}. Если платёж один, выбери лишнюю запись → «Убрать подписку»."
            )
        if not any(r.get("interval") for r in rows):
            lines.append(f"По тарифам {rub(n)} в месяц · {rub(12 * n)} в год.")
        if any("зарезервированы" in v for v in lines):
            lines.append("Резерв уже вычтен из свободных денег. Отметь оплату после списания.")
    b = pair([str(i) for i in range(start + 1, min(start + 8, len(rows)) + 1)], 4)
    more = (["← Предыдущие"] if start else []) + (["Следующие →"] if start + 8 < len(rows) else [])
    if more:
        b.append(more)
    if p["state"] == "picksub":
        return "Выбери номер подписки.\n" + "\n".join(lines), b
    if rows:
        lines.append("Выбери номер для оплаты или изменения.")
    found = suggestions(p)
    if found:
        lines.append(
            "В расходах без расписания — "
            + ", ".join(service_title(r["name"]) or r["name"] for r in found[:4])
            + ("…" if len(found) > 4 else "")
            + "."
        )
    b += [["Добавить подписку"] + (["Из расходов"] if found else [])]
    return "\n".join(lines), b


def contribution(s, n):
    if s.endswith("%"):
        raw = s[:-1].strip()
        check(re.fullmatch(r"\d{1,3}(?:[.,]\d{1,2})?", raw), "Напиши, например, 50%.")
        share = amount(raw)
        check(share <= 10000, "Не больше 100%.")
        result = n * share // 10000
    else:
        result = amount(s)
    check(0 < result <= n, "Укажи сумму от одной копейки до остатка поступления.")
    return result

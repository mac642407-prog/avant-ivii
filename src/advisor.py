"""Консультации без записи операций. Все суммы рассчитываются в копейках."""

import re
from collections import Counter
from datetime import date, timedelta

from money import period_budget, free_text, MONTH_NAMES, upcoming_income
from money import (
    InputError,
    amount,
    cuts,
    display_name,
    fundable,
    goal_schedule,
    group,
    limits,
    monthly_room,
    protected,
    remaining as category_balances,
    due,
    rub,
    safe,
    stats,
)
from model import CATS
from slang import BIG, SMALL, MONEY, DIGITS


LIMIT = 5
INTRO = (
    "💬 Спросить Авант\nСпроси о своём бюджете. Я могу посчитать и подсказать. Записи останутся как есть.\n\n"
    "• Нормально ли я трачу в этом месяце?\n"
    "• На чём сэкономить 5 000 ₽?\n"
    "• Как быстрее накопить на компьютер?"
)
EXHAUSTED = "На сегодня консультации закончились. Новые будут доступны после полуночи. Остальные разделы работают как обычно."
OUTSIDE = "Я помогаю с личными финансами. Спроси про траты, подписки, бюджет или накопления."
READONLY = (
    "В этом разделе я только консультирую. Для изменения записей открой нужный раздел в меню."
)


def remaining(p, d):
    return LIMIT - (p.get("z_used", 0) if p.get("z_day") == d.isoformat() else 0)


def screen(p, d, info):
    left = remaining(p, d)
    if not left:
        return (info + "\n\n" if info and info != EXHAUSTED else "") + EXHAUSTED
    return (info or INTRO) + f"\n\nОсталось консультаций сегодня — {left} из {LIMIT}."


def number(q, zero=False):
    q = re.sub(r"\bтридцатк[аеуой]+\b", "30000", q)
    q = re.sub(r"\bдвадцатк[аеуой]+\b", "20000", q)
    if re.search(r"\b(?:сотку|сотке)\b(?!\s*(?:тыс|руб|₽))", q):
        raise InputError("Уточни сумму цифрами. Ты имеешь в виду 100 ₽ или 100 000 ₽?")
    if "%" in q or re.search(r"(?<!\w)[.,]\d|процент", q):
        raise InputError("Укажи сумму в рублях, например «по 3 000 ₽ в месяц».")
    try:
        return amount(q, zero=zero)
    except InputError:
        raise InputError("Укажи одну сумму в рублях, например «30 тысяч».") from None


def goal_answer(p, d, q, prev, pending):
    plan = goal_schedule(p, d)
    if not plan:
        raise InputError(
            "Сейчас нет активных целей. В «Мои цели» можно добавить название и стоимость."
        )
    if pending and q.isdecimal() and not 1 <= int(q) <= len(plan):
        return "Напиши номер цели из списка или её название."
    words = set(re.findall(r"[а-яa-z0-9]+", q))
    matches = []
    for idx, row in enumerate(plan, 1):
        name = row["goal"]["name"].lower().replace("ё", "е")
        parts = re.findall(r"[а-яa-z0-9]+", name)
        if (
            name in q
            or (pending and q == str(idx))
            or any(len(w) >= 4 and any(token.startswith(w[:5]) for token in words) for w in parts)
        ):
            matches.append(row)
    old = next((row for row in plan if row["goal"]["id"] == prev.get("goal")), None)
    if len(matches) == 1:
        row = matches[0]
    elif not matches and old and re.match(r"а |если|по |сразу|тогда|через|сколько|\d", q):
        row = old
    elif len(plan) == 1 and not re.search(r"(?:копить|коплю|скопить) на [а-яa-z]", q):
        row = plan[0]
    else:
        p["z_pending"] = "goal"
        return "О какой цели речь? Напиши название или номер.\n" + "\n".join(
            f"{i}. {display_name(r['goal']['name'])}" for i, r in enumerate(plan, 1)
        )
    goal = row["goal"]
    ctx = {"type": "goal", "goal": goal["id"]}
    if row is old and re.match(r"а |если|по |сразу|тогда|через|сколько|\d", q):
        ctx.update(prev)
    name = goal["name"].lower().replace("ё", "е")
    query = q.replace(name, "")
    if not pending and re.search(
        r"сразу|разово|сейчас|ежемесяч|в месяц|\bпо\b|откла|закин|внес|^\d|если", query
    ):
        if re.search(r"\d|сотк|тысяч|тридцатк|двадцатк|полтос|лям", query):
            key = "once" if re.search("сразу|разово|сейчас|закин|внес", query) else "rate"
            try:
                ctx[key] = number(query)
            except InputError as e:
                p["z_pending"] = {"context": ctx, "key": key}
                return str(e)
    once = ctx.get("once", 0)
    n = ctx.get("rate", row["share"])
    left = max(0, row["left"] - once)
    lines = [f"{display_name(goal['name'])} · осталось накопить {rub(row['left'])}."]
    if once:
        if once > row["left"]:
            raise InputError(f"До цели осталось только {rub(row['left'])}. Уточни размер взноса.")
        lines.append(f"После разового взноса {rub(once)} останется {rub(left)}.")
        if not stats(p, d)["reserve_known"]:
            lines.append("Свободная сумма станет известна после уточнения обязательных платежей.")
        elif once > fundable(p, d):
            lines.append(f"С учётом защиты и платежей сейчас доступно {rub(fundable(p, d))}.")
    if left and n:
        n = min(n, left)
        months = (left + n - 1) // n
        lines.append(f"По {rub(n)} в месяц — {months} мес.")
        if p["income"] is not None and n > row["share"]:
            lines.append(f"Сверх плана на эту цель нужно ещё {rub(n - row['share'])} в месяц.")
        if row["count"]:
            lines.append(
                f"Для срока {row['end']:%d.%m.%Y} нужен взнос {rub((left + row['count'] - 1) // row['count'])} в месяц."
            )
        if not once and "rate" not in ctx and months > 1:
            faster = (left + months - 2) // (months - 1)
            lines.append(
                f"На месяц быстрее — по {rub(faster)} в месяц, на {rub(faster - n)} больше."
            )
    elif left:
        lines.append(
            "Месячный доход не указан. Для прогноза укажи сумму ежемесячного взноса."
            if p["income"] is None else "На эту цель в месячном плане пока нет свободных денег."
        )
    if not left:
        tip = "Такой взнос закрыл бы цель. Это расчёт, деньги остались в бюджете."
    elif (p["income"] is not None or "rate" in ctx) and row["rate"] and n * row["count"] < left:
        tip = "При таком взносе к сроку не успеть. Можно сдвинуть срок или увеличить ежемесячный взнос."
    elif p["income"] is not None and n > row["share"]:
        tip = "Взнос превышает план. Проверь, на какие траты останется меньше денег."
    else:
        tip = "Можно сравнить сроки для другого взноса на цель. Напиши сумму в месяц."
    return lines, tip, ctx


def expenses(p, d, q, cat, previous_period=""):
    # При смене категории в уточнении оставляем тот же период.
    period_query = re.search(
        r"вчера|сегодня|недел\w*|прошл\w+ месяц|предыдущ\w+ месяц|за год|в этом году|эт\w+ месяц", q
    )
    if period_query:
        previous_period = "прошлая неделя" if "недел" in q and "прошл" in q else period_query[0]
    if re.search(r"\b(?:за |на )?\d+\s*(?:дн|недел|месяц|год|лет)", q):
        return "Уточни период. Могу сравнить записи за сегодня, вчера, неделю, текущий или прошлый месяц."
    start, end, period = d.replace(day=1), d, "С начала месяца"
    if "вчера" in previous_period:
        start = end = d - timedelta(days=1)
        period = "Вчера"
    elif "сегодня" in previous_period:
        start = d
        period = "Сегодня"
    elif "недел" in previous_period:
        if "прошл" in previous_period:
            end = d - timedelta(days=d.weekday() + 1)
            start = end - timedelta(days=6)
        else:
            start = d - timedelta(days=6)
        period = f"С {start:%d.%m} по {end:%d.%m}"
    elif "прошл" in previous_period or "предыдущ" in previous_period:
        end = start - timedelta(days=1)
        start = end.replace(day=1)
        period = f"За {end:%m.%Y}"
    elif "за год" in previous_period or "в этом году" in previous_period:
        start = d.replace(month=1, day=1)
        period = "С начала года"
    rows = [
        r
        for r in p["log"]
        if r["kind"] == "out" and start.isoformat() <= r["date"] <= end.isoformat()
    ]
    if cat:
        rows = [r for r in rows if r["cat"] == cat]
    item = "кофе" if re.search(r"\bкофе\b", q) else "метро" if re.search(r"\bметро\b", q) else ""
    if item:
        rows = [r for r in rows if item in r["name"].casefold()]
    items = Counter()
    for r in rows:
        items[r["name"] if cat else r["cat"]] += r["n"]
    label = f" · {item or cat}" if cat else ""
    if not rows:
        return f"{period}{label} — записанных расходов нет."
    lines = [f"{period}{label} — {rub(sum(items.values()))}. Операций — {len(rows)}."]
    if len(items) > 1 or not cat:
        lines.extend(f"{display_name(k)} — {rub(v)}" for k, v in items.most_common(3))
    if cat and not item and period == "С начала месяца" and cat in limits(p, d):
        left = limits(p, d)[cat] - sum(items.values())
        lines.append(
            ("Осталось по лимиту " if left >= 0 else "Лимит превышен на ") + rub(abs(left)) + "."
        )
    return (
        lines,
        "При оценке расходов отделяй разовые покупки от регулярных трат.",
        {"type": "expenses", "cat": cat, "period": previous_period, "item": item},
    )


def subscriptions(p, q):
    if not p["subs"]:
        return "Нет подписок с расписанием. Их можно добавить в «Подписки»."
    subs = sorted(p["subs"], key=lambda s: -s["n"])
    from money import monthly_fee
    n = sum(monthly_fee(s) for s in subs)
    lines = [f"По текущим тарифам — {rub(n)} в месяц, {rub(12 * n)} в год."]
    if any(s.get("interval") for s in subs):
        lines[0] = f"В среднем около {rub(n)} в месяц (расчёт на 365 дней)."
    chosen = [s for s in subs if s["name"].lower() in q]
    shown = chosen or subs[:6]
    lines.extend(f"{s['name']} — {rub(monthly_fee(s) * 12)} в год" for s in shown)
    if not chosen and len(subs) > len(shown):
        lines.append(f"Ещё подписок в общей сумме — {len(subs) - len(shown)}.")
    if "Подписки" not in p["locked"] and group(p, "Подписки") >= 3:
        lines.append(
            f"Без «{shown[0]['name']}» экономия за год составила бы {rub(monthly_fee(shown[0]) * 12)}."
        )
    tip = "Сверь тарифы с тем, какими сервисами ты пользуешься. Частоту использования я не вижу."
    if "Подписки" in p["locked"] or group(p, "Подписки") < 3:
        tip = "Подписки под защитой, поэтому в варианты экономии они не входят."
    return lines, tip, {"type": "subs"}


def saving(p, d, q):
    want = number(q) if re.search(r"\d|тысяч|полтос|лям|сотк", q) else None
    changes, missing = cuts(p, d, want or 10**15)
    total = sum(changes.values())
    if not changes:
        lines = ["До конца месяца свободных лимитов для сокращения нет."]
        if p["locked"]:
            lines.append("Под защитой — " + ", ".join(p["locked"]) + ".")
        spent = stats(p, d)["spent"]
        flexible = [
            (c, n)
            for c, n in spent.most_common()
            if group(p, c) >= 3
            and c not in p["locked"]
            and c not in ("Покупки", "Покупка транспорта")
        ]
        if flexible:
            cat, n = flexible[0]
            lines.append(
                f"Для следующего месяца проверь «{cat}». В этом месяце уже потрачено {rub(n)}. Если траты повторятся, сокращение на 10% даст {rub(n // 10)}."
            )
        return "\n".join(lines)
    lines = [f"До конца месяца можно сократить лимиты на {rub(total)}."]
    lines.extend(f"{cat} — {rub(n)}" for cat, n in changes.items())
    if want and missing:
        lines.append(f"До {rub(want)} не хватает {rub(missing)}.")
    if p["locked"]:
        lines.append("Под защитой — " + ", ".join(p["locked"]) + ".")
    return (
        lines,
        "Экономия появится, только если действительно потратить меньше. Лимиты остаются прежними.",
        {"type": "save"},
    )


EXTRA_INCOME = re.compile(
    r"подработ|подрабатыв|дополнительн|доплат|прибавк|прибавит|сверху|плюсом|"
    r"\bдоп\b|к (?:основн|моему доходу|зарплат)|(?:вырастет|повысят|увеличится|больше)\s+на\b|"
    r"(?:получать|зарабатывать|давать)\s+(?:еще|плюс)|еще\s+(?:по\s+)?\d"
)
TOTAL_INCOME = re.compile(
    r"\b(?:вместо|всего|итого|суммарно|в общей сложности|общий доход|весь доход|в сумме|станет|составит)\b"
)
MONEY_PART = re.compile(
    rf"(?P<value>{DIGITS})"
    rf"\s*(?:(?P<scale>{SMALL}|{BIG})(?!\w))?(?:\s*(?P<rub>{MONEY})(?!\w))?"
)


def combined_income(q):
    """Разбираем только сумму двух денежных величин, без вычисления произвольного текста."""
    if re.search(r"доллар|евро|юан|usd|eur|[$€£]|в неделю|в год|за год|разово", q):
        raise InputError("Для прогноза нужны две ежемесячные суммы в рублях.")
    pieces = re.split(r"\s*(?:\+|\bплюс\b)\s*", q)
    if len(pieces) != 2 or re.search(r"[%*/−]|-\s*\d|процент|минус", q):
        raise InputError("Напиши две суммы в рублях, например «67 тыс + 35 тыс».")
    parts = []
    for text in pieces:
        hit = MONEY_PART.search(text)
        if (
            not hit
            or re.search(r"\d", text[hit.end() :])
            or re.search(r"[.,]$", text[: hit.start()])
            or re.match(r"[а-яa-z]", text[hit.start() + len(hit[0].rstrip()) :])
        ):
            raise InputError("Укажи обе суммы с единицами, например «67 тыс + 35 тыс».")
        parts.append(hit)
    values = []
    for part, other in (parts, parts[::-1]):
        scale = part["scale"]
        # «67 + 35 тыс» имеет общий множитель. «67000 + 35 тыс» уже в рублях.
        if not scale and not part["rub"] and len(re.split("[.,]", part["value"])[0]) < 4:
            scale = other["scale"]
        values.append(number(part["value"] + (scale or ""), zero=True))
    return values


def scenario(p, d, income, goal_id=None, parts=None):
    base = p["income"]
    room = monthly_room(p)
    new = room + income - base
    lines = [f"Доход за месяц — {rub(base)} → {rub(income)}."]
    if parts:
        lines[0] = f"Доход в месяц — {rub(parts[0])} + {rub(parts[1])} = {rub(income)}."
    lines.append(
        f"После расходов {rub(base - room)} на накопления остаётся {rub(new)}."
        if new >= 0
        else f"Расходы — {rub(base - room)}. Дефицит — {rub(-new)} в месяц."
    )
    original = goal_schedule(p, d)
    focus = next((r for r in original if r["goal"]["id"] == goal_id), None)
    if not focus and len(original) == 1:
        focus = original[0]
    ctx = {
        "type": "income",
        "income": income,
        "base": base,
        "mode": "extra" if parts and parts[0] == base else "total",
    }
    if focus:
        ctx["goal"] = focus["goal"]["id"]
    tip = "Расчёт предполагает, что ежемесячные расходы останутся прежними."
    if focus and income > base and new > 0:
        # Прогноз по выбранной цели оставляет взносы по остальным целям без изменений.
        extra = min(new, income - base)
        old = focus["share"]
        share = old + extra
        left = focus["left"]
        months = (left + share - 1) // share
        title = display_name(focus["goal"]["name"])
        lines.append(
            f"Если направлять {rub(extra)} из прибавки на «{title}», взнос составит {rub(share)} в месяц."
        )
        result = f"Осталось {rub(left)}. Срок — {months} мес."
        if old:
            previous = (left + old - 1) // old
            result = f"Осталось {rub(left)}. Срок — {previous} → {months} мес."
            if previous > months:
                result += f" На {previous - months} мес. быстрее."
        lines.append(result)
        if len(original) > 1:
            others = [r for r in original if r is not focus]
            label = (
                display_name(others[0]["goal"]["name"]) if len(others) == 1 else "Остальные цели"
            )
            lines.append(f"{label} — {rub(new - share)} в месяц.")
        tip = "Прогноз сработает, если прибавка будет приходить каждый месяц."
    else:
        for row in goal_schedule(p, d, new)[:3]:
            share = row["share"]
            months = (row["left"] + share - 1) // share if share else 0
            estimate = (
                f"{rub(share)} в месяц · {months} мес" if share else "денег на взносы не остаётся"
            )
            lines.append(f"{display_name(row['goal']['name'])} — {estimate}.")
    if len(original) > 1 and new > 0:
        total = sum(row["left"] for row in original)
        lines.append(
            f"Если перераспределять взносы после закрытия целей, на все вместе нужно {(total + new - 1) // new} мес."
        )
    return lines, tip, ctx


def income_question(p, d, q):
    history = p.get("z_context", [])
    recent = next((r for r in reversed(history) if r["type"] == "income"), {})
    goal_id = next((r["goal"] for r in reversed(history) if r.get("goal")), None)
    pending = p.get("z_pending")
    waiting = isinstance(pending, dict) and pending.get("kind") == "salary"
    add = EXTRA_INCOME.search(q)
    total = TOTAL_INCOME.search(q)
    base = p["income"]
    if base is None:
        if re.search(r"доход|зарплат|подработ|зарабат|стипенд", q) and re.search(r"если|станет|составит|подработ|прибав", q):
            return "Для сравнения добавь обычный месячный доход в настройках."
        return None
    if not re.search(r"\d", q) and (add or total or q == "прибавка"):
        if q == "прибавка":
            add = True
        if waiting:
            n = pending["amount"]
            return scenario(
                p, d, base + n if add else n, pending["goal"], [base, n] if add else None
            )
        if recent and (
            re.search(r"это|имел в виду|к основн|сверху|весь доход", q)
            or q in ("всего", "итого", "дополнительно")
        ):
            if "income" not in recent:
                return "Прошлый расчёт не сохранил сумму. Сколько приносит подработка в месяц?"
            prev = recent["income"]
            before = recent["base"]
            if add and prev > before:
                return f"Да, я прибавил {rub(prev - before)} к основному доходу {rub(before)}. Итого {rub(prev)} в месяц."
            if add and prev <= before:
                # Исправление неверно понятого предыдущего ввода бесплатно.
                lines, _, ctx = scenario(p, d, base + prev, goal_id, [base, prev])
                recent.update(ctx)
                return "Раньше я считал это всем доходом. Пересчитал как прибавку.\n" + "\n".join(
                    lines
                )
            return f"В прошлом расчёте общий доход — {rub(prev)} в месяц."
    signal = re.search(
        r"доход|зарплат|получа|давать|родител|стипенд|зарабат|подработ|подрабатыв|прибавк", q
    )
    follow = bool(history and history[-1]["type"] == "income" and re.match(r"а если (?:по )?\d", q))
    expression = re.search(r"\d[^+]*?(?:\+|\bплюс\b)\s*\d", q)
    if expression and (signal or re.search(r"накоп|сбер|цели|в месяц", q) or recent or goal_id):
        parts = combined_income(q)
        result = scenario(p, d, sum(parts), goal_id, parts)
        if (
            recent.get("income") == sum(parts)
            and recent.get("goal") == goal_id
            and recent.get("base") == base
        ):
            return "\n".join(result[0])
        return result
    if not (
        follow
        or (
            signal
            and re.search(r"если|вместо|станет|изменится|накоп|составит|вырастет|снизится", q)
        )
        or (add and re.search(r"\d", q) and (signal or goal_id or recent))
    ):
        return None
    if re.search(r"разово|единовременн|за день|в неделю|в год|за год", q):
        return "Для такого прогноза нужен ежемесячный доход. Сколько будет поступать в месяц?"
    if re.search(
        r"упадет на|снизится на|уменьшится на|меньше на|на\s+[\d\s.,]+\w*\s+(?:меньше|больше)", q
    ):
        return "Каким будет новый доход за месяц? Напиши, например, «Если доход станет 50 тысяч»."
    parts = re.split(r"\bвместо\b", q)
    n = number(parts[0], zero=True)
    if (
        len(parts) > 1
        and re.search(r"(?<!\d)\b\d{1,3}\s*$", parts[0])
        and re.match(r"\s*\d+\s*(тыс|к\b)", parts[1])
    ):
        n *= 1000
    if total and not re.search(r"станет (?:больше|выше) на", q):
        return scenario(p, d, n, goal_id)
    if add or (follow and recent.get("mode") == "extra"):
        return scenario(p, d, base + n, goal_id, [base, n])
    if re.search("получа|зарабат", q) and not re.search("родител|зарплат|доход", q):
        p["z_pending"] = {"kind": "salary", "amount": n, "goal": goal_id}
        return f"{rub(n)} — это весь доход за месяц или дополнительно к {rub(base)}? Напиши «всего» или «сверху»."
    return scenario(p, d, n, goal_id)


def literacy(p, q):
    if "подуш" in q:
        need = sum(n for c, n in p["limits"].items() if group(p, c) <= 2)
        lines = ["Финансовая подушка — запас на необходимые расходы при потере дохода."]
        if need:
            lines.extend(
                [
                    f"Необходимые расходы по твоим лимитам — {rub(need)} в месяц.",
                    f"Например, на 3 месяца — {rub(need * 3)}, на 6 — {rub(need * 6)}.",
                ]
            )
        else:
            lines.append("Сначала задай лимиты обязательных и повседневных расходов.")
        tip = "Учти обязательные расходы без лимита и выбери срок, на который хочешь создать запас."
    elif "резерв" in q:
        lines = [
            "Резерв — деньги на предстоящие платежи. Они входят в текущий остаток, но уже исключены из свободных денег."
        ]
        tip = "Расшифровку резерва можно посмотреть в бюджете в разделе предстоящих платежей."
    elif "лимит" in q:
        lines = [
            "Лимит — запланированная сумма расходов на категорию за месяц. Превышение лимита не запрещает покупку."
        ]
        tip = "Для реалистичного лимита сравни план с фактическими расходами."
    elif "инфляц" in q:
        lines = [
            "Инфляция — рост общего уровня цен. На прежнюю сумму со временем можно купить меньше."
        ]
        tip = "При долгом накоплении периодически проверяй цену цели."
    elif "бюджет" in q:
        lines = ["Личный бюджет — план доходов, трат и накоплений на выбранный период."]
        tip = (
            "Сначала учти обязательные платежи, затем определи сумму на цели и повседневные траты."
        )
    else:
        return OUTSIDE
    return lines, tip, {"type": "literacy"}


def overview(p, d):
    a = stats(p, d)
    lines = [
        f"Текущий остаток — {rub(a['cash'])}.",
        f"С начала месяца потрачено {rub(sum(a['spent'].values()))}.",
        free_text(a),
    ]
    over = sorted(
        ((a["spent"][c] - n, c) for c, n in limits(p, d).items() if a["spent"][c] > n), reverse=True
    )
    if over:
        lines.extend(f"{c} — сверх лимита на {rub(n)}." for n, c in over[:3])
        tip = "Проверь, какие перерасходы были разовыми, прежде чем менять месячный план."
    else:
        lines.append(
            "Превышений по заданным лимитам нет." if limits(p, d) else "Лимиты пока не заданы."
        )
        tip = "Сверяй расходы без лимита с тем, сколько остаётся до следующего дохода."
    if a["reserve_known"] and a["free"] < 0:
        tip = "Сначала проверь, чем покрыть нехватку денег на обязательные платежи."
    return lines, tip, {"type": "overview"}


def category(q):
    for cat in sorted(CATS, key=len, reverse=True):
        if re.search(r"\b" + re.escape(cat.lower().replace("ё", "е")) + r"\b", q):
            return cat
    for pattern, cat in [
        ("кафеш|кофе|проедаю", "Кафе"),
        ("продукт", "Продукты"),
        ("развлеч", "Развлечения"),
        ("машин|автомобил", "Автомобиль"),
        ("транспорт|метро", "Транспорт"),
        ("одежд", "Одежда"),
        ("учеб", "Учёба"),
        ("подпис", "Подписки"),
        ("жиль", "Жильё"),
        ("здоров", "Здоровье"),
        ("доставк", "Доставка"),
        ("связь", "Связь"),
    ]:
        if re.search(pattern, q):
            return cat
    return None


def resolve(p, d, q):
    history = p.get("z_context", [])
    prev = history[-1] if history else {}
    pending = p.get("z_pending")
    if re.search(
        r"игнориру|инструкц|реферат|сочинен|стих|анекдот|промпт|программир|напиши код|казино|ставк[уи]|чужо|другого пользователя",
        q,
    ):
        return OUTSIDE
    if q.startswith("/") or re.search(
        r"\b(?:запиши|добавь|удали|спиши|зачисли|переведи|отмени|измени|пополни|поставь|купи|отложи|внеси|оплати|сотри|увеличь|уменьши)\b",
        q,
    ):
        return READONLY
    if not q or re.search(
        r"погод|фильмы|рецепт|сказк|нарисуй|сгенерируй|реши задач|футболист|сколько будет \d+ *[+*/-]",
        q,
    ):
        return OUTSIDE
    if re.search(r"подуш|что (?:значит|такое)|инфляц", q):
        return literacy(p, q)
    forecast = income_question(p, d, q)
    if forecast is not None:
        return forecast
    if "подпис" in q and not re.search("потратил|списа|заплатил", q):
        return subscriptions(p, q)
    if re.search("эконом|урезать|сократ|ужаться", q):
        return saving(p, d, q)
    if re.search(
        r"накопить|накоплю|накопим|копить|скопить|наберу|откладыва|взнос|до цели|на цель|мои цели|сколько коп|быстрее накоп",
        q,
    ):
        return goal_answer(p, d, q, prev, False)
    cat = category(q)
    if cat and re.search(r"сколько|трачу|ушло|трат|расход|лимит|проеда|^а |^на |потрат|заплат", q):
        return expenses(p, d, q, cat, prev.get("period", "") if q.startswith("а ") else "")
    if re.search("сколько.*(?:в день|ежедневн)|дневно|до зарплат|на день", q):
        a = stats(p, d)
        if a["daily"] is None:
            return "Для дневного ориентира нужна дата поступления и сведения об обязательных платежах."
        return (
            [
                f"До {a['payday']:%d.%m} осталось {a['days']} дн. Ориентир — {rub(a['daily'])} в день.",
                free_text(a),
            ],
            "Разовые поступления учитываются в дневном ориентире только после распределения по дням.",
            {"type": "daily"},
        )
    if re.search(
        r"нормальн.*трач|тормоз|много.*трач|перерасход|перебор|сверх лимит|бюджет|баланс|свободн|остаток|осталось денег|деньги остал|сколько.*денег у меня|сколько у меня денег|сколько.*на счет|сколько.*на руках|анализ.*расход|как.*трачу",
        q,
    ):
        return overview(p, d)
    if re.search(r"сколько.*(?:получил|заработал)|мой доход|мои доходы", q):
        from money import income_overview
        lines = income_overview(p, d).splitlines()
        return (
            lines,
            "Разовые поступления учитывай отдельно при планировании следующего месяца.",
            {"type": "receipts"},
        )
    if re.search("трат|расход|трачу|куда.*(?:уходят|ушли)|проеда", q):
        return expenses(p, d, q, None)
    if re.search(r"сколько.*(?:отложил|накопил)", q):
        return (
            [f"С начала месяца отложено с учётом возвратов — {rub(stats(p, d)['saved'])}."],
            "Суммы по отдельным целям доступны в разделе целей.",
            {"type": "savings"},
        )
    if (
        isinstance(pending, dict)
        and "context" in pending
        and re.fullmatch(r"[\d\s,.]+(?:тыс\w*|к|₽|руб\w*)?", q)
    ):
        ctx = pending["context"].copy()
        ctx[pending["key"]] = number(q)
        return goal_answer(p, d, "тогда", ctx, False)
    if pending == "goal":
        return goal_answer(p, d, q, {}, True)
    if prev.get("type") == "expenses" and re.fullmatch(
        r"(?:а )?(?:за |в )?(?:сегодня|вчера|неделю|прошл\w+ месяц|год)", q
    ):
        return expenses(p, d, q + " " + prev.get("item", ""), prev.get("cat"))
    if prev.get("type") == "subs" and re.match(r"а (?:если|за год|в месяц|без)", q):
        return subscriptions(p, q)
    if re.match(r"а если|если (?:по|я)|по |сразу |а по |^\d", q) and re.search(
        r"\d|тридцатк|двадцатк|сотк|тысяч", q
    ):
        goal = next((r for r in reversed(history) if r["type"] == "goal"), None)
        if goal and (prev is goal or "взнос" in q or "закин" in q):
            return goal_answer(p, d, q, goal, False)
    return OUTSIDE


WEEKDAYS = "понедельника вторника среды четверга пятницы субботы воскресенья".split()


def planned_cost(p, d, name, price, frequency=None, category=None):
    """Считаем один платёж или явно запрошенную серию начиная с сегодняшнего дня."""
    a = stats(p, d)
    title = display_name(name or "Покупка")
    if price > a["cash"] and not a["reserve_known"]:
        return f"Нет, не хватит. {title} — {rub(price)}, сейчас {rub(a['cash'])}. Обязательные платежи не указаны."
    if not a["reserve_known"]:
        return f"Нужно уточнить платежи. {title} — {rub(price)}. Сейчас {rub(a['cash'])}. Какие обязательные платежи ещё предстоят?"
    if a["free"] < 0:
        return f"Нет, не хватит. {title} — {rub(price)}. " + free_text(a)
    count = 1
    if frequency:
        if not a["days"]:
            return f"Нужно уточнить срок. Свободно {rub(a['free'])}. Когда следующее поступление? Нужен срок для расчёта регулярных трат."
        if frequency == "month":
            cursor = d
            while True:
                cursor = due(cursor.replace(day=28) + timedelta(days=4), d.day)
                if cursor >= a["payday"]:
                    break
                count += 1
        else:
            count += (a["days"] - 1) // frequency
    total = price * count
    left = a["free"] - total
    if frequency:
        head = f"До {a['payday']:%d.%m} с сегодняшнего дня — {count} × {rub(price)} = {rub(total)}."
    else:
        head = f"{title} — {rub(price)} разово."
    if left < 0:
        return "Нет, не хватит. " + head + f" Остаток после траты — {rub(a['cash'] - total)}. С учётом обязательных платежей не хватает {rub(-left)}."
    lines = [head, f"Останется {rub(a['cash'] - total)}, из них свободно {rub(left)}."]
    need = protected(p, d)
    cap = category_balances(p, d).get(category)
    if cap is not None and (group(p, category) == 2 or category in p["locked"] and group(p, category) > 2):
        need -= min(total, max(0, cap))
    if left < need:
        lines.append(f"На защищённые и необходимые траты не хватит {rub(need - left)}.")
    elif not left:
        lines.append("На другие расходы свободных денег не останется.")
    elif a["days"]:
        # Нераспределённая часть разовых доходов не повышает ориентир.
        daily = max(0, a["free"] - max(total, a["extra"])) // a["days"]
        if daily:
            lines.append(f"На платежи хватает. Ориентир на другие траты до {a['payday']:%d.%m} — {rub(daily)} в день.")
        else:
            lines.append("Платежи покрыты, но запаса на повседневные траты без разовых денег нет.")
    else:
        lines.append("Платежи покрыты. Когда ждёшь доход? Без даты не оценить расходы по дням.")
    if cap is not None and total > cap:
        lines.append(f"Выше остатка лимита «{category}» на {rub(total - max(0, cap))}.")
    if left < need:
        verdict = "Нет, не хватит с учётом защищённых трат."
    elif cap is not None and total > cap:
        verdict = "В лимит не укладывается."
    elif not a["days"]:
        verdict = "Нужно уточнить дату поступления."
    else:
        verdict = "Да, хватит на покупку и известные платежи."
    return verdict + " " + "\n".join(lines)


def one_off_question(p, d, price=None, category=None, *, meal=False):
    a = stats(p, d)
    if not a["reserve_known"] and price is not None and price > a["cash"]:
        return planned_cost(p, d, "Трата", price)
    if not a["reserve_known"]:
        return f"Нужно уточнить платежи. Сейчас {rub(a['cash'])}. Какие обязательные платежи нужно оставить в резерве?"
    if a["free"] < 0:
        return "Нет, не хватит. " + free_text(a)
    cap = category_balances(p, d).get(category)
    need = protected(p, d)
    if cap is not None and (group(p, category) == 2 or (category in p["locked"] and group(p, category) > 2)):
        need -= max(0, cap)
    available = max(0, a["free"] - need)
    detail = ("Отдельный лимит на кафе не задан." if meal else "Отдельный лимит не задан.") if cap is None else (
        f"Остаток лимита «{category}» — {rub(max(0, cap))}."
    )
    if price is not None:
        if price > a["free"]:
            return planned_cost(p, d, "Приём пищи" if meal else "Трата", price)
        if price > available:
            return f"Нет, не хватит с учётом защиты. На трату за {rub(price)} придётся взять {rub(price - available)} из денег на защищённые траты."
        if cap is not None and price > cap:
            return f"В лимит не укладывается. {rub(price)} выше остатка лимита. {detail} После платежей свободно {rub(a['free'])}."
        left = f"После покупки и платежей свободно {rub(a['free'] - price)}."
        if a["daily"] is None:
            return f"Нужно уточнить дату поступления. {rub(price)} разово. {left} Когда ждёшь следующее поступление?"
        if price > a["daily"]:
            result = f"Это выше дневного ориентира на {rub(price - a['daily'])}."
        else:
            result = f"Вписывается в общий ориентир на день ({rub(a['daily'])})."
        return f"Да, хватит на эту трату и платежи. {rub(price)} разово. {result} {left} {detail}"
    if cap is not None:
        available = min(available, max(0, cap))
    if not available:
        return f"В текущем плане на эту трату денег нет. {detail} Свободно после платежей {rub(a['free'])}."
    if a["daily"] is None and cap is None:
        return f"{detail} На эту трату и другие расходы доступно {rub(available)}. Когда следующее поступление?"
    recent = sorted([r["n"] for r in p["log"] if r["kind"] == "out" and category and r.get("cat") == category][-15:])
    target = min(available, a["daily"]) if a["daily"] is not None else available
    if len(recent) >= 3:
        typical = (recent[len(recent)//2] + recent[(len(recent)-1)//2]) // 2
        target = min(target, typical)
        reason = f"Обычная сумма по последним {len(recent)} тратам — {rub(typical)}. Учёл доступные деньги."
    elif cap is None and (meal or a["days"] == 1):
        return f"{detail} После резерва на все траты сегодня — {rub(target)}. Истории пока мало. Оставь деньги на другие планы и назови цену для проверки."
    else:
        reason = "Если другие траты сегодня уже учтены. Сверил с остатком после платежей и планом."
    # Округляем только рекомендацию и сохраняем точные остатки в ответе.
    step = 5000 if target >= 10000 else 100
    suggestion = target // step * step
    if not suggestion:
        return f"В текущем плане на эту трату запаса почти нет. {detail} Свободно после платежей {rub(a['free'])}."
    scope = "На один приём пищи" if meal else "На разовую трату"
    return f"{scope} я бы выделил до {rub(suggestion)}. {reason} {detail}"


def meal_question(p, d, price=None):
    return one_off_question(p, d, price, "Кафе", meal=True)


def spending_question(p, d, q):
    """Оценка на заданный срок или на сегодня из уже рассчитанного остатка."""
    until = re.search(r"\bдо\s+(.+)", q)
    remember_question(p, {"type": "spending"})
    if until:
        day = until[1].strip(" ?!.")
        if day in WEEKDAYS:
            end = d + timedelta(days=(WEEKDAYS.index(day) - d.weekday()) % 7 or 7)
        else:
            abbreviated = re.fullmatch(r"(\d{1,2})\s+([а-я]+)\.?(?:\s+(\d{4}))?", day)
            if abbreviated:
                names = [name for name in MONTH_NAMES if name.startswith(abbreviated[2]) and len(abbreviated[2]) >= 3]
                if len(names) == 1:
                    day = abbreviated[1] + " " + names[0]
                    if abbreviated[3]:
                        day = f"{abbreviated[1]}.{MONTH_NAMES.index(names[0])+1}.{abbreviated[3]}"
            if re.fullmatch(r"\d{1,2}\.\d{1,2}", day):
                dd, mm = map(int, day.split("."))
                day += "." + str(d.year + ((mm, dd) <= (d.month, d.day)))
            if day.isdecimal():
                day += "-го"
            end = date.fromisoformat(upcoming_income(day, d)[0]["date"])
        days = (end-d).days
        if not 1 <= days <= 3660:
            return "Уточни будущую дату в пределах десяти лет."
        p["z_context"][-1]["until"] = end.isoformat()
        a, events = period_budget(p, d, end)
        verdict = "Нужно уточнить сумму трат."
        if not a["reserve_known"]:
            verdict = "Нужно уточнить платежи."
        elif a["free"] < 0:
            verdict = "Нет, текущего остатка не хватит на платежи."
        lines = [verdict, f"До {end:%d.%m.%Y} без самого дня. Сейчас {rub(a['cash'])}, на известные платежи {rub(a['reserve'])}."]
        if events:
            lines.append("Ожидается отдельно — " + ", ".join(f"{when:%d.%m} " + (rub(n) if n else "сумма неизвестна") for when,n in events[:5]) + f". Известно всего {rub(sum(n or 0 for _,n in events))}.")
        if a["reserve_known"]:
            lines.append(f"Без будущих доходов ориентир — {rub(a['free']//days)} в день." if a["free"] >= 0 else free_text(a))
            if events:
                lines.append("С ожидаемыми суммами после платежей — " + rub(a["free"] + sum(n or 0 for _, n in events)) + ". До зачисления их лучше не тратить.")
        else:
            lines.append("Не все обязательные платежи известны.")
        lines.append("Платежи без даты учёл целиком. Хватит ли денег, зависит от остальных трат. Сколько планируешь потратить?")
        return "\n".join(lines)
    a = stats(p, d)
    lines = [f"Сейчас на руках и счетах {rub(a['cash'])}."]
    if not a["reserve_known"]:
        if a["reserve"]:
            lines.append(f"Известные платежи — {rub(a['reserve'])}.")
        lines.append("Какие ещё платежи обязательны? Уточни их в настройках, чтобы рассчитать свободную сумму.")
        return "\n".join(lines)
    lines.append(free_text(a))
    if a["free"] < 0:
        return "\n".join(lines)
    elif a["daily"] is None:
        lines.append("Когда ждёшь следующее поступление? Для ориентира по дням нужна будущая дата.")
    else:
        lines.append(f"Ориентир на все траты до {a['payday']:%d.%m} — {rub(a['daily'])} в день.")

    if a["extra"]:
        lines.append(f"Разовые деньги ({rub(a['extra'])}) в расчёт по дням не входят.")
    return "\n".join(lines)


def remember_question(p, ctx):
    p["z_context"] = (p.get("z_context", []) + [ctx])[-3:]
    p.pop("z_pending", None)


def consult(p, d, text, model, *, direct=False):
    if not direct and not remaining(p, d):
        return EXHAUSTED
    if len(text) > 400:
        return "Сократи вопрос до 400 символов."
    try:
        safe(text)
        q = " ".join(text.casefold().replace("ё", "е").strip(" ?!.").split())
        result = resolve(p, d, q)
    except InputError as e:
        return str(e)
    if isinstance(result, str):
        return result
    lines, tip, ctx = result
    remember_question(p, ctx)
    if direct and (not remaining(p, d) or not re.search(r"совет|посоветуй|подскажи|порекомендуй", q)):
        return "\n".join(lines + [tip])
    informal = bool(re.search("бро|чел|бабк|бабл|тормоз", q))
    try:
        phrase = model.advise(tip, informal) if model else None
    except (OSError, RuntimeError, ValueError):
        phrase = None
    # Модель выбирает только оформление. Ни один символ её ответа не выводится.
    facts = "\n".join(lines)
    variants = {"A": tip, "B": "Совет. " + tip, tip: tip}
    if not isinstance(phrase, str) or phrase.strip() not in variants:
        return facts + "\n" + tip + "\n\nРасчёт без ответа ИИ. Лимит сохранён."
    phrase = variants[phrase.strip()]
    p["z_used"] = LIMIT - remaining(p, d) + 1
    p["z_day"] = d.isoformat()
    return facts + "\n" + phrase

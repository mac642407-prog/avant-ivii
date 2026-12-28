"""Один и тот же диалог для Telegram, локального режима и тестов."""

from slang import normalize, Ambiguous
import advisor
from local_qwen import FAST, attach, label_for, classify
from labels import short_title, tidy
import copy
import time
import json
import uuid
from money import (
    InputError,
    check,
    rub,
    amount,
    parse,
    schedule,
    upcoming_income,
    onboarding_bills,
    pending_bills,
    IncomeWording,
    INCOME_DATE,
    ONBOARD_NEGATION,
    goal,
    purchase,
    split_deadline,
    goaltext,
    monthly_room,
    stats,
    remaining,
    cuts,
    limits,
    group,
    month,
    paid,
    due,
    date,
    timedelta,
    Counter,
    re,
    safe,
)
from model import EXAMPLES, CATS, GROUPS, Classifier, label_key, VEHICLE, known_category
from money import word_dates, checked_interval, free_text, period_budget, bill_input, sub_dates, future_rows, plan_label, income_overview, plan_date, nextday
from services import service_key, service_title, subscription_conflict

from operations import pair
from operations import (
    UNDO,
    HELP,
    ALL,
    FILTERS,
    PERIOD,
    CASH,
    FULL,
    PART,
    LOCK,
    GROUP,
    SAVE,
    PRIORITIES,
    ids,
    groups,
    line,
    history_view,
    history_action,
    next_month,
    matches,
    suggestions,
    subs_view,
    contribution,
)
from money import (
    display_name,
    deadline_text,
    windfall,
    protected,
    fundable,
    accrued,
    goal_plan,
    allocation,
    amounts,
)

OK = "✅ Подтвердить"
FIX = "✏️ Исправить"
BACK = "⬅️ Назад"
HOME = "🏠 Меню"
ADD = "➕ Добавить расход"
BUD = "💰 Мой бюджет"
BUY = "🛍 Могу ли я купить?"
GOALS = "🎯 Мои цели"
HIST = "📋 История операций"
SUB = "🔔 Подписки"
INC = "💵 Добавить доход"
SET = "⚙️ Настройки"
ASK_Z = "💬 Спросить Z"
MENU = [["💰 Бюджет", "📋 История"], ["🎯 Цели", SET]]
ACTION_STATES = {
    BUD: "budget",
    HIST: "hist",
    GOALS: "goals",
    SET: "settings",
    ADD: "expense",
    INC: "income",
    SUB: "subs",
    BUY: "buy",
    ASK_Z: "advisor",
}
ACTION_ALIASES = {
    "💰 Бюджет": BUD,
    "📋 История": HIST,
    "📋 История расходов": HIST,
    "🎯 Цели": GOALS,
    "/add": ADD,
}
BUDGET_MENU = [["Категории", "Платежи"], ["Подписки", "Поступления"]]
BUDGET_CHILDREN = {"income", "subs", "buy", "advisor"}
HELP_MENU = MENU
SOURCES = ["Помогают родители", "Работаю", "Стипендия", "Свой вариант"]
EDIT = "📝 Изменить список"
RESET = "🔄 Ввести заново"
MANUAL = "Сменить категорию"
CONT = "Дальше"
SKIP = "Пропустить"
ONCE = "Разовая трата"
MONTHLY = "Каждый месяц"
CURRENT = "Только в этом месяце"
TITLES = ["", "Источники дохода", "Доход", "Даты", "Жильё", "Остаток", "Платежи", "Цель", "План"]
ASK = [
    "Привет! Я Авант\n\nОткрой расходы за прошлый месяц и напиши их одним сообщением. Например, «продукты 12к, общага 4900, такси 3500, кино 1200».\n\nТолько названия и суммы в рублях. Не отправляй ФИО, чеки и реквизиты. Можно использовать учебные данные.",
    "Откуда приходят деньги? Выбери один или несколько ответов и нажми «Дальше».",
    "Сколько всего получаешь за обычный месяц? Напиши сумму цифрами.",
    "В какие дни приходят деньги? Укажи день месяца и сумму. Например, «5 числа 25к, 20 числа 15к». Для одного поступления достаточно дня.",
    "Где ты живёшь? Напиши своими словами, без адреса.",
    "Сколько сейчас денег на руках и счетах без уже отложенных накоплений? Учти сегодняшние поступления. Будущие доходы запишем, когда они придут.",
    "Что обязательно оплатить до конца месяца? Напиши «жильё 4900, связь 600» или «нет». Не включай подписки, их добавим отдельно. В начале следующего месяца резерв обновится по постоянным категориям.",
    "На что копишь? Напиши цель и сумму, например «ПК 600 тыс». Срок необязателен. Можешь добавить «к августу» или дату в формате ДД.ММ.ГГГГ.",
    "",
]


DAILY = "По дням"
CATEGORIES = "Все категории"
RESERVE = "Предстоящие платежи"
BUDGET_ALIASES = {
    "Распределить деньги по дням": DAILY,
    "Категории": CATEGORIES,
    "Платежи": RESERVE,
    "Подписки": SUB,
    "Доход": INC,
    "Покупка": BUY,
    "Спросить Z": ASK_Z,
}
DONE = "🏆 Достигнутые цели"
ONLY_GOALS = "Только цели"
CLARIFY = "Уточнить покупку"
DREAMS = "💭 Мечты"
ADD_DREAM = "Добавить мечту"
PICK_PLAN = "Выбрать этот вариант"
PROFILE_DELETE = "🗑 Удалить профиль"
RENAME = "✏️ Название"


def goal_ids(p, dream=False):
    return [
        i
        for i, g in enumerate(p["goals"])
        if bool(g.get("dream")) == dream and (dream or accrued(p, g) < g["n"])
    ]


def achieved(p):
    return [i for i, g in enumerate(p["goals"]) if not g.get("dream") and accrued(p, g) >= g["n"]]


def completion_date(p, g):
    # Для старых целей опираемся на дату взноса, которым достигнута сумма.
    if g.get("completed_on"):
        return g["completed_on"]
    paid = 0
    for row in p["log"]:
        if row.get("goal") == g["id"]:
            paid += row["n"] * (-1 if row["kind"] == "release" else 1)
            if paid >= g["n"]:
                return row["date"]
    return None


def update_achievements(before, p, d):
    previous = {before["goals"][i]["id"] for i in achieved(before)}
    complete = set(achieved(p))
    for i, g in enumerate(p["goals"]):
        if i not in complete:
            g.pop("completed_on", None)
        elif g["id"] not in previous:
            g["completed_on"] = d.isoformat()


def goal_caption(name):
    short = re.sub(r"^(?:(?:я|хочу|купить|нов(?:ый|ую|ое|ые)|мечтаю|о|на|поездка|путешествие|съездить|полететь|в)\s+)+", "", name, flags=re.I)
    short = re.split(r"\s+(?:в|к|до|на)\s+", short, maxsplit=1, flags=re.I)[0]
    words = short.split() or name.split()
    label = words[0] if words else "Цель"
    if len(label) > 16:
        label = next((w for w in words if 3 <= len(w) <= 16), "Цель")
    return label[:1].upper() + label[1:]


def goal_buttons(p, indices):
    buttons = []
    for j, i in enumerate(indices, 1):
        buttons.append(f"{j}. {goal_caption(p['goals'][i]['name'])}")
    return pair(buttons)


def achievements_page(p):
    data = achieved(p)
    start = min(p.get("done_page", 0), max(0, (len(data) - 1) // 8) * 8)
    page = data[start : start + 8]
    lines = [DONE]
    if not data:
        return "Пока нет достигнутых целей.", []
    for j, i in enumerate(page, 1):
        g = p["goals"][i]
        lines.append(f"{j}. {display_name(g['name'])} — {rub(accrued(p, g))} ✓")
    lines.append(
        "Всего накоплено по этим целям — " + rub(sum(accrued(p, p["goals"][i]) for i in data)) + "."
    )
    buttons = goal_buttons(p, page)
    scroll = (["← Предыдущие"] if start else []) + (
        ["Следующие →"] if start + 8 < len(data) else []
    )
    if scroll:
        buttons.append(scroll)
    return "\n".join(lines), buttons


def dream(p, name, price=0):
    original = name
    name = re.sub(r"^(?:я )?(?:хочу|мечтаю о|хотелось бы)\s+", "", name, flags=re.I)
    name = name[:1].upper() + name[1:]
    check(
        0 < len(name) <= 60 and re.search("[а-яёa-z]", name, re.I),
        "Напиши название до 60 символов.",
    )
    check(len(goal_ids(p, True)) < 20, "Сначала освободи место в списке мечтаний.")
    p["goals"].append(dict(id=uid(), name=name, n=price, dream=True, end=None, full_name=original))
    enter(p, "dreams")


def suggested_plan(p, d):
    if not p["is_extra"]:
        return {}
    a = stats(p, d)
    if not a["reserve_known"]:
        return {}
    budget = min(p["sum"], max(0, a["free"] + p["sum"] - protected(p, d)))
    result = allocation(p, d, budget)
    goals = [g for g in p["goals"] if not g.get("dream")]
    if any(result.get(g["id"], 0) < g["n"] - accrued(p, g) for g in goals):
        return (
            result
            if any(g["id"] in result and result[g["id"]] == g["n"] - accrued(p, g) for g in goals)
            else {}
        )
    left = budget - sum(result.values())
    for g in p["goals"]:
        need = g["n"] - accrued(p, g)
        if g.get("dream") and 0 < need <= left:
            result[g["id"]] = need
            left -= need
    return result


def plan_lines(p, shares):
    by_id = {g["id"]: g for g in p["goals"]}
    lines = []
    for key, n in shares.items():
        g = by_id[key]
        icon = "💭" if g.get("dream") else "🎯"
        mark = " ✓" if n == g["n"] - accrued(p, g) else ""
        lines.append(f"{icon} {display_name(g['name'])} — {rub(n)}{mark}")
    return "\n".join(lines)


UNDO_SECONDS = 5 * 60


def forget_undo(p):
    for key in ("undo", "undo_label", "undo_until", "undo_button", "undo_steps"):
        p.pop(key, None)


def undo_button(before, p, changed):
    # Текстовая клавиатура Telegram не передаёт скрытый идентификатор.
    p["undo_seq"] = p.get("undo_seq", 0) + 1
    return f"Отменить №{p['undo_seq']}"


def undo_description(before, p, changed):
    if "log" in changed:
        added = p["log"][len(before["log"]) :]
        if not added:
            return "Изменение истории отменено."
        if added[0]["kind"] == "in":
            return (
                "Поступление "
                + rub(added[0]["n"])
                + (" и связанные взносы отменены." if len(added) > 1 else " отменено.")
            )
        if added[0]["kind"] == "save":
            return "Взносы отменены. В бюджет возвращено " + rub(total(added)) + "."
        if added[0]["kind"] == "daily":
            return "Дневной ориентир восстановлен."
        if added[0]["kind"] == "release":
            return "Перенос отменён. Накопления восстановлены."
        return "Расход на " + rub(total(added)) + " отменён."
    for field, label in (
        ("limits", "Прежний лимит восстановлен."),
        ("changes", "Прежние лимиты восстановлены."),
        ("locked", "Прежняя защита восстановлена."),
        ("goals", "Изменение целей отменено."),
        ("subs", "Изменение подписок отменено."),
    ):
        if field in changed:
            return label
    return "Изменения настроек отменены."


def uid():
    return uuid.uuid4().hex[:12]


def default():
    return dict(
        state="intro_balance",
        draft=[],
        src=[],
        answers={},
        groups={},
        locked=[],
        limits={},
        log=[],
        goals=[],
        subs=[],
        changes={},
        notify=True,
    )


def rows(*names):
    return [list(names[i : i + 2]) for i in range(0, len(names), 2)]


def total(items):
    return sum(r["n"] for r in items)


def aggregate(items):
    out = Counter()
    for r in items:
        out[r["cat"]] += r["n"]
    return dict(out)


def listing(items):
    return (
        "\n".join(
            f"{i}. {display_name(r['name'])} → {r['cat']} · {rub(r['n'])}"
            for i, r in enumerate(items, 1)
        )
        + f"\n\nИтого {rub(total(items))}"
    )


def unknown_rows(items):
    return [
        i
        for i, r in enumerate(items)
        if r["cat"] == "Прочее"
        and not r.get("manual")
        and r["name"].casefold()
        not in ("жидкость для вейпа", "выданный заём", "прочее", "нотариус", "покупка")
    ]


def refine_row(p, idx, text, model, d):
    field = "draft" if p["state"] == "review" else "pending"
    items = p[field]
    check(idx in unknown_rows(items), "Выбери строку из списка.")
    name = short_title(tidy(text))
    check(
        0 < len(name) <= 60
        and re.search("[а-яёa-z]", name, re.I)
        and not re.search(r"[,;\n]|₽|\bруб", name, re.I),
        "Напиши только название одной покупки. Сумму я сохраню.",
    )
    title, cat = classify(model, [name])[0]
    items[idx] = personalize(p, [dict(name=title, cat=cat, n=items[idx]["n"])])[0]
    if field == "pending":
        p["dupe"] = duplicates(p, items, d)
    return "Обновил название. Сумма осталась прежней."


def review_note(items, draft=False):
    notes = []
    if draft and any(r["cat"] == VEHICLE for r in items):
        notes.append(
            "Покупку транспорта учту в итоге за прошлый месяц. В ежемесячный лимит она не войдёт."
        )
    uncertain = [str(i + 1) for i in unknown_rows(items)]
    if uncertain:
        hint = (
            ("Проверь «Прочее» в строке " if len(uncertain) == 1 else "Проверь «Прочее» в строках ")
            + ", ".join(uncertain)
            + "."
        )
        if len(uncertain) == 1:
            name = items[int(uncertain[0]) - 1]["name"]
            hint += f" Что значит «{name}»? Напиши точное название без суммы или подтверди список."
        else:
            hint += " Нажми «Уточнить покупку», чтобы изменить одну строку."
        notes.append(hint)
    return "".join("\n\n" + note for note in notes)


VOICE_REPLY = "Пока я не умею распознавать голосовые сообщения. Напиши текстом или воспользуйся голосовым вводом"
HELP_TEXT = """Привет, я Авант! Со мной ты сможешь следить за своими финансами, планировать расходы и копить на то, что важно.

Что я умею?
💰 Бюджет — узнай, сколько денег осталось, какие платежи предстоят и сколько можно потратить.
📋 История — просматривай и изменяй свои доходы и расходы.
🎯 Цели — откладывай деньги на покупки и мечты.
⚙️ Настройки — управляй платежами, лимитами, уведомлениями и личными данными.

Подробнее о настройках
- Личные данные — укажи остаток денег, доходы и ожидаемые поступления.
- Группы расходов — выбери группу важности для каждой категории.
- Лимиты — установи ограничения на расходы в разных категориях.
- Защита трат — отметь категории, на которых я не буду предлагать экономить.
- Платежи — укажи оставшиеся обязательные платежи. Подписки с графиком добавляй в бюджете.
- Уведомления — включай и выключай напоминания. 🟢 включены, 🔴 выключены.
- Удалить профиль — удалить свои данные из бота.
Общение с ботом
Не обязательно искать нужную кнопку. Пиши прямо в чат, сколько потратил, заработал или получил в подарок, когда ждёшь следующую выплату, какую подписку оформил или что хочешь купить. Можешь спросить, хватит ли денег до определённой даты или сколько можно выделить на покупку.

Например:
«Потратил 350 на обед»
«Получил стипендию 17к»
«Могу купить наушники за 5к?»"""
HELP_PAGES = {
    BUD: "Свободные деньги — остаток после платежей. Ориентир на день зависит от даты поступления. Здесь можно проверить категории, подписки и план поступлений.",
    HIST: "Выбери операцию для правки. Фильтры разделяют расходы, поступления и взносы. Ищи по названию, сумме или номеру.",
    GOALS: "Напиши «Ноутбук 80к к марту». Выбери цель для взноса. Мечту можно сохранить без цены и позже начать копить.",
    SET: "В личных данных можно сверить остаток. Защита трат исключает категорию из советов об экономии. Нажми индикатор, чтобы переключить уведомления.",
}


def onboarding_totals(a):
    lines = [f"💰 Текущий остаток — {rub(a['cash'])}"]
    if not a["reserve_known"]:
        lines.append("Обязательные платежи не указаны. Добавь их в настройках для расчёта свободных денег.")
        return lines
    lines += [f"На платежи — {rub(a['reserve'])}", free_text(a)]
    if a["daily"] is not None:
        lines.append(f"До {a['payday']:%d.%m} · {rub(a['daily'])} в день")
    else:
        lines.append("Для дневного ориентира нужна дата будущего поступления.")
    return lines


def main_summary(p, d, *, hints=True):
    a = stats(p, d)
    lines = [f"💰 Текущий остаток — {rub(a['cash'])}"]
    if a["reserve_known"]:
        lines.extend([f"На платежи — {rub(a['reserve'])}", free_text(a)])
    elif a["reserve"]:
        lines.append(f"Известные платежи — {rub(a['reserve'])}")
    else:
        lines.append("Обязательные платежи пока не указаны.")
    if a["daily"] is not None:
        lines.append(f"До {a['payday']:%d.%m} · {rub(a['daily'])} в день")
    if hints:
        lines.append("Напиши «обед 350», «получил 15к» или «хватит до пятницы?»")
    return "\n".join(lines)


def summary(p, d):
    a = stats(p, d)
    lines = onboarding_totals(a)
    if a["extra"] and a["daily"] == 0:
        lines.append("Разовые поступления можно распределить по дням.")
    lines += [
        "",
        f"За месяц по {d:%d.%m}",
        f"Получено — {rub(a['inc'])}",
        f"Потрачено — {rub(sum(a['spent'].values()))}",
        f"Отложено — {rub(a['saved'])}",
    ]
    over = sorted(
        ((a["spent"][c] - n, c) for c, n in limits(p, d).items() if a["spent"][c] > n), reverse=True
    )
    if over:
        lines += ["", "🔴 Сверх лимита"] + [f"{c} — {rub(diff)}" for diff, c in over[:2]]
        if len(over) > 2:
            lines.append(f"Ещё категорий с перерасходом — {len(over) - 2}.")
    return "\n".join(lines)


def category_summary(p, d):
    a = stats(p, d)
    s = "Осталось по категориям"
    for c, n in limits(p, d).items():
        left = n - a["spent"][c]
        if left < 0:
            s += f"\n🔴 {c} — лимит превышен на {rub(-left)}"
        else:
            s += f"\n{'🟠' if left * 5 <= n else '🟢'} {c} — {rub(left)}"
        if c in p["locked"]:
            s += " 🔒"
    for c in sorted(a["spent"].keys() - limits(p, d).keys()):
        s += f"\n⚪ {c} • без лимита, потрачено {rub(a['spent'][c])}"
    return s + "\n\nЛимиты на месяц. 🔒 Бот не предлагает сокращать эти траты."


def plan(p):
    txt = "План на обычный месяц\n"
    for i in range(1, 5):
        entries = [f"{c}  {rub(n)}" for c, n in p["limits"].items() if group(p, c) == i]
        if entries:
            txt += "\n" + GROUPS[i] + "\n" + "\n".join(entries) + "\n"
    delta = monthly_room(p)
    if delta is None:
        return txt + "\nУкажи месячный доход в настройках для расчёта плана."
    txt += f"\nДоход {rub(p['income'])} • расходы {rub(p['income'] - delta)}"
    if delta < 0:
        txt += f"\n⚠️ Не хватает {rub(-delta)} в месяц. Проверь разовые траты и лимиты."
    else:
        txt += f"\nОстаток до накоплений {rub(delta)}"
    return txt


def review_plan(p, d):
    """Согласовать исключения по отдельным записям, не по сумме всей категории."""
    original = aggregate(r for r in p["draft"] if r["cat"] != VEHICLE)
    questions = []
    for r in p["draft"]:
        cat = r["cat"]
        # Не переписывать заданные вручную лимиты. Транспорт уже исключён.
        if cat != VEHICLE and r["n"] > p["income"] and p["limits"].get(cat) == original[cat]:
            questions.append(["expense", cat, r["name"], r["n"]])
    if "start" not in p or p["start"] == month(d):
        for cat, n in p["bills"].items():
            if n and cat not in original and cat not in p["limits"] and group(p, cat) == 1:
                questions.append(["bill", cat, cat, n])
    if questions:
        p["proposal"] = {"limits": p["limits"].copy(), "questions": questions}
        enter(p, "frequency")
    else:
        p["frequency_checked"] = True
        enter(p, "main" if "start" in p else "q8")


def plan_preview(p, d):
    text = plan(p)
    if "start" not in p:
        bills = ", ".join(c + " " + rub(n) for c, n in p["bills"].items()) or "нет"
        left = p["opening"] - sum(p["bills"].values())
        text += f"\n\nОсталось оплатить в этом месяце • {bills}"
        text += f"\nПосле этих платежей {rub(left)} из {rub(p['opening'])}."
    if p["goals"]:
        text += "\n\n" + (goal_plan(p, d) if "start" in p else goaltext(p, p["goals"][0], d))

    return text


def answer_frequency(p, s):
    proposal = p["proposal"]
    kind, cat, _, n = proposal["questions"][0]
    caps = proposal["limits"]
    check(s in (MONTHLY, ONCE if kind == "expense" else CURRENT), "Выбери периодичность.")
    if kind == "expense" and s == ONCE:
        caps[cat] -= n
        if not caps[cat]:
            del caps[cat]
    if kind == "bill" and s == MONTHLY:
        caps[cat] = n
    proposal["questions"].pop(0)
    if not proposal["questions"]:
        if "start" in p:
            enter(p, "approve_plan")
        else:
            p["limits"] = p.pop("proposal")["limits"]
            p["frequency_checked"] = True
            enter(p, "q8")


def num(s, items):
    check(s.isdigit() and 1 <= int(s) <= len(items), "Выбери номер из списка.")
    return int(s) - 1


def pick(items):
    return [
        list(map(str, range(i, min(i + 5, len(items) + 1)))) for i in range(1, len(items) + 1, 5)
    ]


def personalize(p, items):
    choices = {
        label_key(short_title(name)): cat for name, cat in p.get("category_choices", {}).items()
    }
    registered = {service_key(sub["name"]) for sub in p["subs"]}
    for row in items:
        if not row.get("manual"):
            key = label_key(row["name"])
            candidate = "Подписки" if service_key(key) in registered else row["cat"]
            row["cat"] = choices.get(key, candidate)
    return items


def remember(p, items):
    # Только явные исправления после подтверждения. «Покупки» — разовый лимит.
    for row in items:
        if row.get("manual") and row["cat"] != "Покупки":
            p.setdefault("category_choices", {})[label_key(row["name"])] = row["cat"]


def editlist(items, s, model, p):
    out = copy.deepcopy(items)
    for cmd in re.split(
        r",\s+(?=[а-яё])|;|\n|\s+и\s+(?=убери|удали|добавь|поменяй|измени)", s.lower()
    ):
        if re.match(r"(убери|удали|поменяй|измени)\s", cmd):
            action, word = cmd.split(maxsplit=1)
            word = re.split(r"\s+(?:с|на)\s+\d", word)[0]
            found = [
                i for i, r in enumerate(out) if word in (str(i + 1), r["name"], r["cat"].lower())
            ]
            check(len(found) == 1, "Укажи номер строки. Например, «убери 2» или «измени 1 на 500».")
            if action in ("убери", "удали"):
                out.pop(found[0])
            else:
                out[found[0]]["n"] = amount(re.split(r"\s+на\s+", cmd)[-1])
        else:
            out.extend(personalize(p, parse(cmd, model)))
    check(1 <= len(out) <= 20, "Оставь от 1 до 20 записей или нажми «Ввести заново».")
    return out


def enter(p, st):
    p["state"] = st


INTRO = {
    "intro_balance": "Привет! Я Авант. Помогу следить за тратами и понять, сколько можно тратить. Сколько денег у тебя сейчас на повседневные расходы без накоплений?",
    "intro_income": "Когда ждёшь следующее поступление и сколько придёт, если знаешь? Можно перечислить несколько. Например, «через неделю 20к и 25-го 5к».",
    "intro_bills": "Что обязательно оплатить до ближайшего поступления? Например, «жильё 5000, связь 500». Если платежей нет, так и напиши.",
}
QUESTION = re.compile(r"\?|^\s*(?:а\s+)?(?:как|почему|зачем|что|где|сколько|можно ли|нужно ли|если|когда|подскажи|расскажи)\b", re.I)
INCOME_FALLBACK = (
    'Раздели текст на фразы о поступлениях. Верни только JSON-массив строк. '
    'Каждая строка должна быть точной последовательной цитатой из сообщения '
    'и содержать дату одного поступления. Ничего не добавляй, не меняй и не пропускай.'
)


def parse_upcoming(s, d, model):
    try:
        return upcoming_income(s, d)
    except IncomeWording as error:
        ask = getattr(getattr(model, "qwen", None), "ask", None)
        if not ask or not re.search(r"\d|недел|завтра", s, re.I):
            raise
        try:
            chunks = json.loads(ask(INCOME_FALLBACK, s, 500) or "null")
            if not isinstance(chunks, list) or not 2 <= len(chunks) <= 12:
                raise error
            rest = s
            for chunk in chunks:
                if not isinstance(chunk, str) or not chunk.strip() or not rest.startswith(chunk.strip()):
                    raise error
                rest = rest[len(chunk.strip()):].lstrip(" \t,;\n")
                rest = re.sub(r"^(?:и|потом|затем)\s+", "", rest, flags=re.I)
            if rest:
                raise error
        except (ValueError, TypeError):
            raise error
        return upcoming_income(s, d, chunks)


def explicit_monthly_income(upcoming):
    amounts = [entry["n"] for entry in upcoming or [] if entry["monthly_day"]]
    return sum(amounts) if amounts and all(amounts) else None


def intro(p, s, d, model):
    st = p["state"]
    if s in ("/start", "/menu"):
        return ""
    if s.casefold() == BACK.casefold():
        p.pop("opening_check", None)
        p["state"] = {"intro_income": "intro_balance", "intro_bills": "intro_income"}.get(st, st)
        return ""
    if st == "intro_bills" and p.get("opening_check"):
        options = p.pop("opening_check")
        if s in options:
            p["opening"], s = options[s]
            p["checked_opening"] = True
    if QUESTION.search(s):
        return "Я пока настраиваю бюджет. После анкеты есть раздел «Как пользоваться»."
    skip = s.casefold().strip(" .!") in (SKIP.casefold(), "не знаю", "пока не знаю")
    if st == "intro_balance":
        if s.casefold().strip(" .!") in ("денег нет", "нет денег", "доступных денег нет", "ничего нет", "ноль"):
            p.update(opening=0, state="intro_income")
            return ""
        check(not ONBOARD_NEGATION.search(re.sub(r"\bбез (?:уже отложенных )?накоплений\b", "", s, flags=re.I)),
              "Сколько денег доступно сейчас? Если денег нет, напиши «0».")
        balance = normalize(s, onboarding=True)
        check(not re.search(r"\b(?:или|либо|около|примерно|может|от|до)\b|\d\s*[-–+]\s*\d", balance, re.I),
              "Какой у тебя точный остаток на повседневные траты?")
        check(not re.search(r"\b(?:числа|завтра|через|прид[её]т|поступит|получу)\b", balance, re.I),
              "Сколько денег уже доступно сейчас?")
        p.update(opening=amount(balance, True), state="intro_income")
    elif st == "intro_income":
        p.update(upcoming=None if skip else parse_upcoming(s, d, model), state="intro_bills")
    else:
        bills = None if skip else onboarding_bills(s)
        cash = p["opening"]
        if not p.pop("checked_opening", False) and 0 < cash < 100000 and sum(x["n"] for x in bills or []) >= cash * 10:
            p["opening_check"] = {rub(n): [n, s] for n in (cash, cash * 1000)}
            return f"Платежи — {rub(sum(x['n'] for x in bills))}. Проверь остаток. Ты имел в виду {rub(cash)} или {rub(cash * 1000)}?"
        p.update(first_bills=bills, bills={}, income=explicit_monthly_income(p["upcoming"]),
                 schedule=[], start=month(d), last=d.isoformat(), onboard_date=d.isoformat(), state="main")
        return "\n".join(onboarding_totals(stats(p, d))) + "\n\n" + HELP_TEXT
    return ""


def show(p, d, info=""):
    st = p["state"]
    b = []
    msg = ""
    if st in INTRO:
        keys = [] if st == "intro_balance" else [[SKIP, BACK]]
        if st == "intro_bills":
            keys.insert(0, ["Нет"])
        if st == "intro_bills" and p.get("opening_check"):
            return info or "Уточни остаток.", [list(p["opening_check"]), [BACK]]
        prompt = INTRO[st]
        if st == "intro_bills" and not p.get("upcoming"):
            prompt = prompt.replace("до ближайшего поступления", "в ближайшее время")
        return (info or prompt), keys
    if st.startswith("q"):
        k = int(st[1:])
        msg = ASK[k]
        if k == 1:
            msg += "\n\nВыбрано • " + (", ".join(p["src"]) or "пока ничего")
            b = rows(*SOURCES) + [[CONT]]
        if k in (2, 3, 4):
            b = [["Свой вариант"]]
        if k == 7:
            b = [[SKIP, "По шагам"]]
        if k == 8:
            msg = plan_preview(p, d)
            b = [[OK], [GROUP, "Лимиты"]]
        if k in range(2, 8) and str(k) in p["answers"]:
            msg += "\n\nБыло • " + p["answers"][str(k)]
            b.append(["Оставить"])
        if k:
            b += [[BACK]]
        if k >= 2:
            b += [["К началу анкеты"]]
    elif st == "frequency":
        kind, cat, name, n = p["proposal"]["questions"][0]
        if kind == "expense":
            msg = (
                f"«{name}» • {rub(n)}\nЭта трата больше месячного дохода {rub(p['income'])}. "
                "Повторять её в плане каждый месяц?\n\nРазовая трата останется в итоге за прошлый месяц."
            )
            b = [[ONCE, MONTHLY]]
        else:
            msg = (
                f"{cat} • {rub(n)}\nСумма уже в резерве на этот месяц. "
                "Закладывать её и на следующие месяцы?"
            )
            b = [[MONTHLY, CURRENT]]
    elif st == "approve_plan":
        msg = plan_preview({**p, "limits": p["proposal"]["limits"]}, d)
        msg += "\n\nСохранить изменения лимитов? История операций останется прежней."
        b = [[OK]]
    elif st == "custom":
        msg = "Напиши источник дохода."
        b = [[BACK]]
    elif st == "review":
        msg = listing(p["draft"]) + review_note(p["draft"], draft=True) + "\nВсё правильно?"
        b = [[OK, FIX]]
    elif st == "fix":
        msg = "Изменить отдельные строки или очистить черновик?"
        b = [[EDIT, RESET], [BACK]]
    elif st == "editlist":
        msg = (
            listing(p["draft"])
            + "\n\nНапример, «убери такси, добавь 1500 на спортзал и поменяй продукты с 12000 на 10500»."
        )
        b = [[MANUAL], [BACK]]
    elif st == "main":
        if isinstance(info, ChatReply) or info.startswith("💰 Текущий остаток — "):
            # Анкета уже сформировала итог перед первым показом меню.
            msg = info
        else:
            msg = main_summary(p, d, hints=not info)
            if info:
                msg += "\n\n" + info
        undo = [[p["undo_button"]]] if p.get("undo") else []
        return msg, undo + MENU
    elif st == "advisor":
        return advisor.screen(p, d, info), [[BACK, HOME]]
    elif st == "help":
        msg = HELP_TEXT
        b = [row[:] for row in HELP_MENU]
    elif st == "help_page":
        key = p["topic"]
        title = next((s for row in MENU for s in row if ACTION_ALIASES.get(s,s) == key), "")
        msg = (title + "\n\n" + HELP_PAGES[key]) if key in HELP_PAGES else HELP_TEXT
        if "start" not in p:
            msg += "\n\nРаздел откроется после анкеты. Нажми «Назад», чтобы вернуться к подсказкам."
        if "start" in p:
            b = [["Открыть раздел"]]
    elif st == "budget":
        msg = summary(p, d) + "\nНапиши «получил 15к» или «могу купить наушники за 5к?»"
        if isinstance(info, ChatReply):
            msg, info = info, ""
        b = BUDGET_MENU[:]
        a = stats(p, d)
        if a["extra"] and a["daily"] is not None:
            b.append([DAILY])
    elif st == "categories":
        msg = category_summary(p, d)
    elif st in ("daily", "daily_confirm") and stats(p, d)["daily"] is None:
        msg = "Для расчёта уточни дату поступления и обязательные платежи."
    elif st == "daily":
        a = stats(p, d)
        msg = f"Сколько выделить из разовых поступлений до {a['payday']:%d.%m}? Доступно {rub(a['extra'])}. Разделю сумму на {a['days']} дн. Остаток и резерв не изменятся."
    elif st == "daily_confirm":
        a = stats(p, d)
        new = (a["free"] - a["extra"] + p["daily_n"]) // a["days"]
        msg = f"Выделить {rub(p['daily_n'])} из разовых денег? До {a['payday']:%d.%m} ориентир в день изменится с {rub(a['daily'])} до {rub(new)}."
        b = [[OK]]
    elif st == "reserve":
        a = stats(p, d)
        bills = (
            p["bills"]
            if p["start"] == month(d)
            else {c: n for c, n in p["limits"].items() if group(p, c) == 1 and c != "Подписки"}
        )
        lines = [f"{c} — {rub(n - a['spent'][c])}" for c, n in bills.items() if n > a["spent"][c]]
        lines.extend(f"{name} — {rub(n)}" for name, n in pending_bills(p, d))
        for sub in p["subs"]:
            horizon = a["payday"] or next_month(d).replace(day=1)
            for day in sub_dates(p, sub, d, horizon):
                lines.append(f"{sub['name']} — {rub(sub['n'])} · {day:%d.%m}")
        msg = (
            (f"Предстоящие платежи — {rub(a['reserve'])}\n" if a["reserve_known"]
             else "Указаны только известные платежи. Добавь остальные в настройках.\n")
            + "\n".join(lines)
            + "\nЭти суммы уже вычтены из свободных денег."
            if lines
            else ("Запланированных платежей пока нет." if a["reserve_known"]
                  else "Обязательные платежи пока не указаны. Добавь их в настройках.")
        )
    elif st == "expense":
        msg = "Что купил и сколько потратил? Например, «обед 350, метро 70»."
    elif st == "preview":
        msg = listing(p["pending"]) + review_note(p["pending"])
        if p["dupe"]:
            dupes = duplicate_rows(p, p["pending"], d)
            if dupes:
                msg += (
                    "\n\n⚠️ Возможный повтор\n"
                    + "\n".join(dupes)
                    + "\nНажми «Всё равно записать», только если покупки разные."
                )
            else:
                msg += "\nПроверь список перед повторной записью."
        if any(r["cat"] == "Подписки" for r in p["pending"]):
            msg += "\nЕсли сервис и цена совпадут с оформленной подпиской, отмечу её оплаченной."
        b = [["Всё равно записать" if p["dupe"] else OK, MANUAL], [FIX]]
    elif st == "refine":
        item = p[p["refine_field"]][p["refine_idx"]]
        msg = f"Что за покупка «{item['name']}» на {rub(item['n'])}? Напиши только название."
        if label_key(item["name"]) == "жижа":
            b = [["Жидкость для вейпа"], ["Незамерзающая жидкость"]]
    elif st == "refine_pick":
        items = p[p["refine_field"]]
        indices = unknown_rows(items)
        msg = "Что уточнить?\n" + "\n".join(
            f"{i + 1}. {display_name(items[i]['name'])} — {rub(items[i]['n'])}" for i in indices
        )
        b = rows(*(str(i + 1) for i in indices))
    elif st in ("chooseLine", "chooseCat"):
        items = p[p["field"]]
        if st == "chooseLine":
            msg = listing(items) + "\nВыбери строку."
            b = pick(items)
        else:
            msg = "Выбери категорию. После подтверждения запомню её для этого названия. «Покупки» действуют один раз."
            b = rows(*CATS)
    elif st == "settings":
        msg = "⚙️ Настройки\nЗащищённые статьи • " + (", ".join(p["locked"]) or "нет")
        b = rows(
            "Личные данные",
            GROUP,
            "Лимиты",
            LOCK,
            "Платежи",
            "Уведомления " + ("🟢" if p["notify"] else "🔴"),
            PROFILE_DELETE,
            "Справка",
        )
        if info == "toggle":
            msg, info = ("Уведомления включены" if p["notify"] else "Уведомления выключены"), ""
    elif st == "profile":
        msg = "Личные данные\n" + income_overview(p, d)
        msg += "\nИсточники — " + (", ".join(p["src"]) or "Не указано")
        msg += "\nЖильё — " + (p["answers"].get("4") or "Не указано")
        b = rows("Источники дохода", "Доход и даты", "Жильё", "Сверить остаток")
        b += [["Поступления"], ["Расходы за месяц"], ["🎯 Цели"]]
    elif st.startswith("profile_"):
        msg = {
            "src": "Напиши источники дохода.",
            "income": ASK[2],
            "dates": ASK[3],
            "upcoming": INTRO["intro_income"] + "\nВведи новый список целиком.",
            "previous": (
                "Какие расходы были в прошлом месяце? Например, «продукты 12к, транспорт 2к». "
                "Этот список для справки. Он не меняет остаток и лимиты."
                + ("\nЗаписано: " + ", ".join(
                    f"{row['name']} {rub(row['n'])}" for row in p["previous_expenses"]
                ) if p.get("previous_expenses") else "")
            ),
            "home": ASK[4],
            "balance": "Укажи фактический остаток без накоплений. История сохранится.",
        }[st[8:]]
    elif st == "bills":
        msg = ASK[6] + "\nУкажи весь остаток платежей заново."
    elif st == "wipe":
        msg = "Удалить профиль? Анкета, история, накопления, подписки и настройки будут удалены без возможности восстановления. Переписка в Telegram сохранится."
        b = [["Да, удалить всё"]]
    elif st in ("Группы", "Лимиты", "Защита статей"):
        names = ", ".join(p["locked"]) or "нет"
        if st == "Защита статей":
            msg = f"🔒 Защищены — {names}.\nНе предложу экономить на них. Записывать и менять расходы можно. Нажми категорию для переключения."
        else:
            msg = (
                plan(p)
                + "\n"
                + (
                    "Выбери категорию, чтобы изменить её роль в бюджете."
                    if st == "Группы"
                    else f"🔒 Защищены от сокращений — {names}. Выбери категорию для изменения лимита."
                )
            )
        b = rows(*[("🔒 " if c in p["locked"] else "") + c for c in CATS[:-1]])
    elif st == "group":
        msg = p["cat"] + " • выбери группу."
        b = [[x] for x in GROUPS[1:]]
    elif st == "limit":
        msg = p["cat"] + " • новый месячный лимит в рублях?"
    elif st == "plans":
        start = p["page_plan"]
        entries = future_rows(p, d)
        msg = "Будущие поступления"
        for j, (when, i, e) in enumerate(entries[start:start+8], start + 1):
            msg += f"\n{j}. {when:%d.%m.%Y} — " + plan_label(e)
        b = pair([str(i + 1) for i in range(start, min(start + 8, len(entries)))], 4)
        if len(entries) > 8:
            b.append((["←"] if start else []) + (["→"] if start+8 < len(entries) else []))
        b.append(["Добавить в план"])
        if not entries:
            msg += "\nНет отдельных записей."
        if p["schedule"]:
            msg += "\nМесячный график — Личные данные → Доход и даты."
    elif st in ("plan_entry", "plan_delete"):
        e = p["upcoming"][p["plan_idx"]]
        msg = f"{plan_date(e,d):%d.%m.%Y} — " + plan_label(e)
        if st == "plan_delete":
            msg += "\nУдалить из плана?"
            b = [["Да, удалить"]]
        else:
            b = [["Изменить", "Удалить"]]
    elif st == "plan_input":
        msg = "Укажи дату и сумму, например «7 января 20к» или «каждый месяц 5-го 10к»."
    elif st == "income_cycle":
        msg = "Как часто и когда в следующий раз? Например, «каждый месяц 15-го» или «еженедельно завтра»."
        if p.get("cycle"):
            msg = "Когда следующее поступление?"
        if p["is_extra"]:
            msg = "Это поступление из плана или отдельная сумма?"
        if p.get("links"):
            msg += "\nВыбери запись по дате."
            b = [[f"График {j+1} · {x['date']}"] for j,x in enumerate(p["links"])]
            b.append(["Добавить отдельно"])
    elif st == "bundle":
        draft = p["bundle"]
        msg = "Черновик. " + ", ".join(f"{x['name']} — {rub(x['n'])}" for x in draft["items"])
        msg += "\nПодписка — " + (draft["name"] or "уточни название сервиса") + (" " + rub(draft["n"]) if draft["n"] else "")
        prompt, b = bundle_prompt(p, d)
        msg += "\n" + prompt
    elif st == "expected_confirm":
        msg = ("Заменить запись?" if p.get("editing_plan") is not None else "Добавить в план?") + " Текущий баланс останется прежним.\n"
        msg += "\n".join(f"{date.fromisoformat(e['date']):%d.%m.%Y} — " + plan_label(e) for e in p["expected_entries"])
        if duplicate_plan(p):
            msg += "\nТакая запись уже есть. Подтверди только отдельное поступление."
        b = [["Добавить отдельно" if duplicate_plan(p) else CONFIRM_EXPECTED]]
    elif st == "income":
        msg = "" if p.get("income_source") and info else "Сколько пришло? Например, «бабушка подарила 5000» или «стипендия 3000»."
    elif st == "inchoice" and p["is_extra"] is None:
        msg = f"{p['label']} — {rub(p['sum'])}. Это разовое или регулярное поступление?"
        if p["dupe"]:
            msg += f"\n⚠️ Такое поступление уже было {p.get('received_on', d.isoformat())}. Продолжай только для второй выплаты."
        b = [[CHOOSE_EXTRA], [CHOOSE_REGULAR]]
    elif st == "inchoice":
        msg = (
            ("✓ " + (CHOOSE_EXTRA if p["is_extra"] else CHOOSE_REGULAR))
            + " — "
            + rub(p["sum"])
            + ". Как распределить?"
        )
        if p.get("receipt_plan"):
            entry = p["receipt_plan"]
            msg += "\n" + ("Связать с планом " if entry.get("linked") else "Следующее — ") + entry["date"] + " · " + plan_label(entry)
        if p["dupe"]:
            msg += f"\n⚠️ Уже было {p.get('received_on', d.isoformat())} — «{display_name(p['label'])}» на {rub(p['sum'])}. Продолжай, если деньги пришли ещё раз."
        b = [[CASH]] + ([[FULL, PART]] if goal_ids(p) else []) + [[CHOOSE_REGULAR if p["is_extra"] else CHOOSE_EXTRA]]
        if p["is_extra"]:
            msg += "\nМесячный доход не изменится."
            proposed = suggested_plan(p, d)
            if proposed:
                msg += "\nМожно распределить по приоритетам\n" + plan_lines(p, proposed)
                msg += "\nВ бюджет — " + rub(p["sum"] - sum(proposed.values())) + "."
                b.insert(0, [PICK_PLAN])
    elif st == "split":
        left = p["sum"] - sum(p.get("shares", {}).values())
        msg = f"Осталось {rub(left)}. Сколько отложить? «20» — это 20 ₽, «20%» — {rub(left // 5)} от остатка."
    elif st == "split_more":
        msg = (
            plan_lines(p, p["shares"])
            + "\nНа цели — "
            + rub(sum(p["shares"].values()))
            + ". В бюджет — "
            + rub(p["sum"] - sum(p["shares"].values()))
            + "."
        )
        b = [["Завершить распределение"]]
        if sum(p["shares"].values()) < p["sum"] and any(
            not g.get("dream") and g["id"] not in p["shares"] and g["n"] > accrued(p, g)
            for g in p["goals"]
        ):
            b.append(["Ещё на цель"])
    elif st == "goals":
        active = goal_ids(p)
        msg = goal_plan(p, d)
        if active:
            msg += "\nВыбери цель для взноса или изменения."
        if len(active) < 8:
            msg += "\nМожно сразу написать цель и сумму, например «Ноутбук 80к»."
        b = goal_buttons(p, active) + [(["Новая цель"] if len(active) < 8 else []) + [DREAMS]]
        finished = achieved(p)
        if finished:
            b.append([DONE])
            if not active:
                msg = f"🏆 Достигнуто целей — {len(finished)}.\nНапиши следующую цель и сумму."
        if allocation(p, d, fundable(p, d)):
            b.append(["Распределить"])
    elif st == "done":
        msg, b = achievements_page(p)
    elif st == "done_card":
        g = p["goals"][p["gi"]]
        msg = f"🏆 {display_name(g['name'])}\nНакоплено {rub(accrued(p, g))}."
        completed = completion_date(p, g)
        if completed:
            msg += f"\nЦель достигнута {date.fromisoformat(completed):%d.%m.%Y}."
        b = [["Удалить из достижений"]]
    elif st == "drop_done":
        g = p["goals"][p["gi"]]
        msg = f"Удалить «{display_name(g['name'])}» из достижений? Взносы останутся в истории. Баланс не изменится."
        b = [["Да, удалить"]]
    elif st == "dreams":
        items = goal_ids(p, True)
        msg = "💭 Мечты · вне месячного плана"
        for j, i in enumerate(items, 1):
            g = p["goals"][i]
            msg += f"\n{j}. {g.get('full_name', g['name'])}" + (" — " + rub(g["n"]) if g["n"] else "")
        if len(items) < 20:
            msg += "\nМожно сразу написать мечту. Цена по желанию, например «Проектор за 45к»."
        b = goal_buttons(p, items) + ([[ADD_DREAM]] if len(items) < 20 else [])
    elif st == "dream_new":
        msg = "О чём мечтаешь? Достаточно названия. Если знаешь цену, напиши «Поездка в Японию за 200к»."
    elif st == "dream_move":
        g = p["goals"][p["gi"]]
        msg = f"Уже отложено {rub(accrued(p, g))}. Что сделать с накоплениями?"
        b = [["Оставить на мечте"], ["Вернуть в бюджет"]]
    elif st == "dream_cost":
        msg = "Сколько нужно накопить на эту цель?"
    elif st == "suggest_confirm":
        msg = "Отметить эти суммы как отложенные?\n" + plan_lines(p, p["planned"])
        msg += "\nВ бюджет — " + rub(p["sum"] - sum(p["planned"].values())) + "."
        msg += "\nЭто запись в бюджете. Переводить деньги нужно самостоятельно."
        b = [[OK]]
        if any(g.get("dream") and g["id"] in p["planned"] for g in p["goals"]):
            b.append([ONLY_GOALS])
    elif st == "allocate":
        msg = "Максимум по приоритетам. Проверь, сколько останется на жизнь до дохода.\n" + plan_lines(
            p, p["alloc"]
        )
        msg += (
            "\nВ бюджетном учёте останется "
            + rub(stats(p, d)["free"] - sum(p["alloc"].values()))
            + ". Реальные переводы сделай самостоятельно."
        )
        b = [[OK]]
    elif st == "goal_card":
        g = p["goals"][p["gi"]]
        saved = accrued(p, g)
        if g.get("dream"):
            msg = (
                "💭 "
                + g.get("full_name", g["name"])
                + ("\nЦена — " + rub(g["n"]) if g["n"] else "")
                + ("\nУже отложено — " + rub(saved) if saved else "")
            )
            b = [(["Начать копить"] if len(goal_ids(p)) < 8 else []) + ["Изменить мечту"]] + (
                [["Удалить мечту"]] if not saved else []
            )
        else:
            msg = (
                f"🎯 {display_name(g.get('full_name', g['name']))}\nОтложено {rub(saved)} из {rub(g['n'])}. Осталось {rub(g['n'] - saved)}.\n"
                + PRIORITIES[g.get("priority", 1)]
                + " приоритет"
            )
            if g.get("end"):
                msg += " · " + deadline_text(date.fromisoformat(g["end"]), d)
            b = (
                ([[SAVE]] if saved < g["n"] else [])
                + [["Изменить цель", "В мечты"]]
                + ([["Удалить цель"]] if not saved else [])
            )
    elif st == "activate":
        msg = "Выбери приоритет новой цели. Срок можно указать позже."
        b = rows(*PRIORITIES)
    elif st == "priority":
        msg = "Какую цель финансировать первой?"
        b = rows(*PRIORITIES)
    elif st == "remove_goal":
        msg = (
            "Удалить мечту?" if p["goals"][p["gi"]].get("dream") else "Удалить цель без накоплений?"
        )
        b = [["Да, удалить"]]
    elif st == "edit_goal":
        msg = "Что изменить?"
        b = [["Название", "Стоимость"]] + (
            [] if p["goals"][p["gi"]].get("dream") else [["Срок", "Приоритет"]]
        )
    elif st in ("goal_title", "goal_cost", "goal_end"):
        msg = {
            "goal_title": "Напиши название.",
            "goal_cost": "Сколько стоит? Напиши только сумму.",
            "goal_end": "Когда хочешь накопить? Например, «к августу» или «01.08.2027».",
        }[st]
        if st == "goal_end":
            b = [["Без срока"]]
    elif st == "goal_when":
        msg = f"{p['goal_draft']['name']} — к какой дате? Укажи день и год, например 01.{p['deadline_month']}."
        b = [["01." + p["deadline_month"]]]
    elif st == "newgoal":
        msg = ASK[7] + "\nЕсли в названии много цифр, выбери «По шагам»."
        b = [["По шагам"]]
    elif st == "purchase_name":
        msg = f"Цена уже есть • {rub(p['price'])}.\nКак назвать цель? Напиши только название."
    elif st == "purchase_deadline":
        msg = (
            f"🎯 {display_name(p['purchase_name'])} · {rub(p['price'])}\n"
            "К какому сроку хочешь накопить? Напиши «к августу» или дату в формате ДД.ММ.ГГГГ."
        )
        b = [["Без срока", "Изменить название"]]
    elif st == "pickgoal":
        msg = (
            "Куда отложить " + rub(p["portion"]) + "?\n"
            if p.get("add_income")
            else "Выбери цель.\n"
        ) + "\n".join(
            f"{i}. {display_name(g['name'])}"
            for i, g in enumerate((p["goals"][k] for k in goal_ids(p)), 1)
        )
        b = goal_buttons(p, goal_ids(p))
    elif st == "save_confirm":
        g = p["goals"][p["gi"]]
        msg = f"Отметить взнос {rub(p['save_n'])} на цель «{display_name(g['name'])}»? Останется накопить {rub(g['n'] - accrued(p, g) - p['save_n'])}."
        b = [[OK]]
    elif st == "save":
        g = p["goals"][p["gi"]]
        msg = (
            display_name(g["name"])
            + " • Сколько ты фактически отложил? Осталось "
            + rub(g["n"] - accrued(p, g))
            + "."
        )
    elif st in ("subs", "picksub"):
        msg, b = subs_view(p, d)
    elif st == "suggest_sub":
        data = suggestions(p)[p["suggest_page"] : p["suggest_page"] + 8]
        msg = "Нашёл оплаты без расписания. Выбери одну, если она повторяется.\n" + "\n".join(
            f"{i}. {service_title(r['name']) or r['name']} — {rub(r['n'])}"
            for i, r in enumerate(data, 1)
        )
        b = pick(data)
        if p["suggest_page"]:
            b += [["Предыдущие"]]
        if p["suggest_page"] + 8 < len(suggestions(p)):
            b += [["Следующие"]]
    elif st == "subday":
        msg = p["newsub"]["name"] + " — в какой день месяца списывают деньги?"
    elif st == "sub_card":
        sub = p["subs"][p["si"]]
        msg = sub["name"] + " — " + rub(sub["n"]) + (f" · каждые {sub['interval']} дн." if sub.get("interval") else f" · {sub['day']}-го числа.")
        b = [["Оплачено", "Изменить подписку"], ["Убрать подписку"]]
    elif st == "sub_edit":
        msg = "Что изменить?"
        b = [["Цена", "День списания"]]
    elif st in ("sub_price", "sub_date"):
        msg = "Новая цена в рублях?" if st == "sub_price" else "Новый день списания от 1 до 31?"
    elif st == "sub_remove":
        msg = "Убрать из расписания? Прошлые расходы сохранятся. Для отключения самой услуги обратись в сервис."
        b = [["Да, убрать"]]
    elif st == "sub_early":
        sub = p["subs"][p["si"]]
        hit = matches(p, d, sub)
        msg = f"По плану первый платёж {due(date.fromisoformat(sub['from'] + '-01'), sub['day']):%d.%m.%y}.\n"
        msg += (
            "В расходах уже есть "
            + rub(hit["n"])
            + ". Учесть эту оплату за текущий месяц без повторной записи?"
            if hit
            else "Отметить оплату " + rub(sub["n"]) + " сегодня и начать учёт с этого месяца?"
        )
        b = [["Да, учесть"]]
    elif st == "newsub":
        msg = (
            "Напиши название, цену и день списания через точку с запятой. Например, «Иви; 299; 20»."
        )
    elif st == "subwhen":
        msg = "Когда учесть первый платёж в резерве?"
        day = p["newsub"]["day"]
        if day > 28:
            msg += f"\nЕсли в месяце нет {day}-го числа, учту последний день месяца."
        b = [["В этом месяце", "Со следующего"]]
    elif st == "buy":
        msg = "Что хочешь купить и за сколько? Например, «мышка за 4500»."
    elif st == "offer":
        msg, b = offer(p, d)
        msg += "\nМожно сразу написать другую покупку."
    elif st == "hist":
        msg, b = history_view(p)
    elif st == "filters":
        msg = "Какие операции показать?"
        b = rows(*FILTERS) + [[PERIOD]]
    elif st == "hist_search":
        msg = "Введи номер, сумму, категорию, название или дату. Только номер — «№8», только сумма — «8 ₽»."
    elif st == "hist_period":
        msg = "Укажи дату или период, например «01-12-26 21-12-26»."
    elif st == "entry":
        r = p["log"][p["idx"]]
        ix = groups(p)[r["op"]]
        msg = line(p, ix, True)
        if r.get("cat"):
            msg += "\n" + r["cat"]
        if len(ix) > 1:
            msg += "\nПри удалении отменятся и доход, и связанные взносы."
        b = [[RENAME, "Новая сумма"], ["Удалить запись"]] if r["kind"] != "release" else [[RENAME]]
        if r["kind"] == "daily":
            b = [["Удалить запись"]]
        if r["kind"] == "out" and not r.get("sub"):
            b.append([MANUAL])
    elif st == "rename":
        msg = "Как назвать эту операцию? Напиши до 60 символов."
    elif st == "history_category":
        r = p["log"][p["idx"]]
        msg = f"{display_name(r['name'])} · {rub(r['n'])}\nСейчас • {r['cat']}. Выбери новую категорию для этой записи."
        b = rows(*CATS)
    elif st == "editentry":
        msg = "Напиши правильную сумму."
    elif st == "delentry":
        msg = "Удалить выбранную операцию?"
        b = [["Да, удалить"]]
    else:
        raise RuntimeError(st)
    if st in ("preview", "review"):
        items = p["draft" if st == "review" else "pending"]
        uncertain = unknown_rows(items)
        if len(uncertain) == 1 and label_key(items[uncertain[0]]["name"]) == "жижа":
            b += [["Жидкость для вейпа"], ["Незамерзающая жидкость"]]
        elif uncertain:
            b.append([CLARIFY])
    if st not in ("review", "fix", "editlist", "custom") and not st.startswith("q"):
        if "start" in p:
            b += [[BACK, HOME]]
        else:
            b += [[BACK]]
    if (
        p.get("undo")
        and "start" in p
        and (
            st in ("hist", "budget", "categories", "reserve") or (info and not info.startswith("⚠️"))
        )
    ):
        b.append([p["undo_button"]])
    return (info + "\n\n" if info else "") + msg, b


def offer(p, d):
    a = stats(p, d)
    price = p["price"]
    left = a["free"] - price
    title = display_name(p.get("purchase_name") or "Покупка")
    msg = f"{title} — {rub(price)}\n"
    b = [
        row
        for row in [
            (["Начать копить"] if len(goal_ids(p)) < 8 else [])
            + ([ADD_DREAM] if p.get("purchase_name") else [])
        ]
        if row
    ]
    if not a["reserve_known"]:
        return msg + "Укажи обязательные платежи в настройках, чтобы оценить покупку.", b + [["Записать покупку"]]
    if left < 0:
        return msg + f"🔴 С учётом резерва не хватает {rub(-left)}.", b
    if left < protected(p, d):
        return (
            msg
            + f"🔴 Останется {rub(left)}. На необходимые и защищённые траты нужно {rub(protected(p, d))}. Не хватает {rub(protected(p, d) - left)}."
            + lock_note(p),
            b,
        )
    available = remaining(p, d)
    flexible = sum(
        max(0, n)
        for c, n in available.items()
        if group(p, c) >= 3 and c not in p["locked"] and c not in ("Подписки", "Покупки")
    )
    gap = max(0, flexible + protected(p, d) - left)
    msg += f"Свободно {rub(a['free'])} → {rub(left)}.\n"
    daily = max(0, a["free"] - max(price, a["extra"])) // a["days"] if a["days"] else None
    if not gap:
        msg += "🟢 Можно купить без сокращения лимитов."
        if a["extra"] >= price:
            msg += "\nХватит разовых поступлений. Дневной ориентир не изменится."
    else:
        take, missing = cuts(p, d, min(price, flexible), p["reverse"])
        msg += (
            "🟡 Можно, если изменить лимиты. Вариант на этот месяц\n"
            + "\n".join(c + " — сократить на " + rub(n) for c, n in take.items())
            + lock_note(p)
        )
        if take and not missing and sum(take.values()) == price:
            b.insert(0, ["Перераспределить", "Другой вариант"])
        msg += "\nПеренос лимита сам по себе денег не списывает."
    if daily != a["daily"]:
        msg += f"\nВ день {rub(a['daily'])} → {rub(daily)}."
    b.append(["Записать покупку"])
    return msg, b


def lock_note(p):
    return (
        "\n🔒 Не сокращаю — " + ", ".join(p["locked"]) + ". Защиту можно изменить в настройках."
        if p["locked"]
        else ""
    )


def record(p, d, kind, name, n, cat="", **kw):
    if kind == "out" and cat == "Подписки" and service_title(name):
        name = "Подписка " + service_title(name)
    p["log"].append(dict(kind=kind, name=name, n=n, cat=cat, date=d.isoformat(), **kw))
    p["last"] = d.isoformat()


def income(p, d, g=None, n=0):
    link = uid()
    shares = {g["id"]: n} if g else p.get("shares", {})
    adding = p.get("add_income")
    if adding:
        check(sum(shares.values()) <= p["sum"], "Проверь распределение.")
        entry = p.pop("receipt_plan", None)
        if entry and "index" in entry:
            i = entry["index"]
            check(i < len(p.get("upcoming") or []) and p["upcoming"][i] == entry["source"], "План изменился. Выбери запись заново.")
            current = p["upcoming"][i]
            when = date.fromisoformat(entry["date"])
            if current.get("monthly_day"):
                current["date"] = nextday(when, current["monthly_day"]).isoformat()
            elif current.get("interval"):
                current["date"] = (when + timedelta(days=current["interval"])).isoformat()
            else:
                p["upcoming"].pop(i)
        elif entry and not p["is_extra"] and not entry.get("linked"):
            save_plan(p, [entry])
        record(p, date.fromisoformat(p.get("received_on", d.isoformat())), "in", p["label"], p["sum"], link=link, extra=p["is_extra"], budgeted=True, schedule_date=entry["date"] if entry else None, schedule_index=entry.get("legacy") if entry else None)
    lines = []
    if adding:
        lines.append("✅ Получено " + rub(p["sum"]) + ".")
    for key, v in shares.items():
        target = next(x for x in p["goals"] if x["id"] == key)
        left = target["n"] - accrued(p, target)
        check(0 < v <= left, "Взнос превышает остаток цели. Осталось " + rub(left) + ".")
        record(p, d, "save", target["name"], v, goal=key, link=link if adding else uid())
        lines.append(
            f"🎯 {display_name(target['name'])} — {rub(v)}. "
            + ("Цель достигнута!" if v == left else f"Осталось {rub(left - v)}.")
        )
    if adding:
        available = p["sum"] - sum(shares.values())
        lines.append("В бюджет — " + rub(available) + ".")

    p.update(state="main", add_income=False, shares={})
    return "\n".join(x for x in lines if x)


def settle(p, d, sub, early=False):
    check(not paid(p, d, sub), "Уже оплачено.")
    if sub.get("date"):
        day = plan_date(sub, d) if sub.get("interval") else due(d, sub["day"])
        record(p, d, "out", sub["name"], sub["n"], "Подписки", sub=sub["id"], cycle_date=day.isoformat())
        enter(p, "subs")
        return "Оплата учтена — " + rub(sub["n"])
    hit = matches(p, d, sub)
    enter(p, "subs")
    if hit:
        hit["sub"] = sub["id"]
        return "Нашёл оплату в истории. Повторно не записываю."
    record(p, d, "out", sub["name"], sub["n"], "Подписки", sub=sub["id"])
    return "Оплата учтена — " + rub(sub["n"]) + ("." if early else ". Резерв на этот платёж снят.")


def expense_key(row):
    title = short_title(row["name"])
    key = label_key(service_key(title))
    # Совпадения с названиями из старой истории, до нормализации.
    if key == "мойка" and row["cat"] in ("Быт", "Автомобиль"):
        key = "автомойка"
    return key, row["n"]


def duplicate_rows(p, data, d):
    today = {}
    for r in p["log"]:
        if r["date"] == d.isoformat() and r["kind"] == "out":
            today[expense_key(r)] = r.get("op")
    seen = {}
    matches = []
    for i, r in enumerate(data, 1):
        key = expense_key(r)
        if key in today or key in seen:
            reason = []
            if key in today:
                reason.append("сегодня" + (f" в №{today[key]}" if today[key] else ""))
            if key in seen:
                reason.append(f"в строке {seen[key]}")
            title = display_name(r["name"])
            matches.append(f"Строка {i} · {title} — {rub(r['n'])} · уже есть " + " и ".join(reason))
        seen.setdefault(key, i)
    return matches


def duplicates(p, data, d):
    return bool(duplicate_rows(p, data, d))


def back(p):
    st = p["state"]
    parents = {
        "goal_when": "goals", "plans": p.get("plan_origin", "budget"), "plan_entry": "plans",
        "plan_delete": "plan_entry", "plan_input": "plans", "income_cycle": "inchoice",
        "profile": "settings",
        "profile_dates": "profile_income",
        "bills": "settings",
        "wipe": "settings",
        "rename": "entry",
        "done": "goals",
        "done_card": "done",
        "drop_done": "done_card",
        "dreams": "goals",
        "dream_new": "dreams",
        "dream_move": "goal_card",
        "dream_cost": "goal_card",
        "suggest_confirm": "inchoice",
        "activate": "goal_card",
        "Группы": "settings",
        "Лимиты": "settings",
        "Защита статей": "settings",
        "limit": "Лимиты",
        "group": "Группы",
        "hist_search": "hist",
        "hist_period": "filters",
        "filters": "hist",
        "entry": "hist",
        "history_category": "entry",
        "editentry": "entry",
        "delentry": "entry",
        "preview": "expense",
        "chooseCat": "chooseLine",
        "chooseLine": "preview",
        "inchoice": "income",
        "split": "split_more" if p.get("shares") else "inchoice",
        "pickgoal": ("split" if p.get("splitting") else "inchoice")
        if p.get("add_income")
        else "goals",
        "save": "goal_card" if p.get("via_card") else "pickgoal",
        "newgoal": "goals",
        "goal_card": "dreams"
        if st == "goal_card" and p["goals"][p["gi"]].get("dream")
        else "goals",
        "priority": "edit_goal" if p.get("goal_mode") == "edit" else "goal_card",
        "remove_goal": "goal_card",
        "edit_goal": "goal_card",
        "allocate": "goals",
        "offer": "buy",
        "purchase_name": "offer",
        "purchase_deadline": "purchase_name" if p.get("entered_name") else "offer",
        "goal_title": "newgoal",
        "goal_cost": "goal_title",
        "goal_end": "goal_cost",
        "newsub": "subs",
        "picksub": "subs",
        "subwhen": p.get("sub_origin", "newsub"),
        "subday": "suggest_sub",
        "suggest_sub": "subs",
        "sub_card": "subs",
        "sub_edit": "sub_card",
        "sub_date": "sub_edit",
        "sub_price": "sub_edit",
        "sub_early": "sub_card",
        "sub_remove": "sub_card",
        "categories": "budget",
        "reserve": "budget",
        "daily": "budget",
        "daily_confirm": "daily",
        "save_confirm": "goal_card",
        "help_page": "help",
        "help": p.get("help_return", "main"),
    }
    if st == "split_more":
        key = p["share_keys"].pop()
        p["portion"] = p["shares"].pop(key)
        enter(p, "pickgoal")
    elif st.startswith("profile_") and st != "profile_dates":
        enter(p, "profile")
    elif st in ("goal_title", "goal_cost", "goal_end") and p.get("goal_mode") == "edit":
        enter(p, "edit_goal")
    elif st == "preview" and p.get("from_offer"):
        enter(p, "offer")
    elif st in BUDGET_CHILDREN and p.get("budget_parent") in ("budget", "reserve", "categories"):
        enter(p, p["budget_parent"])
    elif st == "goals" and p.get("goals_parent") == "profile":
        enter(p, "profile")
    else:
        enter(p, parents.get(st, "main"))


def open_action(p, action):
    p.pop("income_source", None)
    origin = p["state"]
    p.update(
        subpage=0,
        filter=ALL,
        period=None,
        search="",
        from_offer=False,
        via_card=False,
        shares={},
        splitting=False,
        budget_parent=origin if origin in ("budget", "reserve", "categories") else None,
        goals_parent="profile" if action == GOALS and origin == "profile" else None,
    )
    if action != BUD:
        p.update(page=0, add_income=False)
    if origin in ("frequency", "approve_plan"):
        p.pop("proposal", None)
    enter(p, ACTION_STATES[action])


class ChatReply(str):
    """Ответ на вопрос вместо очередной сводки меню."""


RECEIVED = re.compile(
    r"\b(?:получил[аи]?|подарил[аи]?|заработал[аи]?|пришл[аои]|поступил[аои]?|"
    r"начислили|начислил[а]?|зачислили|выплатили|стипенди[яю]|ст[ие]п(?:ух)?[ау]|зп|подарок|зарплат[ау]|доход|преми[яю])\b"
)
EXPECTED = re.compile(
    r"\b(?:получу|получим|прид[еу]т|поступ[ия]т|ожидаю|жду|зачислят|выплатят|переведут|начислят|зачислят|пришлют|перекинут|дадут)\b"
)
QUESTION_WORDS = re.compile(
    r"\?|\b(?:сколько|хватит|хватает|почему|как|могу|можно|стоит ли|како[йея]|"
    r"где|когда|зачем|ли|если|подскажи|посоветуй|порекомендуй|сэкономить|"
    r"бюджет|остаток|баланс|дешевле|дороже|подойдет|достаточно|посчитай|получится|реально)\b|^(?:мой доход|мои доходы|а |что )"
)
UNCERTAIN_EVENT = re.compile(
    r"\b(?:не|нет|ни|никогда|отменил[аи]?|возможно|вроде|наверное|может|либо|или|"
    r"хотел[аи]?|буду|будет|планирую|собираюсь|собирался|потрачу|бы|хочу|надо|нужно|план|намерен|вдруг)\b"
)
SPENDING_QUESTION = re.compile(
    r"хватит|хватает|позволить|можно потратить|могу потратить|покушать|поесть|обед|"
    r"ужин|завтрак|кафе|ресторан|кино|развлеч|на еду|погулять|на день|в день|на сегодня"
)
# Намерение определяет форма глагола. Цена и предмет могут стоять с любой стороны.
ONE_OFF_QUESTION = re.compile(
    r"\b(?:выделить|потратить|потрачу|сходить|пойти|поехать|заложить|отвести|"
    r"оставить|позволить|израсходовать|потратиться|заплатить|отдать|стоит брать|"
    r"могу\s+на|можно\s+на)\b"
    r"|\bхватит(?: ли)?\b.*\bна\b"
)
HISTORY_QUESTION = re.compile(r"\b(?:потратил[аи]?|трачу|заплатил[аи]?|потрачено|ушло|израсходовал[аи]?)\b")
RETURNED_MONEY = re.compile(r"\b(?:вернул[аи]?|вернул(?:ись|ось)|возврат(?:или|ил[аи]?)?|возместил[аи]?|компенсировал[аи]?)\b")
REGULAR_INCOME = re.compile(r"\b(?:регулярно|ежемесячно|каждый месяц|стипенди[яю]|зарплат[ау]|оклад)\b")
CHOOSE_EXTRA = "Разовое поступление"
CHOOSE_REGULAR = "Регулярное поступление"
CONFIRM_EXPECTED = "Добавить в план"


PURCHASE_VERB = re.compile(r"\b(?:купить|куплю|приобрести|приобрету|заказать|возьму|взять|позволить себе|оплатить|заплатить за)\b")
MEAL = re.compile(r"\b(?:поесть|есть в|покушать|кушать|перекус\w*|пообеда\w*|обед\w*|ужин\w*|поужина\w*|завтрак\w*|позавтрака\w*|питаться|прием пищи|на еду)\b")
EXPENSE_VERB = re.compile(r"\b(?:оплатил[аи]?|потратил[аи]?|заплатил[аи]?|купил[аи]?|заказал[аи]?|списали|израсходовал[аи]?)\b")
WRITE_EXPENSE = re.compile(r"^(?:пожалуйста[, ]+)?(?:запиши|добавь|учти|внеси)(?:\s+(?:в расходы|расход|трату))?\s+", re.I)
BALANCE_REPORT = re.compile(
    r"\b(?:осталось|остал[аось]+|остаток|баланс|доступно|в наличии)\b|"
    r"^(?:у меня )?(?:сейчас )?(?:на (?:карте|счете|руках)|в кошельке|наличными)\b"
)
TRANSFER = re.compile(r"\b(?:перев[ео]\w*|переброс\w*|перекин\w*|отправил[аи]?|скинул[аи]?|прислал[аи]?)\b")
FREQUENCY = re.compile(
    r"\b(?:(?P<day>ежедневно|каждый день|раз в день|в день|в сутки)|"
    r"(?P<week>еженедельно|каждую неделю|раз в неделю|в неделю)|"
    r"(?P<month>ежемесячно|каждый месяц|раз в месяц|в месяц)|"
    r"(?P<interval>каждые\s+(\d+)\s+(?:дня|дней)))\b"
)


def purchase_reply(p, d, text, previous=None, frequency=None):
    text = text.strip(" ?!.")
    old = previous or {}
    name, price = old.get("name", ""), old.get("price")
    frequency = frequency or old.get("frequency")
    norm = normalize(text)
    if not re.search(r"\d", norm):
        if not re.search(r"дешевле|дороже", text, re.I):
            name = short_title(text.strip(" ,")) if text else ""
        else:
            price = None
    elif re.fullmatch(r"(?:за |по )?[\d\s.,]+(?:₽|р|руб\w*)?", norm, re.I):
        price = amount(norm)
    else:
        try:
            name, price = purchase(text)
        except InputError as error:
            if "цену отдельно" not in str(error):
                raise
            name, price = text, None
    check(len(name) <= 60, "Как коротко назвать покупку?")
    ctx = dict(type="purchase", name=name, price=price, frequency=frequency)
    advisor.remember_question(p, ctx)
    if not name or not price:
        p["z_pending"] = "purchase_details"
        if name:
            return f"Какую цену проверить для «{display_name(name)}»?"
        return "Что хочешь купить?" if price else "Что хочешь купить и за сколько?"
    return advisor.planned_cost(p, d, name, price, frequency, known_category(name))


def period_reply(p, d, q, previous):
    end = date.fromisoformat(previous["until"])
    days = (end - d).days
    check(days > 0, "До какого дня пересчитать расходы?")
    pending = p.get("z_pending")
    n = pending["n"] if isinstance(pending, dict) and pending.get("kind") == "period_amount" else None
    if re.search(r"\d", normalize(q)):
        n = amount(q)
    if n is None:
        return "Какую сумму проверить?"
    if re.search(r"\b(?:по|в день|ежедневно|каждый день|в сутки)\b", q):
        n *= days
    elif days > 1 and not re.search(r"всего|за весь|суммарно|разово|на весь|итого", q):
        p["z_pending"] = dict(kind="period_amount", n=n)
        return f"{rub(n)} всего до {end:%d.%m} или каждый день?"
    p.pop("z_pending", None)
    a, events = period_budget(p, d, end)
    if not a["reserve_known"]:
        return "Нужно уточнить обязательные платежи в настройках."
    left = a["free"] - n
    result = f"останется {rub(left)}" if left >= 0 else f"не хватит {rub(-left)}"
    answer = "Да, хватит." if left >= 0 else "Нет, не хватит из текущего остатка."
    return f"{answer} Если до {end:%d.%m} потратить {rub(n)}, {result} без будущих поступлений. Ожидается ещё {rub(sum(v or 0 for _,v in events))} по известным суммам."


def expense_evidence(p, text):
    if EXPENSE_VERB.search(text) or re.search(r"\b(?:расход|оплата|покупка|трата)\b", text):
        return True
    for row in re.split(r"[,;]\s*(?=[а-яa-z])|\s+и\s+", text):
        matches = amounts(row) if row.strip() else []
        if not matches:
            continue
        name = (row[:matches[-1].start()] + row[matches[-1].end():]).strip(" ,.-")
        name = re.sub(r"^(?:на|за)\s+|\s+за$", "", name)
        key = label_key(name)
        if (key in p.get("category_choices", {}) or key in FAST or known_category(name)
                or MEAL.fullmatch(name) or key in {label_key(c) for c in CATS}):
            return True
    return False


def save_plan(p, entries):
    p["upcoming"] = sorted((p.get("upcoming") or []) + entries, key=lambda e: e["date"])
    if not p["schedule"] and ("first_bills" in p or p["income"] is None):
        p["income"] = explicit_monthly_income(p["upcoming"])


def duplicate_plan(p):
    if p.get("editing_plan") is not None:
        return False
    seen = list(p.get("upcoming") or [])
    for entry in p["expected_entries"]:
        if entry in seen:
            return True
        seen.append(entry)
    return False


def confirm_plan(p, entries, d, index=None):
    check(all(e["date"] > d.isoformat() for e in entries), "Укажи будущую дату.")
    p.update(state="expected_confirm", expected_entries=entries, editing_plan=index,
             expected_origin="plans" if index is not None or p["state"] == "plan_input" else p["state"])


def manage_plan(p, s, d, model):
    st = p["state"]
    if st == "plans":
        rows = future_rows(p, d)
        if s in ("←", "→"):
            page = p["page_plan"] + (8 if s == "→" else -8)
            check(0 <= page < len(rows), "Выбери страницу.")
            p["page_plan"] = page
        elif s == CONFIRM_EXPECTED:
            p.update(state="plan_input", plan_idx=None)
        elif s.isdigit() and 1 <= int(s) <= len(rows):
            p.update(state="plan_entry", plan_idx=rows[int(s)-1][1])
        else:
            confirm_plan(p, parse_upcoming(s, d, model), d)
    elif st == "plan_entry":
        check(s in ("Изменить", "Удалить"), "Выбери действие.")
        enter(p, "plan_input" if s == "Изменить" else "plan_delete")
    elif st == "plan_delete":
        check(s == "Да, удалить", "Подтверди удаление.")
        p["upcoming"].pop(p["plan_idx"])
        save_plan(p, [])
        p.update(state="plans", page_plan=0)
        return "Запись удалена из плана."
    else:
        entries = parse_upcoming(s, d, model)
        check(len(entries) == 1, "Укажи одно поступление.")
        confirm_plan(p, entries, d, p["plan_idx"])
    return ""


def cycle_of(s):
    m = FREQUENCY.search(s.casefold())
    if not m:
        return None
    if m["interval"]:
        step = int(re.search(r"\d+", m[0])[0])
        return checked_interval(step)
    return {"day": 1, "week": 7, "month": "month"}[m.lastgroup]


def set_cycle(p, s, d):
    if s == "Добавить отдельно" and not p["is_extra"] and p.get("links"):
        p["links"] = []
        return "Укажи новый график."
    if s in ("Отдельная сумма", "Добавить отдельно") and p["is_extra"]:
        p.update(state="inchoice", receipt_plan=None)
        return ""
    linked = re.match(r"График (\d+) · ", s)
    check(linked or not p["is_extra"], "Выбери запись или отдельную сумму.")
    if linked:
        i = int(linked[1]) - 1
        check(0 <= i < len(p["links"]), "Выбери действующий график.")
        entry = p["links"][i]
        check(s == f"График {i+1} · {entry['date']}", "Выбери актуальную дату.")
    else:
        p["cycle"] = cycle_of(s) or p.get("cycle")
        dates = list(INCOME_DATE.finditer(s))
        check(len(dates) <= 1, "Укажи одну дату следующего поступления.")
        match = dates[0] if dates else None
        if match:
            when = upcoming_income(match[0], d)[0]["date"]
            if when == d.isoformat() and p["cycle"] == "month" and match["dom"]:
                when = nextday(d, int(match["dom"])).isoformat()
            p["next_receipt"] = when
        if not p["cycle"] or not p.get("next_receipt"):
            return ""
        when = date.fromisoformat(p.pop("next_receipt"))
        check(when > d, "Укажи следующую дату.")
        entry = dict(date=when.isoformat(), n=p["sum"], monthly_day=when.day if p["cycle"] == "month" else None)
        if not entry["monthly_day"]:
            entry["interval"] = p["cycle"]
    p.update(receipt_plan=entry, state="inchoice")
    return ""


def bundle_prompt(p, d):
    x = p["bundle"]
    if not x["name"]:
        return "Как называется сервис?", []
    if not x["n"]:
        return "Сколько стоит подписка?", []
    if not x["cycle"]:
        return "Как часто списывают? Можно указать «каждые 14 дней».", [["Каждый месяц", "Раз в неделю"]]
    if not x.get("date"):
        return "Когда следующее списание? Например, «20-го» или «через неделю».", []
    if x["paid"] is None:
        return "Первое списание уже было?", [["Да", "Нет"]]
    hit = matches(p, d, x)
    detail = "Привяжу оплату из истории." if hit else "Учту первую оплату сегодня." if x["paid"] else "Без первой оплаты."
    duplicate = duplicates(p, x["items"], d)
    if duplicate:
        detail += " ⚠️ Похожая трата уже есть в истории."
    cycle = "ежемесячно" if x["cycle"] == "month" else f"каждые {x['cycle']} дн."
    return f"{cycle}, следующее списание {x['date']}. {detail}", [["Всё равно записать" if duplicate else OK, "Отказаться"]]


def billing_date(s, d):
    short = re.fullmatch(r"(\d{1,2})\.(\d{1,2})\.?", s.strip())
    if short:
        dd, mm = map(int, short.groups())
        s = f"{dd}.{mm}.{d.year + ((mm,dd) <= (d.month,d.day))}"
    dates = upcoming_income(s, d)
    check(len(dates) == 1, "Укажи одну дату списания.")
    when = dates[0]["date"]
    check(when > d.isoformat(), "Укажи будущую дату.")
    return when


def update_bundle(p, s, d):
    x = p["bundle"]
    safe(s)
    if not x["name"]:
        check(s != OK and len(s) <= 36, "Напиши название сервиса.")
        x["name"] = service_title(s) or s
    elif not x["n"]:
        x["n"] = amount(s)
    elif not x["cycle"]:
        x["cycle"] = cycle_of(s)
        if INCOME_DATE.search(s):
            x["date"] = billing_date(FREQUENCY.sub("", s.casefold()).strip(), d)
        check(x["cycle"], "Напиши «каждый месяц» или «каждые N дней».")
    elif not x.get("date"):
        x["date"] = billing_date(s, d)
    elif x["paid"] is None:
        check(s.casefold() in ("да", "нет"), "Первое списание уже было?")
        x["paid"] = s.casefold() == "да"
    else:
        confirmation = "Всё равно записать" if duplicates(p, x["items"], d) else OK
        check(s == confirmation and x["date"] > d.isoformat(), "Подтверди актуальный график или вернись назад.")
        issue = subscription_conflict(p["subs"], x["name"])
        check(not issue, issue)
        sub = dict(name=x["name"], n=x["n"], day=date.fromisoformat(x["date"]).day, id=uid(), date=x["date"])
        sub["from"] = x["date"][:7]
        if x["cycle"] != "month":
            sub["interval"] = checked_interval(x["cycle"])
        hit = matches(p, d, sub)
        if hit:
            hit.update(sub=sub["id"], initial=True)
        elif x["paid"]:
            record(p, d, "out", sub["name"], sub["n"], "Подписки", sub=sub["id"], initial=True)
        for row in x["items"]:
            record(p, d, "out", row["name"], row["n"], row["cat"])
        p["subs"].append(sub)
        p.pop("bundle")
        enter(p, "main")
        return "Расписание и расходы сохранены." if x["items"] or x["paid"] else "Расписание сохранено."
    return ""


def receipt_date(s, d):
    relative = list(re.finditer(r"\b(?:позавчера|вчера|сегодня)\b", s, re.I))
    matches = list(INCOME_DATE.finditer(re.sub(r"\bсегодня\b", "", s, flags=re.I)))
    check(len(relative) + len(matches) <= 1, "Укажи одну дату получения.")
    if relative:
        m = relative[0]
        day = d - timedelta(days={"позавчера": 2, "вчера": 1, "сегодня": 0}[m[0].lower()])
    elif matches:
        m = matches[0]
        try:
            if m["iso"]:
                day = date.fromisoformat(m[0])
            elif m["dotted"]:
                day = date(*reversed(list(map(int, m[0].split(".")))))
            elif m["calendar_month"]:
                from money import MONTH_NAMES
                month_number = MONTH_NAMES.index(m["calendar_month"].lower()) + 1
                dd = int(m["calendar_day"])
                day = date(d.year - ((month_number, dd) > (d.month, d.day)), month_number, dd)
            else:
                day = date.fromisoformat(upcoming_income(m[0], d)[0]["date"])
        except (ValueError, OverflowError):
            raise InputError("Проверь календарную дату получения.")
    else:
        return d, s
    check(day <= d, "Деньги уже пришли или пока ожидаются?")
    return day, (s[:m.start()] + " " + s[m.end():]).strip()


def subscription_action(q):
    """Без слова «подписка» нужен известный сервис или явный период оформления."""
    actions = re.finditer(
        r"\b(?:оформил[аи]?|подключил[аи]?|продлил[аи]?|оплатил[аи]?|купил[аи]?)\s+"
        r"(?P<explicit>(?:новую\s+)?подписку\b)?", q)
    for action in actions:
        if action["explicit"]:
            return action
        candidate = re.split(r"[,;!]|\s+и\s+(?=" + EXPENSE_VERB.pattern + ")", q[action.end():], maxsplit=1)[0]
        if FREQUENCY.search(candidate) and re.match("оформ|подключ|продл", action[0]):
            return action
        service = re.sub(r"\b(?:за|по|на)\b|\d+(?:[.,]\d+)?\s*(?:рублей|руб|₽|[кk]\b)?",
                         " ", FREQUENCY.sub("", INCOME_DATE.sub("", candidate))).strip(" .,-")
        if service_title(service):
            return action
    return None


def route_message(p, s, d, model):
    """Только главный экран и бюджет. None оставляет обычный разбор расхода."""
    safe(s)
    q = " ".join(s.casefold().replace("ё", "е").split())
    previous = (p.get("z_context") or [{}])[-1]
    mixed = re.split(r"(?:,\s*|\s+(?:и|но|а)\s+)(?=не\s+(?:купил|заказал|потратил|оплатил))", s, maxsplit=1, flags=re.I)
    if (len(mixed) == 2 and EXPENSE_VERB.search(mixed[0].lower()) and not QUESTION_WORDS.search(q)
            and not UNCERTAIN_EVENT.search(mixed[0].lower()) and not RECEIVED.search(q)
            and not re.search(r"подписк", q)):
        open_action(p, ADD)
        handle(p, mixed[0].strip(), d, model)
        return "В черновике только совершённая трата. Проверь её перед записью."
    if re.search(r"\b(?:передумал[аи]?|отказал[аои]?с[ья]|раздумал[аи]?|не стал[аи]?|не буду|не купил[аи]?)\b", q):
        p.pop("z_context", None)
        p.pop("z_pending", None)
        return ChatReply("Ничего не записываю. Прошлые операции без изменений.")
    transfer = TRANSFER.search(q)
    if transfer and re.search(r"между|сво[яеийю]|себе|с карты на карту|со счета на счет", q):
        return ChatReply("Между своими счетами деньги просто перемещаются. Баланс тот же.")
    if q.startswith("/") or s in (OK, CASH, CONFIRM_EXPECTED, "Всё равно записать"):
        return ChatReply("Нет операции для подтверждения. Что хочешь проверить или записать?")
    question = bool(QUESTION_WORDS.search(q))
    if re.search(r"\d\s*(?:балл\w*|очк\w*|миль|мил[ия]|градус\w*|шаг\w*|км|кг|час\w*|минут\w*)\b", q):
        return ChatReply("Какую сумму в рублях нужно проверить?")
    pending = p.get("z_pending")
    short_reply = re.fullmatch(r"[\d\s.,]+(?:к|k|тыс|₽|руб)?", q)
    if (BALANCE_REPORT.search(q) and re.search(r"\d", q) and "?" not in q
            and not re.search(r"\b(?:сколько|хватит|если|могу|ли)\b", q)
            and not EXPENSE_VERB.search(q) and not RECEIVED.search(q)):
        return ChatReply(f"Сейчас в учёте {rub(stats(p, d)['cash'])}. Для сверки открой «Настройки» → «Личные данные» → «Сверить остаток».")
    if re.search(r"\b(?:не|нет|ни|никогда)\b", q) and not question:
        return ChatReply("Что произошло на самом деле? Уточни действие и сумму.")
    if re.search(r"\bдо\s+", q) and (re.search(r"хватит|достаточно|прожи|протян|дотян|рассчитай", q) or re.match(r"^(?:а )?до ", q)):
        parts = re.split(r",?\s+если\s+", q, maxsplit=1)
        result = advisor.spending_question(p, d, parts[0])
        if len(parts) == 2 and p["z_context"][-1].get("until") and re.search(r"\d", parts[1]):
            return ChatReply(period_reply(p, d, parts[1], p["z_context"][-1]))
        return ChatReply(result)
    if (previous.get("type") in ("purchase", "meal", "one_off") and (previous.get("price") or 0) >= 100000
            and re.fullmatch(r"(?:а )?(?:если )?(?:за |по )?\d{1,2}(?:[.,]\d{1,2})?\??", q)):
        n = amount(q)
        title = previous.get("name") or previous.get("category") or "Трата"
        raise Ambiguous(f"«{display_name(title)}» — ты имеешь в виду {rub(n * 1000)}?",
                        {rub(v): "за " + rub(v) for v in (n * 1000, n)})
    if previous.get("type") in ("meal", "one_off") and re.fullmatch(r"(?:а )?(?:если )?(?:за )?[\d\s.,]+(?:к|k|тыс|₽|руб\w*)?\??", q):
        price = amount(q)
        meal = previous["type"] == "meal"
        category = "Кафе" if meal else previous.get("category")
        advisor.remember_question(p, dict(type=previous["type"], category=category, price=price))
        return ChatReply(advisor.one_off_question(p, d, price, category, meal=meal))
    if previous.get("type") == "spending" and previous.get("until") and (
        short_reply or re.fullmatch(r"(?:а )?(?:если )?(?:по |всего |за весь период |на весь период )?[\d\s.,]+(?:к|k|тыс|₽|руб\w*)?\s*(?:в день|всего|ежедневно|каждый день)?\??", q)
        or (isinstance(pending, dict) and pending.get("kind") == "period_amount"
            and re.fullmatch(r"(?:всего|за весь период|в день|каждый день|ежедневно|суммарно|в сутки)[.!]?", q))
    ) and not EXPENSE_VERB.search(q) and not RECEIVED.search(q):
        return ChatReply(period_reply(p, d, q, previous))
    s = " ".join(s.split())
    subscription = subscription_action(q)
    if subscription and not question and not UNCERTAIN_EVENT.search(q):
        check(not RECEIVED.search(q) and not EXPECTED.search(q), "Пришли поступление отдельно от подписки.")
        prefix = re.sub(r"(?:[,;.!]?\s*и|[,;.!])?\s*$", "", s[:subscription.start()]).strip(" ,;.!")
        items = []
        tail = s[subscription.end():].strip()
        pieces = re.split(r"(?:[,;.!]\s*(?:и\s+)?|\s+и\s+)(?=(?:я\s+)?" + EXPENSE_VERB.pattern + ")", tail, maxsplit=1, flags=re.I)
        if len(pieces) > 1:
            tail = pieces[0]
        cadence = FREQUENCY.search(tail.casefold())
        cycle = cycle_of(tail)
        if cadence:
            tail = tail[:cadence.start()] + tail[cadence.end():]
        check(len(INCOME_DATE.findall(tail)) <= 1, "Какую одну дату списания использовать?")
        billing = INCOME_DATE.search(tail)
        when = None
        if billing:
            when = billing_date(billing[0], d)
            tail = re.sub(r"\b(?:списание|спишут|платеж|платёж)\s*$", "", tail[:billing.start()], flags=re.I) + " " + tail[billing.end():]
        tail = normalize(tail)
        prices = amounts(tail) if tail.strip() else []
        check(len(prices) <= 1, "Укажи стоимость подписки отдельно от других сумм.")
        title = tail[:prices[0].start()] + tail[prices[0].end():] if prices else tail
        title = re.sub(r"\b(?:за|по)\b", "", title, flags=re.I).strip(" .,-")
        title = re.sub(r"^на\s+", "", title, flags=re.I)
        if prefix.casefold() not in ("", "я"):
            items.extend(parse(prefix, model))
        if len(pieces) > 1:
            items.extend(parse(pieces[1], model))
        p.update(state="bundle", bundle=dict(items=items, name=service_title(title) or title, cycle=cycle, date=when,
                 n=amount(tail) if prices else None, paid=True if subscription[0].startswith("оплат") else None))
        return ""
    cadence = FREQUENCY.search(q)
    buy = PURCHASE_VERB.search(q)
    if cadence and re.search(r"\d", normalize(q)) and not (
        RECEIVED.search(q) or EXPECTED.search(q) or EXPENSE_VERB.search(q)
        or re.search(r"накоп|отлож|откладыв|эконом|зарабат|если.*доход", q)
    ):
        frequency = cycle_of(q)
        body = q[:cadence.start()] + " " + q[cadence.end():]
        n = amount(body)
        name = re.sub(r"^(?:хочу|планирую|буду|можно ли|могу ли|могу)\s+", "", body)
        name = re.split(r"\s+(?:по|за|на)\s+(?=\d)|\d", name)[0].strip(" .?")
        name = name or "Регулярная трата"
        advisor.remember_question(p, dict(type="purchase", name=name, price=n, frequency=frequency))
        return ChatReply(advisor.planned_cost(p, d, name, n, frequency, known_category(name)))
    # Если цена указана перед глаголом, разбор хвоста потерял бы её.
    price_before_verb = buy and re.search(r"\d", normalize(q[:buy.start()]))
    if buy and not price_before_verb and not re.search(r"\bне\b", q):
        return ChatReply(purchase_reply(p, d, q[buy.end():].strip()))
    if previous.get("type") == "purchase" and not (
        RECEIVED.search(q) or EXPECTED.search(q) or EXPENSE_VERB.search(q) or WRITE_EXPENSE.match(q) or transfer
    ):
        follow = re.match(r"^(?:а )?(?:если )?(?:за |по |дешевле|дороже)", q) or short_reply
        if re.fullmatch(r"(?:а )?если [\d\s.,]+(?:к|k|тыс|₽|руб)?\??", q):
            follow = True
        if follow or (pending == "purchase_details" and not question and not UNCERTAIN_EVENT.search(q)):
            detail = re.sub(r"^(?:а )?(?:если )?", "", q)
            if re.search(r"(?:дешевле|дороже) на ", detail) and previous.get("price"):
                difference = amount(detail)
                price = previous["price"] + (-difference if "дешевле" in detail else difference)
                check(price > 0, "Какую итоговую цену проверить?")
                detail = rub(price)
            return ChatReply(purchase_reply(p, d, detail, previous))
    if (question and (MEAL.search(q) or ONE_OFF_QUESTION.search(q) or price_before_verb)
            and not HISTORY_QUESTION.search(q)
            and not re.search(r"\b(?:до|эконом\w*|накоп\w*|записал\w*)\b", q)):
        meal = bool(MEAL.search(q))
        norm = normalize(q)
        price = amount(q) if re.search(r"\d", norm) else None
        target = re.split(r"(?:^|\s)(?:на|в)\s+", norm)[-1]
        name = re.split(r"\b(?:за|по|я|могу|можно|ли|сколько)\b|\d", target, maxsplit=1)[0].strip(" ?!.,")
        category = "Кафе" if meal else advisor.category(q)
        if name and not category:
            key = label_key(short_title(name))
            category = known_category(key) or next(
                (cat for cat, (_, examples) in EXAMPLES.items() if key in examples.split("|")), None
            )
        if not category:
            matches = {
                cat for cat, (_, examples) in EXAMPLES.items()
                if any(re.search(r"\b" + re.escape(word) + r"\b", q) for word in examples.split("|"))
            }
            if len(matches) == 1:
                category = matches.pop()
        advisor.remember_question(p, dict(type="meal" if meal else "one_off", category=category, price=price))
        return ChatReply(advisor.one_off_question(p, d, price, category, meal=meal))
    if question and re.search(r"\bза\s+\d", normalize(q)) and not re.search(r"расход|потрат|сколько.*за .*дн", q) and not EXPENSE_VERB.search(q) and not RECEIVED.search(q):
        detail = re.sub(r"^(?:могу|можно|хватит|ли|мне|я|на|денег)(?:\s+(?:могу|можно|хватит|ли|мне|я|на|денег))*\s+", "", q)
        return ChatReply(purchase_reply(p, d, detail))
    if question or (pending and not RECEIVED.search(q) and (short_reply or not re.search(r"\d", q))):
        if re.search(r"потратил|заплатил|потрачено|израсходовал", q) and not re.search(r"\bесли\b", q):
            return ChatReply(advisor.consult(p, d, s, None, direct=True))
        if SPENDING_QUESTION.search(q) and not re.search(r"эконом|накоп|сократ|сколько трачу", q):
            return ChatReply(advisor.spending_question(p, d, q))
        answer = advisor.consult(p, d, s, getattr(model, "qwen", None), direct=True)
        if answer == advisor.OUTSIDE:
            answer = "Что проверим — сколько можно потратить, цену покупки или расходы за период?"
        return ChatReply(answer)
    if UNCERTAIN_EVENT.search(q):
        return ChatReply("Это уже произошло или ты только планируешь? Уточни, что нужно учесть.")
    incoming_transfer = transfer and (
        re.search(r"\bмне\b", q) or (
            re.search(r"\b[а-яa-z]+\b", q[:transfer.start()])
            and re.search(r"(?:ли|ла|л)$", transfer[0])
            and not re.search(r"\b(?:я|мы|ему|ей|им|другу|маме|папе|родителям|вчера|сегодня|утром|вечером)\b", q)
        )
    )
    if transfer and not incoming_transfer and not EXPECTED.search(q):
        return ChatReply("Это перевод между своими счетами, полученный доход или оплата?")
    if re.search(r"\b(?:я подарил[а]?|подарил[а]? (?:маме|папе|другу|подруге)|отдал[а]?|одолжил[а]?)\b", q):
        return ChatReply("Ты получил деньги или отдал их? Уточни, пожалуйста.")
    dated = bool(INCOME_DATE.search(q.replace("сегодня", "")))
    if dated and re.search(r"\b(?:получил[аи]?|начислили|зачислили|пришл[аои]|поступил[аои]?|выплатили)\b", q) and not EXPECTED.search(q):
        dated = False
    if EXPECTED.search(q) or (dated and RECEIVED.search(q) and not re.search(r"получил[аи]?.*кажд|кажд.*получил", q)):
        check(not re.search(r"\b(?:получил[аи]?|потратил[аи]?|купил[аи]?)\b", q),
              "Деньги уже пришли или пока ожидаются?")
        entries = parse_upcoming(s, d, model)
        confirm_plan(p, entries, d)
        return ""
    if dated or re.search(r"\b(?:запланировал[аи]?|соберусь|куплю|оплачу|заплачу|в будущем)\b", q):
        return ChatReply("Что планируешь — покупку или поступление денег?")
    refund = RETURNED_MONEY.search(q)
    if refund and re.search(r"\b(?:я|мы|ему|ей|им|другу|маме|папе|родителям)\b", q) and not re.search(r"\b(?:мне|нам)\b", q):
        return ChatReply("Этот возврат получил ты или деньги вернул ты?")
    incoming_refund = refund and (
        re.search(r"\b(?:мне|нам)\b", q) or refund[0].endswith(("ли", "лись", "лось")) or refund[0] == "возврат"
    )
    if refund and not incoming_refund and not RECEIVED.search(q):
        return ChatReply("Этот возврат получил ты или деньги вернул ты?")
    if RECEIVED.search(q) or incoming_transfer or incoming_refund:
        check(not re.search(r"\b(?:купил[аи]?|потратил[аи]?|заплатил[аи]?)\b", q),
              "Пришли доход и расход отдельными сообщениями.")
        open_action(p, INC)
        return handle(p, s, d, model, inferred_income=True, refund=bool(incoming_refund))
    request = WRITE_EXPENSE.match(s)
    if request:
        open_action(p, ADD)
        return handle(p, s[request.end():], d, model)
    norm = normalize(s)
    if re.fullmatch(r"[\d\s.,]+(?:₽|руб)?", norm):
        return ChatReply("Это расход, доход или цена для проверки? Добавь название или действие.")
    if not re.search(r"\d", norm):
        return ChatReply("Что хочешь узнать или записать? Например, «обед 350» или «сколько осталось?»")
    if not expense_evidence(p, norm.casefold()):
        return ChatReply("Это расход? Если да, напиши «запиши» перед названием и суммой.")
    if p["state"] == "budget":
        open_action(p, ADD)
        return handle(p, s, d, model)
    return None


def handle(p, s, d, model, *, inferred_income=False, refund=False):
    st = p["state"]
    if st in ("income_cycle", "plan_input", "intro_income", "profile_upcoming", "plans") or (
        st in ("main", "budget", "income", "bundle") and
        re.search(r"получ|ст[еи]п|зарплат|поступ|прид[её]т|ожида|кажд|до |подпис|оформил|списан", s, re.I)
    ):
        s = word_dates(s)
    if s in (HELP, "/help", "Справка"):
        if st not in ("help", "help_page"):
            p["help_return"] = st
        enter(p, "help")
        return ""
    if st in INTRO:
        return intro(p, s, d, model)
    s = ACTION_ALIASES.get(s, s)
    if st in ("goals", "dreams", "done", "pickgoal") and re.match(r"^\d+\. ", s):
        indices = achieved(p)[p["done_page"]:p["done_page"]+8] if st == "done" else goal_ids(p, st == "dreams")
        check(any(s in row for row in goal_buttons(p, indices)), "Выбери цель из текущего списка.")
        s = s.split(".")[0]
    if st == "budget":
        s = BUDGET_ALIASES.get(s, s)
    if "start" in p and s in ACTION_STATES and st != "help":
        if st == "expected_confirm":
            p.pop("expected_entries", None)
            p.pop("expected_origin", None)
        open_action(p, s)
        return ""
    if st == "expected_confirm":
        if s in (BACK, HOME, "/start", "/menu"):
            enter(p, p["expected_origin"] if s == BACK else "main")
            p.pop("expected_entries")
            p.pop("expected_origin")
            return ""
        choices = ("Добавить отдельно",) if duplicate_plan(p) else (CONFIRM_EXPECTED, "Добавить в будущие поступления")
        check(s in choices, "Подтверди добавление или вернись назад.")
        entries = p.pop("expected_entries")
        check(all(e["date"] > d.isoformat() for e in entries), "Дата уже наступила. Вернись назад и уточни поступление.")
        if p.pop("editing_plan", None) is not None:
            p["upcoming"].pop(p["plan_idx"])
        save_plan(p, entries)
        origin = p.pop("expected_origin")
        p["page_plan"] = 0
        enter(p, "plans" if origin == "plans" else "main")
        return "Поступление добавлено в план. Баланс изменится, когда запишешь доход."
    if st == "advisor":
        if s.startswith("Отменить №"):
            return advisor.READONLY
        if s == BACK:
            back(p)
            return ""
        if s in (HOME, "/start", "/menu"):
            enter(p, "main")
            return ""
        if s == UNDO or s.startswith("↩️"):
            return advisor.READONLY
        return advisor.consult(p, d, s, getattr(model, "qwen", None))
    if "start" in p and (s == UNDO or s.startswith(("Отменить №", "↩️ Отменить ", "↩️ Вернуть "))):
        check(
            s == UNDO or s == p.get("undo_button"),
            "Эта отмена уже недоступна. Проверь историю операций.",
        )
        change = p.get("undo")
        check(change, "Нечего отменять.")
        p.update(change)
        label = p.get("undo_label", "Последнее изменение отменено.")
        forget_undo(p)
        enter(p, "main")
        return "↩️ " + label
    if st in ("help", "help_page"):
        if s in (HOME, "/menu", "/start"):
            enter(p, "main" if "start" in p else p.get("help_return", "q0"))
        elif s == BACK:
            back(p)
        elif st == "help" and s in HELP_PAGES:
            p.update(topic=s, state="help_page")
        elif st == "help_page" and s == "Открыть раздел" and "start" in p:
            enter(p, "main")
            return handle(p, p["topic"], d, model)
        else:
            raise InputError("Выбери раздел или вернись назад.")
        return ""
    if s == "/recheck" and st in ("q8", "main", "frequency", "approve_plan"):
        p.pop("proposal", None)
        review_plan(p, d)
        return plan_preview(p, d) if p["state"] == "main" else ""
    if st in ("frequency", "approve_plan"):
        if s in (HOME, "/menu", "/start", BACK):
            p.pop("proposal", None)
            enter(p, "main" if "start" in p else "q7")
        elif st == "frequency":
            answer_frequency(p, s)
        else:
            check(s == OK, "Подтверди обновление или вернись в меню.")
            p["limits"] = p.pop("proposal")["limits"]
            enter(p, "main")
            return "Обновил лимиты.\n\n" + summary(p, d)
        return ""
    if s == "/recheck":
        check(
            st in ("q1", "review") and p.get("draft") and "start" not in p,
            "Повторная проверка доступна на экране списка, в начале анкеты, на этапе плана и в главном меню.",
        )
        # Перепроверяем автоматические предложения, сохраняя выбор человека.
        auto = [r for r in p["draft"] if not r.get("manual")]
        for row, cat in zip(auto, model.predict([r["name"] for r in auto])):
            row["cat"] = cat
        personalize(p, p["draft"])
        enter(p, "review")
        return "Проверь категории. Суммы не менялись."
    if s in ("/start", "/menu", HOME) and "start" in p:
        enter(p, "main")
        return ""
    if s in ("/start", "/menu"):
        return ""
    if s == "К началу анкеты" and "start" not in p:
        enter(p, "q0")
        return ""
    if s == BACK and st in ("refine", "refine_pick"):
        enter(
            p,
            "refine_pick"
            if st == "refine" and len(unknown_rows(p[p["refine_field"]])) > 1
            else p["refine_parent"],
        )
        return ""
    if st == "bundle" and s in ("Отказаться", "Отмена", "Не надо", "Нет, отменить", BACK):
        p.pop("bundle", None)
        enter(p, "main")
        return "Ничего не записано."
    if st == "income_cycle" and s == BACK:
        p["is_extra"] = None
    if s == BACK and "start" in p:
        back(p)
        return ""
    if s == BACK and st in ("goal_title", "goal_cost", "goal_end"):
        enter(p, {"goal_title": "q7", "goal_cost": "goal_title", "goal_end": "goal_cost"}[st])
        return ""
    if s == BACK and "start" not in p:
        if st.startswith("q") and st != "q0":
            enter(p, "review" if st == "q1" else "q" + str(int(st[1:]) - 1))
        else:
            enter(
                p,
                {
                    "custom": "q1",
                    "editlist": "fix",
                    "fix": "review",
                    "chooseCat": "chooseLine",
                    "chooseLine": "editlist",
                    "limit": "Лимиты",
                    "group": "Группы",
                }.get(st, "q8"),
            )
        return ""
    if st in ("main", "profile", "budget") and re.fullmatch(r"(?:покажи |мои )?(?:будущие |плановые |ожидаемые )?поступления\??", s, re.I):
        p.update(state="plans", plan_origin=st, page_plan=0)
        return ""
    if st in ("plans", "plan_entry", "plan_input", "plan_delete"):
        return manage_plan(p, s, d, model)
    if st == "goal_when":
        rest, end = split_deadline(s, d)
        check(not rest and end, "Укажи ДД.ММ.ГГГГ.")
        p["goals"].append(dict(p.pop("goal_draft"), id=uid(), end=end))
        enter(p, "goals")
        return "Цель добавлена."
    if st == "bundle":
        return update_bundle(p, s, d)
    if st == "income_cycle":
        return set_cycle(p, s, d)
    if st == "main" or (st == "budget" and s not in (
        CATEGORIES, RESERVE, DAILY, "Детали резерва", "На повседневные расходы"
    )):
        result = route_message(p, s, d, model)
        if result is not None:
            return result
    if st in (
        "main",
        "expense",
        "q0",
        "income",
        "buy",
        "offer",
        "newgoal",
        "dream_new",
        "goals",
        "dreams",
        "q7",
        "editlist",
        "save",
        "daily",
        "split",
        "limit",
        "goal_cost",
        "dream_cost",
        "purchase_deadline",
        "goal_end",
        "editentry",
    ) and s not in ACTION_STATES:
        s = tidy(s)
        check(s, "Напиши название и сумму.")
    if st in ("q7", "newgoal", "buy", "dream_new"):
        try:
            normalize(s)
        except Ambiguous:
            raise
        except InputError:
            pass
    if st in ("q7", "newgoal") and s == "По шагам":
        p.update(state="goal_title", goal_mode="first" if st == "q7" else "add")
        return ""
    if st in ("settings", "q8"):
        s = {"Не предлагать сокращать": "Защита статей", LOCK: "Защита статей", GROUP: "Группы"}.get(s, s)
    if st in ("Защита статей", "Лимиты", "Группы"):
        s = s.removeprefix("🔒 ")
    if st != "hist_period":
        safe(s)
    if st in (
        "q0",
        "q2",
        "q3",
        "q5",
        "q6",
        "expense",
        "income",
        "save",
        "split",
        "limit",
        "editentry",
        "profile_balance",
        "profile_income",
        "profile_dates",
        "bills",
        "goal_cost",
        "dream_cost",
        "sub_price",
        "newsub",
        "editlist",
        "main",
    ) and s not in ACTION_STATES:
        s = normalize(s)
    if st in ("review", "preview"):
        field = "draft" if st == "review" else "pending"
        indices = unknown_rows(p[field])
        if s == CLARIFY and indices:
            p.update(
                refine_parent=st,
                refine_field=field,
                refine_idx=indices[0],
                state="refine_pick" if len(indices) > 1 else "refine",
            )
            return ""
        if (
            len(indices) == 1
            and s not in (OK, FIX, MANUAL, "Всё равно записать", CLARIFY)
            and s not in ACTION_STATES
            and not re.search(r"\d|^/", s)
        ):
            return refine_row(p, indices[0], s, model, d)
    if st == "refine_pick":
        check(
            s.isdecimal() and int(s) - 1 in unknown_rows(p[p["refine_field"]]),
            "Нажми номер нужной строки.",
        )
        p.update(refine_idx=int(s) - 1, state="refine")
        return ""
    if st == "refine":
        enter(p, p["refine_parent"])
        return refine_row(p, p["refine_idx"], s, model, d)
    if st == "q0":
        p["draft"] = personalize(p, parse(s, model))
        enter(p, "review")
    elif st == "review":
        check(s in (OK, FIX), "Выбери действие.")
        if s == FIX:
            enter(p, "fix")
        else:
            remember(p, p["draft"])
            p["limits"] = aggregate(r for r in p["draft"] if r["cat"] != VEHICLE)
            enter(p, "q1")
    elif st == "fix":
        check(s in (EDIT, RESET), "Выбери действие.")
        if s == RESET:
            p["draft"] = []
            p["limits"] = {}
            enter(p, "q0")
        else:
            enter(p, "editlist")
    elif st in ("editlist", "preview") and s == MANUAL:
        p["field"] = "draft" if st == "editlist" else "pending"
        enter(p, "chooseLine")
    elif st == "chooseLine":
        p["idx"] = num(s, p[p["field"]])
        enter(p, "chooseCat")
    elif st == "chooseCat":
        check(s in CATS, "Выбери категорию.")
        p[p["field"]][p["idx"]].update(cat=s, manual=True)
        if p["field"] == "pending":
            p["dupe"] = duplicates(p, p["pending"], d)
        enter(p, "review" if p["field"] == "draft" else "preview")
    elif st == "editlist":
        p["draft"] = editlist(p["draft"], s, model, p)
        enter(p, "review")
    elif st == "q1":
        if s == CONT:
            check(p["src"], "Выбери хотя бы один источник.")
            enter(p, "q2")
        elif s == SOURCES[-1]:
            enter(p, "custom")
        elif s in p["src"]:
            p["src"].remove(s)
        elif s in SOURCES:
            p["src"].append(s)
        else:
            raise InputError("Выбери кнопку.")
    elif st == "custom":
        check(len(s) < 50 and len(p["src"]) < 8, "Сократи название источника.")
        if s not in p["src"]:
            p["src"].append(s)
        enter(p, "q1")
    elif st in ("q2", "q3", "q4", "q5", "q6", "q7"):
        k = st[1:]
        if s == "Свой вариант":
            return "Введи ответ сообщением."
        if s == "Оставить" and k in p["answers"]:
            s = p["answers"][k]
        if k == "2":
            p["income"] = amount(s)
        if k == "3":
            p["schedule"] = schedule(s, p["income"])
        if k == "4":
            check(len(s) < 80, "Напиши кратко, без адреса.")
        if k == "5":
            p["opening"] = amount(s, True)
        if k == "6":
            p["bills"] = aggregate(bill_input(s, model))
        if k == "7":
            p["goals"] = (
                []
                if s.lower() in (SKIP.lower(), "нет", "пока нет")
                else [dict(goal(s, d), id=uid())]
            )
        p["answers"][k] = s
        enter(p, "q" + str(int(k) + 1))
        if k == "7":
            review_plan(p, d)
    elif st == "q8" or st == "settings":
        if s in ("Группы", "Лимиты") or (st == "settings" and s == "Защита статей"):
            enter(p, s)
        elif st == "q8":
            check(s == OK, "Подтверди план или измени его.")
            # Старые анкеты могли остановиться на плане до появления уточнений.
            if not p.get("frequency_checked"):
                review_plan(p, d)
                if p["state"] == "frequency":
                    return ""
            p["start"] = month(d)
            p["last"] = d.isoformat()
            enter(p, "main")
            return (
                "✅ План сохранён. Свободно "
                + rub(stats(p, d)["free"])
                + ".\nНовичок? Нажми «❓ Как пользоваться», чтобы познакомиться с меню. Подписки с датами добавь в разделе «Подписки»."
            )
        elif s.startswith("Уведомления"):
            if s.endswith(("🟢", "🔴")):
                p["notify"] = s.endswith("🔴")
            else:
                p["notify"] = not p["notify"]
            return "toggle"
        else:
            opts = {
                "Анкета": "profile",
                "Личные данные": "profile",
                PROFILE_DELETE: "wipe",
                "Удалить данные": "wipe",
                "Платежи": "bills",
            }
            check(s in opts, "Выбери действие.")
            enter(p, opts[s])
    elif st == "profile":
        opts = {
            "Источники дохода": "src",
            "Доход и даты": "income",
            "Жильё": "home",
            "Сверить остаток": "balance",
        }
        opts["Расходы за месяц"] = opts["Расходы прошлого месяца"] = "previous"
        check(s in opts, "Выбери поле.")
        enter(p, "profile_" + opts[s])
    elif st.startswith("profile_"):
        check(len(s) <= 180, "Сократи ответ.")
        if st == "profile_src":
            p["src"] = [s]
        if st == "profile_home":
            p["answers"]["4"] = s
        if st == "profile_income":
            p["tmp"] = amount(s)
            enter(p, "profile_dates")
            return ""
        if st == "profile_dates":
            p["schedule"] = schedule(s, p["tmp"])
            p["income"] = p.pop("tmp")
            p["answers"].update({"2": rub(p["income"]), "3": s})
        if st == "profile_upcoming":
            p["upcoming"] = parse_upcoming(s, d, model)
            if not p["schedule"]:
                p["income"] = explicit_monthly_income(p["upcoming"])
        if st == "profile_previous":
            p["previous_expenses"] = onboarding_bills(s)
        if st == "profile_balance":
            old, new = stats(p, d)["cash"], amount(s, True)
            p["opening"] += new - old
            enter(p, "profile")
            return f"Остаток изменён: {rub(old)} → {rub(new)}"
        enter(p, "profile")
        return "Анкета обновлена."
    elif st == "bills":
        bills = aggregate(bill_input(s, model))
        spent = stats(p, d)["spent"]
        p["bills"] = {c: n + spent[c] for c, n in bills.items()}
        if "first_bills" in p:
            p["first_bills"] = []
        p["start"] = month(d)
        enter(p, "settings")
        return "Платежи обновлены. Резерв — " + rub(stats(p, d)["reserve"]) + "."
    elif st == "wipe":
        check(s == "Да, удалить всё", "Для отмены нажми «Меню».")
        p.clear()
        p.update(default())
        return "Локальные данные удалены."
    elif st in ("Группы", "Лимиты", "Защита статей"):
        check(
            s in CATS and s != "Покупки",
            "Выбери обычную категорию. Лимит «Покупки» создаётся отдельно.",
        )
        p["cat"] = s
        if st == "Защита статей":
            if s in p["locked"]:
                p["locked"].remove(s)
            else:
                p["locked"].append(s)
            return "Защита включена." if s in p["locked"] else "Защита снята."
        else:
            enter(p, "group" if st == "Группы" else "limit")
    elif st in ("limit", "group"):
        if st == "limit":
            p["limits"][p["cat"]] = amount(s, True)
            p["changes"].get(month(d), {}).pop(p["cat"], None)
        else:
            check(s in GROUPS[1:], "Выбери группу.")
            p["groups"][p["cat"]] = GROUPS.index(s)
        enter(p, "settings" if "start" in p else "q8")
        return "Сохранено."
    elif st == "budget" and s == CATEGORIES:
        enter(p, "categories")
    elif st == "budget" and s in (RESERVE, "Детали резерва"):
        enter(p, "reserve")
    elif st == "budget" and s in (DAILY, "На повседневные расходы"):
        a = stats(p, d)
        check(a["daily"] is not None, "Сначала уточни дату поступления и обязательные платежи.")
        check(a["extra"], "Нет свободных разовых поступлений.")
        enter(p, "daily")
    elif st in ("daily", "daily_confirm"):
        a = stats(p, d)
        check(a["daily"] is not None, "Сначала уточни дату поступления и обязательные платежи.")
        n = amount(s) if st == "daily" else p["daily_n"]
        check(n <= a["extra"], "Доступно из разовых денег " + rub(a["extra"]) + ".")
        if st == "daily":
            p.update(state="daily_confirm", daily_n=n, daily_date=d.isoformat())
        else:
            check(s == OK and p["daily_date"] == d.isoformat(), "Вернись назад и проверь сумму.")
            record(p, d, "daily", "На повседневные расходы", n, reserve=a["reserve"])
            enter(p, "main")
            return f"На повседневные расходы до {a['payday']:%d.%m} выделено {rub(n)}.\nТеперь доступно {rub(stats(p, d)['daily'])} в день."
    elif st in ("main", "expense"):
        p["from_offer"] = False
        check(
            not re.search(r"\b(перев[её]л|подарили|зарплата|доход|получил[аи]?)\b", s.lower()),
            "Для дохода напиши в меню «получил 15к». Переводы между своими счетами не записывай.",
        )
        check(
            not re.search(r"вчера|позавчера|завтра", s.lower()),
            "Записи сохраняются сегодняшней датой. Для сверки используй настройки.",
        )
        data = personalize(p, parse(s, model))
        p["dupe"] = duplicates(p, data, d)
        p["pending"] = data
        enter(p, "preview")
    elif st == "preview":
        if s == FIX:
            enter(p, "expense")
            return "Напиши исправленный список целиком."
        check(s == ("Всё равно записать" if p["dupe"] else OK), "Подтверди список или отмени ввод.")
        remember(p, p["pending"])
        for r in p["pending"]:
            r.pop("manual", None)
            sub = next(
                (
                    x
                    for x in p["subs"]
                    if r["cat"] == "Подписки"
                    and service_key(x["name"]) == service_key(r["name"])
                    and x["n"] == r["n"]
                ),
                None,
            )
            if sub:
                check(not paid(p, d, sub), "Эта подписка уже оплачена. Проверь историю.")
                r["cat"] = "Подписки"
                r["sub"] = sub["id"]
                if sub.get("date"):
                    r["cycle_date"] = (plan_date(sub,d) if sub.get("interval") else due(d, sub["day"])).isoformat()
            if p.get("from_offer"):
                r["from_extra"] = True
            record(p, d, "out", **r)
        enter(p, "main")
        data = p.pop("pending")
        p["from_offer"] = False
        message = "✅ Записал. "
        if len(data) == 1:
            r = data[0]
            message += display_name(r["name"]) + " — " + rub(r["n"]) + "."
            rest = remaining(p, d)
            if r["cat"] in rest:
                left = rest[r["cat"]]
                message += f"\n{r['cat']} · " + (
                    f"лимит превышен на {rub(-left)}." if left < 0 else f"осталось {rub(left)}."
                )
        else:
            message += f"Покупок — {len(data)}, всего {rub(total(data))}."
            rest = remaining(p, d)
            for c in dict.fromkeys(item["cat"] for item in data):
                if rest.get(c, 0) < 0:
                    message += f"\n{c} · лимит превышен на {rub(-rest[c])}."
        if any(r["cat"] == "Подписки" for r in data) and suggestions(p):
            message += "\nДобавить график можно в «Подписки» → «Из расходов»."
        return message
    elif st == "income":
        check(not re.search(r"\b(?:не|нет|если|хочу|планирую)\b|\?", s, re.I) and not EXPECTED.search(s.casefold()), "Укажи только уже полученные деньги.")
        cadence = FREQUENCY.search(s.casefold())
        original = s
        if cadence:
            s = INCOME_DATE.sub("", FREQUENCY.sub("", s.casefold()))
        received, s = receipt_date(s, d)
        p["received_on"] = received.isoformat()
        s = normalize(s)
        if re.fullmatch(r"(?:я\s+)?(?:получил[а]?|начислили|выплатили)\s+ст[еи]п(?:ух[ау]|енди[яю]|[ау])", s, re.I):
            p["income_source"] = "Стипендия"
            return "Сколько составила стипендия?"
        p["sum"] = amount(s)
        m = amounts(s)[0]
        tail = s[m.end():].strip(" .!,")
        if re.fullmatch(r"[а-яёa-z]+", tail, re.I) and not re.fullmatch(
            r"зарплат[ау]|зп|ст[ие]п(?:ух)?[ау]|стипенди[яю]|подарок|преми[яю]|разово|регулярно|наличными|долг|рубл\w*|возврат|пособие|подработка", tail, re.I
        ):
            raise InputError(f"Что означает «{tail}»? Укажи источник перед суммой в рублях.")
        p["label"] = (s[: m.start()] + s[m.end() :]).strip(" .,").removesuffix(" за")[
            :60
        ] or "Поступление"
        source = p.pop("income_source", None)
        if source and p["label"] == "Поступление":
            p["label"] = source
        label = " ".join(p["label"].split())
        p["label"] = label if refund or TRANSFER.search(label.casefold()) or "начисл" in label.casefold() else label_for(model, label)
        if re.fullmatch(r"(?:(?:мне|я|получил[а]?|пришла|начислили)\s+)*(?:ст[ие]п(?:ух)?[ау]|стипенди[яю])", label, re.I):
            p["label"] = "Стипендия"
        elif re.fullmatch(r"(?:получил[а]?\s+)?(?:зп|зарплат[ау])", label, re.I):
            p["label"] = "Зарплата"
        elif re.fullmatch(r"(?:(?:я|мне|получил[а]?|начислили|выплатили)\s+)*(?:премию|премия|премиу)", label, re.I):
            p["label"] = "Премия"
        p.update(is_extra=None, receipt_plan=None, cycle=None, links=[], next_receipt=None)
        if re.search(r"\b(?:разово|разовое|однократно)\b", original, re.I):
            p["is_extra"] = True
        p["dupe"] = any(
            r["date"] == p["received_on"]
            and r["kind"] == "in"
            and r["n"] == p["sum"]
            and label_key(r["name"]) == label_key(p["label"])
            for r in p["log"]
        )
        p.update(add_income=True, state="inchoice", shares={}, share_keys=[])
        if cadence:
            p.update(state="income_cycle", is_extra=False)
            received = date.fromisoformat(p["received_on"])
            p["links"] = [dict(e, date=when.isoformat(), linked=True, index=i, source=copy.deepcopy(e))
                          for when, i, e in future_rows(p, received)
                          if (e.get("monthly_day") or e.get("interval")) and e["n"] == p["sum"]]
            if p["links"]:
                p["cycle"] = cycle_of(original)
                return ""
            return set_cycle(p, original, d)
    elif st == "suggest_confirm":
        proposed = suggested_plan(p, d)
        if s in (ONLY_GOALS, "Без мечтаний") or p.get("only_goals"):
            active = {g["id"] for g in p["goals"] if not g.get("dream")}
            proposed = {k: v for k, v in proposed.items() if k in active}
        if s in (ONLY_GOALS, "Без мечтаний"):
            if not proposed:
                enter(p, "inchoice")
                return "Можно оставить поступление в бюджете."
            p.update(planned=proposed, only_goals=True)
            return ""
        check(s == OK and p["planned"] == proposed, "Вернись и проверь распределение.")
        p["shares"] = p["planned"]
        for g in p["goals"]:
            if g["id"] in p["planned"]:
                g["dream"] = False
        return income(p, d)
    elif st == "inchoice":
        if s == "Сменить тип дохода":
            s = CHOOSE_REGULAR if p["is_extra"] else CHOOSE_EXTRA
        if s in (CHOOSE_EXTRA, CHOOSE_REGULAR, "Обычный доход"):
            p.update(is_extra=s == CHOOSE_EXTRA, cycle=None, receipt_plan=None)
            received = date.fromisoformat(p.get("received_on", d.isoformat()))
            p["links"] = [
                dict(e, date=when.isoformat(), linked=True, index=i, source=copy.deepcopy(e))
                for when, i, e in future_rows(p, received)
                if bool(e.get("monthly_day") or e.get("interval")) != p["is_extra"]
                and (e["n"] == p["sum"] or e["n"] is None and when == received)
            ]
            if not p["is_extra"]:
                from money import legacy_dates
                p["links"] += [dict(date=when.isoformat(), monthly_day=day, n=n, linked=True, legacy=i)
                               for i, day, n, when in legacy_dates(p, received) if n in (None, p["sum"])]
            if p["links"] or not p["is_extra"]:
                enter(p, "income_cycle")
            return ""
        check(p["is_extra"] is not None and (p["is_extra"] or p.get("receipt_plan") or "receipt_plan" not in p), "Укажи тип и график перед распределением.")
        if s == PICK_PLAN:
            p["only_goals"] = False
            p["planned"] = suggested_plan(p, d)
            check(p["planned"], "Нет готового варианта.")
            enter(p, "suggest_confirm")
            return ""
        if s in (CASH, "В бюджет"):
            return income(p, d)
        check(
            goal_ids(p) and s in (FULL, PART, "На цель", "Разделить"),
            "Выбери действие.",
        )
        p["portion"] = p["sum"]
        p["splitting"] = s in (PART, "Разделить")
        enter(p, "split" if p["splitting"] else "pickgoal")
    elif st == "split":
        p["portion"] = contribution(s, p["sum"] - sum(p["shares"].values()))
        enter(p, "pickgoal")
    elif st == "split_more":
        if s == "Завершить распределение":
            return income(p, d)
        check(s == "Ещё на цель" and sum(p["shares"].values()) < p["sum"], "Заверши распределение.")
        enter(p, "split")
    elif st == "goals":
        p.update(add_income=False, via_card=False, shares={}, goal_mode="add")
        if s == "Распределить":
            data = allocation(p, d, fundable(p, d))
            check(data, "Нет доступной суммы или активных целей.")
            p.update(state="allocate", alloc=data)
        elif s in ("Новая цель", SAVE):
            check(s != SAVE or p["goals"], "Добавь цель.")
            enter(p, "newgoal" if s == "Новая цель" else "pickgoal")
        elif s == DREAMS:
            enter(p, "dreams")
        elif s == DONE:
            p.update(state="done", done_page=0)
        elif s.isdecimal():
            active = goal_ids(p)
            p.update(gi=active[num(s, active)], state="goal_card")
        else:
            enter(p, "newgoal")
            return handle(p, s, d, model)
    elif st == "done":
        data = achieved(p)
        if s in ("← Предыдущие", "Следующие →"):
            offset = p["done_page"] + (8 if s == "Следующие →" else -8)
            check(0 <= offset < len(data), "Выбери страницу.")
            p["done_page"] = offset
        else:
            page = data[p["done_page"] : p["done_page"] + 8]
            p.update(gi=page[num(s, page)], state="done_card")
    elif st == "done_card":
        check(s == "Удалить из достижений", "Выбери действие.")
        enter(p, "drop_done")
    elif st == "drop_done":
        check(
            s == "Да, удалить" and p["gi"] in achieved(p), "Подтверди удаление или вернись назад."
        )
        p["goals"].pop(p["gi"])
        p.update(done_page=0, state="done" if achieved(p) else "goals")
        return "Цель удалена из достижений. Все взносы сохранены."
    elif st == "allocate":
        check(s == OK and p["alloc"] == allocation(p, d, fundable(p, d)), "Проверь план заново.")
        p["shares"] = p["alloc"]
        return income(p, d)
    elif st == "dreams":
        if s == ADD_DREAM:
            enter(p, "dream_new")
        elif not s.isdecimal():
            enter(p, "dream_new")
            return handle(p, s, d, model)
        else:
            options = goal_ids(p, True)
            p.update(gi=options[num(s, options)], state="goal_card")
    elif st == "dream_new":
        if re.search(r"\s+за\s+|\s+\d+(?:[.,]\d+)?\s*(?:к|k|тыс\.?|₽|рублей|руб)\s*$", s, re.I):
            dream(p, *purchase(s))
        else:
            dream(p, s)
    elif st == "dream_move":
        g = p["goals"][p["gi"]]
        check(s in ("Оставить на мечте", "Вернуть в бюджет"), "Выбери действие.")
        if s == "Вернуть в бюджет":
            record(p, d, "release", g["name"], accrued(p, g), goal=g["id"])
        g.update(dream=True, end=None)
        enter(p, "dreams")
    elif st == "dream_cost":
        p.update(activate_price=amount(s), state="activate")
    elif st == "activate":
        check(s in PRIORITIES, "Выбери приоритет.")
        p["goals"][p["gi"]].update(dream=False, n=p["activate_price"], priority=PRIORITIES.index(s))
        enter(p, "goals")
    elif st == "goal_card":
        g = p["goals"][p["gi"]]
        if s == SAVE and not g.get("dream"):
            p.update(state="save", via_card=True)
        elif (
            not g.get("dream")
            and re.fullmatch(r"[\d\s.,₽а-яёa-z]+", s, re.I)
            and re.match(r"\d", s)
        ):
            n = amount(s)
            check(
                n <= min(stats(p, d)["free"], g["n"] - accrued(p, g)),
                "Проверь свободный остаток и сумму цели.",
            )
            p.update(state="save_confirm", save_n=n, add_income=False)
        elif s == "В мечты":
            if accrued(p, g):
                enter(p, "dream_move")
            else:
                g.update(dream=True, end=None)
                enter(p, "goals")
        elif s == "Начать копить" and g.get("dream"):
            check(len(goal_ids(p)) < 8, "До восьми активных целей.")
            p.update(activate_price=g["n"], state="activate" if g["n"] else "dream_cost")
        elif s == "Приоритет":
            enter(p, "priority")
        elif s in ("Изменить цель", "Изменить мечту"):
            enter(p, "edit_goal")
        elif s in ("Удалить цель", "Удалить мечту"):
            check(
                not accrued(p, g),
                "Есть накопления. Чтобы сохранить историю, перенеси цель в мечты или исправь взносы в истории.",
            )
            enter(p, "remove_goal")
        else:
            raise InputError("Выбери действие.")
    elif st == "remove_goal":
        check(s == "Да, удалить", "Подтверди удаление.")
        old = p["goals"].pop(p["gi"])
        enter(p, "dreams" if old.get("dream") else "goals")
    elif st == "priority":
        check(s in PRIORITIES, "Выбери приоритет.")
        p["goals"][p["gi"]]["priority"] = PRIORITIES.index(s)
        enter(p, "goals")
    elif st == "edit_goal":
        opts = {
            "Название": "goal_title",
            "Стоимость": "goal_cost",
            "Срок": "goal_end",
            "Приоритет": "priority",
        }
        check(s in opts, "Выбери поле.")
        p.update(state=opts[s], goal_mode="edit")
    elif st in ("goal_title", "goal_cost", "goal_end"):
        editing = p["goal_mode"] == "edit"
        if st == "goal_title":
            check(
                len(s) <= 60 and re.search("[а-яёa-z]", s, re.I), "Напиши название до 60 символов."
            )
            p["goal_draft"] = {"name": s}
            enter(p, "goal_cost")
        elif st == "goal_cost":
            if editing:
                p["goal_draft"] = {}
            n = amount(s)
            check(not editing or n >= accrued(p, p["goals"][p["gi"]]), "Уже отложено больше.")
            p["goal_draft"]["n"] = n
            enter(p, "goal_end")
        else:
            if editing:
                p["goal_draft"] = {}
            end = None
            if s.casefold() != "без срока":
                rest, end = split_deadline(s, d)
                check(not rest and end, "Напиши только срок.")
            p["goal_draft"]["end"] = end
            if not editing:
                g = dict(p["goal_draft"], id=uid())
                if p["goal_mode"] == "first":
                    p["goals"] = [g]
                    p["answers"]["7"] = (
                        g["name"]
                        + " за "
                        + rub(g["n"])
                        + (" " + date.fromisoformat(end).strftime("%d.%m.%Y") if end else "")
                    )
                    review_plan(p, d)
                else:
                    check(len(goal_ids(p)) < 8, "До восьми целей.")
                    p["goals"].append(g)
                    enter(p, "goals")
        if editing:
            if "name" in p["goal_draft"] and p["goal_draft"]["name"] != p["goals"][p["gi"]]["name"]:
                p["goals"][p["gi"]].pop("full_name", None)
            p["goals"][p["gi"]].update(p["goal_draft"])
            enter(p, "goal_card")
    elif st == "newgoal":
        check(len(goal_ids(p)) < 8, "До восьми целей.")
        period = re.search(r"\b(?:к|до|в|на)\s+(январ|феврал|март|апрел|ма[йяею]|июн|июл|август|сентябр|октябр|ноябр|декабр)\w*\b(?:\s+(20\d\d)\b)?", s, re.I)
        if period:
            mo = next(i for i, prefix in enumerate("январ феврал март апрел ма июн июл август сентябр октябр ноябр декабр".split(), 1) if period[1].lower().startswith(prefix))
            year = int(period[2] or d.year + (mo <= d.month))
            body = (s[:period.start()] + " " + s[period.end():]).strip()
            draft = goal(body, d)
            draft["full_name"] = draft["name"] + " " + period[0]
            p.update(state="goal_when", goal_draft=draft, deadline_month=f"{mo:02}.{year}")
            return ""
        p["goals"].append(dict(goal(s, d), id=uid()))
        enter(p, "goals")
    elif st == "purchase_name":
        check(len(s) <= 40 and re.search(r"[а-яёa-z]", s, re.I), "Напиши название до 40 символов.")
        p["purchase_name"] = s
        p["entered_name"] = True
        enter(p, "purchase_deadline")
    elif st == "purchase_deadline":
        if s == "Изменить название":
            enter(p, "purchase_name")
            return ""
        end = None
        if s.casefold() != "без срока":
            rest, end = split_deadline(s, d)
            check(not rest and end, "Нужен только срок или кнопка «Без срока».")
        check(len(goal_ids(p)) < 8, "До восьми целей.")
        p["goals"].append(dict(name=p["purchase_name"], n=p["price"], end=end, id=uid()))
        enter(p, "goals")
        return "Цель добавлена. Деньги не списаны."
    elif st == "pickgoal":
        opts = goal_ids(p)
        p["gi"] = opts[num(s, opts)]
        if p["add_income"]:
            g = p["goals"][p["gi"]]
            if p.get("splitting") and len(opts) > 1:
                check(g["id"] not in p["shares"], "Эту цель уже выбрали.")
                check(
                    p["portion"] <= g["n"] - accrued(p, g),
                    "Слишком много для цели. Вернись назад и выбери меньшую сумму.",
                )
                p["shares"][g["id"]] = p["portion"]
                p["share_keys"].append(g["id"])
                enter(p, "split_more")
                return ""
            return income(p, d, g, p["portion"])
        enter(p, "save")
    elif st in ("save", "save_confirm"):
        check(st == "save" or s == OK, "Подтверди взнос или вернись назад.")
        n = amount(s) if st == "save" else p["save_n"]
        check(n <= stats(p, d)["free"], "Недостаточно свободных денег.")
        return income(p, d, p["goals"][p["gi"]], n)
    elif st in ("subs", "picksub"):
        p.setdefault("subpage", 0)
        if s in ("← Предыдущие", "Следующие →"):
            page = p["subpage"] + (8 if s == "Следующие →" else -8)
            check(0 <= page < len(p["subs"]), "Выбери страницу.")
            p["subpage"] = page
        elif s == "Добавить подписку":
            enter(p, "newsub")
        elif s == "Из расходов" and suggestions(p):
            p.update(state="suggest_sub", suggest_page=0)
        elif s in ("Оплачено", "Убрать подписку") and p["subs"]:
            p.update(state="picksub", subaction=s)
        else:
            p["si"] = num(s, p["subs"])
            enter(p, "sub_card")
            if st == "picksub":
                return handle(p, p["subaction"], d, model)
    elif st == "suggest_sub":
        page = p["suggest_page"]
        if s in ("Предыдущие", "Следующие"):
            target = page + (8 if s == "Следующие" else -8)
            check(0 <= target < len(suggestions(p)), "Выбери страницу.")
            p["suggest_page"] = target
        else:
            data = suggestions(p)[page : page + 8]
            r = data[num(s, data)]
            p["newsub"] = dict(name=service_title(r["name"]) or r["name"], n=r["n"], id=uid())
            enter(p, "subday")
    elif st == "subday":
        s = word_dates(s).removesuffix("-го")
        check(s.isdigit() and 1 <= int(s) <= 31, "День от 1 до 31.")
        p["newsub"]["day"] = int(s)
        p.update(sub_origin="subday", state="subwhen")
    elif st == "newsub":
        parts = [x.strip() for x in s.split(";")]
        if len(parts) == 3:
            parts[2] = word_dates(parts[2]).removesuffix("-го")
        check(len(parts) == 3 and 0 < len(parts[0]) <= 36, "Формат «Иви; 299; 20».")
        check(
            parts[2].isdecimal() and 1 <= int(parts[2]) <= 31,
            "Укажи день списания от 1 до 31. В коротком месяце возьму последний день.",
        )
        issue = subscription_conflict(p["subs"], parts[0])
        check(not issue, issue)
        p["newsub"] = dict(
            name=service_title(parts[0]) or parts[0],
            n=amount(parts[1]),
            day=int(parts[2]),
            id=uid(),
        )
        p.update(sub_origin="newsub", state="subwhen")
    elif st == "subwhen":
        check(s in ("В этом месяце", "Со следующего"), "Выбери месяц.")
        sub = p.pop("newsub")
        issue = subscription_conflict(p["subs"], sub["name"])
        check(not issue, issue)
        sub["from"] = month(d if s == "В этом месяце" else next_month(d))
        hit = matches(p, d, sub)
        p["subs"].append(sub)
        p.update(state="subs", subpage=(len(p["subs"]) - 1) // 8 * 8)
        if hit:
            hit["sub"] = sub["id"]
            note = (
                " Расписание начнётся " + due(next_month(d), sub["day"]).strftime("%d.%m.%y") + "."
                if sub["from"] > month(d)
                else ""
            )
            return (
                f"✓ {sub['name']} — нашёл оплату {rub(hit['n'])} от {date.fromisoformat(hit['date']):%d.%m}. Повторного расхода нет."
                + note
            )
    elif st in ("sub_card", "sub_early", "sub_edit", "sub_remove", "sub_price", "sub_date"):
        sub = p["subs"][p["si"]]
        if st == "sub_card":
            if s == "Убрать подписку":
                enter(p, "sub_remove")
            elif s == "Изменить подписку":
                enter(p, "sub_edit")
            else:
                check(s == "Оплачено", "Выбери действие.")
                if paid(p, d, sub):
                    return "Уже учтено в этом месяце. Повторного списания нет."
                if sub["from"] > month(d):
                    enter(p, "sub_early")
                else:
                    return settle(p, d, sub)
        elif st == "sub_early":
            check(s == "Да, учесть", "Подтверди или вернись назад.")
            sub["from"] = month(d)
            return settle(p, d, sub, early=True)
        elif st == "sub_remove":
            check(s == "Да, убрать", "Подтверди удаление.")
            p["subs"].pop(p["si"])
            p.update(state="subs", subpage=0)
        elif st == "sub_edit":
            check(s in ("Цена", "День списания"), "Выбери поле.")
            enter(p, "sub_price" if s == "Цена" else "sub_date")
        else:
            if st == "sub_price":
                sub["n"] = amount(s)
            else:
                s = word_dates(s).removesuffix("-го")
                check(s.isdigit() and 1 <= int(s) <= 31, "День от 1 до 31.")
                sub["day"] = int(s)
                if sub.get("interval"):
                    sub["date"] = nextday(d, int(s)).isoformat()
                    sub["from"] = sub["date"][:7]
            enter(p, "sub_card")
            return "Расписание обновлено. Прошлые суммы сохранены."
    elif st == "buy" or (
        st == "offer"
        and s
        not in (
            ADD_DREAM,
            "Записать покупку",
            "Начать копить",
            "Другой вариант",
            "Перераспределить",
        )
    ):
        p["purchase_name"], p["price"] = purchase(s)
        check(len(p["purchase_name"]) <= 40, "Сократи название покупки до 40 символов.")
        p["entered_name"] = False
        p["reverse"] = False
        enter(p, "offer")
    elif st == "offer":
        if s == ADD_DREAM and p.get("purchase_name"):
            dream(p, p["purchase_name"], p["price"])
            return "Мечта сохранена."
        if s == "Записать покупку":
            check(any(s in row for row in offer(p, d)[1]), "Проверь бюджет ещё раз.")
            name = p.get("purchase_name") or "Покупка"
            cat = known_category(name) or "Покупки"
            if label_key(name) in ("самокат", "электросамокат", "авто", "машина", "автомобиль"):
                cat = VEHICLE
            data = [dict(name=name, n=p["price"], cat=cat)]
            p.update(state="preview", from_offer=True, pending=data, dupe=duplicates(p, data, d))
            return ""
        if s == "Начать копить":
            check(len(goal_ids(p)) < 8, "До восьми целей.")
            enter(p, "purchase_deadline" if p.get("purchase_name") else "purchase_name")
            return ""
        if s == "Другой вариант":
            p["reverse"] = not p["reverse"]
            return ""
        check(
            s == "Перераспределить" and s in offer(p, d)[1][0],
            "Сейчас перераспределение недоступно.",
        )
        take, _ = cuts(p, d, p["price"], p["reverse"])
        cap = limits(p, d)
        updates = p["changes"].setdefault(month(d), {})
        for c, n in take.items():
            updates[c] = cap[c] - n
        updates["Покупки"] = cap.get("Покупки", 0) + p["price"]
        enter(p, "main")
        return "Лимит перенесён без списания. При записи выбери «Покупки»."
    elif st in ("hist", "filters", "hist_search", "hist_period"):
        history_action(p, s)
    elif st == "entry":
        r = p["log"][p["idx"]]
        check(
            r["kind"] != "daily" or s == "Удалить запись",
            "Это изменение дневного ориентира. Его можно отменить удалением записи.",
        )
        if s == RENAME:
            enter(p, "rename")
            return ""
        check(r["kind"] != "release", "Для возврата доступно только изменение названия.")
        if s == MANUAL and r["kind"] == "out" and not r.get("sub"):
            enter(p, "history_category")
            return ""
        check(s in ("Новая сумма", "Удалить запись"), "Выбери действие.")
        enter(p, "editentry" if s == "Новая сумма" else "delentry")
    elif st == "rename":
        check(len(s) <= 60, "До 60 символов.")
        r = p["log"][p["idx"]]
        r["name"] = s
        enter(p, "entry")
        return "Название сохранено."
    elif st == "history_category":
        r = p["log"][p["idx"]]
        check(s in CATS and r["kind"] == "out" and not r.get("sub"), "Выбери категорию.")
        r["cat"] = s
        enter(p, "main")
        return f"{display_name(r['name'])} → {s} · {rub(r['n'])}"
    elif st in ("editentry", "delentry"):
        r = p["log"][p["idx"]]
        affected = {a["goal"] for a in p["log"] if a["op"] == r["op"] and "goal" in a}
        check(
            not any(
                z["kind"] == "release" and z["goal"] in affected and z["op"] > r["op"]
                for z in p["log"]
            ),
            "Этот взнос уже возвращён в бюджет.",
        )
        if st == "editentry":
            n = amount(s)
            if r["kind"] == "in":
                check(
                    n
                    >= sum(x["n"] for x in p["log"] if x["op"] == r["op"] and x["kind"] == "save"),
                    "Сумма меньше связанных взносов.",
                )
            if r["kind"] == "save":
                g = next((g for g in p["goals"] if g["id"] == r["goal"]), None)
                check(g is not None, "Цель удалена. Изменить размер старого взноса нельзя.")
                other = accrued(p, g) - r["n"]
                check(
                    n <= g["n"] - other and n - r["n"] <= stats(p, d)["free"],
                    "Слишком большой взнос.",
                )
            old = r["n"]
            r["n"] = n
        else:
            check(s == "Да, удалить", "Подтверди удаление.")
            p["log"].pop(p["idx"])
            if "link" in r:
                p["log"] = [x for x in p["log"] if x.get("link") != r["link"]]
        enter(p, "main")
        return f"{display_name(r['name'])} — {rub(old)} → {rub(n)}" if st == "editentry" else "Запись удалена."
    else:
        raise InputError("Выбери действие кнопкой.")
    return ""


def reminder(p, d):
    if not p.get("notify") or not p.get("start") or p.get("sent") == d.isoformat():
        return ""
    a = stats(p, d)
    lines = []
    tomorrow = d + timedelta(days=1)
    for sub in p["subs"]:
        if (
            (plan_date(sub, tomorrow) if sub.get("interval") else due(tomorrow, sub["day"])) == tomorrow
            and sub["from"] <= month(tomorrow)
            and not paid(p, tomorrow, sub)
        ):
            lines.append("Завтра • " + sub["name"] + " " + rub(sub["n"]))
    if a["reserve_known"] and a["free"] <= 0:
        lines.append("Свободный остаток исчерпан. Проверь резерв платежей.")
    if (d - date.fromisoformat(p["last"])).days >= 3:
        lines.append(
            "Три дня без записей. Обнови расходы или нажми /nothing, если ничего не тратил."
        )
    return "\n".join(lines)


class BotDB:
    """Атомарная запись состояния. Один сериализованный обработчик."""

    def __init__(self, path=":memory:", model=None):
        import sqlite3
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.execute("PRAGMA secure_delete=ON")
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY, data TEXT, last_id INTEGER)"
        )
        self.model = model or attach(Classifier())

    def load(self, user):
        row = self.db.execute("SELECT data,last_id FROM users WHERE id=?", (user,)).fetchone()
        return (json.loads(row[0]), row[1]) if row else (default(), 0)

    def save(self, user, p, mid):
        with self.db:
            self.db.execute(
                "INSERT OR REPLACE INTO users VALUES(?,?,?)",
                (user, json.dumps(p, ensure_ascii=False), mid),
            )

    def erase(self, user):
        with self.db:
            self.db.execute("DELETE FROM users WHERE id=?", (user,))

    def reply(self, user, s, d=None, mid=0):
        d = d or date.today()
        p, prev = self.load(user)
        if mid and mid <= prev:
            return None
        if "start" in p:
            ids(p)
            if p.get("undo") and (
                time.time() >= p.get("undo_until", 0)
                or not p.get("undo_button")
                or not 0 <= p.get("undo_steps", 2) < 2
            ):
                forget_undo(p)
            p.setdefault("subpage", 0)
            p.setdefault("is_extra", windfall(p.get("label", "")))
            p.setdefault("shares", {})
            p.setdefault("share_keys", [])
            if p["state"] == "hist":
                p.setdefault("filter", ALL)
        if p.get("clarify"):
            choices = p.pop("clarify")
            if s in choices:
                s = choices[s]
            elif s in (BACK, "Ввести вручную"):
                msg, keys = show(p, d, "Напиши сообщение заново с уточнением." if s != BACK else "")
                self.save(user, p, mid or prev)
                return msg, keys
        before = copy.deepcopy(p)
        if s == "/nothing" and "start" in p and p["state"] != "advisor":
            p["last"] = d.isoformat()
            info = "Отметил день без расходов."
        else:
            try:
                large = re.search(r"(?<![\d.,])(\d{4,5}|\d{1,2} \d{3})\s*(?:тыс(?:яч[аиу]?)?\.?|[кk]|к[ао]с[аы]р\w*)\b", s, re.I)
                if large and large[0].lower().endswith(" к") and re.match(
                    r"\s+(?:январ|феврал|март|апрел|ма[йяею]|июн|июл|август|сентябр|октябр|ноябр|декабр|\d{1,2}\.)", s[large.end():], re.I
                ):
                    large = None
                if large and len(s) <= 1000:
                    safe(s)
                    units = int(large[1].replace(" ", ""))
                    raise Ambiguous.amounts(s, large, (units, units * 1000))
                info = handle(p, s.strip(), d, self.model)
            except Ambiguous as e:
                p = before
                if not large and (p["state"] in INTRO or p["state"] in ("profile_upcoming", "profile_previous")):
                    info = str(e) + " Повтори ответ с суммой цифрами."
                else:
                    p["clarify"] = e.options
                    self.save(user, p, mid or prev)
                    return str(e), [list(e.options), ["Ввести вручную", BACK]]
            except InputError as e:
                p = before
                info = "⚠️ " + str(e)
            except Exception:
                p = before
                info = "⚠️ Не удалось обработать сообщение. Изменения отменены. /menu"
        if p["state"] != "advisor" and not isinstance(info, ChatReply):
            p.pop("z_context", None)
            p.pop("z_pending", None)
        if "start" in p:
            ids(p)
            if p.get("undo") and p["state"] != before["state"]:
                p["undo_steps"] += 1
                if p["undo_steps"] >= 2:
                    forget_undo(p)
            if (
                "start" in before
                and s != UNDO
                and s != before.get("undo_button")
                and s != "/nothing"
            ):
                if p["log"] != before["log"] or p["goals"] != before["goals"]:
                    update_achievements(before, p, d)
                fields = "log goals limits subs groups changes bills first_bills locked opening income answers src schedule upcoming start category_choices previous_expenses last".split()
                changed = {k: before.get(k, None if k == "upcoming" else {}) for k in fields if p.get(k) != before.get(k)}
                if changed:
                    p["undo"] = changed
                    p["undo_label"] = undo_description(before, p, changed)
                    p["undo_button"] = undo_button(before, p, changed)
                    p["undo_until"] = time.time() + UNDO_SECONDS
                    p["undo_steps"] = 0
                    if not info:
                        info = "✓ Сохранено."
        msg, buttons = show(p, d, info)
        if getattr(getattr(self.model, "qwen", None), "last_error", "") and p["state"] in (
            "review",
            "preview",
        ):
            msg += "\nQwen не ответил. Проверь категории, предложенные запасной моделью."
        if not self.model.ready and p["state"] in ("review", "preview"):
            msg += "\n⚠️ Модель отключена. Использован словарь. Проверь категории вручную."
        if info == "Локальные данные удалены.":
            short_title.cache_clear()
            if getattr(self.model, "qwen", None):
                self.model.qwen.cache.clear()
            self.erase(user)
        else:
            self.save(user, p, mid or prev)
        return msg, buttons

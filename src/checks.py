"""Воспроизводимые сценарии. Никаких сетевых вызовов и персональных данных."""

import asyncio, json, sys, tempfile
from pathlib import Path
from dialog import *
from operations import SEARCH
from money import stats, amount, schedule, nextday, parse
from services import SERVICES, service_title
from model import Classifier

DAY = date(2026, 12, 14)
BASIC = "продукты 6000, такси 3500, кино 2000, доставка 4500, общага 4900"
STEPS = [
    "/start",
    BASIC,
    OK,
    "Помогают родители",
    "Стипендия",
    CONT,
    "40к",
    "1 числа 25к, 31 числа 15к",
    "Общежитие",
    "16000",
    "нет",
    "наушники 18к к марту",
    OK,
]


class TestRun:
    def __init__(self):
        self.model = Classifier()
        assert self.model.ready, "Нужна установленная модель"
        self.db = BotDB(model=self.model)
        self.report = []
        self.events = []
        self.user = 0

    def start(self, setup=True):
        self.user += 1
        # Сохраняем проверку старых незавершённых анкет и зрелых профилей.
        self.db.save(self.user, dict(default(), state="q0"), 0)
        if setup:
            self.send(*STEPS)
            assert self.p()["state"] == "main"

    def send(self, *items, d=DAY):
        for item in items:
            self.msg, self.kb = self.db.reply(self.user, item, d)
            self.events.append([item, self.msg])
            assert "Не удалось обработать" not in self.msg, self.msg
        return self.msg

    def p(self):
        return self.db.load(self.user)[0]

    def ok(self, test, out):
        print(len(self.report) + 1, test, "OK")
        self.report.append(dict(scenario=test, result=out, passed=True, dialog=self.events))
        self.events = []

    def new_onboarding(self):
        def fresh():
            self.user += 1
            self.send("/start")
            assert self.p()["state"] == "intro_balance" and CONT not in str(self.kb)

        fresh()
        self.send("Можно ли указать 15 000?", "около 15к")
        assert self.p()["state"] == "intro_balance"
        self.send("у меня 15 000 рублей", "мне придёт 20 тысяч через неделю", BACK, BACK)
        assert self.p()["state"] == "intro_balance"
        self.send("на руках 15к", "мне придёт 20 тысяч через 10 дней и 5-го 5к")
        assert self.p()["state"] == "intro_bills"
        assert self.p()["upcoming"] == [
            dict(date="2026-12-24", n=2000000, monthly_day=None),
            dict(date="2027-01-05", n=500000, monthly_day=None),
        ]
        self.send("жильё пять косарей, связь 500")
        assert self.kb == MENU and self.p()["income"] is None and not self.p()["log"]
        assert all(term in self.msg for term in ("15 000 ₽", "5 500 ₽", "9 500 ₽", "950 ₽ в день", "Потратил 350 на обед"))
        self.send("обед 350", OK, "/start")
        assert self.p()["state"] == "main" and stats(self.p(), DAY)["cash"] == 1465000
        self.send("связь 500", OK)
        assert stats(self.p(), DAY)["reserve"] == 500000
        assert stats(self.p(), DAY + timedelta(days=25))["payday"] is None
        self.ok("Новая анкета и первый расход", "Три шага, назад, два поступления, резерв и ориентир")

        for answer, amounts_expected in (
            ("5 числа 50к и 25 50К", [5000000, 5000000]),
            ("5 числа 50к и 25 числа 50К", [5000000, 5000000]),
            ("5 числа 5тыс и 10 числа 10 тыс", [500000, 1000000]),
            ("5числа 5тыс, 10 числа 10 тыс", [500000, 1000000]),
        ):
            fresh()
            self.send("косарь", answer)
            assert self.p()["state"] == "intro_bills" and CONT not in str(self.kb)
            assert sorted(a["n"] for a in self.p()["upcoming"]) == amounts_expected
            assert len(self.p()["upcoming"]) == 2
            self.send("Нет")
            assert self.p()["state"] == "main"
        self.ok("Регрессии дат и денежных сокращений", "Все четыре примера приняты сразу")

        fresh()
        self.send("сОтКа", "32 числа 5к", "2026-02-30 5к", "завтра 5к или 10к")
        assert self.p()["state"] == "intro_income"
        self.send("завтра полтос")
        assert self.p()["state"] == "intro_income" and "полтос" in self.msg
        self.send("завтра 50 ₽", SKIP)
        p = self.p()
        assert p["opening"] == 10000 and p["first_bills"] is None
        assert p["upcoming"][0]["n"] == 5000 and stats(p, DAY)["daily"] is None
        self.send(BUD, BACK, "обед 30", OK)
        assert stats(self.p(), DAY)["cash"] == 7000
        fresh()
        self.send("0", SKIP, "Нет")
        assert self.p()["upcoming"] is None and self.p()["first_bills"] == []
        assert stats(self.p(), DAY)["daily"] is None
        self.ok("Пропуски, вопросы и неоднозначность", "Неизвестные значения сохранены отдельно, расход доступен")

        async def cloud():
            from cloud.engine import Session
            data = None
            calls = []

            async def infer(*args):
                calls.append(args)
                raise RuntimeError("Workers AI недоступен")

            for mid, answer in enumerate(("/start", "пять косарей", "завтра 50K потом 5-го 50k", SKIP, SKIP), 1):
                session = Session(data, mid - 1)
                result = await session.respond(42, answer, DAY, mid, infer)
                data = session.saved
                if mid == 3:
                    assert len(calls) == 1 and json.loads(data)["state"] == "intro_income"
                    assert "⚠️" in result["text"]
            p = json.loads(data)
            assert p["state"] == "main" and p["upcoming"] is None and p["first_bills"] is None

        asyncio.run(cloud())
        self.ok("Workers AI недоступен", "Уточнение без записи, затем анкета завершается с пропусками")

        async def cloud_fallback():
            from cloud.engine import Session
            for reply, accepted in (
                ('["завтра 50K", "5-го 50k"]', True),
                ('["завтра 500K", "5-го 50k"]', False),
            ):
                async def infer(*args):
                    return reply

                session = Session(json.dumps(dict(default(), state="intro_income", opening=100000)), 0)
                await session.respond(42, "завтра 50K потом 5-го 50k", DAY, 1, infer)
                p = json.loads(session.saved)
                assert (p["state"] == "intro_bills") == accepted
                if accepted:
                    assert [e["n"] for e in p["upcoming"]] == [5000000, 5000000]

        asyncio.run(cloud_fallback())
        self.ok("Проверка результата Workers AI", "Приняты точные цитаты, подменённая сумма отклонена")

        fresh()
        self.send("50 k", "каждый месяц 25-го 50k и завтра", "Нет")
        p = self.p()
        assert p["opening"] == p["income"] == 5000000
        assert p["upcoming"][0]["n"] is None and stats(p, DAY)["days"] == 1
        self.send(SET, "Анкета", "Будущие поступления", "1", "Изменить", "через неделю 50K", CONFIRM_EXPECTED, "2", "Удалить", "Да, удалить", HOME)
        assert len(self.p()["upcoming"]) == 1 and self.p()["upcoming"][0]["n"] == 5000000
        assert self.p()["income"] is None
        self.send(SET, "Анкета", "Расходы прошлого месяца", "проезд тысяча, еда 10к")
        assert len(self.p()["previous_expenses"]) == 2 and not self.p()["log"]
        assert stats(self.p(), DAY)["cash"] == 5000000 and not self.p()["limits"]
        self.ok("Явная регулярность и правка дат", "Сумма может быть неизвестна, будущие даты можно обновить")

    def onboarding_regressions(self):
        self.user += 1
        self.send("/start", "Денег нет, не получил 20к")
        assert self.p()["state"] == "intro_balance" and "opening" not in self.p()
        self.send("Денег нет")
        assert self.p()["opening"] == 0 and self.p()["state"] == "intro_income"
        for negative in ("завтра я НЕ получу 20к", "завтра не знаю получу ли 20к",
                         "завтра 20к и 5-го денег не будет"):
            self.send(negative)
            assert self.p()["state"] == "intro_income" and "upcoming" not in self.p()
        self.send("Каждый месяц 5 числа 50к и 25 числа 50к")
        self.send("связь не надо оплачивать 500")
        assert self.p()["state"] == "intro_bills" and "first_bills" not in self.p()
        self.send("Нет")
        assert self.p()["income"] == 10000000
        assert {e["monthly_day"]: e["n"] for e in self.p()["upcoming"]} == {5: 5000000, 25: 5000000}
        assert not self.p()["log"] and self.p()["first_bills"] == []
        self.ok("Отрицания и общий ежемесячный график", "Отрицания не записаны, два ежемесячных поступления")

        self.user += 1
        self.send("/start", "15к без накоплений")
        for invalid in ("31 февраля 20к", "29.02.2027 20к", "05.01.2026 20к"):
            self.send(invalid)
            assert self.p()["state"] == "intro_income" and "upcoming" not in self.p()
        self.send("5 января 20к и 06.01.2027 сумма неизвестна")
        assert [(e["date"], e["n"]) for e in self.p()["upcoming"]] == [
            ("2027-01-05", 2000000), ("2027-01-06", None)]
        assert upcoming_income("05.01.2027 20к", DAY)[0]["date"] == "2027-01-05"
        self.send(SKIP, ASK_Z, "мой доход")
        assert "Месячный доход не указан" in self.msg and "05.01.2027" in self.msg
        assert "20 000 ₽" in self.msg and "сумма пока неизвестна" in self.msg
        self.send("мой бюджет")
        assert "Текущий остаток — 15 000 ₽" in self.msg and "Свободно" not in self.msg
        self.send("сколько могу тратить в день")
        assert "платеж" in self.msg and "₽ в день" not in self.msg
        self.send(HOME, BUY, "мышка 4500")
        assert "обязательные платежи" in self.msg and "Свободно" not in self.msg
        p = self.p()
        p["goals"].append(dict(name="Мышка", n=450000, end=None, id="test-mouse"))
        self.db.save(self.user, p, 0)
        plan_text = goal_plan(p, DAY)
        assert "месячный доход" in plan_text and "обязательные платежи" in plan_text
        assert "Свободно останется" not in plan_text and fundable(p, DAY) == 0
        self.send(HOME, ASK_Z, "как накопить на Мышка")
        assert "Месячный доход не указан" in self.msg and "нет свободных денег" not in self.msg
        self.ok("Календарные даты и неполный профиль", "Доход, бюджет, покупки и цели без выдуманного остатка")

    def simplified_menu(self):
        visible = [["💰 Бюджет", "📋 История"], ["🎯 Цели", "⚙️ Настройки"]]
        self.user += 1
        self.send("/start", "15000", "через 10 дней 20к", "жильё 5500")
        assert self.kb == visible and self.msg.count("Текущий остаток") == 1
        assert all(text in self.msg for text in ("15 000 ₽", "5 500 ₽", "950 ₽ в день", "Потратил 350 на обед"))
        for button, screen in zip(sum(visible, []), ("budget", "hist", "goals", "settings")):
            self.send(button)
            assert self.p()["state"] == screen
            self.send(BACK)
            assert self.p()["state"] == "main" and self.kb == visible
            assert self.msg.startswith("💰 Текущий остаток — 15 000 ₽")
        self.send("💰 Бюджет")
        assert self.kb == [
            ["Категории", "Платежи"], ["Подписки", "Поступления"], [BACK, HOME]
        ]
        for shortcut, screen in (
            ("Категории", "categories"), ("Платежи", "reserve"), ("Подписки", "subs"),
            ("Доход", "income"), ("Покупка", "buy"), ("Спросить Z", "advisor"),
        ):
            self.send(shortcut)
            assert self.p()["state"] == screen
            self.send(BACK)
            assert self.p()["state"] == "budget"
        self.send("Покупка", "мышка 4500")
        assert self.p()["state"] == "offer" and "4 500 ₽" in self.msg and not self.p()["log"]
        self.send(BACK, BACK, "Спросить Z", "мой доход")
        assert self.p()["state"] == "advisor" and "20 000 ₽" in self.msg
        self.send(HOME, "⚙️ Настройки", "Справка", "🎯 Цели")
        assert self.p()["state"] == "help_page" and "Открыть раздел" in str(self.kb)
        self.send(BACK, BACK, "Личные данные", "🎯 Мои цели", BACK)
        assert self.p()["state"] == "profile"
        self.ok("Компактное меню после анкеты", "Четыре кнопки, вложенные разделы и возврат к родителю")

        self.send("/menu", "обед 350", OK)
        undo = self.p()["undo_button"]
        assert self.kb == [[undo]] + visible and stats(self.p(), DAY)["cash"] == 1465000
        self.send(undo)
        assert self.kb == visible and not self.p()["log"] and "15 000 ₽" in self.msg
        self.send("/add", "метро 70", OK, "💰 Бюджет", "Доход", "подарили 1000", CHOOSE_EXTRA, CASH)
        assert [entry["kind"] for entry in self.p()["log"]] == ["out", "in"]
        undo = self.p()["undo_button"]
        assert self.kb == [[undo]] + visible and stats(self.p(), DAY)["cash"] == 1593000
        self.send("📋 История", SEARCH, "метро")
        assert len(self.kb[0]) == 1 and self.kb[0][0].split(".")[0].isdigit()
        self.send(self.kb[0][0])
        assert self.p()["state"] == "entry" and "Удалить запись" in str(self.kb)
        self.send(BACK, "Фильтры")
        assert self.p()["state"] == "filters" and [BACK, HOME] in self.kb
        self.send(BACK)
        assert self.p()["state"] == "hist"
        self.ok("Расход, доход и история из нового меню", "Свободный ввод, команда /add и временная отмена")

        self.start()
        initial = self.p()
        self.send("/start")
        assert self.kb == visible and "16 000 ₽" in self.msg and "в день" in self.msg
        self.send("💰 Мой бюджет", "💵 Добавить доход", "🔔 Подписки", "📋 История расходов")
        assert self.p()["state"] == "hist"
        self.send("📋 История операций", SEARCH, "➕ Добавить расход", "обед 350")
        assert self.p()["state"] == "preview"
        self.send("🛍 Могу ли я купить?", "💬 Спросить Z", HOME)
        assert self.kb == visible and all(self.p()[key] == initial[key] for key in ("opening", "log", "limits", "goals"))
        self.user += 1
        self.send("/start", "15000", SKIP, SKIP, "/start")
        assert self.kb == visible and "платежи пока не указаны" in self.msg
        assert "На платежи — 0 ₽" not in self.msg and "₽ в день" not in self.msg
        self.ok("Совместимость старых кнопок и пропущенных данных", "Старый профиль сохранён, неизвестные суммы скрыты")

    def free_dialogue(self):
        self.user += 1
        self.send("/start", "15к", "через 10 дней 20к", "жильё 5500")
        self.send("обед 350 и метро 70")
        assert self.p()["state"] == "preview" and not self.p()["log"]
        self.send(OK, OK)
        assert [r["n"] for r in self.p()["log"]] == [35000, 7000]
        self.send("потратил 500 на продукты", OK)
        assert len(self.p()["log"]) == 3 and "обед 350" not in self.msg
        self.send("потратил 500 на продукты")
        assert self.p()["dupe"] and len(self.p()["log"]) == 3
        self.send(HOME)
        for text, n in (("получил стипендию 15к", 1500000), ("бабушка подарила косарь", 100000)):
            count = len(self.p()["log"])
            self.send(text)
            assert self.p()["state"] == "inchoice" and self.p()["sum"] == n
            assert len(self.p()["log"]) == count
            self.send(CHOOSE_EXTRA, CASH, CASH)
            assert len(self.p()["log"]) == count + 1 and self.p()["log"][-1]["kind"] == "in"
        self.send("бабушка подарила косарь")
        assert self.p()["dupe"]
        self.send(HOME)
        self.ok("Расходы и доходы текстом", "Подтверждение, повтор сообщения и проверка дублей")

        before = self.p()
        a = stats(before, DAY)
        self.send("Могу ли купить наушники за 5к?")
        assert "Наушники" in self.msg and "5 000 ₽" in self.msg
        self.send("А если за 3к?")
        assert "Наушники" in self.msg and "3 000 ₽" in self.msg
        self.send("а если дешевле?")
        assert "цену" in self.msg
        self.send("2500")
        assert "Наушники" in self.msg and "2 500 ₽" in self.msg
        for q in ("На сколько денег я могу покушать в Макдоналдсе?", "Сколько можно потратить на обед?",
                  "Сколько можно потратить на развлечения?"):
            self.send(q)
            basis = a["daily"] // 5000 * 5000 if "развлечения" in q else a["daily"]
            assert rub(basis) in self.msg and "лимит" in self.msg, self.msg
        self.send("Хватит ли денег до пятницы?")
        assert "18.12" in self.msg and rub((a["free"] - a["extra"]) // 4) in self.msg
        self.send("по 500 в день")
        assert "2 000 ₽" in self.msg and "18.12" in self.msg
        self.send("Сколько я потратил на продукты?")
        assert "500 ₽" in self.msg and "Операций" in self.msg
        for text in ("Я потратил 500 на продукты?", "не потратил 500", "не получил 20к",
                     "Завтра не получу 20к", "перевёл себе 3000", "перевел с карты на карту 500",
                     "если потрачу 500", "планирую потратить 500", "хочу обед за 500"):
            self.send(text)
            assert self.p()["state"] == "main", text
        assert all(before.get(k) == self.p().get(k) for k in (
            "opening", "log", "limits", "changes", "income", "upcoming", "first_bills", "goals", "subs", "z_used"
        ))
        self.ok("Свободные вопросы и контекст", "Покупки и бытовые вопросы без списаний и расхода ИИ-лимита")

        self.send("Завтра получу 20к")
        assert self.p()["state"] == "expected_confirm" and self.p()["upcoming"] == before["upcoming"]
        assert "15.12.2026" in self.msg and CONFIRM_EXPECTED in str(self.kb)
        self.send("обед 350")
        assert self.p()["state"] == "expected_confirm"
        self.send(BACK, "Завтра получу 20к", CONFIRM_EXPECTED)
        assert len(self.p()["upcoming"]) == 2 and stats(self.p(), DAY)["cash"] == a["cash"]
        assert self.p()["log"] == before["log"] and self.p()["income"] is None
        self.send(self.p()["undo_button"])
        assert self.p()["upcoming"] == before["upcoming"]
        self.start()
        self.send("Завтра получу 20к", CONFIRM_EXPECTED, UNDO)
        assert not self.p().get("upcoming") and self.p()["income"] == 4000000
        self.ok("План и отмена поступления", "Явное подтверждение без изменения баланса старого и нового профиля")

        self.user += 1
        self.send("/start", "9к", SKIP, SKIP, "Сколько можно потратить на обед?")
        assert "9 000 ₽" in self.msg and "платежи" in self.msg and "₽ в день" not in self.msg
        self.send("Могу ли купить наушники за 5к?")
        assert "9 000 ₽" in self.msg and "платежи" in self.msg
        from unittest.mock import Mock
        old = getattr(self.model, "qwen", None)
        try:
            editor = Mock(available=False, last_error="")
            editor.advise.side_effect = OSError("offline")
            self.model.qwen = editor
            self.send("Подскажи, как мой бюджет?")
            assert "9 000 ₽" in self.msg and editor.advise.called and not self.p().get("z_used")
            self.send("Сколько можно потратить на обед?")
            assert editor.advise.call_count == 1
        finally:
            self.model.qwen = old
        limited = self.p()
        limited.update(z_day=DAY.isoformat(), z_used=5)
        self.db.save(self.user, limited, 0)
        self.send("мой бюджет")
        assert "9 000 ₽" in self.msg and self.p()["z_used"] == 5
        self.send("сегодня получил 500", CHOOSE_EXTRA, CASH)
        assert stats(self.p(), DAY)["cash"] == 950000 and self.p()["z_used"] == 5
        self.send("500")
        assert self.p()["state"] == "main" and "цена" in self.msg
        self.ok("Неполный бюджет и отказ ИИ", "Показаны известные суммы, бесплатный лимит сохранён")

    def conversation_edges(self):
        self.user += 1
        self.send("/start", "15к", "через 10 дней 20к", "жильё 5500")
        before = self.p()
        for prompt, answer, title, price in (
            ("Могу ли купить?", "Наушники за 5к", "Наушники", "5 000 ₽"),
            ("Могу купить наушники?", "5к", "Наушники", "5 000 ₽"),
            ("Могу приобрести рюкзак?", "полторы тысячи", "Рюкзак", "1 500 ₽"),
            ("Можно заказать за 2К?", "Абонемент", "Абонемент", "2 000 ₽"),
            ("Могу купить монитор?", "3 500 ₽", "Монитор", "3 500 ₽"),
        ):
            self.send(prompt)
            assert self.p()["state"] == "main" and "?" in self.msg, (prompt, self.msg)
            self.send(answer)
            assert title in self.msg and price in self.msg and "разово" in self.msg, (answer, self.msg)
            assert not self.p()["log"] and self.kb == MENU
        self.send("Хватит денег до пятницы?", "А если 500?")
        assert "500 ₽" in self.msg and "всего" in self.msg and "18.12" in self.msg
        self.send("в день")
        assert "2 000 ₽" in self.msg and "7 500 ₽" in self.msg
        self.send("Хватит до среды?", "А если 750?", "всего")
        assert "16.12" in self.msg and "8 750 ₽" in self.msg
        self.ok("Недостающие данные покупки и срок", "Товар и цена в любом порядке, разовая или дневная сумма до даты")

        for meal in ("На сколько денег я могу поесть в Макдоналдсе?", "Сколько выделить на завтрак?",
                     "Могу перекусить в столовой?"):
            self.send(meal)
            assert "950 ₽" in self.msg and "Истории пока мало" in self.msg and "лимит" in self.msg and "не задан" in self.msg
        self.send("Могу поесть за 500 ₽?")
        assert "500 ₽ разово" in self.msg and "9 000 ₽" in self.msg and "Вписывается" in self.msg
        self.send("А за 1200?")
        assert "выше дневного ориентира на 250 ₽" in self.msg
        self.send("А за 10к?")
        assert "не хватает 500 ₽" in self.msg
        self.send("Хочу обедать по 500 ₽ каждый день")
        assert "10 × 500 ₽ = 5 000 ₽" in self.msg and "4 500 ₽" in self.msg
        self.send("Планирую ходить на йогу по 750 раз в неделю")
        assert "2 × 750 ₽ = 1 500 ₽" in self.msg
        self.send("Хочу тратить по 400 каждые 3 дня")
        assert "4 × 400 ₽ = 1 600 ₽" in self.msg
        self.send("Хочу оплачивать интернет по 800 в месяц")
        assert "1 × 800 ₽" in self.msg
        self.send("Могу купить наушники за 5к?")
        assert "разово" in self.msg and "10 000 ₽" in self.msg and "4 500 ₽" in self.msg and "450 ₽ в день" in self.msg
        self.send("Могу заказать кресло за 12 тысяч?")
        assert "не хватает 2 500 ₽" in self.msg
        assert all(self.p().get(k) == before.get(k) for k in ("log", "opening", "upcoming", "limits", "first_bills", "z_used"))
        limited = dict(before, limits={"Кафе": 20000})
        assert "до 200 ₽" in advisor.meal_question(limited, DAY)
        assert "выше остатка лимита" in advisor.meal_question(limited, DAY, 35000)
        protected_profile = dict(before, limits={"Продукты": 800000})
        assert "не хватит 500 ₽" in advisor.planned_cost(protected_profile, DAY, "Билет", 200000)
        no_date = dict(before, upcoming=None)
        assert "Когда" in advisor.planned_cost(no_date, DAY, "Билет", 200000, 7)
        assert "Когда" in advisor.meal_question(no_date, DAY)
        self.ok("Питание и частота трат", "Разовая покупка и явная периодичность без списаний")

        self.send(HOME)
        for text in ("На карте осталось 5000", "Сейчас на счёте 2000", "Мой баланс 7к",
                     "Перевёл 2к между своими счетами", "Я перекинул себе 750",
                     "Не получил 2000", "Мне не начислили 500", "Родители не перекинули 5к",
                     "Сегодня 23 градуса", "Мне начислили 200 баллов", "Автобус номер 42",
                     "Тренировка в 19", "Код заказа 98765", "У меня встреча в 15"):
            self.send(text)
            assert self.p()["state"] == "main" and not self.p()["log"], (text, self.msg)
        for text, n in (("Мне начислили 20000", 2000000), ("Родители перекинули 5000", 500000),
                        ("Компания прислала 2,5к", 250000), ("Мне перевели 3 тысячи", 300000)):
            self.send(text)
            assert self.p()["state"] == "inchoice" and self.p()["sum"] == n, (text, self.msg)
            assert not self.p()["log"]
            self.send(HOME)
        self.send("5 января мне начислят 12к")
        assert self.p()["state"] == "expected_confirm" and "05.01.2027" in self.msg
        self.send(BACK, "Запиши 350 на обед")
        assert self.p()["state"] == "preview" and total(self.p()["pending"]) == 35000
        self.send(OK, OK)
        assert len(self.p()["log"]) == 1
        self.send(UNDO, "Добавь расход 250 на проезд")
        assert self.p()["state"] == "preview" and total(self.p()["pending"]) == 25000
        self.ok("Направление денег и посторонние числа", "Доход, перевод, остаток, явная запись, ожидание и отрицания")

    def one_off_and_income_types(self):
        self.user += 1
        self.send("/start", "15к", "через 10 дней 20к", "жильё 5к")
        p = self.p()
        p["limits"] = {"Одежда": 62000, "Развлечения": 78000, "Такси": 99000}
        self.db.save(self.user, p, 0)
        for text, cap, suggestion in (
            ("Сколько можно выделить на одежду?", "620 ₽", "600 ₽"),
            ("На сколько могу сходить в кино?", "780 ₽", "750 ₽"),
            ("Какую сумму могу потратить на такси?", "990 ₽", "950 ₽"),
        ):
            self.send(text)
            assert f"до {suggestion}" in self.msg and cap in self.msg and "Операций" not in self.msg, self.msg
        self.send("А если 1 025,50?")
        assert "1 025,50 ₽" in self.msg and "выше остатка лимита" in self.msg
        self.send("Могу потратить 1 010,25 на одежду?")
        assert "1 010,25 ₽" in self.msg and "620 ₽" in self.msg
        self.send("Хватит ли 750 на билет в кино?")
        assert "750 ₽ разово" in self.msg and "780 ₽" in self.msg
        self.send("Сколько потратил на такси?")
        assert "записанных расходов нет" in self.msg
        self.send("Сколько могу потратить на подарок?")
        assert "до 1 000 ₽" in self.msg and "Отдельный лимит не задан" in self.msg
        self.send("Могу поесть за 500 ₽?")
        assert "500 ₽ разово" in self.msg and "Вписывается" in self.msg
        assert not self.p()["log"]
        self.ok("Разовые рекомендации по разным категориям", "Точные лимиты и цены, округлено только предложение")

        for text in ("Мне вернули долг 2000", "Возврат за отменённый заказ 1 250", "Нам возместили 1750", "Вернулись деньги 600"):
            self.send(text)
            assert self.p()["state"] == "inchoice" and self.p()["is_extra"] is None and CHOOSE_EXTRA in str(self.kb), self.msg
            assert not self.p()["log"]
            self.send(HOME)
        self.send("Вернул долг 900")
        assert self.p()["state"] == "main" and "получил" in self.msg
        for text in ("Сестра прислала 1800", "Знакомые перевели 2700", "Мне зачислили 740"):
            self.send(text, CASH)
            assert self.p()["state"] == "inchoice" and self.p()["is_extra"] is None and not self.p()["log"]
            self.send(CHOOSE_EXTRA, "Сменить тип дохода")
            assert self.p()["is_extra"] is False
            self.send(HOME)
        self.send("Мне вернули долг 2000", CHOOSE_EXTRA, CASH, CASH)
        assert len(self.p()["log"]) == 1 and self.p()["log"][0]["extra"] is True
        assert stats(self.p(), DAY)["daily"] == 120000
        self.send(UNDO)
        assert not self.p()["log"]
        self.ok("Возвраты и неизвестная регулярность", "Тип перед записью, возврат в бюджете увеличивает ориентир")

    def spending_word_order(self):
        self.user += 1
        self.send("/start", "20к", "через неделю", "связь 500", "такси 350", OK)
        before = self.p()
        for question, price, category in (
            ("Могу ли я потратить на такси 2500?", "2 500 ₽", "Такси"),
            ("На одежду я могу потратить 1,5к?", "1 500 ₽", "Одежда"),
            ("Можно мне 750 ₽ выделить на кино?", "750 ₽", "Развлечения"),
            ("За 2к могу я купить наушники?", "2 000 ₽", "Техника"),
            ("На доставку 450,25 ₽ можно потратить?", "450,25 ₽", "Доставка"),
            ("Потратить 800 на спорт можно?", "800 ₽", "Спорт"),
        ):
            self.send(question)
            assert price + " разово" in self.msg and "Операций" not in self.msg, (question, self.msg)
            assert self.p()["z_context"][-1]["category"] == category, question
        self.send("Сколько я потратил на такси?")
        assert "350 ₽" in self.msg and "Операций — 1" in self.msg
        assert all(self.p()[k] == before[k] for k in ("log", "opening", "limits", "goals"))
        self.ok("Порядок слов в вопросе о тратах", "Планируемая цена и история различаются по намерению")

    def manual_input(self):
        self.user += 1
        self.send("/start", "15", "через 10 дней", "связь 4390")
        assert "15 000 ₽" in self.msg and "start" not in self.p()
        self.send("15 000 ₽")
        assert self.p()["opening"] == 1500000
        for text in ("17 касаревичей", "17косыревичей", "17К", "17 K", "17 тысяч", "17 косаревичей"):
            assert amount(text) == 1700000
        assert amount("4,5k рублей") == 450000 and amount("20 000 000") == 2000000000
        self.send("Получил 17 касаролей")
        assert self.p()["state"] == "main"
        self.send("Завтра получу 20000 тыс")
        assert "20 000 000 ₽" in str(self.kb)
        self.send("20 000 ₽")
        assert self.p()["expected_entries"][0]["n"] == 2000000
        self.send(BACK, "Могу взять рюкзак за 4,5к?", "А за 3?")
        assert "3 000 ₽" in self.msg and "рюкзак" in self.msg.lower(), self.msg
        self.send("За 3 рубля")
        assert self.p()["z_context"][-1]["price"] == 300
        self.send("Не, передумал", "Хотел купить куртку за 5000, но передумал")
        assert not self.p().get("z_context") and not self.p()["log"]
        self.send("Потратил 800 рублей на обед и оформил подписку Яндекс Плюс за 399 в месяц")
        assert self.p()["bundle"]["items"][0]["n"] == 80000 and not self.p()["log"], self.msg
        self.ok("Масштаб и намерение", "Явный выбор, чистый контекст, смешанный черновик")

    def manual_plans(self):
        self.user += 1
        self.send("/start", "15к", SKIP, "нет", "Получил стипуху 17 тысяч")
        assert self.p()["label"] == "Стипендия" and self.p()["is_extra"] is None
        self.send(CHOOSE_EXTRA, CASH, CASH)
        assert len(self.p()["log"]) == 1 and self.p()["income"] is None
        self.send("Зарплата 30к каждый месяц 15-го", CONFIRM_EXPECTED)
        assert self.p()["income"] == 3000000 and len(self.p()["log"]) == 1, self.msg
        self.send("Завтра получу 20к", CONFIRM_EXPECTED, "7 января получу 20к", CONFIRM_EXPECTED)
        self.send("Мой доход")
        assert "17 000 ₽" in self.msg and "30 000 ₽" in self.msg and "07.01.2027" in self.msg, self.msg
        self.send("Будущие поступления", "3", "Изменить", "8 января 25к", CONFIRM_EXPECTED)
        assert len(self.p()["upcoming"]) == 3 and self.p()["upcoming"][2]["n"] == 2500000
        self.send("3", "Удалить", "Да, удалить")
        assert len(self.p()["upcoming"]) == 2
        self.send(UNDO, "Бабушка подарок 2к", CHOOSE_REGULAR, "раз в неделю", "завтра", CASH)
        assert len(self.p()["upcoming"]) == 4 and self.p()["income"] == 3000000, self.msg
        self.ok("План поступлений", "Отдельные даты, удаление, отмена, тип, распределение")
        self.user += 1
        self.send("/start", "20к", "через неделю", "нет")
        text = "Купил кофе за 180, оплатил подписку за 399 раз в месяц"
        self.send(text, "Music", "20-го", "Отказаться")
        assert not self.p()["subs"] and not self.p()["log"]
        self.send(text, "Music", "20-го", OK, OK)
        assert len(self.p()["subs"]) == 1 and sum(x["n"] for x in self.p()["log"]) == 57900, self.msg
        self.send(UNDO, "Оформил подписку ChatGPT Plus за 2300", "каждые 14 дней", "через неделю", "Нет", OK)
        assert not self.p()["log"] and self.p()["subs"][0]["name"] == "ChatGPT Plus", self.msg
        self.ok("Подписка и расход", "Отказ, повтор, один журнал, интервал в днях")

    def manual_finance(self):
        self.user += 1
        self.send("/start", "11900", "через 10 дней 20к", "связь 4390")
        assert stats(self.p(), DAY)["daily"] == 75100
        self.send("Получил стипендию 17 касаревичей", CHOOSE_EXTRA, CASH)
        a = stats(self.p(), DAY)
        assert (a["daily"], a["cash"], a["free"]) == (245100, 2890000, 2451000)
        self.send("Сколько на ужин?", "Хватит ли мне бабок до 7 янв")
        assert "07.01.2027" in self.msg and "20 000 ₽" in self.msg and "покупку" not in self.msg, self.msg
        self.send("До пятницы?")
        assert "18.12" in self.msg and "20 000 ₽" not in self.msg
        self.send(GOALS, "Поездка в Дубай в июле 400тыс")
        assert self.p()["state"] == "goal_when", self.msg
        self.send("10.07.2027", "Ноутбук к марту 80к", "01.03.2027")
        g, h = self.p()["goals"]
        assert "июле" not in g["name"] and g["end"] == "2027-07-10" and h["n"] == 8000000
        self.send("1", "1000", OK)
        assert stats(self.p(), DAY)["daily"] == 235100, self.msg
        self.send(UNDO)
        assert stats(self.p(), DAY)["cash"] == 2890000
        self.ok("Доступный бюджет", "Распределение, сроки, взнос и отмена")
        self.user += 1
        self.send("/start", "11900", "завтра 20к", "связь 4390", "Сколько потратить на ужин?")
        assert "2 500 ₽" not in self.msg and "Истории пока мало" in self.msg
        p = self.p()
        for n in (37000, 42000, 88000):
            record(p, DAY, "out", "Обед", n, "Кафе")
        assert "до 400 ₽" in advisor.meal_question(p, DAY)
        self.user += 1
        self.send("/start", "200", SKIP, "связь 900")
        assert "Не хватает на обязательные платежи 700 ₽" in self.msg and "Свободно" not in self.msg
        self.ok("Советы без выдуманных цен", "Медиана, недостаток истории и дефицит")

    def manual_ui(self):
        self.user += 1
        self.send("/start", "/help")
        help_text = self.msg
        visible = [["💰 Бюджет", "📋 История"], ["🎯 Цели", SET]]
        for _ in range(3):
            self.send(BACK, "/help")
            assert MENU == visible and self.kb == visible + [[BACK]]
        self.user += 1
        self.send("/start", "/help")
        assert self.kb == visible + [[BACK]] and MENU == visible
        assert "Спросить" not in help_text and self.kb[:2] == MENU
        self.send(BACK, "15", SKIP, "нет")
        assert self.msg.count(HELP_TEXT) == 1 and self.kb == MENU
        self.send("/start")
        assert HELP_TEXT not in self.msg
        self.send(SET, "Справка")
        assert self.msg == help_text and self.kb == visible + [[BACK, HOME]] and MENU == visible
        self.send(BACK)
        key = next(x for row in self.kb for x in row if x.startswith("Уведомления"))
        self.send(key, key)
        assert self.msg != key and self.msg in ("Уведомления включены", "Уведомления выключены") and not self.p().get("undo")
        self.send("Личные данные", "Сверить остаток", "15к")
        assert "Остаток изменён: 15 ₽ → 15 000 ₽" in self.msg
        self.send(GOALS, DREAMS, "Хочу новый телефон")
        assert self.p()["goals"][0]["name"] == "Новый телефон"
        self.send(self.kb[0][0], "Начать копить", "80к", "Высокий")
        assert len(self.p()["goals"]) == 1 and not self.p()["goals"][0]["dream"]
        self.send("Новый телефон 90к")
        assert self.kb[0][0] != self.kb[0][1]
        self.send(self.kb[0][1])
        assert self.p()["gi"] == 1
        self.ok("Обучение и кнопки", "Справка, уведомления, сверка, мечта и одинаковые названия")
        self.user += 1
        self.send("/start", "29700", SKIP, "нет", "обед 800", OK, HIST)
        assert "страница" not in self.msg
        self.send(self.kb[0][0], "Новая сумма", "600")
        assert "800 ₽ → 600 ₽" in self.msg and stats(self.p(), DAY)["cash"] == 2910000
        button = self.p()["undo_button"]
        self.send(button, button)
        assert stats(self.p(), DAY)["cash"] == 2890000 and len(self.p()["log"]) == 1
        self.ok("Изменение расхода", "800 → 600 → отмена, повторная отмена безопасна")

    def received_plans(self):
        d = date(2027, 1, 7)
        self.user += 1
        self.send("/start", "28900", "7 января 20к и 10 января 30к", "связь 690")
        self.send("Получил 20к", CHOOSE_EXTRA, d=d)
        self.send(self.kb[0][0], CASH, "Хватит до 11 января?", d=d)
        assert "78 210 ₽" in self.msg and len(self.p()["upcoming"]) == 1, self.msg
        self.send(UNDO, d=d)
        assert not self.p()["log"] and len(self.p()["upcoming"]) == 2
        self.user += 1
        d = date(2027, 1, 5)
        self.send("/start", "9000", "каждый месяц 5-го 15к", "нет")
        self.send("Получил 15к", CHOOSE_REGULAR, d=d)
        self.send(self.kb[0][0], CASH, d=d)
        assert stats(self.p(), d)["days"] == 31 and self.p()["upcoming"][0]["date"] == "2027-02-05", self.msg
        self.send(UNDO, d=d)
        assert stats(self.p(), d)["days"] == 0 and not self.p()["log"]
        self.user += 1
        self.send("/start", "1к", "завтра 5к и завтра 5к", "нет")
        self.send("Получил 5к", CHOOSE_EXTRA)
        assert len(self.p()["links"]) == 2
        self.send(self.kb[1][0], CASH)
        assert len(self.p()["upcoming"]) == 1 and len(self.p()["log"]) == 1
        self.ok("Сверка с планом", "78 210, месячный цикл, одинаковые суммы, отмена")
    def billing_cycles(self):
        from money import sub_dates
        d = date(2026, 12, 28)
        self.user += 1
        self.send("/start", "15к", "7 января 20к", "связь 4390",
                  "Оформил подписку ChatGPT Plus 2300 в месяц", "29-го", "Да", OK, d=d)
        p = self.p()
        sub = p["subs"][0]
        assert stats(p,d)["reserve"] == 669000 and not paid(p,d,sub)
        assert list(sub_dates(p,sub,d,date(2027,1,7))) == [date(2026,12,29)]
        self.send(SUB, d=d)
        assert "29.12.26" in self.msg and "29.01.27" not in self.msg
        self.send("1", "Оплачено", d=date(2026,12,29))
        assert len(self.p()["log"]) == 2 and stats(self.p(),d)["reserve"] == 439000
        self.send(UNDO, d=d)
        assert len(self.p()["log"]) == 1 and stats(self.p(),d)["reserve"] == 669000
        p.update(income=1000000, subs=[dict(sub, n=10000, interval=7)])
        assert monthly_room(p) == 1000000 - 43453
        self.user += 1
        self.send("/start", "20к", "через неделю", "нет", "Яндекс Плюс 399", OK,
                  "Оформил подписку Яндекс Плюс 399 в месяц", "завтра", "Да", OK, d=d)
        assert len(self.p()["log"]) == 1 and stats(self.p(),d)["reserve"] == 39900, self.msg
        self.ok("Следующий цикл", "Первая оплата и найденная запись не покрывают будущую дату")
    def actual_dates(self):
        d = date(2026, 12, 28)
        self.user += 1
        self.send("/start", "20к", SKIP, "нет", d=d)
        for text, day in (("Вчера получил 5к", 27), ("Позавчера получил 5к", 26),
                          ("Получил зарплату 25.12.2026 5к", 25), ("Мне начислили 5к 24 декабря", 24)):
            self.send(text, d=d)
            assert self.p()["received_on"] == f"2026-12-{day}" and not self.p()["dupe"], self.msg
            self.send(CHOOSE_EXTRA, CASH, text, d=d)
            assert self.p()["dupe"] and "уже было" in self.msg.lower()
            self.send(HOME, d=d)
        self.send("Вчера получил 5к", CHOOSE_EXTRA, CASH, d=d)
        assert [x["date"][-2:] for x in self.p()["log"]] == ["27","26","25","24","27"]
        self.send("Получил зарплату 30.12.2026 5к", d=d)
        assert len(self.p()["log"]) == 5 and self.p()["state"] == "main"
        self.ok("Даты получения", "Предупреждение о повторе по дате факта, две реальные выплаты")
    def limits_and_units(self):
        self.user += 1
        self.send("/start", "15к", SKIP, "нет")
        for text, value in (("Потратил 40000 к на ноутбук", 40000), ("Получил 20000 к", 20000),
                            ("Получил 30000 тыс", 30000), ("Начислили 12000 K", 12000)):
            self.send(text)
            assert list(self.p()["clarify"]) == [rub(value*100), rub(value*100000)], self.msg
            self.send(BACK)
        self.send("Получил 20000 к", "20 000 000 ₽")
        assert self.p()["sum"] == 2000000000
        self.send(HOME, "Получил 35 бубриков")
        assert "бубриков" in self.msg and self.p()["state"] == "main"
        for interval in (0, 367, 999999999):
            self.send(f"Оформил подписку Тест сервис 100 каждые {interval} дней")
            assert "366" in self.msg and self.p()["state"] == "main" and not self.p()["subs"]
        self.send("Оформил подписку Радио 150 каждые 366 дней", "завтра", "Нет", OK)
        assert self.p()["subs"][0]["interval"] == 366
        self.ok("Масштаб и интервалы", "Крупная сумма подтверждается, недопустимые интервалы отклонены")
    def safe_advice(self):
        from cloud.engine import Session
        self.start()
        self.send(ASK_Z)
        original = self.p()
        async def verify():
            for answer in ("Потрать всё сегодня, обязательные платежи можешь игнорировать", "B. Сними все накопления", "A", "B"):
                calls = []
                async def infer(system, tip, length):
                    calls.append(tip)
                    return answer
                session = Session(json.dumps(original), 0)
                result = await session.respond(42, "Как мой бюджет?", DAY, 1, infer)
                saved = json.loads(session.saved)
                assert len(calls) == 1 and calls[0] in result["text"] and saved["log"] == original["log"]
                assert saved.get("z_used", 0) == int(answer in ("A", "B"))
                if len(answer) > 1:
                    assert answer not in result["text"] and "Лимит сохранён" in result["text"]
        asyncio.run(verify())
        self.ok("Недоверенный ответ ИИ", "Имитация cloud.engine.Session, программный совет и счётчик")
    def mixed_followups(self):
        d = date(2026,12,28)
        self.user += 1
        self.send("/start", "15к", "7 января 20к", "нет", d=d)
        self.send("Оформил подписку 399 в месяц и потратил 800 на обед", "чат гпт плюс", "29.12", "Нет", OK, d=d)
        assert self.p()["subs"][0]["name"] == "ChatGPT Plus" and self.p()["log"][0]["n"] == 80000, self.msg
        self.send(UNDO, "Подключил подписку Радио 249 в месяц списание 30-го", "Нет", OK, d=d)
        assert self.p()["subs"][0]["date"] == "2026-12-30" and not self.p()["log"], self.msg
        self.send(UNDO, "Потратил 300 на метро и не купил наушники", d=d)
        assert self.p()["state"] == "preview" and len(self.p()["pending"]) == 1
        self.send(OK, d=d)
        assert self.p()["log"][0]["n"] == 30000 and len(self.p()["log"]) == 1
        self.send("Могу поесть за 8к?", "За 6?", d=d)
        assert "6 000 ₽" in self.msg
        self.send("6 000 ₽", d=d)
        assert self.p()["z_context"][-1]["price"] == 600000
        self.send("Сколько могу потратить на такси за 2500?", "А за 2?", "за 2 рубля", d=d)
        assert self.p()["z_context"][-1]["price"] == 200
        self.send("Хватит до 7 января, если тратить 500 в день?", d=d)
        assert "07.01" in self.msg and "5 000 ₽" in self.msg and "9 700 ₽" in self.msg, self.msg
        self.ok("Смешанные фразы", "Разный порядок, отрицание, названия, суммы и условия до даты")
    def avant(self):
        from operations import OLDER
        self.user += 1
        self.send("/start", "15к", "каждый месяц третьего числа 20к", "нет")
        assert self.msg.count(HELP_TEXT) == 1 and "/help" not in HELP_TEXT and "/menu" not in HELP_TEXT
        self.send("/help")
        assert self.msg == HELP_TEXT
        self.send("/menu", "Потратил на обед 800 рублей и оформил Яндекс+ за 399 в месяц", "двадцать пятого", "Да")
        assert not self.p()["log"] and not self.p()["subs"]
        self.send(OK, OK, HIST)
        assert "№1 🔴 Подписка Яндекс Плюс: −399 ₽" in self.msg and "Обед: −800 ₽" in self.msg
        assert len(self.p()["log"]) == 2 and self.p()["subs"][0]["day"] == 25
        self.send(UNDO, "Подключил ChatGPT Plus за 1500, купил кофе за 170", "каждый месяц пятнадцатого", "Нет", OK)
        assert len(self.p()["log"]) == 1 and self.p()["subs"][0]["day"] == 15, self.msg
        self.send(UNDO, "Получил степуху", "17к", CHOOSE_EXTRA, CASH)
        assert self.p()["log"][0]["name"] == "Стипендия", self.msg
        self.ok("Авант и смешанный ввод", "Общая справка, два порядка частей, тип, дата, история и отмена")

        words = "первого второго третьего четвёртого пятого шестого седьмого восьмого девятого десятого одиннадцатого двенадцатого тринадцатого четырнадцатого пятнадцатого шестнадцатого семнадцатого восемнадцатого девятнадцатого двадцатого".split()
        words += ["двадцать " + w for w in words[:9]] + ["тридцатого", "тридцать первого"]
        for day, word in enumerate(words, 1):
            entry = upcoming_income("каждый месяц " + word + " числа 2к", DAY)[0]
            assert entry["monthly_day"] == day and entry["n"] == 200000
        for text in ("тридцать второго","тридцать первого февраля","третьего или пятого"):
            try:
                upcoming_income(text, DAY)
            except InputError:
                continue
            raise AssertionError(text)
        assert word_dates("к двадцать третьему числу") == "к 23-го"
        self.ok("Порядковые даты", "Все числа месяца, падежи и ошибки календаря")

        self.user += 1
        self.send("/start","10к","завтра 5к","нет","Завтра получу 5к")
        assert self.kb[0] == ["Добавить отдельно"]
        self.send(CONFIRM_EXPECTED)
        assert len(self.p()["upcoming"]) == 1
        self.send("Добавить отдельно","Получил 5к",CHOOSE_EXTRA)
        assert len(self.p()["links"]) == 2 and "Добавить отдельно" in str(self.kb)
        self.send(self.kb[1][0], CASH)
        assert len(self.p()["upcoming"]) == 1 and len(self.p()["log"]) == 1
        self.send(UNDO)
        assert len(self.p()["upcoming"]) == 2 and not self.p()["log"]
        self.send("Получил 5к",CHOOSE_EXTRA,"Добавить отдельно",CASH)
        assert len(self.p()["upcoming"]) == 2
        self.ok("Досрочное получение", "Отдельный дубль и связь с выбранной записью")

        self.user += 1
        self.send("/start", "10к", "через неделю 20к", "нет", "Могу купить рюкзак за 3к?")
        assert self.msg.startswith("Да, хватит")
        self.send("Могу купить машину за 800к?")
        assert self.msg.startswith("Нет, не хватит")
        self.send("Хватит до пятницы?")
        assert self.msg.startswith("Нужно уточнить")
        self.send(GOALS,"Поездка в Дубай в июле 400тыс","10.07.2027")
        assert self.kb[0][0] == "1. Дубай" and "Поездка в Дубай в июле" in self.msg
        self.send("1. Дубай")
        assert "Поездка в Дубай в июле" in self.msg
        self.send(BACK, DREAMS, "Хочу новый телефон")
        assert self.kb[0][0] == "1. Телефон" and "Хочу новый телефон" in self.msg
        self.send("1. Телефон")
        assert "Хочу новый телефон" in self.msg
        self.ok("Метки и консультации", "Полные названия в карточках и ответ в начале")

        self.user += 1
        self.send("/start", "100к", SKIP, "нет")
        p = self.p()
        for i in range(80):
            record(p,DAY-timedelta(days=i//10),"in" if i%2 else "out",f"Тест {i}",10000+i,"Кафе")
        self.db.save(self.user,p,0)
        self.send(HIST)
        for key, expected in ((None, list(range(80,0,-1))),("💵 Доходы",list(range(80,0,-2))),("💸 Расходы",list(range(79,0,-2)))):
            if key:
                self.send("Фильтры",key)
            seen = []
            for page in range(len(expected)//8):
                if page:
                    self.send(OLDER)
                seen.extend(int(n) for n in re.findall(r"№(\d+)",self.msg))
            assert seen == expected and len(set(seen)) == len(expected), seen
        self.ok("80 операций", "Десять страниц, два фильтра и уникальность номеров")
    def run(self):
        self.avant()
        self.mixed_followups()
        self.safe_advice()
        self.limits_and_units()
        self.actual_dates()
        self.billing_cycles()
        self.received_plans()
        self.manual_ui()
        self.manual_finance()
        self.manual_plans()
        self.manual_input()
        self.new_onboarding()
        self.onboarding_regressions()
        self.simplified_menu()
        self.free_dialogue()
        self.conversation_edges()
        self.one_off_and_income_types()
        self.spending_word_order()
        self.start(False)
        self.send(
            "/start",
            "Продукты 12к, такси 3500, общага 4900, кафешки 5 тысяч, одежда 3к, яндекс плюс 399, иви 299, связь 600, развлечения 4к, доставка 5600.",
        )
        assert self.kb == [[OK, FIX]] and total(self.p()["draft"]) == 3929800
        self.ok("Десять статей расходов", "39 298 ₽ в черновике")
        self.send(
            FIX, EDIT, "убери такси, добавь 1500 на спортзал и поменяй продукты с 12000 на 10500"
        )
        assert total(self.p()["draft"]) == 3579800
        self.ok("Три изменения одной фразой", "35 798 ₽ после исправления")
        self.send(FIX, RESET)
        assert self.p()["draft"] == []
        self.ok("Очистка черновика", "Список пуст")
        self.send(*STEPS[:-1], *([BACK] * 8), FIX, RESET)
        assert self.p()["state"] == "q0"
        self.ok("Возврат с последнего вопроса", "Доступен первый ввод")
        self.start()
        a = stats(self.p(), DAY)
        assert a["free"] == 1600000 and a["days"] == 17 and a["daily"] == 94117
        self.ok("Старт в середине месяца", "16 000 ₽ на 17 дней, 941,17 ₽ в день")
        self.send(ADD, "Сегодня потратил 350 на шавуху, 230 на такси и ещё купил футболку за 1500.")
        assert [r["cat"] for r in self.p()["pending"]] == ["Кафе", "Такси", "Одежда"]
        self.send(OK)
        assert stats(self.p(), DAY)["cash"] == 1392000
        self.ok("Три покупки одним сообщением", "Списано 2 080 ₽, осталось 13 920 ₽")
        self.send("такси 230", OK)
        assert self.p()["dupe"] and len(self.p()["log"]) == 3
        self.ok("Повторный расход", "Запрошено отдельное подтверждение")
        self.send(HOME, "кофе 230", MANUAL, "1", "Такси")
        assert not self.p()["dupe"]
        self.send(HOME, "Такси 230", MANUAL, "1", "Транспорт")
        assert self.p()["dupe"] and "Строка 1" in self.msg
        self.ok(
            "Повтор после смены категории",
            "Разные названия разрешены, повтор распознан и после смены категории",
        )
        self.send(
            HOME, HIST, "3", "Новая сумма", "1600", HIST, "3", "Удалить запись", "Да, удалить"
        )
        assert stats(self.p(), DAY)["cash"] == 1542000
        self.ok("Правка и удаление", "Баланс пересчитан до 15 420 ₽")
        self.start()
        self.send(BUY, "хочу купить мышку за 4500")
        assert "676,47" in self.msg
        self.send("Перераспределить")
        cap = limits(self.p(), DAY)
        assert (
            cap["Покупки"] == 450000
            and sum(cap.values()) == sum(self.p()["limits"].values())
            and not self.p()["log"]
        )
        self.ok(
            "Проверка покупки за 4 500 ₽", "941,17 → 676,47 ₽ в день, перенос лимита без списания"
        )
        self.send(BUY, "ноутбук 80к")
        assert "Перераспределить" not in str(self.kb)
        self.ok("Слишком дорогая покупка", "Перенос лимитов недоступен")
        self.send(HOME, INC, "подарили 5000", CHOOSE_EXTRA, PART, "2000", "1")
        assert stats(self.p(), DAY)["cash"] == 1900000 and self.p()["income"] == 4000000
        self.ok("Разовый доход", "2 000 ₽ на цель, 3 000 ₽ в бюджет")
        self.send(GOALS)
        assert "2 000 ₽ из 18 000 ₽" in self.msg and "5 333,34" in self.msg
        self.ok("Прогресс накоплений", "2 000 ₽ из 18 000 ₽, три взноса")
        self.send(HOME, SUB, "Добавить подписку", "Иви; 299; 15", "В этом месяце")
        assert stats(self.p(), DAY)["reserve"] == 29900 and "Завтра" in reminder(self.p(), DAY)
        self.ok("Резерв и напоминание", "За день до оплаты отложено 299 ₽")
        self.send(HOME, "Иви 299", OK, SUB, "Оплачено", "1")
        assert (
            stats(self.p(), DAY)["reserve"] == 0
            and stats(self.p(), DAY)["spent"]["Подписки"] == 29900
        )
        self.ok("Двойная оплата подписки", "В истории только одно списание 299 ₽")
        self.start()
        self.send(ADD, "метро без цены")
        assert not self.p()["log"] and self.p()["state"] == "expense"
        self.ok("Ввод без суммы", "Запрошено уточнение, расхода нет")
        self.send("карта 1111 2222 3333 4444")
        assert "реквизиты" in self.msg and "1111" not in str(self.p())
        self.events[-1][0] = "[синтетический номер удалён]"
        self.ok("Номер карты во вводе", "Отклонён до сохранения")
        self.send("такси 3700", OK)
        assert "лимит превышен на 200 ₽" in self.msg
        self.ok("Превышение лимита", "Перерасход по такси 200 ₽")
        self.send(SET, "Платежи", "20 числа заплатить за квартиру 12к")
        assert stats(self.p(), DAY)["free"] == 30000
        self.send(HOME, "общага 12000", OK)
        assert stats(self.p(), DAY)["free"] == 30000
        self.ok("Погашение обязательного платежа", "Резерв снят без повторного вычета")
        self.send(BUD, d=date(2027, 1, 1))
        a = stats(self.p(), date(2027, 1, 1))
        assert a["reserve"] == 490000 and not a["spent"] and a["cash"] == 30000
        self.ok("Смена года", "Лимиты обновились, остаток перенесён")
        assert nextday(date(2028, 2, 1), 31) == date(2028, 2, 29)
        assert nextday(date(2027, 2, 1), 31) == date(2027, 2, 28)
        self.ok("Короткий месяц", "31-е переносится на последний день февраля")
        assert schedule("5 25000,20 15000", 4000000) == [[5, 2500000], [20, 1500000]]
        assert amount("1 234,56") == 123456
        for space in (" ", "  ", "\u00a0", "\u202f", "\u2009", "\u2007"):
            assert amount(f"10{space}000") == 1000000
            assert amount(f"57{space}342 ₽") == 5734200
            assert amount(f"1{space}002{space}003,05") == 100200305
            assert amount(f"две штуки по 10{space}000") == 2000000
            assert advisor.combined_income(f"57{space}342 + 10{space}000") == [5734200, 1000000]
        assert schedule("5 числа 10 000, 20 числа 57 342", 6734200) == [[5, 1000000], [20, 5734200]]
        for invalid in ("-10 000", "10 00", "57 34 2", "10\n000", "10 000 57 342"):
            try:
                amount(invalid)
            except InputError:
                continue
            raise AssertionError(invalid)
        for s in ["-1", "100 USD", "1,5 миллиарда", "0"]:
            try:
                amount(s)
            except InputError:
                continue
            raise AssertionError(s)
        self.ok("Рубли и копейки", "1 234,56 ₽ принято, четыре неверные суммы отклонены")
        self.start()
        self.send("кофе 222")
        self.db.reply(self.user, OK, DAY, 97)
        assert self.db.reply(self.user, OK, DAY, 97) is None and len(self.p()["log"]) == 1
        self.ok("Повторная доставка сообщения", "Одна операция вместо двух")
        self.db.model = Classifier(offline=True)
        self.send(ADD, "неизвестное 150")
        assert "отключена" in self.msg and "Прочее" in self.msg
        self.db.model = self.model
        self.ok("Модель недоступна", "Ручная проверка, данные не списаны")
        assert self.model.predict(["булочка"])[0] == "Продукты"
        self.ok("Повтор после добавления примера", "Булочка попала в продукты")
        self.send(HOME, SET, "Удалить данные", "Да, удалить всё")
        assert self.p() == default() and self.db.load(self.user - 1)[0]["log"]
        self.ok("Удаление профиля", "Соседний профиль сохранён")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "state.sqlite"
            db = BotDB(path, self.model)
            db.save(42, dict(default(), state="q0"), 0)
            db.reply(42, "такси 300", DAY)
            db.db.close()
            db = BotDB(path, self.model)
            assert db.load(42)[0]["state"] == "review" and db.load(43)[0] == default()
            db.db.close()
        self.ok("Перезапуск SQLite", "Черновик восстановлен у нужного пользователя")
        asyncio.run(self.mock())
        self.ok(
            "Маршрутизация aiogram", "Личный текст принят, фото отклонено, группа проигнорирована"
        )
        self.start(False)
        self.send("хрумки 150, чипсы 100, газява 80, досуг 300", OK)
        assert self.p()["limits"] == {"Продукты": 33000, "Развлечения": 30000}
        old = self.p()
        old["draft"][0]["cat"] = "Подписки"
        old["limits"] = aggregate(old["draft"])
        self.db.save(self.user, old, 0)
        self.send("/recheck")
        assert self.p()["draft"][0]["cat"] == "Продукты"
        assert self.p()["limits"]["Подписки"] == 15000
        self.send(OK)
        assert self.p()["limits"] == {"Продукты": 33000, "Развлечения": 30000}
        self.ok("Проверка старого списка", "Категория исправлена, сумма 630 ₽ сохранилась")
        self.start()
        self.send("хрумки 150", MANUAL, "1", "Кафе", HOME, "хрумки 180")
        assert self.p()["pending"][0]["cat"] == "Продукты"
        self.send(MANUAL, "1", "Кафе", OK, "ХРУМКИ 200")
        assert self.p()["pending"][0]["cat"] == "Кафе"
        self.start(False)
        self.send("хрумки 200")
        assert self.p()["draft"][0]["cat"] == "Продукты"
        self.ok("Личные исправления", "Только подтверждённая правка и только в своём профиле")
        self.start(False)
        self.send("питбайк 200000, метро 1700, досуг 300, Иви 299")
        old = self.p()
        assert old["draft"][0]["cat"] == "Покупка транспорта"
        old["draft"][0]["cat"] = old["draft"][2]["cat"] = "Подписки"
        self.db.save(self.user, old, 0)
        self.send("/recheck", OK)
        assert self.p()["limits"] == {"Транспорт": 170000, "Развлечения": 30000, "Подписки": 29900}
        assert total(self.p()["draft"]) == 20229900
        self.ok("Покупка транспорта", "Питбайк учтён разово, на проезд осталось 1 700 ₽ в месяц")
        count = 0
        for title, variants in SERVICES.items():
            for label in [title, *variants.split("|")]:
                items = parse(label + " 299", self.model)
                assert len(items) == 1 and items[0]["n"] == 29900, label
                assert items[0]["cat"] == "Подписки" and service_title(items[0]["name"]) == title, (
                    label
                )
                count += 1
        self.ok(
            "Справочник подписок",
            f"{len(SERVICES)} сервисов, проверены все варианты написания ({count})",
        )
        self.start(False)
        self.send(
            "Яндекс Еда 700, МТС связь 180, Сбер 250, зюбряка 150, подписка на новый сервис 350"
        )
        assert [r["cat"] for r in self.p()["draft"]] == [
            "Доставка",
            "Связь",
            "Прочее",
            "Прочее",
            "Подписки",
        ]
        assert "Проверь" in self.msg and not self.p()["subs"]
        self.ok(
            "Защита от ложной подписки", "Неясные названия отмечены для проверки. Резерв не создан"
        )
        self.start()
        self.send(SUB, "Добавить подписку", "Сбер Прайм; 299; 20", "В этом месяце")
        self.send("Добавить подписку", "SberPrime; 299; 20")
        assert len(self.p()["subs"]) == 1 and "Уже есть" in self.msg
        self.send(HOME, "SberPrime 299", OK, SUB, "Оплачено", "1")
        a = stats(self.p(), DAY)
        assert a["reserve"] == 0 and a["spent"]["Подписки"] == 29900
        self.ok("Один сервис под двумя именами", "Сбер Прайм и SberPrime дали одно списание 299 ₽")
        self.start(False)
        self.send(
            "продукты 12к, общага 4900, такси 3500, кино 1200, питбайк 200000, театр 400000",
            OK,
            "Помогают родители",
            CONT,
            "67 тыс",
            "5 числа вся сумма",
            "общежитие",
            "40 тыс",
            "связь 650, общага 3000",
            "на пк 600 тыс к августу",
        )
        assert self.p()["state"] == "frequency" and "400 000 ₽" in self.msg
        self.send(ONCE, MONTHLY)
        p = self.p()
        assert p["limits"]["Развлечения"] == 120000 and total(p["draft"]) == 62160000
        assert monthly_room(p) == 4475000 and sum(p["limits"].values()) == 2225000
        assert "75 000 ₽" in self.msg and "выше месячного дохода" in self.msg
        self.ok(
            "Крупная разовая трата",
            "В лимите остались 1 200 ₽ на кино, прогноз взноса показан до подтверждения",
        )
        self.send(OK)
        assert stats(self.p(), DAY)["free"] == 3635000
        self.send("связь 650", OK)
        assert stats(self.p(), DAY)["free"] == 3635000
        self.ok(
            "Счёт и месячный лимит",
            "Оплата связи из резерва не уменьшает свободные деньги повторно",
        )
        self.send(GOALS, "Новая цель", "на пк 600000")
        assert (
            self.p()["goals"][-1]["end"] is None
            and "без срока" in self.msg
            and "44 750 ₽" in self.msg
        )
        self.ok("Цель без даты", "Показан общий бюджет для активных целей")
        self.start(False)
        self.send("кино 1200, театр 90000", *STEPS[2:11], SKIP, MONTHLY, OK)
        assert self.p()["limits"]["Развлечения"] == 9120000
        self.send("/recheck", ONCE, HOME)
        assert self.p()["limits"]["Развлечения"] == 9120000
        self.send("/recheck", ONCE, OK)
        assert self.p()["limits"]["Развлечения"] == 120000 and not self.p()["log"]
        self.ok(
            "Пересмотр сохранённого плана",
            "Отмена оставляет лимиты без изменений, подтверждение сохраняет новый план",
        )
        self.start()
        self.send(BUY, "Хочу купить айфон за 120 тысяч", "Начать копить")
        assert "Айфон · 120 000 ₽" in self.msg and "Без срока" in str(self.kb)
        self.send("31.02.2027")
        assert len(self.p()["goals"]) == 1 and "Такой даты нет" in self.msg
        self.send("к августу")
        g = self.p()["goals"][-1]
        assert (g["name"], g["n"], g["end"]) == ("айфон", 12000000, "2027-08-01")
        assert len(self.p()["goals"]) == 2 and not self.p()["log"]
        self.ok("Из покупки в цель", "Название и цена перенесены, указать нужно только срок")
        self.send(
            HOME, BUY, "игровую мышку за 4500 рублей", "Другой вариант", "Начать копить", HOME
        )
        assert len(self.p()["goals"]) == 2
        self.send(BUY, "айфон 15 за 75000", "Начать копить", "Без срока")
        g = self.p()["goals"][-1]
        assert g["name"] == "айфон 15" and g["n"] == 7500000 and g["end"] is None
        self.ok(
            "Отмена и номер модели", "Отмена не создаёт цель. Модель 15 и цена 75 000 ₽ разделены"
        )
        self.send(HOME, BUY, "4500,50", "Начать копить")
        assert self.p()["state"] == "purchase_name"
        self.send("мышка", "01.04.2027")
        g = self.p()["goals"][-1]
        assert (g["name"], g["n"], g["end"]) == ("мышка", 450050, "2027-04-01")
        self.ok("Известна только цена", "При вводе названия и даты сохранились копейки")
        self.start()
        self.send(ADD, "Купил энергос за 150, чипсы за 120, сигареты за 250 и дошик за 80")
        assert [r["cat"] for r in self.p()["pending"]] == ["Продукты"] * 4
        self.send(OK)
        assert stats(self.p(), DAY)["spent"]["Продукты"] == 60000
        self.ok("Продукты одним сообщением", "Четыре позиции на 600 ₽")
        self.send(
            ADD,
            "Барбершоп 1800, цветы девушке 3500, бензин 2000, штраф за парковку 1500, корм для кота 700",
        )
        cats = ["Уход за собой", "Подарки", "Автомобиль", "Штрафы", "Питомцы"]
        assert [r["cat"] for r in self.p()["pending"]] == cats
        assert total(self.p()["pending"]) == 950000
        assert Classifier(offline=True).predict([r["name"] for r in self.p()["pending"]]) == cats
        self.ok("Бытовые траты", "Пять категорий на 9 500 ₽ с моделью и без неё")
        self.send(OK, HIST, "9", MANUAL, "Прочее")
        assert self.p()["log"][-1]["cat"] == "Прочее"
        self.send(HIST, "9", MANUAL, "Питомцы")
        a = stats(self.p(), DAY)
        assert len(self.p()["log"]) == 9 and a["cash"] == 590000 and a["spent"]["Питомцы"] == 70000
        self.ok("Смена категории в истории", "Сумма, число записей и текущий остаток сохранены")
        self.send(ADD)
        for bad in ("Потратил минус 500 рублей на продукты", "Такси -500", "кофе 180, такси −500"):
            self.send(bad)
            assert "отрицательной" in self.msg and self.p()["state"] == "expense"
        assert stats(self.p(), DAY)["cash"] == 590000
        self.ok("Минус словом или знаком", "Ввод отклонён, остаток прежний")
        self.start(False)
        self.send("/help", GOALS, BACK, BACK)
        assert self.p()["state"] == "q0"
        self.send(*STEPS)
        for section in HELP_PAGES:
            self.send(HELP, section)
            assert "Открыть раздел" in str(self.kb)
            self.send("Открыть раздел")
            assert self.p()["state"] not in ("help", "help_page")
            self.send(HOME)
        assert not self.p()["log"]
        self.ok("Инструкция", "Все разделы открываются без финансовых операций")
        self.send(SET, "Анкета", "Источники дохода", BACK, BACK)
        assert self.p()["state"] == "settings"
        self.send(GROUP, "Такси", BACK, BACK)
        assert self.p()["state"] == "settings"
        self.send(LOCK, "Такси")
        assert "🔒 Такси" in str(self.kb) and "Такси" in self.msg
        self.send(BACK, "Лимиты")
        assert "🔒 Такси" in str(self.kb)
        self.send("🔒 Такси", "3000")
        assert self.p()["limits"]["Такси"] == 300000 and "Такси" in self.p()["locked"]
        self.ok("Навигация и защита", "Защита видна в двух меню и допускает ручную смену лимита")
        self.send(
            HOME,
            GOALS,
            "Новая цель",
            "BMW M5 12000000 к февралю", "01.02.2027",
            "Новая цель",
            "По шагам",
            "iPhone 17 Pro Max 256 гигабайт",
            "120000",
            "Без срока",
        )
        a, b = self.p()["goals"][-2:]
        assert (a["name"], a["n"], a["end"]) == ("BMW M5", 1200000000, "2027-02-01")
        assert b["name"] == "iPhone 17 Pro Max 256 гигабайт" and b["n"] == 12000000
        self.ok(
            "Модель в названии цели",
            "Номер модели и объём памяти сохранились, цена выделена отдельно",
        )
        self.send(
            "2",
            "В мечты",
            "2",
            "Приоритет",
            "Высокий",
            "2",
            "Изменить цель",
            "Стоимость",
            "110000",
            BACK,
        )
        p = self.p()
        assert p["goals"][1]["dream"] and list(allocation(p, DAY, 5000000)) == [b["id"]]
        assert "128 000 ₽" in self.msg
        self.ok(
            "Мечта и приоритет",
            "Мечта исключена, активная цель с высоким приоритетом финансируется первой",
        )
        self.send(
            HOME,
            INC,
            "подарили 50000", CHOOSE_EXTRA,
            PART,
            "20%",
            "1",
            "Ещё на цель",
            "50%",
            "2",
            "Завершить распределение",
        )
        p = self.p()
        assert accrued(p, p["goals"][0]) == 1000000 and accrued(p, p["goals"][2]) == 2000000
        assert stats(p, DAY)["extra"] == 0 and stats(p, DAY)["daily"] == 3600000 // 17
        self.ok(
            "Один подарок на две цели",
            "10 000 и 20 000 ₽ распределены, 20 000 ₽ входят в дневной ориентир",
        )
        self.send(HIST)
        assert self.msg.count("№") == 1 and "14-12-26" in self.msg and "20 000 ₽" in self.msg
        self.send(UNDO)
        assert not self.p()["log"] and len(self.p()["goals"]) == 3
        self.ok("Отмена распределения", "Связанные поступление и взносы отменяются вместе")
        self.send(INC, "выигрыш 1000000", CHOOSE_EXTRA, CASH, BUY, "мышка за 4500».")
        assert (
            "🟢" in self.msg
            and "Выигрыш" not in self.msg
            and "Перераспределить" not in str(self.kb)
        )
        self.send("Записать покупку", OK)
        assert stats(self.p(), DAY)["cash"] == 101150000 and stats(self.p(), DAY)["daily"] == 101150000 // 17
        self.ok(
            "Покупка из выигрыша",
            "Разовые деньги покрывают покупку без сокращения такси, ориентир пересчитан",
        )
        self.send(GOALS, "Распределить")
        assert len(self.p()["log"]) == 2
        self.send(OK)
        assert stats(self.p(), DAY)["saved"] == 12800000
        self.send(UNDO)
        assert stats(self.p(), DAY)["saved"] == 0
        self.ok(
            "Распределение по приоритетам",
            "План применяется только после подтверждения, предусмотрена отмена",
        )
        self.start()
        self.send(
            ADD,
            ", ".join(f"такси {i}" for i in range(10, 28)),
            OK,
            INC,
            "зарплата 5000", CHOOSE_EXTRA,
            CASH,
            HIST,
        )
        assert self.kb[0] == ["19", "18", "17", "16"] and self.msg.count("№") == 8
        self.send("Следующая →")
        assert self.kb[0][0] == "11"
        self.send("В конец ⏭")
        assert "№1 🔴" in self.msg
        self.send("⏮ В начало", "Фильтры", "💵 Доходы")
        assert self.msg.count("№") == 1 and "№19" in self.msg
        self.ok("Сквозные номера", "Перелистывание и фильтр доходов сохраняют номера")
        self.send(
            ALL,
            "Фильтры",
            PERIOD,
            "01-12-26 14-12-26",
            SEARCH,
            "№12",
            "12",
            "Удалить запись",
            "Да, удалить",
            HIST,
        )
        assert "№12" not in self.msg and "всего 18" in self.msg
        self.send(UNDO, HIST, SEARCH, "21")
        assert "№12" in self.msg
        self.ok(
            "Поиск и восстановление",
            "Период, поиск по номеру и сумме, восстановление удалённой операции",
        )
        self.start()
        self.send("тг премиум 350, Яндекс плюс 399", OK, SUB)
        assert "Из расходов" in str(self.kb) and not self.p()["subs"]
        self.send("Из расходов", "1", "25", "В этом месяце")
        assert "нашёл оплату" in self.msg and stats(self.p(), DAY)["reserve"] == 0
        self.send("Добавить подписку", "Telegram Premium; 350; 30", "Со следующего")
        assert "30.01.27" in self.msg and paid(self.p(), DAY, self.p()["subs"][1])
        self.send("2", "Оплачено")
        assert "Уже учтено" in self.msg and len(self.p()["log"]) == 2
        self.ok(
            "Подписка из расходов",
            "Уже записанная оплата отмечена и при запуске графика со следующего месяца",
        )
        self.send(BACK, "Добавить подписку", "Иви; 299; 27", "Со следующего", "3", "Оплачено")
        assert "27.01.27" in self.msg and len(self.p()["log"]) == 2
        self.send("Да, учесть")
        assert len(self.p()["log"]) == 3 and stats(self.p(), DAY)["reserve"] == 0
        self.ok("Досрочная оплата", "Списание только после отдельного подтверждения")
        self.send(
            "3", "Изменить подписку", "Цена", "300", "Изменить подписку", "День списания", "26"
        )
        assert self.p()["subs"][2]["day"] == 26 and self.p()["log"][-1]["n"] == 29900
        self.ok("Изменение подписки", "Новый тариф не меняет старый платёж")
        self.start()
        for j in range(21):
            self.send(
                SUB if not j else HOME,
                *([SUB] if j else []),
                "Добавить подписку",
                f"Сервис {j}; 50; 22",
                "В этом месяце",
            )
        assert len(self.p()["subs"]) == 21 and "21." in self.msg
        self.send("← Предыдущие")
        assert "9." in self.msg
        self.ok("Больше двадцати подписок", "21 сервис на трёх страницах")
        self.start()
        self.send("такси 230", OK)
        compact_summary, confirmation = self.msg.split("\n\n", 1)
        assert len(compact_summary.splitlines()) == 4 and 'Свободно — 15 770 ₽' in compact_summary and "15 770 ₽" in compact_summary
        assert "Такси — 230 ₽" in confirmation and len(confirmation) < 135
        self.send(UNDO)
        assert stats(self.p(), DAY)["cash"] == 1600000
        self.ok("Короткая сводка", "После расхода видны сумма и остаток, отмена возвращает 230 ₽")
        self.start()
        self.send(BUY, "хочу купить мерс за 2 ляма")
        assert self.p()["price"] == 200000000 and "🔴" in self.msg
        self.send(ADD_DREAM)
        assert self.p()["goals"][-1]["dream"] and self.p()["goals"][-1]["n"] == 200000000
        self.ok(
            "Цена автомобиля", "Два ляма распознаны как 2 000 000 ₽, мечта вне месячного бюджета"
        )
        for phrase, v in [
            ("2К", 2000),
            ("2 т.", 2000),
            ("2 тысячи", 2000),
            ("полтора косаря", 1500),
            ("1 млн 200 тысяч", 1200000),
            ("полляма", 500000),
            ("сотка", 100),
            ("пятихатка", 500),
            ("два с половиной миллиона", 2500000),
            ("два лимона", 2000000),
            ("сотку тысяч", 100000),
            ("2.5 млн", 2500000),
        ]:
            assert amount(phrase) == v * 100, phrase
        self.send(HOME, ADD, "Купил два лимона за сотку")
        assert self.p()["pending"][0]["n"] == 10000
        self.ok("Денежные сокращения", "Проверены порядок разряда и отличия от количества товара")
        self.send(HOME, ADD, "за ремонт полтос")
        assert "50 000 ₽" in str(self.kb) and not self.p()["log"]
        self.send("50 000 ₽")
        assert self.p()["pending"][0]["n"] == 5000000 and not self.p()["log"]
        self.ok("Неоднозначная сумма", "Запрошено уточнение до сохранения расхода")
        self.start()
        self.send(
            ADD,
            "метро 8, кино 30, такси 2000, вода 55, чай 70, такси 123, кофе 300, дошик 900",
            OK,
            HIST,
            SEARCH,
            "8",
        )
        assert [s.split(".")[0] for s in self.kb[0]] == ["8", "1"] and "−900 ₽" in self.msg and self.msg.count("14-12-26") == 1
        self.send(SEARCH, "№8")
        assert [s.split(".")[0] for s in self.kb[0]] == ["8"]
        self.send(SEARCH, "8р")
        assert [s.split(".")[0] for s in self.kb[0]] == ["1"]
        self.send(SEARCH, "2к")
        assert [s.split(".")[0] for s in self.kb[0]] == ["3"]
        self.send(SEARCH, "14.12.26")
        assert self.msg.count("№") == 8
        self.ok(
            "Универсальный поиск", "Точный номер, номер с суммой, только сумма, сокращение и дата"
        )
        self.send("8", RENAME, "iPhone 17 Pro Max")
        assert "iPhone 17 Pro Max" in self.msg and self.p()["log"][7]["n"] == 90000
        self.send(UNDO)
        assert self.p()["log"][7]["name"] == "дошик" and free_text(stats(self.p(), DAY)) in self.msg
        self.ok("Правка названия", "Регистр сохранён, отмена возвращает в главное меню")
        self.start()
        self.send(GOALS, DREAMS, ADD_DREAM, "Когда-нибудь в Японию", BACK)
        assert "Японию" not in self.msg and "18 000 ₽" in self.msg
        self.send(DREAMS, "1", "Начать копить", "полляма", "Высокий")
        assert "Японию" in self.msg and self.p()["goals"][1]["n"] == 50000000
        self.ok("Мечта без цены", "Стоимость и приоритет заданы при переходе в цели")
        self.send("1", SAVE, "2к", GOALS, "1", "В мечты", "Оставить на мечте")
        assert stats(self.p(), DAY)["cash"] == 1400000
        self.send("1", "Начать копить", "Средний", "1", "В мечты", "Вернуть в бюджет")
        assert stats(self.p(), DAY)["cash"] == 1600000 and not accrued(
            self.p(), self.p()["goals"][0]
        )
        self.send(UNDO)
        assert stats(self.p(), DAY)["cash"] == 1400000
        self.ok("Возврат накоплений", "Проверены оба выбора при переносе в мечты и отмена возврата")
        self.start()
        self.send(
            GOALS,
            "1",
            "Изменить цель",
            "Стоимость",
            "12к",
            BACK,
            "Новая цель",
            "Монитор 28к",
            DREAMS,
            ADD_DREAM,
            "PlayStation 5 за 55к",
            HOME,
            INC,
            "подарили сотку тысяч", CHOOSE_EXTRA,
        )
        assert "5 000 ₽" in self.msg and "PlayStation 5" in self.msg and PICK_PLAN in str(self.kb)
        self.send(PICK_PLAN)
        assert not self.p()["log"]
        self.send(OK)
        assert stats(self.p(), DAY)["cash"] == 2100000 and stats(self.p(), DAY)["saved"] == 9500000
        self.send(UNDO)
        assert not self.p()["log"] and self.p()["goals"][2]["dream"]
        self.ok(
            "Две цели и мечта",
            "Из 100 000 ₽ отложено 95 000 ₽ после подтверждения, проверена отмена",
        )
        self.start()
        self.send(INC, "Выйнгрышь 1 млн", CHOOSE_EXTRA, CASH, HIST)
        assert "Выигрыш" in self.msg
        self.send(HOME, SET, PROFILE_DELETE)
        assert "компьютера" not in self.msg
        self.send("Да, удалить всё")
        assert self.p() == default()
        self.ok(
            "Опечатка и сброс",
            "Правка названия поступления и удаление тестового профиля после подтверждения",
        )
        self.start()
        self.send(
            ADD, "Потратил 350 на бабл ти, 800 на кальянку, 500 на донат в кс и 250 на самокат"
        )
        assert [r["cat"] for r in self.p()["pending"]] == [
            "Кафе",
            "Развлечения",
            "Развлечения",
            "Транспорт",
        ]
        assert "Кальянка →" in self.msg and "1 900 ₽" in self.msg
        self.send(
            OK,
            ADD,
            "Залетел в пятёрку потратил 1500, потом взял шаву за 300 и вызвал яндекс го за 450",
        )
        assert [r["cat"] for r in self.p()["pending"]] == ["Продукты", "Кафе", "Такси"]
        self.send(OK, HIST)
        assert all(
            v in self.msg for v in ("Поход в магазин «Пятёрочка»", "Шаурма", "Такси", "Кальянка")
        )
        assert "вызвал" not in self.msg and "Залетел" not in self.msg
        self.ok("Разговорные покупки", "В истории сохранены короткие названия семи покупок")

        self.start()
        self.send(
            ADD, "пс5 за 55к, PS5 за 55к, iPhone 17 Pro Max 256 ГБ за 120к, RTX 5090 за 250 тысяч"
        )
        pending = self.p()["pending"]
        assert [x["name"] for x in pending] == [
            "PS5",
            "PS5",
            "iPhone 17 Pro Max 256 ГБ",
            "RTX 5090",
        ]
        assert total(pending) == 48000000 and all(r["cat"] == "Техника" for r in pending)
        assert self.p()["dupe"] and "Строка 2" in self.msg
        for item in ("PS5", "PS 5", "RTX 5090", "iPhone 17"):
            self.send(HOME, ADD, item)
            assert self.p()["state"] == "expense"
        self.ok("Цифры в моделях", "Техника распознана, без цены номер модели не списывается")

        self.start()
        self.send(
            ADD, "Бенз 2500, переобувка 3000, незамерзайка 400, мойка 700, замена масла 5000", OK
        )
        assert stats(self.p(), DAY)["spent"] == {"Автомобиль": 1160000}
        self.send(
            ADD, "авто полторы тысячи, каршеринг 2500, заказ из Самоката 900, купил самокат за 1500"
        )
        assert [x["cat"] for x in self.p()["pending"]] == [
            "Транспорт",
            "Транспорт",
            "Доставка",
            VEHICLE,
        ]
        self.send(HOME, ADD, "метро 70, самокат 10000")
        assert "Прокат" in str(self.kb) and len(self.p()["log"]) == 5
        self.send(VEHICLE)
        assert [x["cat"] for x in self.p()["pending"]] == ["Транспорт", VEHICLE]
        assert total(self.p()["pending"]) == 1007000
        self.send(HOME, ADD, "самокат 10000", "Прокат")
        assert self.p()["pending"][0]["cat"] == "Транспорт"
        self.ok("Контекст транспорта", "Обслуживание, каршеринг, покупка и аренда разделены")

        self.start()
        self.send(ADD, "Продуктыы 1500, барбершопп 1800, таксии 350, развличения 2000, кросовки 7к")
        assert "Развлечения → Развлечения" in self.msg and "Кроссовки → Одежда" in self.msg
        self.send(OK, ADD, "кракозябра 1500")
        assert "в строке 1." in self.msg and not self.p()["dupe"]
        self.send(FIX, "бамбуля 1500, кракозябра 700")
        assert "в строках 1, 2." in self.msg and not self.p()["dupe"]
        self.send(FIX, "пятёрочка 1500")
        assert not self.p()["dupe"]
        self.send(FIX, "продукты 1500")
        assert self.p()["dupe"]
        self.send("Всё равно записать")
        assert stats(self.p(), DAY)["spent"]["Продукты"] == 300000
        self.ok(
            "Опечатки и повторы",
            "Разные покупки на одинаковую сумму разрешены, повтор можно подтвердить",
        )

        self.start()
        self.send(BUY, "мерс за 2 ляма", "квартиру за 12 лимонов", "игровую мышку за 2,5к")
        assert "Игровая мышь — 2 500 ₽" in self.msg and not self.p()["log"]
        self.send("Записать покупку", OK)
        assert self.p()["log"][0]["cat"] == "Техника"
        self.send(UNDO)
        assert not self.p()["log"]
        self.ok("Сравнение покупок", "Три запроса подряд, записана только подтверждённая покупка")

        self.start()
        self.send(GOALS, "1", "Изменить цель", "Название")
        assert "памяти" not in self.msg
        self.send("Поездка", "Изменить цель", "Срок")
        for bad in ("31.04.2027", "30 февраля", "29.02.2027"):
            assert "Такой даты нет" in self.send(bad)
        self.send("01.08.2027", d=date(2026, 12, 21))
        assert "223 дн." in self.msg
        self.send(BACK, d=date(2026, 12, 22))
        assert "222 дн." in self.msg
        self.send("1", "5к")
        assert OK in str(self.kb) and not self.p()["log"]
        self.send(BACK, "5к", OK)
        assert stats(self.p(), DAY)["saved"] == 500000
        self.send(UNDO)
        assert stats(self.p(), DAY)["saved"] == 0
        self.ok("Срок и быстрый взнос", "Дни пересчитаны, деньги учтены только после подтверждения")

        self.start()
        self.send(INC, "выигрыш 100000", CHOOSE_EXTRA, CASH, INC, "Продал компьютер за 100к")
        assert not self.p()["dupe"]
        self.send(
            HOME,
            GOALS,
            "Новая цель",
            "Ноутбук 600к",
            HOME,
            INC,
            "Продал компьютер за 100к", CHOOSE_EXTRA,
            PART,
            "3000",
            "1",
            "Ещё на цель",
            "50%",
            "2",
        )
        assert "51 500 ₽" in self.msg and "48 500 ₽" in self.msg
        self.send("Завершить распределение")
        a = stats(self.p(), DAY)
        assert a["inc"] == 20000000 and a["saved"] == 5150000 and a["free"] == 16450000
        self.send(UNDO, INC, "Выигрыш 100к")
        assert self.p()["dupe"] and stats(self.p(), DAY)["saved"] == 0
        self.ok(
            "Распределение дохода",
            "Половина от 97 000 ₽ равна 48 500 ₽, отмена восстанавливает остаток",
        )

        self.start()
        self.send(
            GOALS,
            "Новая цель",
            "Ноутбук 600к",
            "2",
            "Изменить цель",
            "Приоритет",
            "Высокий",
            DREAMS,
            ADD_DREAM,
            "Поездка за 120к",
            ADD_DREAM,
            "Домашний кинотеатр за 200к",
            HOME,
            INC,
            "Подарили 3 ляма", CHOOSE_EXTRA,
        )
        assert self.msg.index("Ноутбук") < self.msg.index("Наушники") < self.msg.index("Поездка")
        self.send(PICK_PLAN, ONLY_GOALS)
        assert "Поездка" not in self.msg and not self.p()["log"]
        self.send(OK)
        assert stats(self.p(), DAY)["saved"] == 61800000 and len(goal_ids(self.p(), True)) == 2
        self.send(UNDO, INC, "Подарили 3 ляма", CHOOSE_EXTRA, PICK_PLAN, OK)
        assert stats(self.p(), DAY)["saved"] == 93800000 and not goal_ids(self.p(), True)
        self.send(UNDO)
        assert len(goal_ids(self.p(), True)) == 2 and not self.p()["log"]
        self.ok(
            "Несколько мечтаний", "Приоритеты соблюдены, мечты можно исключить до подтверждения"
        )

        self.start()
        self.send(
            SUB,
            "Добавить подписку",
            "Иви; 299; 20",
            "В этом месяце",
            HOME,
            INC,
            "подарок 100к", CHOOSE_EXTRA,
            CASH,
            ADD,
            "ремонт 20000",
            OK,
            BUD,
        )
        legacy = self.p()
        assert stats(legacy, DAY)["daily"] == 9570100 // 17
        legacy["log"][0].pop("budgeted")
        self.db.save(self.user, legacy, 0)
        self.send(BUD)
        a = stats(self.p(), DAY)
        assert a["daily"] == 0 and a["reserve"] == 29900 and DAILY in str(self.kb)
        self.send(DAILY, "100000")
        assert self.p()["state"] == "daily"
        self.send("17000")
        assert stats(self.p(), DAY) == a
        self.send(OK)
        now = stats(self.p(), DAY)
        assert now["daily"] == 100000 and now["extra"] == a["extra"] - 1700000
        assert all(now[k] == a[k] for k in ("free", "inc", "spent", "saved", "reserve", "cash"))
        self.send(HIST)
        assert "На повседневные расходы" in self.msg
        self.send(UNDO)
        assert stats(self.p(), DAY) == a
        self.ok(
            "Деньги на каждый день",
            "Выделено по 1 000 ₽ в день без повторного дохода или расхода, проверена отмена",
        )

        self.start()
        self.send(SUB, "Добавить подписку", "Spotify; 299; 32")
        assert "от 1 до 31" in self.msg
        self.send("Яндекс Плюс; 399; 31", "В этом месяце", "Добавить подписку")
        for name in ("Kinopoisk", "Яндекс Музыка", "Яндекс Книги"):
            assert "входит" in self.send(name + "; 399; 25")
        assert len(self.p()["subs"]) == 1
        self.send("Яндекс Диск; 99; 20", "В этом месяце")
        assert len(self.p()["subs"]) == 2
        self.send("1", "Оплачено", "1", "Оплачено")
        assert "Уже учтено" in self.msg and "⚠" not in self.msg
        self.send(HOME, ADD, "Кинопоиск 399", OK, SUB)
        assert "Из расходов" not in str(self.kb)
        self.ok(
            "Состав подписки",
            "Второй график для сервиса в Плюсе не создан, отдельная услуга разрешена",
        )

        self.start()
        self.send(SUB, "Добавить подписку", "Иви; 299; 31", "В этом месяце")
        for dt, want in [
            (date(2027, 2, 1), "28.02.27"),
            (date(2028, 2, 1), "29.02.28"),
            (date(2028, 4, 1), "30.04.28"),
            (date(2028, 5, 1), "31.05.28"),
        ]:
            self.send(HOME, SUB, d=dt)
            assert want in self.msg and self.p()["subs"][0]["day"] == 31
        assert goal("Поездка 50к к 29 февраля 2028", DAY)["end"] == "2028-02-29"
        self.ok(
            "Календарь подписок", "Короткий месяц не меняет день списания для остальных месяцев"
        )
        self.start()
        self.send(
            ADD,
            "Закинул 500 на стим, взял капуч на вынос за 220, сходил в Эрмитаж за 600 и отдал 1500 за чистку зубов",
        )
        data = self.p()["pending"]
        assert [r["name"].casefold() for r in data] == [
            "пополнение steam",
            "капучино навынос",
            "посещение эрмитажа",
            "чистка зубов",
        ]
        assert [r["cat"] for r in data] == ["Развлечения", "Кафе", "Развлечения", "Здоровье"]
        assert total(data) == 282000
        self.send(OK, HIST)
        assert "Пополнение Steam" in self.msg and "Чистка зубов" in self.msg
        self.ok("Смешанный порядок слов", "Суммы до и после названий, четыре записи на 2 820 ₽")

        self.start()
        self.send(ADD, "Купил жижу за 700, тишку за 2500, кроссы за 8000 и шаверму за 350")
        assert "Жидкость для вейпа" in str(self.kb) and not self.p()["log"]
        self.send("Жидкость для вейпа")
        data = self.p()["pending"]
        assert [r["cat"] for r in data] == ["Прочее", "Одежда", "Одежда", "Кафе"]
        assert [r["name"].casefold() for r in data] == [
            "жидкость для вейпа",
            "футболка",
            "кроссовки",
            "шаурма",
        ]
        assert total(data) == 1155000 and not self.p()["log"]
        self.send(FIX, "жижа 400", "Незамерзающая жидкость")
        assert self.p()["pending"][0]["cat"] == "Автомобиль"
        self.ok("Неоднозначное название", "Два значения слова, остальные позиции и суммы сохранены")

        self.start()
        self.send(ADD, "бамбуля 120, метро 70, кракозябра 350", CLARIFY)
        assert self.p()["state"] == "refine_pick"
        self.send("3", BACK, "3", "шаурма")
        assert self.p()["pending"][2] == dict(name="шаурма", n=35000, cat="Кафе")
        self.send("кофе", OK)
        assert stats(self.p(), DAY)["spent"] == {"Кафе": 47000, "Транспорт": 7000}
        self.start(False)
        self.send("кракозябра 600", CLARIFY, "бенз", OK)
        assert self.p()["limits"] == {"Автомобиль": 60000}
        self.ok("Уточнение строки", "Проверены список расходов и первичная анкета")

        self.start()
        self.send(BUY, "Моник за 30 косарей")
        assert "Монитор" in self.msg
        self.send(HOME, ADD, "Моник 13000", OK, "Монитор 13000")
        assert (
            self.p()["dupe"]
            and "Строка 1" in self.msg
            and "Монитор — 13 000 ₽" in self.msg
            and "№1" in self.msg
        )
        self.send(FIX, "Футболку 1800, тишка 1800")
        assert self.p()["dupe"] and "в строке 1" in self.msg
        p = self.p()
        p["log"][0]["name"] = "моник"
        self.db.save(self.user, p, 0)
        self.send(FIX, "Монитор 13000")
        assert self.p()["dupe"] and self.p()["log"][0]["name"] == "моник"
        self.ok(
            "Дубли после нормализации",
            "Совпадение с историей и внутри списка, исходные записи сохранены",
        )

        self.start()
        self.send(
            ADD, "Отдал 3500 за репетитора по вышке, 150 за распечатку курсача и 800 за канцелярию"
        )
        assert all(
            x in self.msg
            for x in ("Репетитор по высшей математике", "Распечатка курсовой", "Канцелярия")
        )
        assert all(r["cat"] == "Учёба" for r in self.p()["pending"])
        for key, want in (
            ("видюху", "видеокарта"),
            ("клаву", "клавиатура"),
            ("красную рубашку", "красная рубашка"),
            ("упаковку воды", "упаковка воды"),
            ("химчистку салона", "химчистка салона"),
            ("iPhone 17 Pro Max 256 ГБ", "iPhone 17 Pro Max 256 ГБ"),
        ):
            assert short_title(key) == want, (key, short_title(key))
        self.ok(
            "Русские падежи",
            "Изменяется главное слово с определениями, сохраняются зависимые слова и модели",
        )

        self.start()
        self.send(ADD, "— Ремонт 50000\\\\.,")
        assert total(self.p()["pending"]) == 5000000
        self.send(FIX, "Кофе 12,75.../")
        assert total(self.p()["pending"]) == 1275
        for invalid in (
            "-500 на такси",
            "—500 на такси",
            "- полляма на мотоцикл",
            ".5 на кофе",
            "Кофе ,5",
            "Такси -500.",
            "Кофе 100, такси -300/",
            "минус 500 на продукты",
        ):
            self.send(HOME, ADD, invalid)
            assert self.p()["state"] == "expense" and not self.p()["log"]
        self.send("Одолжил у друга 500")
        assert self.p()["state"] == "expense" and "доход" in self.msg
        self.send("Одолжил другу 500")
        assert "Выданный заём" in self.msg and not self.p()["log"]
        self.ok(
            "Шум во вводе",
            "Сохранены копейки, отрицательные суммы и обратное направление займа отклонены",
        )

        self.start()
        self.send(
            GOALS,
            "Ноутбук 600к",
            "Поездка в Турцию 120к",
            "Айфон 120к",
            HOME,
            INC,
            "Подарок 858к", CHOOSE_EXTRA,
            PICK_PLAN,
            OK,
            GOALS,
        )
        assert len(achieved(self.p())) == 4 and not goal_ids(self.p()) and DONE in str(self.kb)
        self.send("Путешествие по Азии 350к 29.02.2028", "Новый компьютер 250к")
        assert "1. Путешествие" in self.msg and "2. Новый компьютер" in self.msg
        self.send(
            HOME,
            INC,
            "Подарок 50000", CHOOSE_EXTRA,
            FULL,
            "1",
            GOALS,
            DREAMS,
            "BMW M5 за 12 млн",
            "Съездить в Японию за 350к",
            "Открыть кофейню",
            "Домашний кинотеатр за 200к",
            "Проектор за 45000",
            "Игровое кресло за 30000",
        )
        assert len(goal_ids(self.p(), True)) == 6
        self.send(HOME, INC, "Бабушка подарила 3 ляма", CHOOSE_EXTRA)
        assert all(x in self.msg for x in ("Проектор", "Игровое кресло", "1 825 000 ₽"))
        self.send(PICK_PLAN, ONLY_GOALS)
        assert "2 450 000 ₽" in self.msg and "Проектор" not in self.msg
        self.send(BACK, PICK_PLAN, OK)
        assert (
            len(achieved(self.p())) == 10
            and not goal_ids(self.p())
            and len(goal_ids(self.p(), True)) == 2
        )
        self.db.save(-1, self.p(), 0)
        for action in (GOALS, DONE, "Следующие →"):
            page, _ = self.db.reply(-1, action, DAY)
        assert "Проектор" in page and "Игровое кресло" in page
        self.send(UNDO)
        assert (
            len(achieved(self.p())) == 4
            and len(goal_ids(self.p())) == 2
            and len(goal_ids(self.p(), True)) == 6
        )
        self.ok(
            "Подарок 3 млн ₽",
            "Четыре достижения, две цели и четыре доступные мечты. Остаток подарка 1 825 000 ₽",
        )

        p = self.p()
        self.send(GOALS, DONE, "1")
        assert "14.12.2026" in self.msg
        self.send("Удалить из достижений", "Да, удалить")
        assert (
            len(achieved(self.p())) == 3
            and stats(self.p(), DAY) == stats(p, DAY)
            and self.p()["log"] == p["log"]
        )
        self.send(self.p()["undo_button"])
        assert len(achieved(self.p())) == 4
        self.ok(
            "Удаление достижения",
            "Дата в карточке, взносы и баланс сохранены, удаление можно отменить",
        )

        self.start()
        self.send(ADD, "Такси 321", OK)
        button = self.p()["undo_button"]
        assert button.startswith("Отменить №") and "Такси" in self.msg and "321 ₽" in self.msg
        self.send(BUD)
        from bot import emphasis, keyboard

        assert (
            self.msg.startswith("💰 Текущий остаток — 15 679 ₽")
            and len(self.msg.splitlines()) <= 10
        )
        assert "Осталось по категориям" not in self.msg and button in str(self.kb)
        bold = emphasis(self.msg)[0]
        assert (
            bold.type == "bold"
            and bold.offset == 0
            and bold.length == len(self.msg.splitlines()[0].encode("utf-16-le")) // 2
        )
        keyboard(self.kb)
        self.send(HOME)
        assert button not in str(self.kb) and not self.p().get("undo")
        self.send(button)
        assert "недоступна" in self.msg and len(self.p()["log"]) == 1
        self.send(BUD)
        self.send(CATEGORIES)
        assert "Такси — 3 179 ₽" in self.msg
        self.send(BACK, RESERVE)
        assert "платежей пока нет" in self.msg
        self.send(BACK, HOME, ADD, "Кино 200", OK)
        button = self.p()["undo_button"]
        self.send(HIST)
        assert button in str(self.kb)
        self.send(button)
        assert len(self.p()["log"]) == 1 and not self.p().get("undo")
        self.ok(
            "Бюджет и отмена",
            "После первого перехода отмена доступна, после второго исчезает",
        )

        self.start()
        self.send(ADD, "Кофе 100", OK)
        button = self.p()["undo_button"]
        self.send(ADD, "Бургер 150", OK, button)
        assert "недоступна" in self.msg and len(self.p()["log"]) == 2
        button = self.p()["undo_button"]
        from unittest.mock import patch

        assert UNDO_SECONDS == 300
        with patch("dialog.time.time", return_value=self.p()["undo_until"]):
            self.send(BUD)
            assert button not in str(self.kb)
            self.send(button)
            assert len(self.p()["log"]) == 2 and not self.p().get("undo")
        self.ok("Срок отмены", "Устаревшая кнопка и истёкшие пять минут не меняют записи")

        self.start()
        self.send(ADD, "Кофе 200", OK)
        old = self.p()["undo_button"]
        self.send(INC, "Подарок 3000", CHOOSE_EXTRA, CASH)
        new = self.p()["undo_button"]
        assert old != new and old not in str(self.kb) and new in str(self.kb)
        self.send(old)
        assert len(self.p()["log"]) == 2 and new in str(self.kb)
        self.send(new)
        assert stats(self.p(), DAY)["cash"] == 1580000 and len(self.p()["log"]) == 1
        self.ok("Замена отмены", "Новое поступление заменяет отмену расхода")

        from unittest.mock import Mock

        editor = Mock()
        editor.advise.side_effect = lambda tip, informal: tip
        editor.last_error = ""
        editor.available = False
        self.model.qwen = editor
        self.start()
        self.send(ADD, "кофе 350, такси 3700", OK)
        old = self.p()["undo_button"]
        before = self.p()
        self.send(ASK_Z)
        assert self.kb == [[BACK, HOME]] and "5 из 5" in self.msg and len(MENU) == 2
        for q in [
            "Напиши реферат про бюджет",
            "Два плюс два?",
            "Какая погода?",
            "Удали мою историю",
            "Добавь расход такси 200",
            "/nothing",
            old,
        ]:
            self.send(q)
            assert "5 из 5" in self.msg and not editor.advise.called
        self.send("Бро, я в этом месяце вообще нормально трачу или пора тормозить?")
        assert "сверх лимита на 200 ₽" in self.msg and "4 из 5" in self.msg
        assert editor.advise.call_args.args[1] is True
        self.send("Сколько я проедаю в кафешках?")
        assert "350 ₽" in self.msg and "Кафе" in self.msg
        self.send("А вчера?")
        assert "нет" in self.msg and "3 из 5" in self.msg
        self.send("Сколько я трачу на такси?")
        assert "3 700 ₽" in self.msg and "2 из 5" in self.msg
        self.send("Что такое подушка безопасности?")
        assert "32 700 ₽" in self.msg and "1 из 5" in self.msg
        self.send("На чём сэкономить 5 тысяч?")
        assert "5 000 ₽" in self.msg and "закончились" in self.msg
        assert len(self.p()["z_context"]) == 3
        self.send("Как мой бюджет?")
        assert self.msg == advisor.EXHAUSTED and editor.advise.call_count == 5
        for field in (
            "log",
            "limits",
            "subs",
            "income",
            "goals",
            "last",
            "opening",
            "bills",
            "locked",
        ):
            assert before[field] == self.p()[field], field
        self.ok(
            "Спросить Z",
            "Пять ответов, уточнения и посторонние вопросы бесплатны, бюджет неизменен",
        )

        self.send(HOME, ASK_Z)
        assert self.msg == advisor.EXHAUSTED and "z_context" not in self.p()
        self.send("Сколько на руках?", d=DAY + timedelta(days=1))
        assert "4 из 5" in self.msg
        self.start()
        self.send(ASK_Z)
        assert "5 из 5" in self.msg
        self.ok(
            "Суточный лимит",
            "Смена дня обновляет лимит, пользователи разделены, меню очищает контекст",
        )
        self.send(BACK, GOALS, "Новый компьютер 250000", HOME, ASK_Z, "Как быстрее накопить?")
        assert "О какой цели" in self.msg and "5 из 5" in self.msg
        self.send("2")
        assert "250 000 ₽" in self.msg and "4 из 5" in self.msg
        self.send("А если по тридцатке?")
        assert "9 мес." in self.msg and "30 000 ₽" in self.msg
        self.send("А если я сейчас сразу сотку закину?")
        assert "100 000 ₽" in self.msg and "3 из 5" in self.msg
        self.send("100000")
        assert "150 000 ₽" in self.msg and "5 мес." in self.msg and not self.p()["log"]
        self.send(BACK, ASK_Z, "А если по тридцатке?")
        assert "2 из 5" in self.msg and "9 мес." not in self.msg
        self.ok(
            "Контекст консультаций", "Сценарий с ежемесячным и разовым взносами без записи в журнал"
        )

        self.send("А если родители начнут давать мне 50 тысяч вместо 40?")
        assert "50 000 ₽" in self.msg and "29 100 ₽" in self.msg and "23 100 ₽" in self.msg
        assert self.p()["income"] == 4000000
        self.ok("Сценарий дохода", "Прогноз с сохранением исходного плана")
        self.start()
        self.send(
            SUB,
            "Добавить подписку",
            "Иви; 299; 15",
            "В этом месяце",
            HOME,
            ASK_Z,
            "Сколько я трачу на подписки за год и от чего можно отказаться?",
        )
        assert "3 588 ₽" in self.msg and "299 ₽" in self.msg
        self.send(HOME, SET, LOCK, "Такси", HOME, ASK_Z, "На чём сэкономить 10000?")
        assert "Под защитой — Такси" in self.msg and "Такси —" not in self.msg
        self.ok("Подписки и защита", "Годовые тарифы рассчитаны, защищённые категории исключены")
        editor.advise.side_effect = TimeoutError()
        self.send("Что такое финансовая подушка?")
        assert "Лимит сохранён" in self.msg and "3 из 5" in self.msg
        editor.advise.side_effect = None
        editor.advise.return_value = "Советую отложить 99999 ₽."
        self.send("Как мой бюджет?")
        assert "99999" not in self.msg and "3 из 5" in self.msg
        del self.model.qwen
        self.send("На чём можно сэкономить?")
        assert "Лимит сохранён" in self.msg
        self.ok(
            "Отказ модели", "При сбое и выдуманных числах показан расчёт без списания консультации"
        )
        self.start()
        self.send(ADD, "Кофе 250, бургер 500, такси 700", OK)
        tomorrow = DAY + timedelta(days=1)
        self.send(ADD, "Кофе 300, такси 100", OK, d=tomorrow)
        self.model.qwen = editor
        editor.advise.side_effect = lambda tip, informal: tip
        self.send(ASK_Z, "Сколько потратил на кофе вчера?", d=tomorrow)
        assert "250 ₽" in self.msg and "750 ₽" not in self.msg
        self.send("А на такси?", d=tomorrow)
        assert "Вчера" in self.msg and "700 ₽" in self.msg
        self.send("А сегодня?", d=tomorrow)
        assert "Сегодня" in self.msg and "100 ₽" in self.msg
        self.ok("Период расходов", "Уточнение сохраняет категорию или период предыдущего вопроса")

        with tempfile.TemporaryDirectory() as tmp:
            path = str(Path(tmp) / "test.sqlite")
            db = BotDB(path, model=self.model)
            db.save(1, self.p(), 100)
            db.db.close()
            db = BotDB(path, model=self.model)
            assert db.reply(1, "Сколько на руках?", tomorrow, mid=100) is None
            msg, _ = db.reply(1, "Сколько на руках?", tomorrow, mid=101)
            assert "1 из 5" in msg
            db.db.close()
        del self.model.qwen
        self.ok(
            "Перезапуск консультаций",
            "Счётчик сохраняется, повторное сообщение не списывает консультацию",
        )
        self.start()
        self.model.qwen = editor
        asyncio.run(self.mock(advisor_user=self.user))
        del self.model.qwen
        self.ok(
            "Telegram и Спросить Z",
            "Вход и выход, клавиатура, консультация и бесплатный отказ в тестовом чате",
        )
        self.start()
        p = self.p()
        day = date(2026, 12, 21)
        p.update(
            income=6700000,
            limits={"Жильё": 3009700},
            goals=[
                dict(id="asia", name="Путешествие по Азии", n=35000000, end="2028-02-29"),
                dict(id="pc", name="Новый компьютер", n=25000000),
            ],
            opening=26102700,
        )
        record(p, day, "save", "Путешествие по Азии", 5000000, goal="asia")
        ids(p)
        self.db.save(self.user, p, 0)
        self.model.qwen = editor
        self.send(
            ASK_Z, "Как мне быстрее накопить на мои цели?", "1", "На чем можно сэкономить?", d=day
        )
        self.send(
            "А если я буду подрабатывать и буду получать по 35 тыс в мес когда я накоплю?", d=day
        )
        assert all(
            x in self.msg
            for x in (
                "67 000 ₽ + 35 000 ₽ = 102 000 ₽",
                "71 903 ₽",
                "55 000 ₽",
                "15 → 6 мес.",
                "9 мес. быстрее",
                "16 903 ₽",
                "8 мес.",
            )
        )
        used = self.p()["z_used"]
        self.send("Это доп деньги к основному доходу?", d=day)
        assert "Да, я прибавил" in self.msg and "102 000 ₽" in self.msg
        self.send("Не если я буду получать 67 + 35 тыс насколько быстрее я накоплю?", d=day)
        assert "15 → 6 мес." in self.msg and self.p()["z_used"] == used
        assert all(self.p()[k] == p[k] for k in ("income", "limits", "goals", "log"))
        self.ok(
            "Подработка",
            "Прибавка идёт на выбранную цель. Подтверждение и повторный расчёт не тратят консультации",
        )
        for q in (
            "67к+35к",
            "67 плюс 35 тыс",
            "67000 + 35 тыс",
            "67 000 руб + 35 000 рублей",
            "67 тыс + 35",
        ):
            assert advisor.combined_income(q) == [6700000, 3500000], q
        assert advisor.combined_income("67 тыс + 35 ₽") == [6700000, 3500]
        for q in ("67 + 35 долларов", "67 + 35%", "67+35+10", "67+35 тыс в неделю"):
            try:
                advisor.combined_income(q)
            except InputError:
                continue
            raise AssertionError(q)
        self.ok("Две суммы", "Учтены общие единицы, рубли, пробелы и явные множители")
        self.send("А если я буду получать 35 тыс в месяц?", d=day)
        assert "весь доход" in self.msg and self.p()["z_used"] == used
        self.send("Всего", d=day)
        assert "4 903 ₽" in self.msg and "62 мес." in self.msg
        self.send("Это доп деньги к основному доходу?", d=day)
        assert "102 000 ₽" in self.msg and self.p()["z_used"] == used + 1
        self.send("Если мой доход станет 35 тысяч вместо 67?", d=day)
        assert "4 903 ₽" in self.msg and self.p()["income"] == 6700000
        del self.model.qwen
        self.ok("Замена дохода", "Уточнение при неоднозначности и пересчёт без изменения анкеты")
        self.start()
        self.send(INC, "57 342")
        assert self.p()["state"] == "inchoice" and self.p()["sum"] == 5734200
        self.send(HOME, BUY, "Монитор за 10 000")
        assert self.p()["state"] == "offer" and "10 000 ₽" in self.msg
        self.send(HOME, GOALS, "Ноутбук 57 342 к марту", "01.03.2027")
        assert self.p()["goals"][-1]["n"] == 5734200
        self.send(HOME, ADD, "10 000")
        assert "Вижу сумму 10 000 ₽" in self.msg and not self.p()["log"]
        self.send("Ремонт 10 000,50 рублей, такси 57 342,05 ₽")
        assert [row["n"] for row in self.p()["pending"]] == [1000050, 5734205]
        self.send(FIX, "Ремонт 10 000", OK, HIST, SEARCH, "10 000 ₽")
        assert "Ремонт" in self.msg and stats(self.p(), DAY)["cash"] == 600000
        self.ok("Пробелы в суммах", "Проверены доход, покупка, цель, расход с копейками и поиск")
        return self.report

    async def mock(self, advisor_user=None):
        from aiogram import Bot
        from aiogram.types import Update
        from bot import router
        from unittest.mock import AsyncMock
        from aiogram.client.session.aiohttp import AiohttpSession

        session = AiohttpSession()
        session.make_request = AsyncMock(return_value=True)
        async with Bot(str(999999) + ":" + "x" * 35, session=session) as b:
            dp = router(self.db)
            if advisor_user:
                for i, text in enumerate(
                    ("/menu", ASK_Z, "Как мой бюджет?", "Напиши реферат", BACK), 1
                ):
                    update = Update.model_validate(
                        dict(
                            update_id=i,
                            message=dict(
                                message_id=i,
                                date=1750000000,
                                chat=dict(id=advisor_user, type="private"),
                                text=text,
                            ),
                        ),
                        context={"bot": b},
                    )
                    await dp.feed_update(b, update)
                    answer = session.make_request.call_args.args[1]
                    keys = [[button.text for button in row] for row in answer.reply_markup.keyboard]
                    if i in (1, 5):
                        assert keys == MENU
                    else:
                        assert keys == [[BACK, HOME]]
                        assert ("5 из 5" if i == 2 else "4 из 5") in answer.text
                assert session.make_request.await_count == 5
                return
            for i, (typ, content) in enumerate(
                [
                    ("private", {"text": "/start"}),
                    (
                        "private",
                        {"photo": [dict(file_id="x", file_unique_id="y", width=5, height=6)]},
                    ),
                    ("group", {"text": "такси 12"}),
                ],
                1,
            ):
                u = Update.model_validate(
                    dict(
                        update_id=i,
                        message=dict(
                            message_id=i, date=1750000000, chat=dict(id=999, type=typ), **content
                        ),
                    ),
                    context={"bot": b},
                )
                await dp.feed_update(b, u)
            assert session.make_request.await_count == 2
            assert "текстом" in session.make_request.call_args.args[1].text
            before = self.db.load(999)
            voice = Update.model_validate(dict(update_id=4, message=dict(
                message_id=4, date=1750000000, chat=dict(id=999,type="private"),
                voice=dict(file_id="x",file_unique_id="y",duration=3))), context={"bot": b})
            await dp.feed_update(b, voice)
            assert session.make_request.call_args.args[1].text == VOICE_REPLY
            assert self.db.load(999) == before


if __name__ == "__main__":
    report = TestRun().run()
    if "--export" in sys.argv:
        Path("../Проверки.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf8"
        )
        Path("../Проверки.txt").write_text(
            "Авант • результаты локального прогона\nСинтетические данные. Расчётная дата 14.12.2026. Сетевые вызовы Telegram заменены тестовым адаптером.\n\n"
            + "\n".join(
                f"{i:02}. OK   {r['scenario']} — {r['result']}" for i, r in enumerate(report, 1)
            ),
            encoding="utf8",
        )

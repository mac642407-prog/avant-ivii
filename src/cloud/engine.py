"""Адаптер синхронного диалога для асинхронных D1 и Workers AI."""

import json
import re
from dialog import BotDB, default
from model import Classifier
from local_qwen import NAMES, PROMPT, corrected

AI_MODEL = "@cf/qwen/qwen3.8-27b"


class NeedAI(BaseException):
    """Приостановка до получения ответа модели, за пределами обработки ошибок ввода."""


class AI:
    def __init__(self):
        self.available = True
        self.cache = {}
        self.last_error = ""
        self.answers = {}

    def ask(self, system, text, length):
        key = (system, text, length)
        if key in self.answers:
            return self.answers[key]
        if len(self.answers) >= 2:
            return None
        raise NeedAI(key)

    def advise(self, tip, informal):
        return self.ask(
            "Выбери формат подсказки. A — без заголовка, B — с пометкой «Совет» для рекомендации. "
            "Верни только A или B. " + ("Стиль разговорный." if informal else "Стиль нейтральный."),
            tip,
            140,
        )

    def predict(self, labels):
        if not labels:
            return {}
        result = self.ask(
            PROMPT + ' Верни только JSON вида {"rows":[{"c":0,"t":""}]}.',
            json.dumps(labels, ensure_ascii=False),
            min(800, 80 * len(labels) + 70),
        )
        try:
            rows = json.loads(result[result.index("{") : result.rindex("}") + 1])["rows"]
            if len(rows) != len(labels):
                raise ValueError()
            out = {}
            for name, row in zip(labels, rows):
                idx = row["c"]
                if type(idx) != int or not 0 <= idx < len(NAMES):
                    raise ValueError()
                out[name] = (NAMES[idx], corrected(name, row.get("t", "")))
            return out
        except (AttributeError, TypeError, KeyError, ValueError):
            self.last_error = "invalid"
            return {}


class RemoteModel(Classifier):
    def __init__(self):
        super().__init__(offline=True)
        self.ready = True
        self.qwen = AI()

    def _infer(self, strings):
        from model import EXAMPLES

        return [
            next(
                (
                    c
                    for c, (_, words) in EXAMPLES.items()
                    if c != "Подписки" and s.lower() in words.split("|")
                ),
                "Прочее",
            )
            for s in strings
        ]


class Session(BotDB):
    def __init__(self, data, mid):
        self.data = data
        self.previous = mid
        self.model = RemoteModel()
        self.saved = None

    def load(self, user):
        return (json.loads(self.data) if self.data else default(), self.previous)

    def save(self, user, p, mid):
        self.saved = json.dumps(p, ensure_ascii=False, separators=(",", ":"))

    def erase(self, user):
        self.saved = None

    async def respond(self, user, text, day, mid, infer):
        while True:
            try:
                msg, keys = self.reply(user, text, day, mid)
                return telegram_message(user, msg, keys)
            except NeedAI as exc:
                key = exc.args[0]
                try:
                    value = await infer(*key)
                except Exception:
                    value = None
                self.model.qwen.answers[key] = value


def telegram_message(user, msg, keys):
    out = {
        "chat_id": user,
        "text": msg,
        "reply_markup": {
            "keyboard": [[{"text": s} for s in row] for row in keys],
            "resize_keyboard": True,
        }
        if keys
        else {"remove_keyboard": True},
    }
    match = re.search(r"^💰 Текущий остаток — [^\n]+", msg, re.M)
    if match:
        out["entities"] = [
            dict(
                type="bold",
                offset=len(msg[: match.start()].encode("utf-16-le")) // 2,
                length=len(match[0].encode("utf-16-le")) // 2,
            )
        ]
    return out

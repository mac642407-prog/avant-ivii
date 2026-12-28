"""Денежные выражения. Все замены выполняются до выделения сумм."""

import re
from decimal import Decimal


class InputError(ValueError):
    pass


class Ambiguous(InputError):
    def __init__(self, prompt, options):
        super().__init__(prompt)
        self.options = options

    @classmethod
    def amounts(cls, text, match, options):
        return cls(
            f"«{match[0]}» — какую сумму ты имеешь в виду?",
            {
                f"{n:,} ₽".replace(",", " "): text[: match.start()] + str(n) + text[match.end() :]
                for n in options
            },
        )


ONES = dict(
    zip(
        "ноль один два три четыре пять шесть семь восемь девять десять одиннадцать двенадцать тринадцать четырнадцать пятнадцать шестнадцать семнадцать восемнадцать девятнадцать".split(),
        range(20),
    )
)
ONES.update({"одна": 1, "одну": 1, "две": 2, "полтора": Decimal("1.5"), "полторы": Decimal("1.5")})
TENS = dict(
    zip(
        "двадцать тридцать сорок пятьдесят шестьдесят семьдесят восемьдесят девяносто".split(),
        range(20, 100, 10),
    )
)
HUNDREDS = dict(
    zip(
        "сто двести триста четыреста пятьсот шестьсот семьсот восемьсот девятьсот".split(),
        range(100, 1000, 100),
    )
)
WORDS = {**ONES, **TENS, **HUNDREDS, "сотку": 100, "сотка": 100, "сотни": 100}
WORD = "|".join(WORDS)
# Разделяем разряды только по три цифры. Перенос строки разделяет покупки.
INTEGER = r"(?:\d{1,3}(?:[ \u00a0\u2000-\u200a\u202f]+\d{3})+(?!\d)|\d+)"
DIGITS = rf"{INTEGER}(?:[.,]\d{{1,2}})?"
SPELLED = rf"(?:{WORD})(?:\s+(?:{WORD})){{0,2}}(?:\s+с половиной)?"
COUNT = rf"(?:{DIGITS}|{SPELLED})"
BIG = r"(?:миллион(?:а|ов)?|млн|лям(?:а|ов)?|лимон(?:а|ов)?|мульт(?:а|ов)?)"
SMALL = r"(?:тыс(?:яч(?:[иуа]|ами)?)?|тыщ(?:а|и)?|к[ао]с[аы]р(?:ь|я|ей|ями|ям|ях|евич(?:а|ей|и|ам|ами|ах|ем|у)?)|штук(?:и|а|у)?|[тtкk])"
MULT = re.compile(rf"(?<![\w.,])({COUNT})\s*({BIG}|{SMALL})\b\.?", re.I)
FIXED = {
    r"пол\s*[- ]?(?:миллиона|ляма|лимона)": 500000,
    r"полторушк[ау]|полторашк[ау]": 1500,
    r"пятихатк[ау]|пятисотк[ау]": 500,
    r"сотк[ау]|сотенку": 100,
    r"к[ао]с[аы]р(?:[ья]|евич)|тысяч[ау]|тыщ[ау]": 1000,
    r"лям|миллион": 1000000,
}
UNCERTAIN = {r"полтос(?:а)?": (50, 50000), r"десятк[ау]": (10, 10000), r"сотк[ау]": (100, 100000)}
MONEY = r"(?:руб(?:ль|ля|лей)?|р|₽)"


def number(t):
    if t[0].isdigit():
        return Decimal("".join(t.split()).replace(",", "."))
    words = t.removesuffix(" с половиной").split()
    return Decimal(sum(WORDS[w] for w in words)) + (Decimal(".5") if " с половиной" in t else 0)


def normalize(text, *, onboarding=False):
    s = text.strip()
    if re.search(r"\d(?:[^\W\d_]+)\b", s):
        for suffix in re.findall(r"\d([^\W\d_]+)\b", s):
            if not re.fullmatch(rf"{BIG}|{SMALL}|{MONEY}|числа|го|дней|дня|день|шт|гб|gb|мес", suffix, re.I):
                raise InputError("Что означает единица после числа? Напиши сумму в рублях.")
    s = re.sub(r"\bшт\.?(?=\s+по\b)", "штук", s, flags=re.I)
    s = re.sub(r"\b(\d+)\s+сот(?:ни|ен)\b", lambda m: str(int(m[1]) * 100), s, flags=re.I)
    if len(s) > 1000:
        raise InputError("Сократи сообщение до 1000 символов.")
    # Число предметов перед отдельной ценой не является суммой.
    s = re.sub(
        rf"(?<!\w)({COUNT})\s+(лимон(?:а|ов)?|штук[аи]?)\s+за\s+",
        lambda m: ("лимоны" if m[2].lower().startswith("лимон") else "покупка") + " за ",
        s,
        flags=re.I,
    )

    def product(m):
        count = number(m[1].lower())
        unit = number(m[2].lower())
        return "покупка за " + format(count * unit, "f")

    s = re.sub(rf"(?<!\w)({COUNT})\s+штук[аи]?\s+по\s+({COUNT})(?!\w)", product, s, flags=re.I)

    # Оставляем запятую-разделитель между покупками.
    def scaled(m):
        scale = 1000000 if re.fullmatch(BIG, m[2], re.I) else 1000
        v = number(m[1].casefold()) * scale
        if v != int(v) or v > 99999999:
            raise InputError("Слишком большая сумма или лишние знаки после запятой.")
        return str(int(v))

    s = MULT.sub(
        lambda m: (
            m[0]
            if m[2].lower() == "к"
            and re.match(
                r"\s+(?:январ|феврал|март|апрел|ма[йяю]|июн|июл|август|сентябр|октябр|ноябр|декабр)",
                s[m.end() :],
                re.I,
            )
            and m[0].lower().endswith(" к")
            else scaled(m)
        ),
        s,
    )
    s = re.sub(
        r"(?<!\d)(\d{1,2}000000)\s+(\d{1,3}000)(?!\d)", lambda m: str(int(m[1]) + int(m[2])), s
    )
    for word, options in UNCERTAIN.items():
        m = re.search(rf"\b(?:{word})\b", s, re.I)
        if not m:
            continue
        if re.match(rf"\s*{MONEY}\b", s[m.end() :], re.I):
            s = s[: m.start()] + str(options[0]) + s[m.end() :]
        elif not (
            options[0] == 100
            and (onboarding or m[0].casefold() == s.casefold() or re.search(r"лимон|кофе|такси|проезд|чипс|дошик|булочк", s, re.I))
        ):
            raise Ambiguous.amounts(s, m, options)
    for pattern, n in FIXED.items():
        s = re.sub(rf"\b(?:{pattern})\b", str(n), s, flags=re.I)
    # Цифры уже готовы для разбора. Отдельное преобразование «000» в 0
    # разрушало суммы вроде «10 000» ещё до проверки цены.
    s = re.sub(
        rf"(?<!\w)({SPELLED})(?=\s*(?:{MONEY}\b|$|[,;]))",
        lambda m: format(number(m[1].casefold()), "f"),
        s,
        flags=re.I,
    )
    if re.search(
        r"\d\s*(?:лям\w*|лимон\w*|мил\w*|мл\w*|к[ао]с[аы]р\w*|тугр\w*|фунт\w*|бакс\w*|баков|попуга\w*|фантик\w*|тенге|у\\.е|ты[сщ]\w*|[кk]{2}|лярд\w*|ярд\w*|мрд|млрд|трлн|бакс\w*)\b",
        s,
        re.I,
    ):
        raise InputError("Не разобрал разряд суммы. Напиши цену цифрами в рублях.")
    return s

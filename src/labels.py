"""Короткие названия операций. Словарь работает и без локального анализатора."""

import re
from functools import lru_cache

from model import label_key
from services import service_title
from slang import InputError, FIXED, UNCERTAIN, WORD

VERBS = (
    r"(?:закинул|кинул|внес|внёс|пополнил|скинул|потратил|истратил|израсходовал|"
    r"отдал|выложил|заплатил|платил|оплатил|уплатил|купил|взял|брал|приобр[её]л|заказал|"
    r"докупил|списал|зан[её]с|оставил|пустил|вызвал|"
    r"сходил|съездил|заехал|заш[её]л|залетел|прикупил|отвалил|спустил|потратился|потратилась|"
    r"ушло|ушли|обошл(?:ось|ась)|обош[её]лся)[аи]?"
)

ALIASES = {
    "монитор": "моник|моника|монику|монитор",
    "клавиатура": "клава|клаву|клавиатуру",
    "видеокарта": "видюха|видюху|видяха|видяху|видеокарту",
    "оперативная память": "оперативка|оперативку|озу",
    "компьютер": "комп|компа|компу",
    "ноутбук": "ноут|ноута",
    "телефон": "мобила|мобилу",
    "наушники": "наушники|наушников",
    "кроссовки": "кросовки|кроссы|кроссовкам",
    "футболка": "тишка|тишку|футболку",
    "бензин": "бенз|бенза|бензина",
    "шаурма": "шаву|шава|шавуху|шавуха|шаурму|шаверму|шаверма|шавухи",
    "капучино": "капуч|капучино|каппучино|капуча",
    "капучино навынос": "капуч на вынос|капуч навынос|капучино на вынос|капучино навынос",
    "Пополнение Steam": "стим|steam|пополнение стим|пополнение стима|пополнение steam|баланс steam",
    "Посещение Эрмитажа": "эрмитаж|в эрмитаж|посещение эрмитажа|вход в эрмитаж",
    "чистка зубов": "чистку зубов|чистка зубов",
    "репетитор по высшей математике": "репетитора по вышке|репетитор по вышке|репетитора по высшей математике",
    "распечатка курсовой": "распечатку курсача|распечатка курсача|распечатку курсовой",
    "канцелярия": "канцелярию|канцтовары",
    "жидкость для вейпа": "жижу для вейпа|жидкость для вейпа|жижка для вейпа|жижа для вейпа|для вейпа",
    "жижа": "жижка|жижку|жижу",
    "незамерзающая жидкость": "незамерзайку|незамерзайка|незамерзайки|незамерзающая жидкость|омывайка|омывайку",
    "химчистка салона": "химчистку салона",
    "автомойка": "мойка авто|мойка автомобиля|автомойку",
    "переобувка шин": "переобувка|переобувку|переобувку шин",
    "кальянка": "кальянку",
    "кальянная": "кальянную",
    "игровая мышь": "игровую мышку|игровая мышка|игровую мышь",
    "мышь": "мышку|мышка",
    "машина": "машину",
    "квартира": "квартиру",
    "развлечения": "развличения",
    "Донат в КС": "донат в кс",
    "такси": "яндекс го|яндекс.go|яндекс.го|yandex go",
    "кракозябра": "кракозябру|крокозябра|крокозябру",
    "бебра": "бебру",
    "абракадабра": "абракадабру",
    "энергетик": "энергос|энергоса",
    "газировка": "газява|газяву",
    "общежитие": "общага|общагу|общаге",
}
TITLES = {label_key(word): title for title, words in ALIASES.items() for word in words.split("|")}


@lru_cache(maxsize=1)
def morphology():
    try:
        import pymorphy3

        return pymorphy3.MorphAnalyzer()
    except (ImportError, OSError):
        return None


def nominative(text):
    # Изменяем только главное существительное и его определения.
    # В «чистку зубов» зависимое слово должно остаться в родительном падеже.
    words = text.split()
    if not words or not re.fullmatch("[а-яёА-ЯЁ]+", words[0]) or words[0].isupper():
        return text
    morph = morphology()
    if morph is None:
        return text
    head = []
    for word in words[:4]:
        if not re.fullmatch("[а-яёА-ЯЁ]+", word) or word.isupper():
            return text
        p = morph.parse(word)[0]
        if p.tag.POS not in ("NOUN", "ADJF") or {"Name", "Surn", "Geox", "Abbr"}.intersection(
            p.tag.grammemes
        ):
            return text
        head.append(p)
        if p.tag.POS == "NOUN":
            break
    if not head or head[-1].tag.POS != "NOUN":
        return text
    noun = head[-1]
    if noun.tag.case not in ("accs", "datv", "ablt", "loct") and not (
        noun.tag.case == "gent" and noun.tag.animacy == "anim"
    ):
        return text
    if noun.tag.case == "accs" and any(
        x.tag.case == "nomn" and x.tag.number == noun.tag.number and x.tag.POS == "NOUN"
        for x in morph.parse(noun.word)
    ):
        return text
    if not noun.is_known and not noun.word.endswith(("ку", "ру", "лу")):
        return text
    for i, p in enumerate(head):
        target = {"nomn", noun.tag.number}
        if p.tag.POS == "ADJF" and noun.tag.number == "sing" and noun.tag.gender:
            target.add(noun.tag.gender)
        form = p.inflect(target)
        if not form:
            return text
        words[i] = form.word.capitalize() if words[i][0].isupper() else form.word
    return " ".join(words)


@lru_cache(maxsize=512)
def short_title(name):
    name = " ".join(name.split())
    if service_title(name):
        return name
    name = re.sub(rf"^(?:(?:потом|затем|{VERBS}|в|на)\s+)+", "", name, flags=re.I)
    name = re.sub(rf"\s+{VERBS}$", "", name, flags=re.I)
    key = label_key(name)
    if key in ("пятерку", "пятерке", "пятерочка", "пятерочке", "пятерочку"):
        return "Поход в магазин «Пятёрочка»"
    if re.fullmatch(r"(?:ps|пс)\s*\d", key):
        return "PS" + key[-1]
    if key in TITLES:
        return TITLES[key]
    # Числа и обозначения моделей сохраняются.
    if re.search(r"\d|[A-Za-z]", name):
        return name
    result = nominative(name)
    return TITLES.get(label_key(result), result)


_LEADING_MINUS = re.compile(
    rf"^[—–−-]+\s*(?:\d|(?:{WORD}|{'|'.join(FIXED)}|{'|'.join(UNCERTAIN)})\b)",
    re.I,
)


def tidy(text):
    # Не снимаем начальный минус у суммы и сохраняем дробную часть.
    if re.search(r"(?<!\w)[.,]\d", text):
        raise InputError("Проверь сумму. Для копеек укажи ноль перед запятой, например «0,50 ₽».")
    text = text.strip(' \r\n\t\\/.,;:!?«»"“”„…')
    if _LEADING_MINUS.match(text):
        raise InputError("Сумма не может быть отрицательной. Введи её без минуса.")
    text = re.sub(r"^[—–-]+\s*(?=[A-Za-zА-Яа-яЁё])", "", text)
    return text.rstrip(' \r\n\t\\/.,;:!?«»"“”„…—–-')

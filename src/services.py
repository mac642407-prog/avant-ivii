"""Справочник названий. Цены, периодичность и наличие услуги не предполагаются."""

import re
from unicodedata import normalize


# Название слева тоже участвует в поиске. Справа — альтернативные написания.
SERVICES = {
    "Яндекс Плюс": "Яндекс+|Yandex Plus|Yandex+|Яндекс Plus|Yandex Плюс|Я Плюс|Я+|Яндекс Плюс Мульти",
    "СберПрайм": "SberPrime|Сбер Prime|Sber Прайм",
    "СберПрайм+": "СберПрайм Плюс|SberPrime Plus|SberPrime+",
    "МТС Premium": "МТС Премиум|MTS Premium|MTS Премиум|МТС Прем",
    "Т-Банк Pro": "Т Банк Про|Тинькофф Про|Тинькофф Pro|Tinkoff Pro|T Bank Pro|Т Про|T Pro",
    "Газпром Бонус": "Gazprom Bonus",
    "МегаФон Плюс": "Мегафон+|Megafon Plus",
    "Ozon Premium": "Озон Премиум|Ozon Премиум|Озон Premium",
    "WB Клуб": "ВБ Клуб|Клуб ВБ|Клуб WB|Wildberries Клуб|WB Club",
    "X5 Пакет": "Пакет X5|Пакет Х5|Х5 Пакет",
    "Плюс Магнит": "Магнит Плюс|Магнит+",
    "Кинопоиск": "Кинопоиск HD|Kinopoisk|Kinopoisk HD",
    "Иви": "ivi|ivi.ru|Иви Плюс",
    "Okko": "Окко|Окко Премиум",
    "KION": "Кион|МТС Кион",
    "Wink": "Винк|Wink+",
    "START": "онлайн-кинотеатр Start|кинотеатр Старт",
    "PREMIER": "ТНТ Премьер|ТНТ Premier",
    "Амедиатека": "Amediateka",
    "Netflix": "Нетфликс",
    "Disney+": "Disney Plus|Дисней Плюс",
    "Apple TV+": "Apple TV Plus|Эпл ТВ Плюс",
    "Amazon Prime": "Амазон Прайм",
    "YouTube Premium": "Ютуб Премиум|Ютуб Premium|Ютюб Премиум|YouTube Премиум",
    "YouTube Music": "Ютуб Музыка|Ютуб Мьюзик",
    "Яндекс Музыка": "Яндекс Music|Yandex Music",
    "VK Музыка": "ВК Музыка|VK Music|ВКонтакте Музыка",
    "VK Combo": "ВК Комбо|VK Комбо",
    "Spotify": "Спотифай|Спотифай Премиум|Spotify Premium",
    "Apple Music": "Эпл Мьюзик|Эпл Музыка",
    "Яндекс Книги": "Букмейт|Bookmate",
    "Литрес Подписка": "Подписка Литрес|Litres Подписка",
    "MyBook": "Майбук",
    "Telegram Premium": "Телеграм Премиум|ТГ Премиум|TG Premium|Telegram Премиум|ТГ Прем|Телеграм Premium",
    "Discord Nitro": "Дискорд Нитро",
    "VK Donut": "ВК Донат",
    "iCloud+": "iCloud Plus|Айклауд Плюс|iCloud|Айклауд",
    "Google One": "Гугл Ван",
    "Яндекс Диск": "Yandex Disk|Яндекс Диск Про",
    "Dropbox Plus": "Дропбокс Плюс",
    "PlayStation Plus": "PS Plus|PS+|ПС Плюс|ПС+",
    "Xbox Game Pass": "Game Pass|Геймпасс|Иксбокс Гейм Пасс",
    "EA Play": "ЕА Плей",
    "Nintendo Switch Online": "Нинтендо Свитч Онлайн",
    "ChatGPT Plus": "Чатгпт Плюс|Чат Джипити Плюс|GPT Plus|ChatGPT+",
    "ChatGPT Pro": "Чатгпт Про|GPT Pro",
    "Claude Pro": "Клод Про",
    "GitHub Copilot": "Гитхаб Копайлот",
    "Canva Pro": "Канва Про",
    "Adobe Creative Cloud": "Adobe CC",
}

EXPLICIT = re.compile(r"\bподпис(?:к(?:а|и|у|е|ой|ам|ами|ах)|ок)\b")


def _compact(s):
    return re.sub(r"[\s._«»\"'‐‑–—-]+", "", s.casefold().replace("ё", "е"))


INDEX = {}
for title, variants in SERVICES.items():
    for variant in [title, *variants.split("|")]:
        key = _compact(variant)
        if key in INDEX and INDEX[key] != title:
            raise ValueError("Повтор варианта в справочнике: " + variant)
        INDEX[key] = title


def service_title(name):
    """Ищем название целиком, чтобы разовые покупки у бренда не стали подписками."""
    text = normalize("NFKC", name).strip().casefold()
    text = re.sub(
        r"^(?:оплат[аи]|оплатил[аи]?|списание|продление|продлил[аи]?)\s+(?:за\s+)?", "", text
    )
    text = re.sub(r"\s+(?:на|за)\s+(?:месяц|год)$", "", text)
    key = _compact(text)
    if key in INDEX:
        return INDEX[key]
    text = re.sub(r"^подписк[ауи]\s+(?:на\s+)?|\s+подписк[ауи]$", "", text)
    return INDEX.get(_compact(text))


def service_key(name):
    return service_title(name) or " ".join(name.casefold().split())


PLUS_SERVICES = {"Кинопоиск", "Яндекс Музыка", "Яндекс Книги"}


def subscription_conflict(subs, name):
    key = service_key(name)
    registered = {service_key(r["name"]) for r in subs}
    if key in registered:
        return "Уже есть такая подписка. Открой её по номеру для правки."
    if key in PLUS_SERVICES and "Яндекс Плюс" in registered:
        return f"«{key}» входит в Яндекс Плюс. Второй платёж в расписание не добавлен."
    if key == "Яндекс Плюс" and registered & PLUS_SERVICES:
        titles = ", ".join(sorted(registered & PLUS_SERVICES))
        return f"В расписании уже есть {titles}. Убери отдельное расписание перед добавлением Яндекс Плюса. Прошлые расходы сохранятся."
    return ""


def is_subscription(name):
    return bool(service_title(name) or EXPLICIT.search(name.casefold()))

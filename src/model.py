"""Локальная классификация по близости к примерам. Сеть нужна только для установки."""

import os
import hashlib
import re
from pathlib import Path
from services import is_subscription

HOME = Path(os.getenv("LOCALAPPDATA") or os.getenv("HOME", "/") + "/.local/share") / "Zbereginator"
BASE = "https://huggingface.co/Xenova/multilingual-e5-small/resolve/761b726dd34fb83930e26aab4e9ac3899aa1fa78/"
FILES = {
    "e5.onnx": (
        "onnx/model_quantized.onnx",
        "f80102d3f2a1229f387d3c81909990d8945513e347b0eab049f7de3c6f98c193",
    ),
    "tokenizer.json": (
        "tokenizer.json",
        "0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39",
    ),
}
# 1 — постоянные, 2 — необходимые, 3 — регулярные по выбору, 4 — прочие по выбору
EXAMPLES = {
    "Жильё": (
        1,
        "аренда жилья|общежитие|съём квартиры|плата за общагу|квартплата|коммунальные услуги",
    ),
    "Связь": (1, "мобильная связь|интернет|тариф сотового оператора|оплата телефона"),
    "Продукты": (
        2,
        "продукты|поход в супермаркет|хлеб и молоко|булочка|шоколадка|конфеты|сладости|выпечка|газировка|лимонад|овощи и фрукты|курица и рис|магазин продуктов|пятёрочка|перекрёсток",
    ),
    "Транспорт": (
        2,
        "метро|автобус|проезд на трамвае|электричка|проездной билет|общественный транспорт",
    ),
    "Быт": (2, "порошок для стирки|бытовая химия|шампунь|зубная паста|мыло"),
    "Здоровье": (2, "аптека|лекарства|приём у врача|таблетки|стоматолог"),
    "Учёба": (2, "учебники|канцтовары|тетради|печать курсовой|обучение"),
    "Подписки": (
        3,
        "подписки|иви|яндекс плюс|кинопоиск|онлайн кинотеатр|spotify|подписка на музыку",
    ),
    "Спорт": (3, "тренировки|спортзал|фитнес клуб|абонемент в бассейн"),
    "Такси": (4, "такси|яндекс го|поездка на такси|таксист"),
    "Кафе": (
        4,
        "кафе|столовая|кофе|шаверма|шавуха|ресторан|обед в кафе|капучино|латте|кофейня|кофе с молоком|американо|бургер|пицца",
    ),
    "Доставка": (4, "доставка|заказ еды на дом|яндекс еда|заказал роллы|доставка пиццы"),
    "Развлечения": (4, "кино|развлечения|театр|билет на концерт|боулинг|видеоигры|вечеринка"),
    "Одежда": (
        4,
        "одежда|кроссовки|футболка|ботинки|покупка зимних ботинок|зимняя обувь|куртка|джинсы|обувь",
    ),
    "Техника": (4, "компьютерная мышь|телефон|ноутбук|клавиатура|наушники|электроника"),
    "Кредиты": (1, "кредит|ипотека|платёж по кредиту|погашение кредита"),
    "Прочее": (4, "прочее|разное|другое"),
}
GROUPS = [
    "",
    "Обязательные платежи",
    "Повседневные нужды",
    "Регулярные траты по выбору",
    "Разовые траты по выбору",
]
VEHICLE = "Покупка транспорта"
EXTRA_GROUPS = {"Уход за собой": 4, "Подарки": 4, "Штрафы": 2, "Питомцы": 2, "Автомобиль": 2}
CATS = list(EXAMPLES) + list(EXTRA_GROUPS) + [VEHICLE, "Покупки"]

VEHICLE_PURCHASE = re.compile(
    r"^(?:(?:покупка|новый|подержанный|нового|подержанного)\s+)*"
    r"(?:(?:пи[тн][ -]?байк|мотоцикл|мопед|скутер|квадроцикл|велосипед|электросамокат|самокат)а?"
    r"|автомобил[ья]|машин[ауы]|авто|pit[ -]?bike)(?:\s+[a-z-]+)*$"
)

# Для разговорных названий с понятным значением точное слово надёжнее
# близости векторов. Не проверяем подстроки внутри чужих слов.
ALIASES = {
    "Уход за собой": re.compile(
        r"\b(?:барбершоп[аеу]?|барбер[ау]?|стрижк[аиуе]|парикмахерск(?:ая|ую|ой)|маникюр[а]?|педикюр[а]?)\b"
    ),
    "Подарки": re.compile(r"\b(?:букет(?:ы|а|ик)?|подар(?:ок|ки|ка))\b|^цветы(?:\s+.+)?$"),
    "Штрафы": re.compile(r"\bштраф(?:ы|а|ов)?\b"),
    "Питомцы": re.compile(
        r"\b(?:зоомагазин[ае]?|ветклиник[ауе]|ветеринар[ау]?|(?:кошачий|собачий) корм|"
        r"(?:корм|корма|лакомство|наполнитель) (?:для )?(?:кот[ау]|кошк[еи]|котов|кошек|котенк[ау]|собак[еи]?|щенк[ау]|питомц[ау]))\b"
    ),
    "Продукты": re.compile(
        r"\b(?:энергос(?:ы|а|ов)?|энергетик(?:и|а|ов)?|энергетический напиток|"
        r"сигарет(?:ы|у|а)?|сиги|сигарилки|дошик[аи]?)\b|"
        r"\b(?:хрумк(?:и|а|у|ами|ах)|хрумок|чипс(?:ы|ов|ами|ах)|"
        r"сухарик(?:и|ов|ами|ах)?|сн[еэ]к(?:и|ов|ами|ах)?|газяв[ауы]|газировк[ауы])\b"
    ),
    "Развлечения": re.compile(
        r"\b(?:досуг(?:а|ом)?|кальянк[ауеи]|кальянн(?:ая|ую|ой)|донат в (?:кс|cs|игру))\b"
    ),
    "Кафе": re.compile(r"\b(?:баб[б]?л[ -]?(?:ти|чай)|шаурм[ауые]|шав[ауе]|шавух[ауе])\b"),
    "Техника": re.compile(
        r"^(?:(?:ps|пс|playstation)\s*[1-9](?:\s+(?:pro|slim|про))?|(?:rtx|gtx)\s*\d{3,4}.*|(?:iphone|айфон)\s*\d+.*|игровая мышь)$"
    ),
    "Автомобиль": re.compile(
        r"\b(?:бенз(?:ин[ау]?)?|азс|заправка|незамерзайк[ауи]|замена масла|автомойк[ауи]|"
        r"шиномонтаж|автосервис|мойка (?:авто|машины)|переобувка (?:машины|шин|авто)|"
        r"ремонт (?:машины|авто|автомобиля)|осаго|каско|автозапчасти|переобувка)\b"
    ),
    "Транспорт": re.compile(
        r"\b(?:каршеринг[аеу]?|делимобиль|яндекс драйв|ситидрайв|(?:аренда|прокат) (?:машины|авто|автомобиля|самоката|электросамоката|велосипеда))\b"
    ),
    "Жильё": re.compile(r"^(?:общаг[аеуи]|квартир[аеуы]|квартплата)$"),
    "Связь": re.compile(
        r"^(?:связь|мобильная связь|телефонная связь|мобильный интернет)(?: (?:мтс|билайн|мегафон))?$|^(?:мтс|билайн|мегафон) (?:связь|тариф|интернет)$"
    ),
    "Доставка": re.compile(r"^(?:яндекс[ .-]?еда|yandex eats|доставка еды)$"),
}
COMMON = {
    "Продукты": "лимоны|лимон|вода|сок|сыр|макароны|мясо|молоко|яйца|торт|дошик|доширак|бананы|шоколад|хлеб|пельмени|рис|гречка|вкусняшки|сникерс|масло|фрукты|овощи",
    "Жильё": "жильё|коммуналка|жкх|общежитие",
    "Одежда": "штаны|носки|сапоги|кеды|кофта|свитер|рубашка|шорты|обувь|ремонт кроссовок|кроссовки|футболка",
    "Транспорт": "проезд|маршрутка|метро|парковка",
    "Развлечения": "поход в кино|поход в театр|клуб|бар|бильярд|кинотеатр|пополнение steam|посещение эрмитажа",
    "Кафе": "кафешка|кафешки|капучино|капучино навынос",
    "Такси": "яндекс го|yandex go|такси",
    "Быт": "ремонт|химчистка",
    "Автомобиль": "химчистка салона|дворники|тормозные колодки|новые тормозные колодки|незамерзающая жидкость",
    "Учёба": "канцелярия|распечатка курсовой|репетитор по высшей математике",
    "Здоровье": "линзы|чистка зубов",
    "Прочее": "покупка|нотариус|шмурдяк|кракозябра|крокозябра|бамбуля|флюгегехаймен|бебра|абракадабра|жидкость для вейпа|жижа|выданный заём",
    "Техника": "пылесос|монитор|мышка|мышь|зарядка для телефона|планшет|смартфон|клавиатура|видеокарта|оперативная память|компьютер|ноутбук|телефон|наушники",
}


def label_key(name):
    return " ".join(name.casefold().replace("ё", "е").split())


WORDS = {label_key(word): cat for cat, line in COMMON.items() for word in line.split("|")}


def known_category(name):
    key = label_key(name)
    if re.search(
        r"\b(?:доставка из самоката|заказ из самоката|самокат доставка|доставка самокат)\b", key
    ):
        return "Доставка"
    if key == "поход в магазин «пятерочка»":
        return "Продукты"
    if re.search(r"\b(?:каршеринг[аеу]?|делимобиль|яндекс драйв|ситидрайв)\b", key):
        return "Транспорт"
    if key == "покупка транспорта":
        return VEHICLE
    if key.capitalize() in EXTRA_GROUPS:
        return key.capitalize()
    if is_subscription(key):
        return "Подписки"
    if key in WORDS:
        return WORDS[key]
    if key in ("яндекс", "мтс", "сбер", "озон", "ozon", "банк", "маркетплейс"):
        return "Прочее"
    if re.search(r"\b(?:доставк\w*|абонемент\w*)\b", key):
        return None
    if VEHICLE_PURCHASE.fullmatch(key):
        return VEHICLE
    hits = [cat for cat, pattern in ALIASES.items() if pattern.search(key)]
    return hits[0] if len(hits) == 1 else None


def install():
    from urllib.request import urlopen
    HOME.mkdir(parents=True, exist_ok=True)
    for name, (src, digest) in FILES.items():
        p = HOME / name
        if p.exists() and hashlib.sha256(p.read_bytes()).hexdigest() == digest:
            continue
        print("Загрузка", name, flush=True)
        tmp = p.with_suffix(".part")
        with urlopen(BASE + src, timeout=100) as stream, tmp.open("wb") as out:
            while chunk := stream.read(1024 * 1024):
                out.write(chunk)
        if hashlib.sha256(tmp.read_bytes()).hexdigest() != digest:
            raise ValueError("Неполная загрузка модели. Повторите установку.")
        tmp.replace(p)


class Classifier:
    def __init__(self, offline=False):
        self.ready = False
        if offline:
            return
        try:
            import numpy as np
            from tokenizers import Tokenizer
            import onnxruntime as ort

            self.np = np
            self.tok = Tokenizer.from_file(str(HOME / "tokenizer.json"))
            self.tok.enable_truncation(max_length=48)
            cfg = ort.SessionOptions()
            cfg.intra_op_num_threads = 3
            self.net = ort.InferenceSession(
                str(HOME / "e5.onnx"), sess_options=cfg, providers=["CPUExecutionProvider"]
            )
            self.names = []
            words = []
            for cat, (_, examples) in EXAMPLES.items():
                for w in examples.split("|"):
                    self.names.append(cat)
                    words.append(w)
            self.vectors = self.encode(words)
            self.ready = True
        except Exception as e:
            print("Модель недоступна. Ручная категоризация.", type(e).__name__)

    def encode(self, strings):
        np = self.np
        ids = [t.ids for t in self.tok.encode_batch(["query: " + s.lower() for s in strings])]
        n = max(map(len, ids))
        x = np.array([r + [1] * (n - len(r)) for r in ids], dtype=np.int64)
        mask = (x != 1).astype(np.int64)
        h = self.net.run(None, dict(input_ids=x, attention_mask=mask, token_type_ids=x * 0))[0]
        v = (h * mask[:, :, None]).sum(1) / mask.sum(1)[:, None]
        return v / np.linalg.norm(v, axis=1, keepdims=True)

    def predict(self, strings):
        result = [known_category(s) for s in strings]
        unknown = [i for i, cat in enumerate(result) if cat is None]
        if unknown:
            predictions = self._infer([strings[i] for i in unknown])
            for i, category in zip(unknown, predictions):
                result[i] = category
        return result

    def _choose(self, scores):
        # Сравниваем лучшие примеры разных категорий, а не два синонима.
        i = int(scores.argmax())
        best = self.names[i]
        if best == "Подписки" or scores[i] < 0.85:
            return "Прочее"
        second = max(v for v, c in zip(scores, self.names) if c != best)
        if scores[i] < 0.91 and scores[i] - second < 0.015:
            return "Прочее"
        return best

    def _infer(self, strings):
        if self.ready:
            try:
                # Квантизация зависит от состава пакета. Изолируем запросы.
                scores = self.np.vstack([self.encode([s]) for s in strings]) @ self.vectors.T
                return [self._choose(row) for row in scores]
            except Exception:
                self.ready = False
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


if __name__ == "__main__":
    install()
    if not Classifier().ready:
        raise SystemExit(1)
    print("Модель готова.")

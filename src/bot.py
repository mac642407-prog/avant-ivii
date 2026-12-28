"""Telegram. Только личные сообщения. Токен не сохраняется на диске."""

import asyncio
from contextlib import suppress
from datetime import datetime
from getpass import getpass
import os
from aiogram import Bot, Dispatcher, F
from aiogram.types import (
    KeyboardButton,
    ReplyKeyboardMarkup,
    BotCommand,
    ReplyKeyboardRemove,
    MessageEntity,
)
from aiogram.exceptions import TelegramAPIError
from dialog import BotDB, reminder, VOICE_REPLY
from model import HOME


def keyboard(keys):
    return (
        ReplyKeyboardMarkup(
            keyboard=[[KeyboardButton(text=txt) for txt in row] for row in keys],
            resize_keyboard=True,
            input_field_placeholder="Напиши или выбери действие",
        )
        if keys
        else ReplyKeyboardRemove()
    )


def emphasis(text):
    # Telegram считает позиции в кодовых единицах UTF-16, включая эмодзи.
    for line in text.splitlines(keepends=True):
        if line.startswith("💰 Текущий остаток — "):
            start = text.index(line)
            return [
                MessageEntity(
                    type="bold",
                    offset=len(text[:start].encode("utf-16-le")) // 2,
                    length=len(line.rstrip().encode("utf-16-le")) // 2,
                )
            ]
    return None


def router(db):
    dp = Dispatcher()
    db.busy = asyncio.Lock()

    @dp.message(F.chat.type == "private")
    async def receive(message):
        if not message.text:
            await message.answer(
                VOICE_REPLY if message.voice else "Пока работаю только с текстом. Напиши названия и суммы без реквизитов."
            )
            return
        if message.text == "/model":
            q = getattr(db.model, "qwen", None)
            info = "Qwen 3.5 9B установлен локально." if q and q.available else "Qwen недоступен."
            if q and q.last_error:
                info += " Последний запрос не прошёл. Использую запасной разбор."
            elif q and q.calls:
                info += " Успешных обращений за запуск — " + str(q.calls) + "."
            await message.answer(info + " Суммы и бюджет проверяет программа.")
            return
        async with db.busy:
            task = asyncio.create_task(
                asyncio.to_thread(db.reply, message.chat.id, message.text, mid=message.message_id)
            )
            while not task.done():
                done, _ = await asyncio.wait([task], timeout=2)
                if not done:
                    with suppress(TelegramAPIError):
                        await message.bot.send_chat_action(message.chat.id, "typing")
            result = await task
        if result is not None:
            text, keys = result
            await message.answer(text, reply_markup=keyboard(keys), entities=emphasis(text))

    return dp


async def notifications(db, bot):
    while True:
        now = datetime.now()
        if 10 <= now.hour < 21:
            async with db.busy:
                users = db.db.execute("SELECT id FROM users").fetchall()
            for (user,) in users:
                async with db.busy:
                    p, _ = db.load(user)
                    text = reminder(p, now.date())
                if not text:
                    continue
                try:
                    await bot.send_message(user, text)
                except TelegramAPIError:
                    continue
                async with db.busy:
                    p, last = db.load(user)
                    if last:
                        p["sent"] = now.date().isoformat()
                        db.save(user, p, last)
        await asyncio.sleep(1800)


async def main():
    token = (
        os.getenv("BOT_TOKEN")
        or getpass("Вставь токен BotFather и нажми Enter (символы скрыты) > ").strip()
    )
    HOME.mkdir(parents=True, exist_ok=True)
    async with Bot(token=token) as bot:
        me = await bot.get_me()
        if (await bot.get_webhook_info()).url:
            print("Бот уже подключён к серверу через webhook. Локальный запуск остановлен.")
            return
        db = BotDB(HOME / f"bot-{me.id}.sqlite")
        dp = router(db)
        await bot.set_my_commands(
            [
                BotCommand(command=k, description=v)
                for k, v in [
                    ("start", "Открыть Авант"),
                    ("menu", "Вернуться в меню"),
                    ("help", "Как пользоваться ботом"),
                    ("nothing", "День без расходов"),
                ]
            ]
        )
        await bot.set_my_description(
            description="Авант помогает спланировать траты до следующего дохода. Введи расходы текстом, проверь лимиты и прикинь цену покупки. Не присылай реквизиты."
        )
        print(
            "Бот запущен • https://t.me/"
            + me.username
            + "\nДля остановки нажми Ctrl+C. Не закрывай это окно."
        )
        task = asyncio.create_task(notifications(db, bot))
        try:
            await dp.start_polling(
                bot, handle_as_tasks=False, close_bot_session=False, allowed_updates=["message"]
            )
        finally:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task
            db.model.qwen.close()
            db.db.close()


if __name__ == "__main__":
    import logging

    logging.disable(logging.CRITICAL)
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
    except Exception as e:
        print(
            "Не удалось запустить бота. Проверь токен, интернет и доступ к Telegram.",
            type(e).__name__,
        )
        raise SystemExit(1)

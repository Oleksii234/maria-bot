"""
Напоминания ученикам:
- раз в минуту бот проверяет базу: кому пора напомнить (за 24 ч и за 2 ч до урока)
- в напоминании кнопки «✅ Приду» / «❌ Не смогу»
- «Не смогу» → урок отменяется, и Марии сразу приходит сообщение
- каждое утро (MORNING_TIME, по умолчанию 07:30) Марии приходит список уроков на день
"""
import asyncio
import logging
from datetime import datetime, time

from aiogram import Bot, F, Router
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

import db
from config import ADMIN_ID, MORNING_TIME
from keyboards import BTN_TODAY, admin_kb
from texts import fmt_day, fmt_when, t

router = Router()
CHECK_EVERY_SECONDS = 60


def answer_kb(lesson_id: int, lang: str | None) -> InlineKeyboardMarkup:
    """Кнопки под напоминанием. В callback_data — id урока: rc = приду, rx = не смогу."""
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text=t("btn_yes", lang), callback_data=f"rc:{lesson_id}"),
        InlineKeyboardButton(text=t("btn_no", lang), callback_data=f"rx:{lesson_id}"),
    ]])


async def send_reminder(bot: Bot, lesson: tuple, kind: str) -> None:
    """Отправляет ученику напоминание на его языке."""
    lesson_id, start, fmt, _status, _name, tg_id, lang = lesson
    text = t(f"remind_{kind}", lang, when=fmt_when(datetime.fromisoformat(start), lang), fmt=t(fmt, lang))
    await bot.send_message(tg_id, text, reply_markup=answer_kb(lesson_id, lang))


async def check_reminders(bot: Bot) -> None:
    """Одна проверка: находим уроки, которым пора напомнить, и шлём."""
    for kind in ("24h", "2h"):
        for lesson in await db.lessons_to_remind(kind):
            try:
                await send_reminder(bot, lesson, kind)
            except Exception as e:  # например, ученик заблокировал бота
                logging.warning("Не удалось напомнить об уроке %s: %s", lesson[0], e)
            # Отмечаем в любом случае, чтобы не слать одно и то же каждую минуту
            await db.mark_reminded(lesson[0], kind)


FORMAT_RU = {"offline": "🏠 очно", "online": "💻 онлайн"}


async def today_text(greeting: str) -> str:
    """Список уроков на сегодня для Марии (и для утреннего сообщения, и для кнопки «Сегодня»)."""
    today = db.now_prague().date()
    lessons = await db.lessons_on_day(today)
    if not lessons:
        return f"{greeting} Сегодня ({fmt_day(today, 'ru')}) уроков нет 🎉"
    lines = [f"{greeting} Уроки на сегодня ({fmt_day(today, 'ru')}): {len(lessons)}\n"]
    for _id, start, fmt, status, name in lessons:
        mark = "✅" if status == "confirmed" else "⏳"
        lines.append(f"{mark} {datetime.fromisoformat(start):%H:%M} {name} — {FORMAT_RU[fmt]}")
    lines.append("\n✅ — ученик подтвердил, ⏳ — ещё не ответил")
    return "\n".join(lines)


async def send_morning_list(bot: Bot) -> None:
    """Марии: утренний список уроков на сегодня."""
    await bot.send_message(ADMIN_ID, await today_text("☀️ Доброе утро!"))


async def check_morning(bot: Bot) -> None:
    """Раз в день после MORNING_TIME отправляем утренний список (дату отправки помним в базе)."""
    now = db.now_prague()
    today = now.date().isoformat()
    # После полудня «утренний» список уже не нужен (например, если бот был выключен утром)
    if not ADMIN_ID or not (MORNING_TIME <= now.time() < time(12, 0)):
        return
    if await db.get_setting("morning_sent") == today:
        return  # сегодня уже отправляли
    await db.set_setting("morning_sent", today)
    await send_morning_list(bot)


async def reminder_loop(bot: Bot) -> None:
    """Бесконечный цикл: проверка → пауза минута → проверка …"""
    while True:
        try:
            await db.extend_schedules()  # серии: досоздать уроки на 4 недели вперёд
            await check_reminders(bot)
            await check_morning(bot)
        except Exception:
            logging.exception("Ошибка при проверке напоминаний")
        await asyncio.sleep(CHECK_EVERY_SECONDS)


# ---------- Ответ ученика на напоминание ----------

@router.callback_query(F.data.regexp(r"^r[cx]:\d+$"))
async def on_answer(callback: CallbackQuery) -> None:
    action, lesson_id = callback.data.split(":")
    lesson = await db.get_lesson(int(lesson_id))
    # Проверяем, что на кнопку нажал именно этот ученик
    if lesson is None or lesson[5] != callback.from_user.id:
        await callback.answer()
        return
    _id, start, fmt, status, name, _tg, lang = lesson
    when_ru = f"{fmt_when(datetime.fromisoformat(start), 'ru')}, {t(fmt, 'ru')}"

    if status == "cancelled":
        await callback.message.edit_text(callback.message.text + "\n\n" + t("already_cancelled", lang))
        await callback.answer()
        return

    if action == "rc":
        await db.set_lesson_status(lesson[0], "confirmed")
        await callback.message.edit_text(callback.message.text + "\n\n" + t("answer_yes", lang))
    else:
        await db.set_lesson_status(lesson[0], "cancelled")
        await callback.message.edit_text(callback.message.text + "\n\n" + t("answer_no", lang))
        if ADMIN_ID:
            await callback.bot.send_message(
                ADMIN_ID, f"❌ {name} не сможет прийти на урок\n{when_ru}\nУрок отменён."
            )
    await callback.answer()


# ---------- Для теста: прислать напоминание прямо сейчас ----------

@router.message(F.text == BTN_TODAY, F.from_user.id == ADMIN_ID, StateFilter("*"))
async def btn_today(message: Message, state: FSMContext) -> None:
    """Кнопка Марии «☀️ Сегодня» — уроки на сегодня в любой момент."""
    await state.clear()
    await message.answer(await today_text("☀️"), reply_markup=await admin_kb())


@router.message(Command("test_utro"), F.from_user.id == ADMIN_ID)
async def test_morning(message: Message) -> None:
    await send_morning_list(message.bot)


@router.message(Command("test_napominka"), F.from_user.id == ADMIN_ID)
async def test_reminder(message: Message) -> None:
    lesson = await db.next_lesson()
    if lesson is None:
        await message.answer("Нет будущих уроков. Сначала добавь урок 📝")
        return
    if lesson[5] is None:
        await message.answer(f"Ученик «{lesson[4]}» ещё не подключён к боту — некому напомнить.")
        return
    await send_reminder(message.bot, lesson, "24h")
    await message.answer(f"Отправил напоминание ученику «{lesson[4]}» о ближайшем уроке.")

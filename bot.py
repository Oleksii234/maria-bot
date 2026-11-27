"""
Telegram-бот для уроков Марии. Главный файл — запускай его: python bot.py
- У Марии свои кнопки: уроки (lessons.py) и ученики (здесь)
- Ученик подключается по ссылке, выбирает язык (ru/cs/uk/en) и получает свои кнопки
"""
import asyncio
import os
import secrets
from datetime import datetime

from aiogram import Bot, Dispatcher, F, Router
from aiogram.filters import Command, CommandObject, CommandStart, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    BotCommand, CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message,
)

import db
import lessons
import reminders
from config import ADMIN_ID, BOT_TOKEN, DB_PATH, TEST_MODE
from keyboards import (
    ADMIN_BUTTONS, BTN_AS_ADMIN, BTN_AS_STUDENT, BTN_NEW_STUDENT, BTN_STUDENTS,
    admin_kb, lang_kb, student_kb,
)
from texts import (
    CHOOSE_LANG, LANGS, LINK_INVALID, LINK_TAKEN, NOT_CONNECTED, all_variants, fmt_when, t,
)

dp = Dispatcher()

# Фильтр «сообщение от Марии»: используется в хэндлерах ниже
is_admin = F.from_user.id == ADMIN_ID


class NewStudent(StatesGroup):
    """Состояние «бот ждёт имя нового ученика» (FSM — бот помнит, на каком шаге диалога)."""
    waiting_name = State()


# ---------- Общие действия Марии ----------

async def invite_link(bot: Bot, code: str) -> str:
    me = await bot.get_me()
    return f"https://t.me/{me.username}?start={code}"


async def create_student(message: Message, name: str) -> None:
    code = await db.add_student(name)
    link = await invite_link(message.bot, code)
    await message.answer(
        f"Ученик «{name}» добавлен ✅\n"
        f"Перешли ему эту ссылку — по ней он подключится к боту:\n{link}",
        reply_markup=await admin_kb(),
    )


async def show_students(message: Message) -> None:
    students = await db.list_students()
    if not students:
        await message.answer("Учеников пока нет. Нажми «➕ Новый ученик».", reply_markup=await admin_kb())
        return
    lines = []
    buttons = []
    for sid, name, tg_id, _code, lang in students:
        mark = "✅" if tg_id else "⏳"
        flag = LANGS[lang].split()[0] if lang in LANGS else ""  # только флаг
        lines.append(f"{mark} {name} {flag}")
        buttons.append([InlineKeyboardButton(text=f"{mark} {name}", callback_data=f"st:{sid}")])
    await message.answer(
        "Ученики (✅ подключён, ⏳ ждём):\n" + "\n".join(lines)
        + "\n\nНажми на ученика ниже, чтобы получить ссылку ещё раз или удалить 👇",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons),
    )


# ---------- Карточка ученика: ссылка ещё раз / удалить ----------

@dp.callback_query(F.data.startswith("st:"), is_admin)
async def student_card(callback: CallbackQuery) -> None:
    student = await db.get_student(int(callback.data[3:]))
    if student is None:
        await callback.answer("Этого ученика уже нет", show_alert=True)
        return
    sid, name, tg_id, lang = student
    count = len(await db.upcoming_lessons(sid))
    status = "✅ подключён к боту" if tg_id else "⏳ ещё не открыл ссылку"
    lang_text = LANGS.get(lang, "не выбран")
    buttons = []
    # Серии «каждую неделю»: показываем и даём кнопки изменить / остановить (их обработка — в lessons.py)
    series_lines = []
    for sch_id, weekday, time_str, fmt in await db.student_schedules(sid):
        label = lessons.series_label(weekday, time_str)
        series_lines.append(f"🔁 каждую неделю {label} ({lessons.FORMAT_RU[fmt]})")
        buttons.append([
            InlineKeyboardButton(text=f"✏️ {label} — изменить", callback_data=f"sce:{sch_id}"),
            InlineKeyboardButton(text="⏹ остановить", callback_data=f"scx:{sch_id}"),
        ])
    series_text = ("\n" + "\n".join(series_lines)) if series_lines else "\nРегулярных уроков нет"
    if not tg_id:
        buttons.append([InlineKeyboardButton(text="🔗 Ссылка ещё раз", callback_data=f"sl:{sid}")])
    buttons.append([InlineKeyboardButton(text="🗑 Удалить ученика", callback_data=f"sdx:{sid}")])
    await callback.message.answer(
        f"👤 {name}\n{status}\nЯзык: {lang_text}\nБудущих уроков: {count}{series_text}",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons),
    )
    await callback.answer()


@dp.callback_query(F.data.startswith("sl:"), is_admin)
async def student_link(callback: CallbackQuery) -> None:
    code = await db.get_invite_code(int(callback.data[3:]))
    if code is None:
        await callback.answer("Этого ученика уже нет", show_alert=True)
        return
    await callback.message.answer(
        f"Перешли ученику эту ссылку:\n{await invite_link(callback.bot, code)}"
    )
    await callback.answer()


@dp.callback_query(F.data.startswith("sdx:"), is_admin)
async def student_delete_ask(callback: CallbackQuery) -> None:
    sid = callback.data[4:]
    kb = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="Да, удалить", callback_data=f"sdy:{sid}"),
        InlineKeyboardButton(text="Нет", callback_data="sdn"),
    ]])
    await callback.message.edit_text(
        callback.message.text + "\n\nТочно удалить? Все его уроки тоже удалятся.", reply_markup=kb
    )
    await callback.answer()


@dp.callback_query(F.data == "sdn", is_admin)
async def student_delete_no(callback: CallbackQuery) -> None:
    await callback.message.edit_text("Хорошо, ученик остаётся 👍")
    await callback.answer()


@dp.callback_query(F.data.startswith("sdy:"), is_admin)
async def student_delete_yes(callback: CallbackQuery) -> None:
    name = await db.delete_student(int(callback.data[4:]))
    await callback.message.edit_text(f"🗑 Ученик «{name}» удалён." if name else "Этого ученика уже нет.")
    await callback.answer()


# ---------- /start ----------

@dp.message(CommandStart())
async def cmd_start(message: Message, command: CommandObject, state: FSMContext) -> None:
    await state.clear()
    user = message.from_user
    code = command.args  # то, что после /start (из ссылки t.me/bot?start=КОД)

    # 0) Ссылка-передача: новая «Мария» принимает бота (см. /peredat)
    if code and code.startswith("admin_"):
        await claim_admin(message, code)
        return

    # 1) Пришёл по ссылке-приглашению
    if code:
        result = await db.connect_student(code, user.id)
        if result is None:
            await message.answer(LINK_INVALID)
            return
        status, name = result
        if status == "taken":
            await message.answer(LINK_TAKEN)
            return
        if status == "ok" and ADMIN_ID:
            # Сообщаем Марии, что ученик подключился
            await message.bot.send_message(ADMIN_ID, f"🔔 {name} подключился(-ась) к боту.")
        student = await db.get_student_by_tg(user.id)
        if student[2] is None:
            # Язык ещё не выбран — спрашиваем
            await message.answer(CHOOSE_LANG, reply_markup=lang_kb)
        else:
            await message.answer(t("hello", student[2], name=name), reply_markup=student_kb(student[2], user.id))
        return

    # 2) Мария
    if user.id == ADMIN_ID:
        await message.answer("Привет, Мария! 👋\nВыбери действие кнопками внизу.", reply_markup=await admin_kb())
        return

    # 3) Уже подключённый ученик
    student = await db.get_student_by_tg(user.id)
    if student:
        _id, name, lang = student
        if lang is None:
            await message.answer(CHOOSE_LANG, reply_markup=lang_kb)
        else:
            await message.answer(t("hello", lang, name=name), reply_markup=student_kb(lang, user.id))
        return

    # 4) Незнакомый человек
    await message.answer(NOT_CONNECTED)


# ---------- Ученик: выбор языка ----------

@dp.callback_query(F.data.startswith("lang:"))
async def on_lang_chosen(callback: CallbackQuery) -> None:
    lang = callback.data.split(":", 1)[1]
    student = await db.get_student_by_tg(callback.from_user.id)
    if student is None or lang not in LANGS:
        await callback.answer()
        return
    _id, name, old_lang = student
    await db.set_lang(callback.from_user.id, lang)
    # Убираем кнопки выбора языка из старого сообщения
    await callback.message.edit_text(t("lang_saved", lang))
    if old_lang is None:
        # Первый выбор — приветствуем и сообщаем Марии
        await callback.message.answer(t("welcome", lang, name=name), reply_markup=student_kb(lang, callback.from_user.id))
        if ADMIN_ID:
            await callback.bot.send_message(ADMIN_ID, f"🌐 {name} выбрал(а) язык: {LANGS[lang]}")
    else:
        await callback.message.answer(t("hello", lang, name=name), reply_markup=student_kb(lang, callback.from_user.id))
    await callback.answer()  # убирает «часики» на кнопке


# ---------- Ученик: кнопки ----------

@dp.message(F.text.in_(all_variants("btn_lang")))
async def btn_change_lang(message: Message) -> None:
    await message.answer(CHOOSE_LANG, reply_markup=lang_kb)


@dp.message(F.text.in_(all_variants("btn_lessons")))
async def btn_my_lessons(message: Message) -> None:
    student = await db.get_student_by_tg(message.from_user.id)
    if student is None:
        await message.answer(NOT_CONNECTED)
        return
    student_id, _name, lang = student
    upcoming = await db.upcoming_lessons(student_id)
    if not upcoming:
        await message.answer(t("no_lessons", lang), reply_markup=student_kb(lang, message.from_user.id))
        return
    lines = [
        f"• {fmt_when(datetime.fromisoformat(start), lang)} — {t(fmt, lang)}"
        for start, fmt in upcoming
    ]
    await message.answer(
        t("lessons_header", lang) + "\n" + "\n".join(lines), reply_markup=student_kb(lang, message.from_user.id)
    )


# ---------- Мария: кнопки учеников ----------
# StateFilter("*") — кнопка срабатывает на любом шаге (например, если передумала вводить имя)

@dp.message(F.text == BTN_NEW_STUDENT, is_admin, StateFilter("*"))
async def btn_new_student(message: Message, state: FSMContext) -> None:
    await state.set_state(NewStudent.waiting_name)
    await message.answer("Как зовут ученика? Напиши имя (например: Анна Новак).")


@dp.message(F.text == BTN_STUDENTS, is_admin, StateFilter("*"))
async def btn_students(message: Message, state: FSMContext) -> None:
    await state.clear()
    await show_students(message)


# Имя — любой текст, кроме кнопок и команд (их обрабатывают другие хэндлеры)
@dp.message(NewStudent.waiting_name, is_admin, F.text, ~F.text.in_(ADMIN_BUTTONS), ~F.text.startswith("/"))
async def got_student_name(message: Message, state: FSMContext) -> None:
    await state.clear()
    await create_student(message, message.text.strip())


# ---------- Команды (запасной вариант и для теста) ----------

@dp.message(Command("novy_zak"), is_admin)
async def cmd_new_student(message: Message, command: CommandObject, state: FSMContext) -> None:
    name = (command.args or "").strip()
    if name:
        await state.clear()
        await create_student(message, name)
    else:
        await btn_new_student(message, state)


@dp.message(Command("zaci"), is_admin)
async def cmd_students(message: Message, state: FSMContext) -> None:
    await btn_students(message, state)


# ---------- Переключение Мария ↔ ученик (только для теста с одного аккаунта) ----------

@dp.message(F.text == BTN_AS_STUDENT, is_admin, StateFilter("*"))
@dp.message(Command("zak"), is_admin, StateFilter("*"))
async def as_student(message: Message, state: FSMContext) -> None:
    await state.clear()
    student = await db.get_student_by_tg(message.from_user.id)
    if student is None and TEST_MODE:
        # Тестовый бот: сразу делаем тебя учеником «Я (тест)», без ссылки-приглашения
        code = await db.add_student("Я (тест)")
        await db.connect_student(code, message.from_user.id)
        await message.answer("🧪 Создал тестового ученика «Я (тест)» — это ты.\n" + CHOOSE_LANG,
                             reply_markup=lang_kb)
        return
    if student is None:
        await message.answer("Ты не подключён(а) как ученик. Создай ученика и перейди по его ссылке.")
        return
    _id, name, lang = student
    if lang is None:
        await message.answer(CHOOSE_LANG, reply_markup=lang_kb)
        return
    await message.answer(f"👤 Теперь ты ученик «{name}». Кнопки ученика внизу 👇",
                         reply_markup=student_kb(lang, message.from_user.id))


@dp.message(F.text == BTN_AS_ADMIN, is_admin, StateFilter("*"))
async def as_admin(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer("👩‍🏫 Снова кнопки Марии 👇", reply_markup=await admin_kb())


# ---------- Всё остальное (подключается последним) ----------
# Сюда попадают сообщения, которые не подошли ни под одну кнопку или команду

fallback = Router()


@fallback.message()
async def unknown_message(message: Message) -> None:
    if message.from_user.id == ADMIN_ID:
        await message.answer("Не понял 🙂 Выбери действие кнопками внизу.", reply_markup=await admin_kb())
        return
    student = await db.get_student_by_tg(message.from_user.id)
    if student is None:
        await message.answer(NOT_CONNECTED)
    else:
        await message.answer(t("use_buttons", student[2]), reply_markup=student_kb(student[2]))


# Подключаем остальные части бота (порядок важен: fallback — последним)
dp.include_router(lessons.router)    # кнопки уроков — в файле lessons.py
dp.include_router(reminders.router)  # ответы на напоминания — в reminders.py
dp.include_router(fallback)          # «не понял»


# ---------- Передача бота Марии ----------
# Текущий админ пишет /peredat → получает одноразовую ссылку → пересылает Марии.
# Мария открывает ссылку → её ID записывается в базу (settings.admin_id) →
# бот перезапускается (systemd поднимает его сам) и с этого момента «Мария» — она.

@dp.message(Command("peredat"), is_admin)
async def cmd_handover(message: Message) -> None:
    code = "admin_" + secrets.token_urlsafe(12)
    await db.set_setting("admin_claim_code", code)
    me = await message.bot.get_me()
    await message.answer(
        "🔑 Ссылка для передачи бота (одноразовая):\n"
        f"https://t.me/{me.username}?start={code}\n\n"
        "Перешли её Марии. Когда она откроет ссылку, бот станет её, "
        "а у тебя кнопки управления пропадут."
    )


def restart_bot() -> None:
    """Через 2 секунды завершаем процесс — systemd на сервере сразу запустит бота заново."""
    asyncio.get_running_loop().call_later(2, os._exit, 0)


async def claim_admin(message: Message, code: str) -> None:
    expected = await db.get_setting("admin_claim_code")
    if not expected or code != expected:
        await message.answer(LINK_INVALID)
        return
    new_admin = message.from_user.id
    await db.set_setting("admin_id", str(new_admin))
    await db.set_setting("admin_claim_code", "")       # ссылка одноразовая
    await db.set_setting("admin_welcome_pending", "1")  # поприветствовать после перезапуска
    await message.answer("Привет! 👋 Бот теперь твой. Через пару секунд появятся кнопки…")
    if ADMIN_ID and ADMIN_ID != new_admin:
        await message.bot.send_message(
            ADMIN_ID, f"✅ Бот передан: {message.from_user.full_name} (ID {new_admin}) теперь управляет ботом."
        )
    restart_bot()


async def welcome_new_admin(bot: Bot) -> None:
    """После передачи: сразу присылаем Марии кнопки и короткую подсказку."""
    if await db.get_setting("admin_welcome_pending") != "1" or not ADMIN_ID:
        return
    await db.set_setting("admin_welcome_pending", "")
    await bot.send_message(
        ADMIN_ID,
        "Привет, Мария! 🎉 Это твой помощник для уроков.\n\n"
        "➕ Новый ученик — добавить ученика и получить ссылку для него\n"
        "📝 Добавить урок — один раз или 🔁 каждую неделю\n"
        "☀️ Сегодня / 📅 Уроки — расписание, там же перенос и отмена\n"
        "👥 Ученики — список, серии, удалить\n\n"
        "Ученикам бот сам напоминает за 24 ч и за 2 ч, а если кто-то не сможет — "
        "я сразу напишу тебе. Каждое утро в 7:30 пришлю список уроков на день.",
        reply_markup=await admin_kb(),
    )


async def main() -> None:
    db.DB_PATH = DB_PATH  # maria.db или maria_test.db (тестовый режим)
    await db.init_db()
    bot = Bot(token=BOT_TOKEN)
    await welcome_new_admin(bot)
    # Запускаем проверку напоминаний «в фоне» — она работает параллельно с ботом
    asyncio.create_task(reminders.reminder_loop(bot))
    # Меню команд (кнопка «≡ Меню» слева от поля ввода)
    await bot.set_my_commands([BotCommand(command="start", description="Начать / Start / Почати")])
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())

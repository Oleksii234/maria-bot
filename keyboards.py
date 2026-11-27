"""Клавиатуры бота: кнопки Марии, кнопки ученика, выбор языка."""
from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
)

import db
from config import ADMIN_ID, TEST_MODE
from texts import LANGS, t

# Кнопки Марии (она пишет по-русски)
BTN_ADD_LESSON = "📝 Добавить урок"
BTN_LESSONS = "📅 Уроки"
BTN_TODAY = "☀️ Сегодня"
BTN_NEW_STUDENT = "➕ Новый ученик"
BTN_STUDENTS = "👥 Ученики"

# Кнопки-переключатели для теста с одного аккаунта (Мария сама подключена как ученик).
# У настоящей Марии их не будет: она не подключается учеником.
BTN_AS_STUDENT = "👤 Я ученик (тест)"
BTN_AS_ADMIN = "👩‍🏫 Кнопки Марии"

# Все кнопки Марии — чтобы нажатие кнопки не приняли за имя ученика
ADMIN_BUTTONS = {BTN_ADD_LESSON, BTN_LESSONS, BTN_TODAY, BTN_NEW_STUDENT, BTN_STUDENTS, BTN_AS_STUDENT, BTN_AS_ADMIN}


async def admin_kb() -> ReplyKeyboardMarkup:
    """Кнопки Марии (+ кнопка «Я ученик», если она же подключена учеником — режим теста)."""
    keyboard = [
        [KeyboardButton(text=BTN_ADD_LESSON)],
        [KeyboardButton(text=BTN_TODAY), KeyboardButton(text=BTN_LESSONS)],
        [KeyboardButton(text=BTN_NEW_STUDENT), KeyboardButton(text=BTN_STUDENTS)],
    ]
    # Тестовый бот — кнопка всегда; настоящий — только если Мария сама подключена учеником
    if TEST_MODE or await db.get_student_by_tg(ADMIN_ID):
        keyboard.append([KeyboardButton(text=BTN_AS_STUDENT)])
    return ReplyKeyboardMarkup(keyboard=keyboard, resize_keyboard=True)


def student_kb(lang: str | None, user_id: int | None = None) -> ReplyKeyboardMarkup:
    """Кнопки ученика — на его языке. Если это Мария в режиме теста — плюс кнопка назад."""
    keyboard = [[
        KeyboardButton(text=t("btn_lessons", lang)),
        KeyboardButton(text=t("btn_lang", lang)),
    ]]
    if user_id == ADMIN_ID:
        keyboard.append([KeyboardButton(text=BTN_AS_ADMIN)])
    return ReplyKeyboardMarkup(keyboard=keyboard, resize_keyboard=True)


# Кнопки выбора языка — прямо под сообщением (inline)
_lang_buttons = [
    InlineKeyboardButton(text=title, callback_data=f"lang:{code}")
    for code, title in LANGS.items()
]
# По две кнопки в ряд, чтобы названия языков помещались на экране телефона
lang_kb = InlineKeyboardMarkup(
    inline_keyboard=[_lang_buttons[i:i + 2] for i in range(0, len(_lang_buttons), 2)]
)

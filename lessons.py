"""
Уроки для Марии:
- «📝 Добавить урок» — пошагово кнопками: ученик → день → час → минуты → формат → сохранить
- урок можно сохранить один раз или «🔁 каждую неделю» (серия: бот сам создаёт уроки на 4 недели вперёд)
- «📅 Уроки» — список будущих уроков; нажав на урок, можно его перенести или отменить
- серию можно изменить или остановить в карточке ученика (кнопки sce/scx — здесь же)
Ученику каждый раз приходит уведомление на его языке.
"""
from datetime import date, datetime, timedelta
from html import escape

from aiogram import F, Router
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

import db
from config import ADMIN_ID
from keyboards import BTN_ADD_LESSON, BTN_LESSONS, admin_kb
from texts import WEEKDAYS, fmt_day, fmt_when, t

router = Router()
is_admin = F.from_user.id == ADMIN_ID

FORMAT_RU = {"offline": "🏠 очно", "online": "💻 онлайн"}
HOURS = range(7, 22)          # с 7:00 до 21:xx
MINUTES = range(0, 60, 5)     # 00, 05, 10 ... 55; другое время Мария может написать сама
DAYS_PER_PAGE = 14            # две недели на одной странице


class AddLesson(StatesGroup):
    """Бот в процессе добавления урока (данные копятся в state)."""
    active = State()


# ---------- Вспомогательное ----------

def btn(text: str, data: str) -> InlineKeyboardButton:
    return InlineKeyboardButton(text=text, callback_data=data)


def rows(buttons: list, per_row: int) -> list[list]:
    """Разбивает список кнопок на ряды по per_row штук."""
    return [buttons[i:i + per_row] for i in range(0, len(buttons), per_row)]


CANCEL_ROW = [btn("❌ Отмена", "lx")]


def summary(data: dict) -> str:
    """Что уже выбрано — показываем сверху каждого шага."""
    if "edit_id" in data:
        old = datetime.fromisoformat(data["old_start"])
        lines = ["🔁 Перенос урока", f"Было: {fmt_when(old, 'ru')}"]
    elif "series_id" in data:
        lines = ["🔁 Новое время серии", f"Сейчас: каждую неделю {data['old_series']}"]
    else:
        lines = ["📝 Новый урок"]
    if "name" in data:
        lines.append(f"Ученик: {data['name']}")
    if "day" in data:
        d = date.fromisoformat(data["day"])
        time = f"{data['hour']:02d}:{data['minute']:02d}" if "minute" in data else ""
        label = "Станет" if "edit_id" in data else ("Начиная с" if "series_id" in data else "Когда")
        lines.append(f"{label}: {fmt_day(d, 'ru')} {time}".rstrip())
    if "fmt" in data:
        lines.append(f"Формат: {FORMAT_RU[data['fmt']]}")
    return "\n".join(lines)


def days_kb(page: int) -> InlineKeyboardMarkup:
    today = db.now_prague().date()
    start = today + timedelta(days=page * DAYS_PER_PAGE)
    buttons = []
    for i in range(DAYS_PER_PAGE):
        d = start + timedelta(days=i)
        if not free_hours(d):
            continue  # сегодня уже поздно — день не показываем
        label = "сегодня" if d == today else ("завтра" if d == today + timedelta(days=1) else None)
        text = label or fmt_day(d, "ru")
        buttons.append(btn(text, f"ld:{d.isoformat()}"))
    nav = []
    if page > 0:
        nav.append(btn("⬅️ раньше", f"ldp:{page - 1}"))
    nav.append(btn("позже ➡️", f"ldp:{page + 1}"))
    return InlineKeyboardMarkup(inline_keyboard=rows(buttons, 3) + [nav, CANCEL_ROW])


def free_hours(day: date) -> list[int]:
    """Часы, на которые ещё можно поставить урок (сегодня — только будущие)."""
    now = db.now_prague()
    return [h for h in HOURS if day > now.date() or h > now.hour or (h == now.hour and now.minute < 55)]


def hours_kb(day: date) -> InlineKeyboardMarkup:
    buttons = [btn(f"{h}:00", f"lh:{h}") for h in free_hours(day)]
    return InlineKeyboardMarkup(inline_keyboard=rows(buttons, 5) + [CANCEL_ROW])


def minutes_kb(day: date, hour: int) -> InlineKeyboardMarkup:
    now = db.now_prague()
    mins = [m for m in MINUTES if datetime(day.year, day.month, day.day, hour, m) > now]
    buttons = [btn(f"{hour}:{m:02d}", f"lm:{m}") for m in mins]
    return InlineKeyboardMarkup(inline_keyboard=rows(buttons, 4) + [CANCEL_ROW])


format_kb = InlineKeyboardMarkup(inline_keyboard=[
    [btn(FORMAT_RU["offline"], "lf:offline"), btn(FORMAT_RU["online"], "lf:online")],
    CANCEL_ROW,
])

confirm_kb = InlineKeyboardMarkup(inline_keyboard=[
    [btn("✅ Сохранить", "lok"), btn("❌ Отмена", "lx")],
])

# Для нового урока: сохранить один раз или сделать серией «каждую неделю»
new_confirm_kb = InlineKeyboardMarkup(inline_keyboard=[
    [btn("✅ Только один раз", "lok"), btn("🔁 Каждую неделю", "lokw")],
    CANCEL_ROW,
])


def series_label(weekday: int, time_str: str, lang: str | None = "ru") -> str:
    """«ср 15:00» — день недели и время серии."""
    return f"{WEEKDAYS[lang if lang in WEEKDAYS else 'ru'][weekday]} {time_str}"


def after_time_step(data: dict) -> tuple[str, InlineKeyboardMarkup]:
    """Что показать после выбора времени: при переносе формат уже известен — сразу «Всё верно?»."""
    if "edit_id" in data or "series_id" in data:
        return summary(data) + "\n\nВсё верно?", confirm_kb
    return summary(data) + "\n\nКак проходит урок?", format_kb


async def lost_progress(callback: CallbackQuery) -> None:
    """Если бот перезапускался, он забыл начатый урок — просим начать заново."""
    await callback.message.edit_text("Что-то сбилось 🙈 Нажми «📝 Добавить урок» ещё раз.")
    await callback.answer()


# ---------- Шаг 1: кнопка «Добавить урок» → выбор ученика ----------

@router.message(F.text == BTN_ADD_LESSON, is_admin, StateFilter("*"))
async def start_add_lesson(message: Message, state: FSMContext) -> None:
    await state.clear()
    students = await db.list_students()
    if not students:
        await message.answer("Сначала добавь ученика: «➕ Новый ученик».", reply_markup=await admin_kb())
        return
    await state.set_state(AddLesson.active)
    buttons = [btn(name, f"ls:{sid}") for sid, name, *_ in students]
    kb = InlineKeyboardMarkup(inline_keyboard=rows(buttons, 2) + [CANCEL_ROW])
    await message.answer("📝 Новый урок\nКто ученик?", reply_markup=kb)


# ---------- Шаг 2: ученик выбран → выбор дня ----------

@router.callback_query(F.data.startswith("ls:"), is_admin, AddLesson.active)
async def chosen_student(callback: CallbackQuery, state: FSMContext) -> None:
    student = await db.get_student(int(callback.data[3:]))
    if student is None:
        await lost_progress(callback)
        return
    await state.update_data(student_id=student[0], name=student[1])
    data = await state.get_data()
    await callback.message.edit_text(summary(data) + "\n\nКакой день?", reply_markup=days_kb(0))
    await callback.answer()


@router.callback_query(F.data.startswith("ldp:"), is_admin, AddLesson.active)
async def days_page(callback: CallbackQuery, state: FSMContext) -> None:
    page = int(callback.data[4:])
    await callback.message.edit_reply_markup(reply_markup=days_kb(page))
    await callback.answer()


# ---------- Шаг 3: день выбран → выбор часа ----------

@router.callback_query(F.data.startswith("ld:"), is_admin, AddLesson.active)
async def chosen_day(callback: CallbackQuery, state: FSMContext) -> None:
    day = date.fromisoformat(callback.data[3:])
    await state.update_data(day=day.isoformat())
    data = await state.get_data()
    await callback.message.edit_text(
        summary(data) + "\n\nВо сколько? Выбери час\nили просто напиши время, например 15:40",
        reply_markup=hours_kb(day),
    )
    await callback.answer()


# ---------- Шаг 4: час выбран → выбор минут ----------

@router.callback_query(F.data.startswith("lh:"), is_admin, AddLesson.active)
async def chosen_hour(callback: CallbackQuery, state: FSMContext) -> None:
    data = await state.get_data()
    if "day" not in data:
        await lost_progress(callback)
        return
    hour = int(callback.data[3:])
    await state.update_data(hour=hour)
    day = date.fromisoformat(data["day"])
    await callback.message.edit_text(
        summary(data) + "\n\nТочное время?\n(нет нужного — напиши, например 15:37)",
        reply_markup=minutes_kb(day, hour),
    )
    await callback.answer()


# ---------- Шаг 4б: Мария сама написала время (например 15:40 или 9.25) ----------

@router.message(AddLesson.active, is_admin, F.text.regexp(r"^\s*\d{1,2}[:.]\d{2}\s*$"))
async def typed_time(message: Message, state: FSMContext) -> None:
    data = await state.get_data()
    if "day" not in data:
        await message.answer("Сначала выбери ученика и день кнопками выше 👆")
        return
    hour, minute = (int(x) for x in message.text.strip().replace(".", ":").split(":"))
    if hour > 23 or minute > 59:
        await message.answer("Такого времени нет 🙂 Напиши, например, 15:40")
        return
    d = date.fromisoformat(data["day"])
    if datetime(d.year, d.month, d.day, hour, minute) <= db.now_prague():
        await message.answer("Это время уже прошло. Напиши другое 🙂")
        return
    await state.update_data(hour=hour, minute=minute)
    text, kb = after_time_step(await state.get_data())
    await message.answer(text, reply_markup=kb)


@router.message(AddLesson.active, is_admin, F.text, ~F.text.startswith("/"))
async def typed_something_else(message: Message) -> None:
    """Мария написала что-то, что не похоже на время, — подсказываем."""
    await message.answer("Выбери вариант кнопками выше 👆 или напиши время, например 15:40")


# ---------- Шаг 5: минуты выбраны → формат ----------

@router.callback_query(F.data.startswith("lm:"), is_admin, AddLesson.active)
async def chosen_minute(callback: CallbackQuery, state: FSMContext) -> None:
    await state.update_data(minute=int(callback.data[3:]))
    data = await state.get_data()
    if "hour" not in data:
        await lost_progress(callback)
        return
    text, kb = after_time_step(data)
    await callback.message.edit_text(text, reply_markup=kb)
    await callback.answer()


# ---------- Шаг 6: формат выбран → подтверждение ----------

@router.callback_query(F.data.startswith("lf:"), is_admin, AddLesson.active)
async def chosen_format(callback: CallbackQuery, state: FSMContext) -> None:
    await state.update_data(fmt=callback.data[3:])
    data = await state.get_data()
    if "minute" not in data:
        await lost_progress(callback)
        return
    await callback.message.edit_text(
        summary(data) + "\n\nВсё верно? Урок один раз или каждую неделю в это время?",
        reply_markup=new_confirm_kb,
    )
    await callback.answer()


# ---------- Сохранить ----------

@router.callback_query(F.data.in_({"lok", "lokw"}), is_admin, AddLesson.active)
async def save_lesson(callback: CallbackQuery, state: FSMContext) -> None:
    data = await state.get_data()
    if not {"student_id", "day", "hour", "minute", "fmt"} <= data.keys():
        await lost_progress(callback)
        return
    d = date.fromisoformat(data["day"])
    start_at = datetime(d.year, d.month, d.day, data["hour"], data["minute"])
    if start_at <= db.now_prague():
        await callback.message.edit_text("Это время уже прошло 🙈 Нажми «📝 Добавить урок» ещё раз.")
        await state.clear()
        await callback.answer()
        return

    await state.clear()
    student = await db.get_student(data["student_id"])
    _sid, _name, tg_id, lang = student

    if "edit_id" in data:
        # Перенос существующего урока
        await db.move_lesson(data["edit_id"], start_at)
        old = datetime.fromisoformat(data["old_start"])
        student_text = t("lesson_moved", lang, old=fmt_when(old, lang),
                         new=fmt_when(start_at, lang), fmt=t(data["fmt"], lang))
        text = summary(data).replace("🔁 Перенос урока", "✅ Урок перенесён")
    elif "series_id" in data:
        # Новое время для всей серии
        time_str = f"{data['hour']:02d}:{data['minute']:02d}"
        await db.change_schedule(data["series_id"], d, time_str)
        wd = WEEKDAYS[lang if lang in WEEKDAYS else "ru"][d.weekday()]
        student_text = t("series_changed", lang, wd=wd, time=time_str, fmt=t(data["fmt"], lang), when=fmt_when(start_at, lang))
        text = (summary(data).replace("🔁 Новое время серии", "✅ Время серии изменено")
                + f"\nТеперь: каждую неделю {series_label(d.weekday(), time_str)}")
    elif callback.data == "lokw":
        # Новая серия: урок каждую неделю в этот день и время
        time_str = f"{data['hour']:02d}:{data['minute']:02d}"
        schedule_id = await db.add_schedule(data["student_id"], d.weekday(), time_str, data["fmt"])
        await db.extend_schedules(start_from=d, only_id=schedule_id)
        wd = WEEKDAYS[lang if lang in WEEKDAYS else "ru"][d.weekday()]
        student_text = t("new_series", lang, wd=wd, time=time_str, fmt=t(data["fmt"], lang),
                         when=fmt_when(start_at, lang))
        text = (summary(data).replace("📝 Новый урок", "✅ Серия создана")
                + f"\n🔁 Каждую неделю: {series_label(d.weekday(), time_str)}"
                + f"\nУроки на {db.WEEKS_AHEAD} недели вперёд уже в списке, дальше бот добавляет сам.")
    else:
        await db.add_lesson(data["student_id"], start_at, data["fmt"])
        student_text = t("new_lesson", lang, when=fmt_when(start_at, lang), fmt=t(data["fmt"], lang))
        text = summary(data).replace("📝 Новый урок", "✅ Урок сохранён")

    # Уведомляем ученика на его языке (если он уже подключён к боту)
    note = await notify_student(callback.bot, tg_id, student_text)
    await callback.message.edit_text(f"{text}\n\n{note}")
    await callback.answer("Сохранено")


async def notify_student(bot, tg_id: int | None, text: str) -> str:
    """Шлёт ученику сообщение и возвращает строку-отчёт для Марии."""
    if not tg_id:
        return "⚠️ Ученик ещё не подключён к боту — уведомление не отправлено."
    try:
        await bot.send_message(tg_id, text)
        return "📨 Ученику отправлено уведомление."
    except Exception:
        return "⚠️ Не получилось отправить ученику сообщение (возможно, он удалил бота)."


# ---------- Отмена ----------

@router.callback_query(F.data == "lx", is_admin, StateFilter("*"))
async def cancel_lesson(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await callback.message.edit_text("Отменено.")
    await callback.answer()


# Нажата старая кнопка, а диалог уже закончен (или бот перезапускался)
@router.callback_query(F.data.regexp(r"^(ls|ld|ldp|lh|lm|lf):|^lokw?$"), is_admin)
async def stale_button(callback: CallbackQuery) -> None:
    await lost_progress(callback)


# ---------- Список уроков ----------

@router.message(F.text == BTN_LESSONS, is_admin, StateFilter("*"))
async def show_lessons(message: Message, state: FSMContext) -> None:
    await state.clear()
    lessons = await db.all_upcoming_lessons()
    if not lessons:
        await message.answer("Запланированных уроков нет. Нажми «📝 Добавить урок».", reply_markup=await admin_kb())
        return
    lines = ["📅 Ближайшие уроки:"]
    last_day = None
    for _id, start, fmt, status, name, schedule_id in lessons[:40]:
        dt = datetime.fromisoformat(start)
        if dt.date() != last_day:
            last_day = dt.date()
            lines.append(f"\n<b>{fmt_day(dt, 'ru')}</b>")
        mark = " ✅" if status == "confirmed" else ""
        series = " 🔁" if schedule_id else ""
        lines.append(f"  {dt:%H:%M} {escape(name)} — {FORMAT_RU[fmt]}{series}{mark}")
    lines.append("\n🔁 — урок из серии «каждую неделю»")
    lines.append("Нажми на урок ниже, чтобы перенести или отменить 👇")
    # Кнопка на каждый урок (первые 20, чтобы не было километровой клавиатуры)
    buttons = [
        btn(f"{fmt_when(datetime.fromisoformat(start), 'ru')} {name}", f"le:{lid}")
        for lid, start, _fmt, _st, name, _sch in lessons[:20]
    ]
    await message.answer("\n".join(lines), parse_mode="HTML",
                         reply_markup=InlineKeyboardMarkup(inline_keyboard=rows(buttons, 1)))


# ---------- Карточка урока: перенести / отменить ----------

STATUS_RU = {"planned": "ждём ответа", "confirmed": "✅ ученик подтвердил", "cancelled": "❌ отменён"}


@router.callback_query(F.data.startswith("le:"), is_admin)
async def lesson_card(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    lesson = await db.get_lesson(int(callback.data[3:]))
    if lesson is None or lesson[3] == "cancelled":
        await callback.answer("Этот урок уже отменён", show_alert=True)
        return
    lid, start, fmt, status, name, _tg, _lang = lesson
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [btn("🔁 Перенести", f"lmv:{lid}"), btn("❌ Отменить урок", f"lcx:{lid}")],
    ])
    series_note = ""
    schedule_id = await db.lesson_schedule_id(lid)
    if schedule_id:
        sch = await db.get_schedule(schedule_id)
        if sch and sch[5]:
            series_note = (f"\n🔁 Из серии: каждую неделю {series_label(sch[2], sch[3])}"
                           "\n(перенос и отмена — только этого урока; серию меняют в «👥 Ученики»)")
    await callback.message.answer(
        f"Урок: {name}\n{fmt_when(datetime.fromisoformat(start), 'ru')}, {FORMAT_RU[fmt]}\n"
        f"Статус: {STATUS_RU[status]}{series_note}",
        reply_markup=kb,
    )
    await callback.answer()


@router.callback_query(F.data.startswith("lcx:"), is_admin)
async def cancel_ask(callback: CallbackQuery) -> None:
    lid = callback.data[4:]
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [btn("Да, отменить", f"lcy:{lid}"), btn("Нет", "lcn")],
    ])
    await callback.message.edit_text(callback.message.text + "\n\nТочно отменить урок?", reply_markup=kb)
    await callback.answer()


@router.callback_query(F.data == "lcn", is_admin)
async def cancel_no(callback: CallbackQuery) -> None:
    await callback.message.edit_text("Хорошо, урок остаётся 👍")
    await callback.answer()


@router.callback_query(F.data.startswith("lcy:"), is_admin)
async def cancel_yes(callback: CallbackQuery) -> None:
    lesson = await db.get_lesson(int(callback.data[4:]))
    if lesson is None or lesson[3] == "cancelled":
        await callback.message.edit_text("Этот урок уже отменён.")
        await callback.answer()
        return
    lid, start, _fmt, _status, name, tg_id, lang = lesson
    await db.set_lesson_status(lid, "cancelled")
    when = datetime.fromisoformat(start)
    note = await notify_student(callback.bot, tg_id, t("lesson_cancelled", lang, when=fmt_when(when, lang)))
    await callback.message.edit_text(f"❌ Урок отменён: {name}, {fmt_when(when, 'ru')}\n\n{note}")
    await callback.answer()


@router.callback_query(F.data.startswith("lmv:"), is_admin)
async def move_start(callback: CallbackQuery, state: FSMContext) -> None:
    lesson = await db.get_lesson(int(callback.data[4:]))
    if lesson is None or lesson[3] == "cancelled":
        await callback.message.edit_text("Этот урок уже отменён.")
        await callback.answer()
        return
    lid, start, fmt, _status, name, _tg, _lang = lesson
    student_id = await db.lesson_student_id(lid)
    # Дальше те же шаги, что и при добавлении: день → час → минуты → «Всё верно?»
    await state.clear()
    await state.set_state(AddLesson.active)
    await state.update_data(edit_id=lid, old_start=start, student_id=student_id, name=name, fmt=fmt)
    data = await state.get_data()
    await callback.message.edit_text(summary(data) + "\n\nНа какой день перенести?", reply_markup=days_kb(0))
    await callback.answer()


# ---------- Серия: изменить время / остановить (кнопки из карточки ученика) ----------

@router.callback_query(F.data.startswith("sce:"), is_admin)
async def series_edit_start(callback: CallbackQuery, state: FSMContext) -> None:
    sch = await db.get_schedule(int(callback.data[4:]))
    if sch is None or not sch[5]:
        await callback.answer("Эта серия уже остановлена", show_alert=True)
        return
    sid, student_id, weekday, time_str, fmt, _active, name, _tg, _lang = sch
    # Дальше те же шаги, что и при добавлении: день → час → минуты → «Всё верно?»
    await state.clear()
    await state.set_state(AddLesson.active)
    await state.update_data(series_id=sid, old_series=series_label(weekday, time_str),
                            student_id=student_id, name=name, fmt=fmt)
    data = await state.get_data()
    await callback.message.answer(
        summary(data) + "\n\nС какого дня новое время? (день недели возьму из этой даты)",
        reply_markup=days_kb(0),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("scx:"), is_admin)
async def series_stop_ask(callback: CallbackQuery) -> None:
    sch = await db.get_schedule(int(callback.data[4:]))
    if sch is None or not sch[5]:
        await callback.answer("Эта серия уже остановлена", show_alert=True)
        return
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [btn("Да, остановить", f"scy:{sch[0]}"), btn("Нет", "scn")],
    ])
    await callback.message.answer(
        f"Остановить серию «{sch[6]}: каждую неделю {series_label(sch[2], sch[3])}»?\n"
        "Будущие уроки этой серии удалятся, ученику придёт сообщение.",
        reply_markup=kb,
    )
    await callback.answer()


@router.callback_query(F.data == "scn", is_admin)
async def series_stop_no(callback: CallbackQuery) -> None:
    await callback.message.edit_text("Хорошо, серия продолжается 👍")
    await callback.answer()


@router.callback_query(F.data.startswith("scy:"), is_admin)
async def series_stop_yes(callback: CallbackQuery) -> None:
    sch = await db.get_schedule(int(callback.data[4:]))
    if sch is None or not sch[5]:
        await callback.message.edit_text("Эта серия уже остановлена.")
        await callback.answer()
        return
    sid, _student_id, weekday, time_str, _fmt, _active, name, tg_id, lang = sch
    await db.stop_schedule(sid)
    wd = WEEKDAYS[lang if lang in WEEKDAYS else "ru"][weekday]
    note = await notify_student(callback.bot, tg_id, t("series_stopped", lang, wd=wd, time=time_str))
    await callback.message.edit_text(
        f"⏹ Серия остановлена: {name}, каждую неделю {series_label(weekday, time_str)}\n\n{note}"
    )
    await callback.answer()

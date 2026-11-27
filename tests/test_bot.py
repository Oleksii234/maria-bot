"""
Автотесты бота: программа сама играет роль Марии и ученика.
Настоящий Telegram не нужен — вместо него «фальшивая» сессия, которая
просто запоминает, что бот хотел отправить.

Запуск:  .venv\\Scripts\\python.exe -m pytest -v
"""
import asyncio
import itertools
import os
import sys
import tempfile
from datetime import datetime, timedelta

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from aiogram import Bot  # noqa: E402
from aiogram.client.session.base import BaseSession  # noqa: E402
from aiogram.methods import EditMessageText, GetMe, SendMessage  # noqa: E402
from aiogram.types import Chat, Message, Update, User  # noqa: E402

import bot as bot_module  # noqa: E402
import db  # noqa: E402
import reminders  # noqa: E402
from config import ADMIN_ID  # noqa: E402
from texts import TEXTS, LANGS  # noqa: E402

STUDENT_ID = 555_000_111  # «ученик» в тестах (Мария — ADMIN_ID из .env)
ids = itertools.count(1)


# ---------- Фальшивый Telegram ----------

class FakeSession(BaseSession):
    """Вместо отправки в Telegram — записываем все запросы бота в список."""

    def __init__(self):
        super().__init__()
        self.sent: list = []

    async def make_request(self, bot, method, timeout=None):
        self.sent.append(method)
        if isinstance(method, GetMe):
            return User(id=1, is_bot=True, first_name="Bot", username="test_bot")
        if isinstance(method, SendMessage):
            return Message(message_id=next(ids), date=datetime.now(),
                           chat=Chat(id=method.chat_id, type="private"), text=method.text)
        return True

    async def stream_content(self, *args, **kwargs):
        raise NotImplementedError

    async def close(self):
        pass


class Harness:
    """Помощник: отправить боту сообщение / нажать кнопку и посмотреть ответы."""

    def __init__(self):
        self.session = FakeSession()
        self.bot = Bot(token="42:TEST", session=self.session)
        self.dp = bot_module.dp

    def clear(self):
        self.session.sent.clear()

    def texts_to(self, chat_id):
        """Все тексты, которые бот отправил (или отредактировал) в этом чате."""
        out = []
        for m in self.session.sent:
            if isinstance(m, (SendMessage, EditMessageText)) and m.chat_id == chat_id:
                out.append(m.text)
        return out

    def last_markup(self, chat_id):
        for m in reversed(self.session.sent):
            if isinstance(m, (SendMessage, EditMessageText)) and m.chat_id == chat_id and m.reply_markup:
                return m.reply_markup
        return None

    async def send(self, user_id, text):
        upd = Update.model_validate({
            "update_id": next(ids),
            "message": {
                "message_id": next(ids), "date": int(datetime.now().timestamp()),
                "chat": {"id": user_id, "type": "private"},
                "from": {"id": user_id, "is_bot": False, "first_name": "Test"},
                "text": text,
            },
        }, context={"bot": self.bot})
        await self.dp.feed_update(self.bot, upd)

    async def press(self, user_id, data, text="..."):
        upd = Update.model_validate({
            "update_id": next(ids),
            "callback_query": {
                "id": str(next(ids)), "chat_instance": "x", "data": data,
                "from": {"id": user_id, "is_bot": False, "first_name": "Test"},
                "message": {
                    "message_id": next(ids), "date": int(datetime.now().timestamp()),
                    "chat": {"id": user_id, "type": "private"}, "text": text,
                },
            },
        }, context={"bot": self.bot})
        await self.dp.feed_update(self.bot, upd)


def run(coro):
    return asyncio.run(coro)


@pytest.fixture(autouse=True)
def fresh_db(monkeypatch):
    """Каждый тест — с новой пустой базой во временной папке."""
    path = os.path.join(tempfile.mkdtemp(), "test.db")
    monkeypatch.setattr(db, "DB_PATH", path)
    run(db.init_db())
    yield


def button_datas(markup):
    return [b.callback_data for row in markup.inline_keyboard for b in row]


# ---------- Тексты ----------

def test_all_texts_have_three_languages():
    for key, variants in TEXTS.items():
        assert set(variants) == set(LANGS), f"в тексте «{key}» не хватает языка"


# ---------- Полный сценарий ----------

def test_full_flow():
    """Мария добавляет ученика → ученик подключается, выбирает язык →
    Мария ставит урок → напоминание → ученик «не сможет» → Мария узнаёт."""
    async def scenario():
        h = Harness()

        # 1. Мария добавляет ученика кнопкой
        await h.send(ADMIN_ID, "➕ Новый ученик")
        await h.send(ADMIN_ID, "Анна")
        link_msg = h.texts_to(ADMIN_ID)[-1]
        assert "Анна" in link_msg and "start=" in link_msg
        code = link_msg.split("start=")[1].strip()

        # 2. Ученик открывает ссылку и выбирает чешский
        h.clear()
        await h.send(STUDENT_ID, f"/start {code}")
        assert any("подключился" in t for t in h.texts_to(ADMIN_ID))
        await h.press(STUDENT_ID, "lang:cs")
        assert any("Hotovo, Анна" in t for t in h.texts_to(STUDENT_ID))

        # 3. Мария ставит урок послезавтра в 15:40 (время пишет сама)
        h.clear()
        await h.send(ADMIN_ID, "📝 Добавить урок")
        sid = (await db.list_students())[0][0]
        await h.press(ADMIN_ID, f"ls:{sid}")
        day = (db.now_prague() + timedelta(days=2)).date()
        await h.press(ADMIN_ID, f"ld:{day.isoformat()}")
        await h.send(ADMIN_ID, "15:40")
        await h.press(ADMIN_ID, "lf:online")
        await h.press(ADMIN_ID, "lok")
        assert any("Урок сохранён" in t for t in h.texts_to(ADMIN_ID))
        assert any("Nová lekce" in t and "15:40" in t for t in h.texts_to(STUDENT_ID))

        # 4. «Перематываем» время: до урока 23 часа → приходит напоминание
        start = datetime(day.year, day.month, day.day, 15, 40)
        real_now = db.now_prague
        db.now_prague = lambda: start - timedelta(hours=23)
        try:
            h.clear()
            await reminders.check_reminders(h.bot)
            assert any("Připomínka lekce" in t for t in h.texts_to(STUDENT_ID))
            # второй раз то же напоминание не приходит
            h.clear()
            await reminders.check_reminders(h.bot)
            assert h.texts_to(STUDENT_ID) == []
        finally:
            db.now_prague = real_now

        # 5. Ученик нажимает «Nemůžu» → урок отменён, Мария узнаёт сразу
        lesson_id = (await db.all_upcoming_lessons())[0][0]
        h.clear()
        await h.press(STUDENT_ID, f"rx:{lesson_id}")
        assert any("не сможет прийти" in t for t in h.texts_to(ADMIN_ID))
        assert (await db.get_lesson(lesson_id))[3] == "cancelled"

    run(scenario())


def test_maria_moves_and_cancels_lesson():
    async def scenario():
        h = Harness()
        code = await db.add_student("Петр")
        await h.send(STUDENT_ID, f"/start {code}")
        await h.press(STUDENT_ID, "lang:uk")
        sid = (await db.list_students())[0][0]
        start = (db.now_prague() + timedelta(days=3)).replace(hour=10, minute=0)
        lid = await db.add_lesson(sid, start, "offline")

        # Перенос на день позже, 11:25
        h.clear()
        await h.press(ADMIN_ID, f"lmv:{lid}")
        new_day = (start + timedelta(days=1)).date()
        await h.press(ADMIN_ID, f"ld:{new_day.isoformat()}")
        await h.press(ADMIN_ID, "lh:11")
        await h.press(ADMIN_ID, "lm:25")
        await h.press(ADMIN_ID, "lok")
        assert (await db.get_lesson(lid))[1].endswith("T11:25")
        assert any("Урок перенесено" in t for t in h.texts_to(STUDENT_ID))

        # Отмена
        h.clear()
        await h.press(ADMIN_ID, f"lcy:{lid}")
        assert (await db.get_lesson(lid))[3] == "cancelled"
        assert any("скасовано" in t for t in h.texts_to(STUDENT_ID))

    run(scenario())


def test_button_is_not_taken_as_student_name():
    """Если Мария нажала «Новый ученик», а потом другую кнопку — ученик с именем кнопки не создаётся."""
    async def scenario():
        h = Harness()
        await h.send(ADMIN_ID, "➕ Новый ученик")
        await h.send(ADMIN_ID, "📅 Уроки")
        assert await db.list_students() == []

    run(scenario())


def test_link_cannot_be_used_twice():
    async def scenario():
        h = Harness()
        code = await db.add_student("Анна")
        await h.send(STUDENT_ID, f"/start {code}")
        h.clear()
        await h.send(STUDENT_ID + 1, f"/start {code}")
        assert any("уже использована" in t for t in h.texts_to(STUDENT_ID + 1))

    run(scenario())


def test_stranger_cannot_use_maria_buttons():
    async def scenario():
        h = Harness()
        await h.send(STUDENT_ID, "➕ Новый ученик")
        await h.send(STUDENT_ID, "Хакер")
        assert await db.list_students() == []

    run(scenario())


def test_short_notice_lesson_skips_24h_reminder():
    """Урок через 5 часов: напоминание «за 24 ч» не шлём, «за 2 ч» — шлём."""
    async def scenario():
        code = await db.add_student("Анна")
        await db.connect_student(code, STUDENT_ID)
        sid = (await db.list_students())[0][0]
        start = db.now_prague() + timedelta(hours=5)
        await db.add_lesson(sid, start, "online")
        assert await db.lessons_to_remind("24h") == []
        real_now = db.now_prague
        db.now_prague = lambda: start - timedelta(hours=1)
        try:
            assert len(await db.lessons_to_remind("2h")) == 1
        finally:
            db.now_prague = real_now

    run(scenario())


def test_weekly_series():
    """Серия «каждую неделю»: создание, отмена одного урока, смена времени, остановка."""
    async def scenario():
        h = Harness()
        code = await db.add_student("Анна")
        await h.send(STUDENT_ID, f"/start {code}")
        await h.press(STUDENT_ID, "lang:en")
        sid = (await db.list_students())[0][0]

        # 1. Мария создаёт урок через 2 дня в 15:00 и выбирает «🔁 Каждую неделю»
        first = (db.now_prague() + timedelta(days=2)).date()
        h.clear()
        await h.send(ADMIN_ID, "📝 Добавить урок")
        await h.press(ADMIN_ID, f"ls:{sid}")
        await h.press(ADMIN_ID, f"ld:{first.isoformat()}")
        await h.send(ADMIN_ID, "15:00")
        await h.press(ADMIN_ID, "lf:online")
        await h.press(ADMIN_ID, "lokw")
        assert any("Серия создана" in t for t in h.texts_to(ADMIN_ID))
        assert any("Regular lessons" in t and "15:00" in t for t in h.texts_to(STUDENT_ID))

        lessons = await db.all_upcoming_lessons()
        assert len(lessons) == db.WEEKS_AHEAD          # уроки на 4 недели вперёд
        dates = [datetime.fromisoformat(x[1]).date() for x in lessons]
        assert dates == [first + timedelta(weeks=i) for i in range(db.WEEKS_AHEAD)]
        schedule_id = lessons[0][5]

        # 2. Отменили один урок — повторная проверка его не воскрешает
        await db.set_lesson_status(lessons[1][0], "cancelled")
        assert await db.extend_schedules() == 0
        assert len(await db.all_upcoming_lessons()) == db.WEEKS_AHEAD - 1

        # 3. Мария меняет время серии: с даты через 3 дня, 17:30
        new_first = (db.now_prague() + timedelta(days=3)).date()
        h.clear()
        await h.press(ADMIN_ID, f"sce:{schedule_id}")
        await h.press(ADMIN_ID, f"ld:{new_first.isoformat()}")
        await h.press(ADMIN_ID, "lh:17")
        await h.press(ADMIN_ID, "lm:30")
        await h.press(ADMIN_ID, "lok")
        assert any("New time" in t and "17:30" in t for t in h.texts_to(STUDENT_ID))
        upcoming = await db.all_upcoming_lessons()
        assert upcoming and all(x[1].endswith("T17:30") for x in upcoming)
        assert all(datetime.fromisoformat(x[1]).weekday() == new_first.weekday() for x in upcoming)

        # 4. Остановка серии: будущие уроки исчезают, ученик получает сообщение
        h.clear()
        await h.press(ADMIN_ID, f"scy:{schedule_id}")
        assert await db.all_upcoming_lessons() == []
        assert any("have ended" in t for t in h.texts_to(STUDENT_ID))
        assert await db.extend_schedules() == 0         # остановленная серия больше не растёт

    run(scenario())


def test_switch_to_student_in_test_mode(monkeypatch):
    """Тестовый бот: «👤 Я ученик (тест)» сразу делает Марию учеником, «Кнопки Марии» возвращает."""
    import keyboards
    monkeypatch.setattr(bot_module, "TEST_MODE", True)
    monkeypatch.setattr(keyboards, "TEST_MODE", True)

    async def scenario():
        h = Harness()
        await h.send(ADMIN_ID, "/start")
        admin_buttons = [b.text for row in h.last_markup(ADMIN_ID).keyboard for b in row]
        assert "👤 Я ученик (тест)" in admin_buttons            # кнопка есть даже без учеников

        await h.send(ADMIN_ID, "👤 Я ученик (тест)")
        assert (await db.get_student_by_tg(ADMIN_ID))[1] == "Я (тест)"
        await h.press(ADMIN_ID, "lang:cs")
        student_buttons = [b.text for row in h.last_markup(ADMIN_ID).keyboard for b in row]
        assert "📅 Moje lekce" in student_buttons and "👩‍🏫 Кнопки Марии" in student_buttons

        await h.send(ADMIN_ID, "👩‍🏫 Кнопки Марии")
        assert "📝 Добавить урок" in [b.text for row in h.last_markup(ADMIN_ID).keyboard for b in row]
        assert len(await db.list_students()) == 1                  # второй раз ученика не создаём
        await h.send(ADMIN_ID, "👤 Я ученик (тест)")
        assert len(await db.list_students()) == 1

    run(scenario())


def test_handover_to_maria(monkeypatch):
    """Передача: /peredat → одноразовая ссылка → новая Мария записана в базу, бот перезапускается."""
    import config
    restarted = []
    monkeypatch.setattr(bot_module, "restart_bot", lambda: restarted.append(True))
    MARIA = 777_000_222

    async def scenario():
        h = Harness()
        await h.send(ADMIN_ID, "/peredat")
        link = h.texts_to(ADMIN_ID)[-1]
        code = link.split("start=")[1].split()[0]
        assert code.startswith("admin_")

        # чужой/неверный код не работает
        await h.send(MARIA, "/start admin_wrong")
        assert await db.get_setting("admin_id") is None

        h.clear()
        await h.send(MARIA, f"/start {code}")
        assert await db.get_setting("admin_id") == str(MARIA)
        assert restarted == [True]
        assert any("Бот передан" in t for t in h.texts_to(ADMIN_ID))

        # ссылка одноразовая
        await h.send(MARIA + 1, f"/start {code}")
        assert await db.get_setting("admin_id") == str(MARIA)

        # после «перезапуска» config читает новую Марию из базы
        monkeypatch.setattr(config, "DB_PATH", db.DB_PATH)
        assert config._admin_from_db() == MARIA

    run(scenario())


def test_today_button():
    """Кнопка «☀️ Сегодня» показывает только сегодняшние уроки."""
    async def scenario():
        h = Harness()
        code = await db.add_student("Анна")
        await db.connect_student(code, STUDENT_ID)
        sid = (await db.list_students())[0][0]
        now = db.now_prague()
        await db.add_lesson(sid, now + timedelta(minutes=30), "online")   # сегодня (или сразу после полуночи)
        await db.add_lesson(sid, now + timedelta(days=2), "offline")      # не сегодня
        await h.send(ADMIN_ID, "☀️ Сегодня")
        answer = h.texts_to(ADMIN_ID)[-1]
        today_count = len(await db.lessons_on_day(now.date()))
        if today_count:
            assert "Уроки на сегодня" in answer and f": {today_count}" in answer
        else:
            assert "уроков нет" in answer

    run(scenario())


def test_morning_list_once_a_day():
    async def scenario():
        h = Harness()
        real_now = db.now_prague
        morning = real_now().replace(hour=8, minute=0)
        db.now_prague = lambda: morning
        try:
            await reminders.check_morning(h.bot)
            await reminders.check_morning(h.bot)
        finally:
            db.now_prague = real_now
        assert len([t for t in h.texts_to(ADMIN_ID) if "Доброе утро" in t]) == 1

    run(scenario())

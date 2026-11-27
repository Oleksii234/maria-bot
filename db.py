"""
Работа с базой SQLite: создание таблиц и функции для учеников, уроков и серий
(серия = урок, который повторяется каждую неделю).
Все функции асинхронные (aiosqlite), чтобы не блокировать бота.
"""
import secrets
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import aiosqlite

DB_PATH = "maria.db"
TZ = ZoneInfo("Europe/Prague")  # всё время в боте — пражское

# Схема базы. IF NOT EXISTS — безопасно запускать при каждом старте бота
SCHEMA = """
CREATE TABLE IF NOT EXISTS students (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL,
    telegram_id INTEGER UNIQUE,          -- NULL, пока ученик не подключился
    invite_code TEXT NOT NULL UNIQUE,
    note        TEXT,
    lang        TEXT                     -- ru / cs / uk / en; NULL, пока не выбрал
);

CREATE TABLE IF NOT EXISTS lessons (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id   INTEGER NOT NULL REFERENCES students(id),
    start_at     TEXT NOT NULL,          -- ISO-строка, время Europe/Prague
    format       TEXT NOT NULL CHECK (format IN ('offline', 'online')),
    status       TEXT NOT NULL DEFAULT 'planned'
                 CHECK (status IN ('planned', 'confirmed', 'cancelled')),
    reminded_24h INTEGER NOT NULL DEFAULT 0,
    reminded_2h  INTEGER NOT NULL DEFAULT 0,
    schedule_id  INTEGER REFERENCES schedules(id),  -- NULL — разовый урок
    occurrence   TEXT                    -- для серии: дата «по расписанию» (YYYY-MM-DD)
);

-- Серии: урок каждую неделю в один и тот же день и время
CREATE TABLE IF NOT EXISTS schedules (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id  INTEGER NOT NULL REFERENCES students(id),
    weekday     INTEGER NOT NULL,        -- 0 = понедельник … 6 = воскресенье
    time        TEXT NOT NULL,           -- 'HH:MM'
    format      TEXT NOT NULL CHECK (format IN ('offline', 'online')),
    active      INTEGER NOT NULL DEFAULT 1
);

-- Служебные значения бота (например, дата последнего утреннего списка)
CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT
);
"""


async def init_db() -> None:
    """Создаёт таблицы, если их ещё нет, и добавляет новые колонки в старую базу."""
    async with aiosqlite.connect(DB_PATH) as db:
        await db.executescript(SCHEMA)
        # Если база создана до появления колонки lang — добавляем её
        cur = await db.execute("PRAGMA table_info(students)")
        columns = [row[1] for row in await cur.fetchall()]
        if "lang" not in columns:
            await db.execute("ALTER TABLE students ADD COLUMN lang TEXT")
        # То же для колонок серий в таблице уроков
        cur = await db.execute("PRAGMA table_info(lessons)")
        columns = [row[1] for row in await cur.fetchall()]
        if "schedule_id" not in columns:
            await db.execute("ALTER TABLE lessons ADD COLUMN schedule_id INTEGER")
        if "occurrence" not in columns:
            await db.execute("ALTER TABLE lessons ADD COLUMN occurrence TEXT")
        await db.commit()


async def add_student(name: str, note: str | None = None) -> str:
    """Добавляет ученика и возвращает его код приглашения."""
    # token_urlsafe(8) → ~11 символов из A-Z a-z 0-9 _ - (подходит для ссылки /start)
    invite_code = secrets.token_urlsafe(8)
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT INTO students (name, invite_code, note) VALUES (?, ?, ?)",
            (name, invite_code, note),
        )
        await db.commit()
    return invite_code


async def connect_student(invite_code: str, telegram_id: int) -> tuple[str, str] | None:
    """
    Привязывает Telegram-аккаунт к ученику по коду.
    Возвращает (статус, имя): статус 'ok' | 'already' | 'taken', или None, если код неверный.
    """
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            "SELECT id, name, telegram_id FROM students WHERE invite_code = ?",
            (invite_code,),
        )
        row = await cur.fetchone()
        if row is None:
            return None
        student_id, name, current_tg = row
        if current_tg == telegram_id:
            return "already", name
        if current_tg is not None:
            # Ссылку уже использовал кто-то другой
            return "taken", name
        await db.execute(
            "UPDATE students SET telegram_id = ? WHERE id = ?",
            (telegram_id, student_id),
        )
        await db.commit()
        return "ok", name


async def get_student_by_tg(telegram_id: int) -> tuple[int, str, str | None] | None:
    """Ищет ученика по Telegram ID. Возвращает (id, name, lang) или None."""
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            "SELECT id, name, lang FROM students WHERE telegram_id = ?", (telegram_id,)
        )
        return await cur.fetchone()


async def set_lang(telegram_id: int, lang: str) -> None:
    """Сохраняет язык ученика."""
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE students SET lang = ? WHERE telegram_id = ?", (lang, telegram_id)
        )
        await db.commit()


async def list_students() -> list[tuple[int, str, int | None, str, str | None]]:
    """Все ученики: (id, name, telegram_id, invite_code, lang), по алфавиту."""
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            "SELECT id, name, telegram_id, invite_code, lang FROM students ORDER BY name"
        )
        return await cur.fetchall()


def now_prague() -> datetime:
    """Текущее время в Праге без пояса (так же храним start_at в базе)."""
    return datetime.now(TZ).replace(tzinfo=None, second=0, microsecond=0)


async def get_student(student_id: int) -> tuple[int, str, int | None, str | None] | None:
    """Ученик по id: (id, name, telegram_id, lang) или None."""
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            "SELECT id, name, telegram_id, lang FROM students WHERE id = ?", (student_id,)
        )
        return await cur.fetchone()


async def get_invite_code(student_id: int) -> str | None:
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute("SELECT invite_code FROM students WHERE id = ?", (student_id,))
        row = await cur.fetchone()
        return row[0] if row else None


async def delete_student(student_id: int) -> str | None:
    """Удаляет ученика и все его уроки. Возвращает имя (или None, если ученика нет)."""
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute("SELECT name FROM students WHERE id = ?", (student_id,))
        row = await cur.fetchone()
        if row is None:
            return None
        await db.execute("DELETE FROM lessons WHERE student_id = ?", (student_id,))
        await db.execute("DELETE FROM schedules WHERE student_id = ?", (student_id,))
        await db.execute("DELETE FROM students WHERE id = ?", (student_id,))
        await db.commit()
        return row[0]


async def add_lesson(student_id: int, start_at: datetime, fmt: str) -> int:
    """Добавляет урок и возвращает его id. fmt — 'offline' или 'online'."""
    # Если урок добавлен совсем скоро — лишнее напоминание не шлём
    # (ученик и так только что получил сообщение о новом уроке)
    reminded_24h, reminded_2h = _reminder_flags(start_at)
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            "INSERT INTO lessons (student_id, start_at, format, reminded_24h, reminded_2h) "
            "VALUES (?, ?, ?, ?, ?)",
            (student_id, start_at.isoformat(timespec="minutes"), fmt, reminded_24h, reminded_2h),
        )
        await db.commit()
        return cur.lastrowid


# ---------- Напоминания ----------

# Поля урока, которые нужны для напоминания (одинаковые во всех запросах ниже)
LESSON_FIELDS = (
    "l.id, l.start_at, l.format, l.status, s.name, s.telegram_id, s.lang "
    "FROM lessons l JOIN students s ON s.id = l.student_id"
)


def _iso(dt: datetime) -> str:
    return dt.isoformat(timespec="minutes")


async def lessons_to_remind(kind: str) -> list[tuple]:
    """
    Уроки, которым пора отправить напоминание.
    kind = '24h' — урок через 2…24 часа; kind = '2h' — урок в ближайшие 2 часа.
    Возвращает [(id, start_at, format, status, name, telegram_id, lang)].
    """
    now = now_prague()
    if kind == "24h":
        start_from, start_to, flag = now + timedelta(hours=2), now + timedelta(hours=24), "reminded_24h"
    else:
        start_from, start_to, flag = now, now + timedelta(hours=2), "reminded_2h"
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            f"SELECT {LESSON_FIELDS} "
            f"WHERE l.{flag} = 0 AND l.status != 'cancelled' "
            "AND l.start_at > ? AND l.start_at <= ? AND s.telegram_id IS NOT NULL",
            (_iso(start_from), _iso(start_to)),
        )
        return await cur.fetchall()


async def mark_reminded(lesson_id: int, kind: str) -> None:
    flag = "reminded_24h" if kind == "24h" else "reminded_2h"
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(f"UPDATE lessons SET {flag} = 1 WHERE id = ?", (lesson_id,))
        await db.commit()


async def get_lesson(lesson_id: int) -> tuple | None:
    """Урок по id: (id, start_at, format, status, name, telegram_id, lang) или None."""
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(f"SELECT {LESSON_FIELDS} WHERE l.id = ?", (lesson_id,))
        return await cur.fetchone()


async def next_lesson() -> tuple | None:
    """Ближайший будущий урок (для тестовой команды)."""
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            f"SELECT {LESSON_FIELDS} WHERE l.status != 'cancelled' AND l.start_at > ? "
            "ORDER BY l.start_at LIMIT 1",
            (_iso(now_prague()),),
        )
        return await cur.fetchone()


def _reminder_flags(start_at: datetime) -> tuple[int, int]:
    """Какие напоминания уже не нужны: если до урока меньше 24 ч / 2 ч — помечаем как отправленные."""
    left = start_at - now_prague()
    return int(left <= timedelta(hours=24)), int(left <= timedelta(hours=2))


async def move_lesson(lesson_id: int, new_start: datetime) -> None:
    """Переносит урок: новое время, статус снова «ждём ответа», напоминания заново."""
    r24, r2 = _reminder_flags(new_start)
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE lessons SET start_at = ?, status = 'planned', reminded_24h = ?, reminded_2h = ? "
            "WHERE id = ?",
            (_iso(new_start), r24, r2, lesson_id),
        )
        await db.commit()


async def lesson_student_id(lesson_id: int) -> int | None:
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute("SELECT student_id FROM lessons WHERE id = ?", (lesson_id,))
        row = await cur.fetchone()
        return row[0] if row else None


async def lessons_on_day(day) -> list[tuple[int, str, str, str, str]]:
    """Не отменённые уроки за день (для утреннего списка): [(id, start_at, format, status, name)]."""
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            "SELECT l.id, l.start_at, l.format, l.status, s.name "
            "FROM lessons l JOIN students s ON s.id = l.student_id "
            "WHERE l.status != 'cancelled' AND substr(l.start_at, 1, 10) = ? "
            "ORDER BY l.start_at",
            (day.isoformat(),),
        )
        return await cur.fetchall()


# ---------- Настройки (маленькая таблица «ключ → значение») ----------

async def get_setting(key: str) -> str | None:
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute("SELECT value FROM settings WHERE key = ?", (key,))
        row = await cur.fetchone()
        return row[0] if row else None


async def set_setting(key: str, value: str) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT INTO settings (key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, value),
        )
        await db.commit()


async def set_lesson_status(lesson_id: int, status: str) -> None:
    """status: 'planned' | 'confirmed' | 'cancelled'."""
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("UPDATE lessons SET status = ? WHERE id = ?", (status, lesson_id))
        await db.commit()


async def all_upcoming_lessons() -> list[tuple[int, str, str, str, str, int | None]]:
    """Все будущие (не отменённые) уроки для Марии: [(id, start_at, format, status, name, schedule_id)]."""
    now = now_prague().isoformat(timespec="minutes")
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            "SELECT l.id, l.start_at, l.format, l.status, s.name, l.schedule_id "
            "FROM lessons l JOIN students s ON s.id = l.student_id "
            "WHERE l.status != 'cancelled' AND l.start_at >= ? "
            "ORDER BY l.start_at",
            (now,),
        )
        return await cur.fetchall()


async def upcoming_lessons(student_id: int) -> list[tuple[str, str]]:
    """Будущие (не отменённые) уроки ученика: [(start_at, format)], по времени."""
    now = now_prague().isoformat(timespec="minutes")
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            "SELECT start_at, format FROM lessons "
            "WHERE student_id = ? AND status != 'cancelled' AND start_at >= ? "
            "ORDER BY start_at",
            (student_id, now),
        )
        return await cur.fetchall()


# ---------- Серии (урок каждую неделю) ----------

WEEKS_AHEAD = 4  # на сколько недель вперёд у серии всегда созданы уроки


async def add_schedule(student_id: int, weekday: int, time_str: str, fmt: str) -> int:
    """Создаёт серию и возвращает её id. Уроки создаёт extend_schedules()."""
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            "INSERT INTO schedules (student_id, weekday, time, format) VALUES (?, ?, ?, ?)",
            (student_id, weekday, time_str, fmt),
        )
        await db.commit()
        return cur.lastrowid


async def get_schedule(schedule_id: int) -> tuple | None:
    """Серия: (id, student_id, weekday, time, format, active, name, telegram_id, lang) или None."""
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            "SELECT sc.id, sc.student_id, sc.weekday, sc.time, sc.format, sc.active, "
            "s.name, s.telegram_id, s.lang "
            "FROM schedules sc JOIN students s ON s.id = sc.student_id WHERE sc.id = ?",
            (schedule_id,),
        )
        return await cur.fetchone()


async def student_schedules(student_id: int) -> list[tuple[int, int, str, str]]:
    """Активные серии ученика: [(id, weekday, time, format)]."""
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            "SELECT id, weekday, time, format FROM schedules "
            "WHERE student_id = ? AND active = 1 ORDER BY weekday, time",
            (student_id,),
        )
        return await cur.fetchall()


async def extend_schedules(start_from=None, only_id: int | None = None) -> int:
    """
    Досоздаёт уроки активных серий на WEEKS_AHEAD недель вперёд.
    Урок на дату не создаётся повторно, даже если его перенесли или отменили:
    для этого у урока хранится occurrence — дата «по расписанию».
    Возвращает, сколько уроков создано.
    """
    now = now_prague()
    created = 0
    async with aiosqlite.connect(DB_PATH) as db:
        query = "SELECT id, student_id, weekday, time, format FROM schedules WHERE active = 1"
        params: tuple = ()
        if only_id is not None:
            query += " AND id = ?"
            params = (only_id,)
        cur = await db.execute(query, params)
        for sid, student_id, weekday, time_str, fmt in await cur.fetchall():
            hour, minute = (int(x) for x in time_str.split(":"))
            for i in range(WEEKS_AHEAD * 7):
                day = now.date() + timedelta(days=i)
                if day.weekday() != weekday or (start_from and day < start_from):
                    continue
                start = datetime(day.year, day.month, day.day, hour, minute)
                if start <= now:
                    continue
                exists = await db.execute(
                    "SELECT 1 FROM lessons WHERE schedule_id = ? AND occurrence = ?",
                    (sid, day.isoformat()),
                )
                if await exists.fetchone():
                    continue
                r24, r2 = _reminder_flags(start)
                await db.execute(
                    "INSERT INTO lessons (student_id, start_at, format, reminded_24h, reminded_2h, "
                    "schedule_id, occurrence) VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (student_id, _iso(start), fmt, r24, r2, sid, day.isoformat()),
                )
                created += 1
        await db.commit()
    return created


async def _delete_future_series_lessons(db, schedule_id: int) -> None:
    """Удаляет будущие (не отменённые) уроки серии — перед остановкой или сменой времени."""
    await db.execute(
        "DELETE FROM lessons WHERE schedule_id = ? AND start_at > ? AND status != 'cancelled'",
        (schedule_id, _iso(now_prague())),
    )


async def stop_schedule(schedule_id: int) -> None:
    """Останавливает серию и убирает её будущие уроки."""
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("UPDATE schedules SET active = 0 WHERE id = ?", (schedule_id,))
        await _delete_future_series_lessons(db, schedule_id)
        await db.commit()


async def change_schedule(schedule_id: int, first_day, time_str: str) -> None:
    """Новое время серии: день недели берём из first_day, уроки пересоздаём начиная с него."""
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE schedules SET weekday = ?, time = ? WHERE id = ?",
            (first_day.weekday(), time_str, schedule_id),
        )
        await _delete_future_series_lessons(db, schedule_id)
        await db.commit()
    await extend_schedules(start_from=first_day, only_id=schedule_id)


async def lesson_schedule_id(lesson_id: int) -> int | None:
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute("SELECT schedule_id FROM lessons WHERE id = ?", (lesson_id,))
        row = await cur.fetchone()
        return row[0] if row else None

"""
Настройки из файла .env (токен и ID Марии не храним в коде).

Два режима:
- обычный:  python bot.py         → файл .env      (настоящий бот Марии, работает на сервере)
- тестовый: python bot.py --test  → файл .env.test (тестовый бот, своя отдельная база)
"""
import logging
import os
import sys
from datetime import time

from dotenv import load_dotenv

logging.basicConfig(level=logging.INFO)

TEST_MODE = "--test" in sys.argv
ENV_FILE = ".env.test" if TEST_MODE else ".env"
load_dotenv(ENV_FILE)

BOT_TOKEN = os.getenv("BOT_TOKEN")
ADMIN_ID = int(os.getenv("ADMIN_ID") or 0)
# Файл базы: у тестового бота своя, чтобы не смешивать с настоящими учениками
DB_PATH = os.getenv("DB_PATH") or ("maria_test.db" if TEST_MODE else "maria.db")

# Если Мария уже «приняла» бота по ссылке-передаче (/peredat), её ID записан в базе
# и важнее, чем ADMIN_ID из .env. Читаем при старте (бот после передачи перезапускается).
def _admin_from_db() -> int | None:
    import sqlite3
    try:
        with sqlite3.connect(DB_PATH) as con:
            row = con.execute("SELECT value FROM settings WHERE key = 'admin_id'").fetchone()
            return int(row[0]) if row else None
    except sqlite3.Error:
        return None  # базы или таблицы ещё нет — первый запуск


ADMIN_ID = _admin_from_db() or ADMIN_ID

# Во сколько присылать Марии утренний список уроков (можно поменять в .env)
_h, _m = (os.getenv("MORNING_TIME") or "07:30").split(":")
MORNING_TIME = time(int(_h), int(_m))

if not BOT_TOKEN or "ВСТАВЬ" in BOT_TOKEN:
    raise SystemExit(f"Нет BOT_TOKEN: впиши токен в файл {ENV_FILE}")
if not ADMIN_ID:
    logging.warning("ADMIN_ID не задан — команды Марии работать не будут")
if TEST_MODE:
    logging.warning("🧪 ТЕСТОВЫЙ РЕЖИМ: файл %s, база %s", ENV_FILE, DB_PATH)

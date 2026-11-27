"""
Бэкап базы: копирует maria.db в папку backups/ с датой в имени и хранит последние 30 копий.
Безопасно запускать, пока бот работает (используется встроенный backup SQLite).

На сервере запускается раз в сутки через cron (см. DEPLOY.md):
  0 3 * * *  cd /home/ubuntu/maria-bot && .venv/bin/python deploy/backup.py
"""
import sqlite3
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "maria.db"
BACKUPS = ROOT / "backups"
KEEP = 30

BACKUPS.mkdir(exist_ok=True)
target = BACKUPS / f"maria-{datetime.now():%Y-%m-%d_%H%M}.db"

src = sqlite3.connect(DB)
dst = sqlite3.connect(target)
src.backup(dst)
dst.close()
src.close()

# Удаляем старые копии, оставляем последние KEEP
for old in sorted(BACKUPS.glob("maria-*.db"))[:-KEEP]:
    old.unlink()

print(f"Бэкап готов: {target.name}")

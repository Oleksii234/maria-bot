# Lesson Reminder Bot for a Private Tutor

A Telegram bot that helps a private language tutor keep track of lessons and
cuts down on no-shows. The tutor adds lessons with a few taps; students get
automatic reminders in their own language and can confirm or cancel with one button.

> Built for a real user — my sister, who teaches languages one-on-one and in pairs,
> both in person and online.

## The problem

Lesson times are agreed in chat, and students forget. A missed lesson means lost
time and income. The bot records each agreed lesson and handles the reminders.

## Features

**For the tutor**
- ➕ Add a student and get a personal invite link (deep link `t.me/bot?start=<code>`)
- 📝 Add a lesson with buttons only: student → day → hour → minutes (or type `15:37`) → in person / online → **once or every week** (recurring series auto-created 4 weeks ahead; change time or stop the series in one tap)
- ☀️ "Today" button: today's lessons with confirmation status
- 📅 Upcoming lessons; tap a lesson to **reschedule** or **cancel** it (the student is notified)
- ☀️ Morning summary of the day's lessons with confirmation status
- 🔔 Instant alert when a student cancels
- 👥 Student list: connection status, language, resend invite, delete

**For students**
- Pick a language on first start: 🇷🇺 Russian, 🇨🇿 Czech, 🇺🇦 Ukrainian, 🇬🇧 English
- Reminders **24 h** and **2 h** before the lesson, with ✅ *I'll come* / ❌ *Can't make it* buttons
- 📅 "My lessons" button

## Screenshots

| Tutor: adding a lesson | Student: reminder with one-tap answer |
|---|---|
| <img src="docs/add-lesson.png" width="300" alt="The tutor picks the lesson day with buttons"> | <img src="docs/reminder.png" width="300" alt="Reminder in Czech with buttons: I'll come / I can't"> |

<sub>Test bot with a made-up student; one account plays both the tutor and the student.</sub>

## Tech stack

- **Python 3.11+**, **aiogram 3** (async Telegram framework, FSM for multi-step dialogs)
- **SQLite** via **aiosqlite**
- Background reminder loop on `asyncio` (checks every minute, survives restarts: sent flags are stored in the DB)
- Timezone-aware scheduling (`Europe/Prague`, `zoneinfo`)
- **pytest** end-to-end tests with a fake Telegram session: the full tutor ↔ student flow runs without the network
- Deployment: Linux server + **systemd** service + nightly DB backup (cron)

## Project structure

```
bot.py          entry point: /start, invites, language choice, student management
lessons.py      add / list / reschedule / cancel lessons (tutor)
reminders.py    reminder loop, morning summary, student replies
db.py           SQLite schema and queries
texts.py        all student-facing texts in 4 languages
keyboards.py    reply / inline keyboards
config.py       settings from .env
tests/          end-to-end tests
deploy/         systemd unit and backup script
```

## Run locally

```bash
python -m venv .venv
.venv/Scripts/pip install -r requirements.txt     # Windows (Linux: .venv/bin/pip)
cp .env.example .env                               # then put BOT_TOKEN and ADMIN_ID in it
.venv/Scripts/python bot.py
```

Tests:

```bash
.venv/Scripts/pip install -r requirements-dev.txt
.venv/Scripts/python -m pytest -v
```

Server deployment: see [DEPLOY.md](DEPLOY.md) (in Russian).

> Student texts are available in four languages; the tutor's interface and code comments are in Russian.

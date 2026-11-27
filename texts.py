"""
Тексты бота для учеников на четырёх языках:
ru — русский, cs — чешский, uk — украинский, en — английский.
Чтобы поменять фразу — меняй здесь, код трогать не нужно.
"""

LANGS = {"ru": "🇷🇺 Русский", "cs": "🇨🇿 Čeština", "uk": "🇺🇦 Українська", "en": "🇬🇧 English"}
DEFAULT_LANG = "ru"

TEXTS = {
    "welcome": {
        "ru": "Готово, {name}! ✅\nТеперь я буду напоминать тебе об уроках.",
        "cs": "Hotovo, {name}! ✅\nTeď ti budu připomínat lekce.",
        "uk": "Готово, {name}! ✅\nТепер я нагадуватиму тобі про уроки.",
        "en": "All set, {name}! ✅\nI'll remind you about your lessons.",
    },
    "hello": {
        "ru": "Привет, {name}! Я напомню тебе об уроках.",
        "cs": "Ahoj, {name}! Připomenu ti lekce.",
        "uk": "Привіт, {name}! Я нагадаю тобі про уроки.",
        "en": "Hi, {name}! I'll remind you about your lessons.",
    },
    "lang_saved": {
        "ru": "Язык: русский ✅",
        "cs": "Jazyk: čeština ✅",
        "uk": "Мова: українська ✅",
        "en": "Language: English ✅",
    },
    "btn_lessons": {"ru": "📅 Мои уроки", "cs": "📅 Moje lekce", "uk": "📅 Мої уроки", "en": "📅 My lessons"},
    "btn_lang": {"ru": "🌐 Язык", "cs": "🌐 Jazyk", "uk": "🌐 Мова", "en": "🌐 Language"},
    "no_lessons": {
        "ru": "Запланированных уроков пока нет.",
        "cs": "Zatím nemáš naplánované žádné lekce.",
        "uk": "Запланованих уроків поки немає.",
        "en": "You have no lessons scheduled yet.",
    },
    "lessons_header": {
        "ru": "Твои ближайшие уроки:",
        "cs": "Tvoje nejbližší lekce:",
        "uk": "Твої найближчі уроки:",
        "en": "Your upcoming lessons:",
    },
    "offline": {"ru": "очно", "cs": "osobně", "uk": "очно", "en": "in person"},
    "online": {"ru": "онлайн", "cs": "online", "uk": "онлайн", "en": "online"},
    "new_lesson": {
        "ru": "📚 Новый урок: {when}, {fmt}.\nЯ напомню заранее 🔔",
        "cs": "📚 Nová lekce: {when}, {fmt}.\nPřipomenu ti ji předem 🔔",
        "uk": "📚 Новий урок: {when}, {fmt}.\nЯ нагадаю заздалегідь 🔔",
        "en": "📚 New lesson: {when}, {fmt}.\nI'll remind you beforehand 🔔",
    },
    # ----- Серии (урок каждую неделю) -----
    "new_series": {
        "ru": "📚 Регулярные уроки — каждую неделю: {wd} {time}, {fmt}.\nПервый урок: {when}.\nЯ буду напоминать заранее 🔔",
        "cs": "📚 Pravidelné lekce — každý týden: {wd} {time}, {fmt}.\nPrvní lekce: {when}.\nPřipomenu ti je předem 🔔",
        "uk": "📚 Регулярні уроки — щотижня: {wd} {time}, {fmt}.\nПерший урок: {when}.\nЯ нагадуватиму заздалегідь 🔔",
        "en": "📚 Regular lessons — every week: {wd} {time}, {fmt}.\nFirst lesson: {when}.\nI'll remind you beforehand 🔔",
    },
    "series_changed": {
        "ru": "🔁 Новое время регулярных уроков — каждую неделю: {wd} {time}, {fmt}.\nБлижайший урок: {when}.",
        "cs": "🔁 Nový čas pravidelných lekcí — každý týden: {wd} {time}, {fmt}.\nNejbližší lekce: {when}.",
        "uk": "🔁 Новий час регулярних уроків — щотижня: {wd} {time}, {fmt}.\nНайближчий урок: {when}.",
        "en": "🔁 New time for your regular lessons — every week: {wd} {time}, {fmt}.\nNext lesson: {when}.",
    },
    "series_stopped": {
        "ru": "⏹ Регулярные уроки ({wd} {time}) закончились.\nЕсли это ошибка — напиши Марии.",
        "cs": "⏹ Pravidelné lekce ({wd} {time}) skončily.\nPokud je to chyba, napiš Marii.",
        "uk": "⏹ Регулярні уроки ({wd} {time}) завершено.\nЯкщо це помилка — напиши Марії.",
        "en": "⏹ Your regular lessons ({wd} {time}) have ended.\nIf this is a mistake, message Maria.",
    },
    # ----- Напоминания -----
    "remind_24h": {
        "ru": "⏰ Напоминание об уроке\n{when}, {fmt}\n\nПридёшь?",
        "cs": "⏰ Připomínka lekce\n{when}, {fmt}\n\nPřijdeš?",
        "uk": "⏰ Нагадування про урок\n{when}, {fmt}\n\nПрийдеш?",
        "en": "⏰ Lesson reminder\n{when}, {fmt}\n\nWill you come?",
    },
    "remind_2h": {
        "ru": "⏰ Через 2 часа урок!\n{when}, {fmt}",
        "cs": "⏰ Za 2 hodiny máš lekci!\n{when}, {fmt}",
        "uk": "⏰ За 2 години урок!\n{when}, {fmt}",
        "en": "⏰ Your lesson starts in 2 hours!\n{when}, {fmt}",
    },
    "btn_yes": {"ru": "✅ Приду", "cs": "✅ Přijdu", "uk": "✅ Прийду", "en": "✅ I'll come"},
    "btn_no": {"ru": "❌ Не смогу", "cs": "❌ Nemůžu", "uk": "❌ Не зможу", "en": "❌ I can't"},
    "answer_yes": {
        "ru": "✅ Отлично, ждём тебя!",
        "cs": "✅ Super, těšíme se na tebe!",
        "uk": "✅ Чудово, чекаємо на тебе!",
        "en": "✅ Great, see you there!",
    },
    "answer_no": {
        "ru": "Жаль 😔 Я сообщил Марии, она с тобой свяжется.",
        "cs": "Škoda 😔 Dal jsem vědět Marii, ozve se ti.",
        "uk": "Шкода 😔 Я повідомив Марію, вона з тобою зв'яжеться.",
        "en": "Too bad 😔 I've let Maria know, she'll get in touch with you.",
    },
    # ----- Мария перенесла / отменила урок -----
    "lesson_moved": {
        "ru": "🔁 Урок перенесён\nБыло: {old}\nСтало: {new}, {fmt}",
        "cs": "🔁 Lekce je přesunutá\nBylo: {old}\nNově: {new}, {fmt}",
        "uk": "🔁 Урок перенесено\nБуло: {old}\nСтало: {new}, {fmt}",
        "en": "🔁 Lesson rescheduled\nWas: {old}\nNow: {new}, {fmt}",
    },
    "lesson_cancelled": {
        "ru": "❌ Урок {when} отменён.\nМария свяжется с тобой.",
        "cs": "❌ Lekce {when} je zrušená.\nMarie se ti ozve.",
        "uk": "❌ Урок {when} скасовано.\nМарія зв'яжеться з тобою.",
        "en": "❌ The lesson on {when} is cancelled.\nMaria will get in touch with you.",
    },
    "use_buttons": {
        "ru": "Я понимаю только кнопки внизу 🙂 Если есть вопрос — напиши Марии.",
        "cs": "Rozumím jen tlačítkům dole 🙂 Pokud máš otázku, napiš Marii.",
        "uk": "Я розумію лише кнопки внизу 🙂 Якщо є питання — напиши Марії.",
        "en": "I only understand the buttons below 🙂 If you have a question, message Maria.",
    },
    "already_cancelled": {
        "ru": "Этот урок уже отменён.",
        "cs": "Tato lekce už je zrušená.",
        "uk": "Цей урок уже скасовано.",
        "en": "This lesson has already been cancelled.",
    },
}

# Короткие дни недели (понедельник первый — как в datetime.weekday())
WEEKDAYS = {
    "ru": ["пн", "вт", "ср", "чт", "пт", "сб", "вс"],
    "cs": ["po", "út", "st", "čt", "pá", "so", "ne"],
    "uk": ["пн", "вт", "ср", "чт", "пт", "сб", "нд"],
    "en": ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
}


def fmt_when(dt, lang: str | None) -> str:
    """Дата и время урока по-человечески: «ср 25.11 15:00»."""
    lang = lang if lang in LANGS else DEFAULT_LANG
    return f"{WEEKDAYS[lang][dt.weekday()]} {dt:%d.%m %H:%M}"


# Сообщения для тех, чей язык ещё неизвестен — сразу на всех языках
CHOOSE_LANG = "Выбери язык / Vyber jazyk / Обери мову / Choose your language:"
LINK_INVALID = (
    "Ссылка недействительна. Попроси Марию прислать новую.\n"
    "Odkaz je neplatný. Požádej Marii o nový.\n"
    "Посилання недійсне. Попроси Марію надіслати нове.\n"
    "This link is not valid. Ask Maria for a new one."
)
LINK_TAKEN = (
    "Эта ссылка уже использована. Попроси Марию прислать новую.\n"
    "Tento odkaz už byl použit. Požádej Marii o nový.\n"
    "Це посилання вже використане. Попроси Марію надіслати нове.\n"
    "This link has already been used. Ask Maria for a new one."
)
NOT_CONNECTED = (
    "Привет! 👋 Чтобы подключиться, открой ссылку-приглашение от Марии.\n"
    "Ahoj! 👋 Pro připojení otevři odkaz s pozvánkou od Marie.\n"
    "Привіт! 👋 Щоб підключитися, відкрий посилання-запрошення від Марії.\n"
    "Hi! 👋 To connect, open the invite link from Maria."
)


def t(key: str, lang: str | None, **kwargs) -> str:
    """Возвращает текст на нужном языке и подставляет {name} и т.п."""
    lang = lang if lang in LANGS else DEFAULT_LANG
    return TEXTS[key][lang].format(**kwargs)


def all_variants(key: str) -> set[str]:
    """Все варианты текста кнопки на всех языках — чтобы узнать нажатие."""
    return set(TEXTS[key].values())


def fmt_day(d, lang: str | None) -> str:
    """Только день: «ср 25.11»."""
    lang = lang if lang in LANGS else DEFAULT_LANG
    return f"{WEEKDAYS[lang][d.weekday()]} {d:%d.%m}"

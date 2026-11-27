# Запуск бота 24/7 на сервере

Сервер — это компьютер в интернете, который никогда не выключается.
Берём бесплатный: **Oracle Cloud Free Tier** (Always Free).

## Часть 1. Создать сервер (делаешь сам, ~20 минут)

1. Зарегистрируйся на https://www.oracle.com/cloud/free/
   - Нужна банковская карта: её только проверяют, за Always Free денег не снимают.
   - Регион (Home Region) выбери **Germany Central (Frankfurt)**. Потом его не поменять.
2. В кабинете: **Compute → Instances → Create instance**.
   - Image: **Ubuntu 24.04**.
   - Shape: любой с пометкой **Always Free** (например, `VM.Standard.E2.1.Micro`).
   - Раздел **Add SSH keys** → **Generate a key pair for me** → нажми
     **Save private key**. Сохрани файл (например, `ssh-key.key`) в папку
     `C:\Users\<ты>\.ssh\`. Это ключ от сервера, никому его не давай.
   - Нажми **Create**.
3. Когда сервер запустится, скопируй его **Public IP address** (вида `141.147.xx.xx`).

Дальше можно отдать всё Claude: скажи ему IP и где лежит ключ — он сам
подключится и настроит. Или сделай вручную по Части 2.

## Часть 2. Установить бота на сервер

На своём компьютере (PowerShell), из папки проекта:

```powershell
# скопировать проект на сервер (без .venv и базы)
scp -i ~/.ssh/ssh-key.key -r bot.py config.py db.py keyboards.py lessons.py reminders.py texts.py requirements.txt deploy .env ubuntu@IP:/home/ubuntu/maria-bot/
```

На сервере (`ssh -i ~/.ssh/ssh-key.key ubuntu@IP`):

```bash
sudo apt update && sudo apt install -y python3-venv
cd ~/maria-bot
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt

# служба: бот стартует сам и перезапускается, если упадёт
sudo cp deploy/maria-bot.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now maria-bot
systemctl status maria-bot        # должно быть: active (running)

# бэкап базы каждую ночь в 03:00
(crontab -l 2>/dev/null; echo "0 3 * * * cd /home/ubuntu/maria-bot && .venv/bin/python deploy/backup.py") | crontab -
```

⚠️ **Перед запуском на сервере останови бота на своём компьютере.**
Один и тот же бот не может работать в двух местах сразу.

## Полезные команды на сервере

| Что | Команда |
|---|---|
| Статус | `systemctl status maria-bot` |
| Логи (живые) | `journalctl -u maria-bot -f` |
| Перезапуск после обновления кода | `sudo systemctl restart maria-bot` |
| Список бэкапов | `ls ~/maria-bot/backups` |

## Передача сестре

1. Сестра пишет боту `/start` → видит свой Telegram ID.
2. В `.env` на сервере меняем `ADMIN_ID` на её ID.
3. Удаляем тестовую базу: `rm ~/maria-bot/maria.db` (бот создаст новую, пустую).
4. `sudo systemctl restart maria-bot` — готово.

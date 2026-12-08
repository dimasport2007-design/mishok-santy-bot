# 🚀 Розгортання бота 24/7 на сервері

> **Важливо:** перед запуском бота на сервері **зупиніть локальну копію** на комп'ютері. Telegram дозволяє лише один активний polling-процес для одного токена (`BOT_TOKEN`).

Проєкт уже містить `Dockerfile`, `docker-compose.yml` та `deploy/santa-bot.service`, тому його можна розгорнути будь-яким із трьох способів нижче.

---

## Варіант 1. Railway (найпростіший — без налаштування Linux)

1. Завантажте проєкт у **приватний** репозиторій на GitHub (файл `.env` автоматично ігнорується завдяки `.gitignore`, тому токен у GitHub не потрапить):
   ```powershell
   git init
   git add .
   git commit -m "Initial Secret Santa bot"
   git branch -M main
   git remote add origin https://github.com/ВАШ_ЛОГІН/santa-bot.git
   git push -u origin main
   ```
2. Зареєструйтеся на [railway.com](https://railway.com) та натисніть **New Project → Deploy from GitHub repo**.
3. Railway автоматично знайде `Dockerfile`.
4. У вкладці **Variables** додайте змінні:
   - `BOT_TOKEN` = ваш токен із `@BotFather`
   - `DB_PATH` = `/app/data/santa.db`
5. У вкладці **Volumes** натисніть **Add Volume** і вкажіть Mount Path: `/app/data` (щоб база ігор SQLite не стиралася після перезапусків).
6. Після деплою перевірте вкладку **Logs** — там має з'явитися `Secret Santa bot @mishok_santy_bot started`.

---

## Варіант 2. Linux VPS + Docker (найнадійніший, ~\$3–5/міс)

Підійде будь-який VPS з Ubuntu/Debian (Hetzner, DigitalOcean, Contabo, Oracle Cloud Always Free тощо).

1. Підключіться до сервера по SSH і встановіть Docker:
   ```bash
   curl -fsSL https://get.docker.com | sh
   ```
2. Скопіюйте проєкт на сервер (через `git clone` або `scp`) у папку `/opt/santa-bot`:
   ```bash
   git clone https://github.com/ВАШ_ЛОГІН/santa-bot.git /opt/santa-bot
   cd /opt/santa-bot
   ```
3. Створіть `.env`:
   ```bash
   cp .env.example .env
   nano .env
   ```
   Вкажіть `BOT_TOKEN=...` та збережіть (`Ctrl+O`, `Enter`, `Ctrl+X`).
4. Запустіть бота у фоні з автоперезапуском:
   ```bash
   docker compose up -d --build
   ```
5. Перевірка логів:
   ```bash
   docker compose logs -f
   ```

**Оновлення бота пізніше:**
```bash
cd /opt/santa-bot
git pull
docker compose up -d --build
```

---

## Варіант 3. Linux VPS без Docker (`systemd`)

1. Встановіть Python 3.12+ і скопіюйте проєкт у `/opt/santa-bot`.
2. Створіть віртуальне середовище, залежності та `.env`:
   ```bash
   cd /opt/santa-bot
   python3 -m venv .venv
   .venv/bin/pip install -r requirements.txt
   cp .env.example .env
   nano .env
   ```
3. Встановіть сервіс (у `deploy/santa-bot.service` за потреби замініть `User=ubuntu` на вашого користувача):
   ```bash
   sudo cp deploy/santa-bot.service /etc/systemd/system/santa-bot.service
   sudo systemctl daemon-reload
   sudo systemctl enable --now santa-bot
   ```
4. Перевірка статусу та логів:
   ```bash
   sudo systemctl status santa-bot
   journalctl -u santa-bot -f
   ```

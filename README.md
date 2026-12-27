# AVIATOR GLITCH Telegram Bot

Minimal polling bot with SQLite storage, branded PNG signal cards, manual lifetime premium activation and admin tools.

## 1. Create the Telegram bot
1. Open Telegram and message `@BotFather`.
2. Run `/newbot`, follow the prompts, and copy the token.
3. Never share the token publicly or commit it to GitHub.

## 2. Get your Telegram numeric user ID
Message `@userinfobot` and copy your numeric ID.

## 3. Run locally
Python 3.11+ recommended.

```bash
python -m venv .venv
# Linux/macOS: source .venv/bin/activate
# Windows: .venv\Scripts\activate
pip install -r requirements.txt
```
Set environment variables (do not commit secrets):
- `BOT_TOKEN`: BotFather token
- `ADMIN_IDS`: your numeric Telegram ID
- `ADMIN_CONTACT`: your Telegram username, e.g. `@myname`

Then run `python bot.py`.

## Admin commands
- `/admin` — command help
- `/setsignal 2.45 optional note` — publish a signal
- `/activate USER_ID` — grant lifetime premium after verifying payment
- `/revoke USER_ID` — remove premium
- `/payment USER_ID AMOUNT REFERENCE` — save a manual payment record
- `/users` or `/stats` — counts
- `/broadcast message` — message all registered users

## Free hosting: Oracle Cloud Always Free
Create an Ubuntu VM using an Always Free eligible shape in your home region. Install Python, upload this folder, install requirements, set the environment variables, then run it under `systemd` so it restarts after reboot. Oracle may require a payment card for identity verification and VM capacity is not guaranteed. Stay within the console's Always Free limits.

Example install commands on Ubuntu:
```bash
sudo apt update && sudo apt install -y python3 python3-venv
cd aviator_glitch_bot
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
```

Create `/etc/systemd/system/aviator-bot.service` (replace paths and user):
```ini
[Unit]
Description=Aviator Glitch Telegram Bot
After=network-online.target
Wants=network-online.target

[Service]
User=ubuntu
WorkingDirectory=/home/ubuntu/aviator_glitch_bot
Environment=BOT_TOKEN=YOUR_TOKEN
Environment=ADMIN_IDS=YOUR_NUMERIC_ID
Environment=ADMIN_CONTACT=@your_username
ExecStart=/home/ubuntu/aviator_glitch_bot/.venv/bin/python /home/ubuntu/aviator_glitch_bot/bot.py
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
```
Protect the service file (`sudo chmod 600 /etc/systemd/system/aviator-bot.service`) because it contains your token, then:
```bash
sudo systemctl daemon-reload
sudo systemctl enable --now aviator-bot
sudo systemctl status aviator-bot
```

SQLite database is stored in `aviator.db`; back it up periodically. The bot only distributes signals entered by an admin. It does not predict Aviator outcomes or guarantee winnings.

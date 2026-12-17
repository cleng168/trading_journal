# Telegram Trading Journal Mini App

A mobile-first trading journal inspired by the supplied calendar screenshot. Built with HTML/CSS/JavaScript, Python Flask and SQLite.

## Features
- Monthly calendar with daily net P&L and trade count
- Add, edit and delete trade records
- Trade fields: date, symbol, Buy/Sell, entry, exit, lot size, stop loss, take profit, P&L, status and notes
- Statistics: net P&L, win rate, trade count, trading days, gross profit/loss, profit factor and average P&L
- Each Telegram user gets a separate set of records when Telegram authentication is enabled
- Responsive dark interface

## Run locally
1. Install Python 3.10+.
2. Create and activate a virtual environment.
3. Install packages:
   ```bash
   pip install -r requirements.txt
   ```
4. Copy `.env.example` to `.env` and set values. For local testing, leave `REQUIRE_TELEGRAM_AUTH=0`.
5. Start:
   ```bash
   python app.py
   ```
6. Open `http://127.0.0.1:5000`.

The local demo mode uses one demo account. Do not expose demo mode publicly.

## Connect to Telegram
1. Create a bot using **@BotFather** and copy its bot token.
2. Deploy this Flask app to a public HTTPS domain.
3. Set `TELEGRAM_BOT_TOKEN`, a strong `SECRET_KEY`, and `REQUIRE_TELEGRAM_AUTH=1`.
4. Configure the bot's Main Mini App URL in BotFather to your HTTPS app URL.
5. Add a menu button or Main App launch button to your bot.

Example using `python-telegram-bot` to set a menu button (run separately with your bot token):
```python
from telegram import Bot, MenuButtonWebApp, WebAppInfo
import asyncio, os

async def main():
    bot = Bot(os.environ["TELEGRAM_BOT_TOKEN"])
    await bot.set_chat_menu_button(
        menu_button=MenuButtonWebApp(
            text="Trading Journal",
            web_app=WebAppInfo(url="https://YOUR-DOMAIN.example")
        )
    )

asyncio.run(main())
```

The frontend sends Telegram's `initData` in the `X-Telegram-Init-Data` header. The backend validates its HMAC signature and uses the Telegram user ID to isolate records. Do not trust `initDataUnsafe` for authentication.

## Production deployment notes
- Use HTTPS.
- Keep the bot token and secret key private in environment variables.
- Keep `REQUIRE_TELEGRAM_AUTH=1`.
- Use persistent storage for `trading_journal.db` and back it up.
- Run behind a production WSGI server, for example:
  ```bash
  gunicorn -w 2 -b 0.0.0.0:5000 app:app
  ```
- Configure your hosting platform's reverse proxy and domain.

## Notes
P&L is entered by the user as the realized result. This app records activity; it does not connect to a broker, execute trades, calculate live market prices, or provide trading recommendations.

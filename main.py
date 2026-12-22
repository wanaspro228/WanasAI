import asyncio
import logging
from aiogram import Bot, Dispatcher
from app.config import settings
from app.db import init_db
from app.handlers import router

async def main():
    logging.basicConfig(level=logging.INFO)
    if not settings.bot_token:
        raise RuntimeError("BOT_TOKEN is required")
    if not settings.owner_telegram_id:
        raise RuntimeError("OWNER_TELEGRAM_ID must be set; refusing public startup")
    await init_db()
    bot = Bot(settings.bot_token)
    dp = Dispatcher()
    dp.include_router(router)
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())

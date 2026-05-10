import os
import asyncio
import logging
from dotenv import load_dotenv

from aiogram import Dispatcher, Bot
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.types import BotCommand
from redis.asyncio import Redis
from aiogram.fsm.storage.redis import RedisStorage

from database.base import get_session_pool
from database.sample_data import ensure_default_data
from middlewares.config import ConfigMiddleware
from middlewares.db import DbSessionMiddleware
from middlewares.force_subscription import SubscriptionMiddleware

from handlers import get_handlers_router
from utils.scheduler import start_scheduler
from utils.task_service import restore_active_jobs

load_dotenv()

TOKEN = os.getenv('BOT_TOKEN', '')
DB_URL = os.getenv('DATABASE_URL', '')
logger = logging.getLogger(__name__)

redis = Redis(host='127.0.0.1', port=6379, db=0)
storage = RedisStorage(redis)
dp = Dispatcher(storage=storage)

BOT_COMMANDS = [
    BotCommand(command="start", description="Botni ishga tushirish"),
    BotCommand(command="main_menu", description="Asosiy menyu"),
    BotCommand(command="tasks", description="Vazifalarim"),
    BotCommand(command="cabinet", description="Kabinet"),
    BotCommand(command="settings", description="Sozlamalar"),
    BotCommand(command="referral", description="Do'stlarni taklif qilish"),
    BotCommand(command="docs", description="Bot haqida ma'lumot"),
]

async def main():
    if not TOKEN:
        raise RuntimeError("BOT_TOKEN is required")
    if not DB_URL:
        raise RuntimeError("DATABASE_URL is required")

    session_pool = await get_session_pool(DB_URL)
    await ensure_default_data(session_pool)
    
    dp.update.middleware(DbSessionMiddleware(session_pool))
    dp.update.middleware(ConfigMiddleware(session_pool))
    dp.include_router(get_handlers_router())

    try:
        async with Bot(token=TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML)) as bot:
            
            dp.message.middleware(SubscriptionMiddleware(bot=bot, session=session_pool))
            
            await bot.set_my_commands(BOT_COMMANDS)
            start_scheduler()
            restored_jobs = await restore_active_jobs(bot, session_pool)
            logger.info("Restored %s active scheduled jobs", restored_jobs)
            await dp.start_polling(bot, allowed_updates=["message", "callback_query", "my_chat_member"])
    finally:
        await redis.aclose()


if __name__ == '__main__':
    logging.basicConfig(level=logging.INFO)
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass

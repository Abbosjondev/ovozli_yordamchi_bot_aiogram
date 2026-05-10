from aiogram import BaseMiddleware
from aiogram.types import Message
from sqlalchemy import select

from database.models import Channel
from keyboards.inline_keyboards import subscription_keyboard
from utils.functions import check_user_subscriptions

class SubscriptionMiddleware(BaseMiddleware):
    def __init__(self, bot, session):
        self.bot = bot
        self.session_pool = session

        super().__init__()

    async def __call__(self, handler, event, data):
        if not isinstance(event, Message):
            return await handler(event, data)

        if not event.from_user:
            return await handler(event, data)
        user_id = event.from_user.id
        
        if event.text and event.text.startswith("/start"):
            return await handler(event, data)

        async with self.session_pool() as session:
            channels = await session.execute(
                select(Channel).where(Channel.is_active == True)
            )

        channels = channels.scalars().all()

        not_joined = await check_user_subscriptions(self.bot, user_id, channels)

        if not_joined:
            await event.answer(
                "📢 Botdan foydalanish uchun quyidagi kanallarga obuna bo'ling:",
                reply_markup=subscription_keyboard(not_joined)
            )
            return
        return await handler(event, data)
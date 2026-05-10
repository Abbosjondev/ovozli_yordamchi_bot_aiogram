from typing import Any, Awaitable, Callable, Dict
from aiogram import BaseMiddleware
from aiogram.types import TelegramObject
from sqlalchemy import select
from database.models import Config
import time

class ConfigMiddleware(BaseMiddleware):
    def __init__(self, session_pool):
        self.session_pool = session_pool
        self.cache = None
        self.last_update = 0
        self.ttl = 60 * 10 # 10 daqiqa

    async def __call__(
        self,
        handler: Callable[[TelegramObject, Dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: Dict[str, Any]
    ) -> Any:
        current_time = time.time()
        if self.cache is None or (current_time - self.last_update) > self.ttl:
            async with self.session_pool() as session:
                result = await session.execute(select(Config).limit(1))
                self.cache = result.scalar_one_or_none()
                self.last_update = current_time

        data["config"] = self.cache
        return await handler(event, data)
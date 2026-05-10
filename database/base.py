import os

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass

async def get_session_pool(url):
    echo = os.getenv("SQLALCHEMY_ECHO", "false").lower() == "true"
    engine = create_async_engine(url, echo=echo, pool_pre_ping=True)
    return async_sessionmaker(engine, expire_on_commit=False)

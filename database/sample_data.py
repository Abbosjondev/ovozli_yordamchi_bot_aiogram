from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker

from database.models import Config, Plan, Price


async def ensure_default_data(session_pool: async_sessionmaker) -> None:
    async with session_pool() as session:
        plan_count = await session.scalar(select(func.count(Plan.id)))
        if not plan_count:
            session.add_all(
                [
                    Plan(name="Foydalanuvchi", daily_tokens=5, referral_bonus=15, monthly_price=0),
                    Plan(name="Tanish", daily_tokens=15, referral_bonus=25, monthly_price=15000),
                    Plan(name="Do'st", daily_tokens=35, referral_bonus=50, monthly_price=35000),
                    Plan(name="Qadrdon", daily_tokens=80, referral_bonus=100, monthly_price=75000),
                ]
            )
            await session.flush()

        config = await session.scalar(select(Config).limit(1))
        if not config:
            session.add(
                Config(
                    id=1,
                    default_plan_id=1,
                    bonus_general_tokens=5,
                    bonus_tokens=0,
                    bonus_tokens_for_referral_user=5,
                )
            )

        price_count = await session.scalar(select(func.count(Price.id)))
        if not price_count:
            session.add_all(
                [
                    Price(tokens_count=10, price=10000),
                    Price(tokens_count=25, price=22000),
                    Price(tokens_count=50, price=40000),
                    Price(tokens_count=100, price=75000),
                ]
            )

        await session.commit()

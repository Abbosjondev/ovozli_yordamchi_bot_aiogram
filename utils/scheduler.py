from apscheduler.schedulers.asyncio import AsyncIOScheduler
from aiogram import Bot, html
from sqlalchemy import select

from database.models import Task, User

scheduler = AsyncIOScheduler(timezone="Asia/Tashkent")

async def send_reminder_job(bot: Bot, user_id: int, task_id: int, task_name: str, session_factory):
    try:
        async with session_factory() as session:
            user_res = await session.execute(select(User).where(User.telegram_id == user_id))
            user = user_res.scalar_one_or_none()
            if user and user.is_active == "active":
                await bot.send_message(
                    user_id,
                    f"⏰ {html.bold('ESLATMA:')}\n\n📌 {task_name}",
                    disable_notification=not user.notifications_enabled,
                )
            task = await session.get(Task, task_id)
            if task and task.schedule_type == 'date':
                task.status = "done"
                await session.commit()
    except Exception as e:
        print(f"Reminder error: {e}")

def start_scheduler():
    if not scheduler.running:
        scheduler.start()
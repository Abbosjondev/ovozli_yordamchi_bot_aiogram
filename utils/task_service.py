import json
import os
from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from aiogram import Bot, html
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from database.models import Task, User
from utils.scheduler import scheduler, send_reminder_job


APP_TZ = ZoneInfo("Asia/Tashkent")
ACTIVE_STATUS = "active"
DONE_STATUS = "done"


def dumps_schedule_kwargs(value: dict[str, Any]) -> str:
    return json.dumps(value, ensure_ascii=False, default=str)


def loads_schedule_kwargs(value: str | dict[str, Any] | None) -> dict[str, Any]:
    if isinstance(value, dict):
        return value
    if not value:
        return {}
    try:
        parsed = json.loads(value)
        return parsed if isinstance(parsed, dict) else {}
    except (TypeError, json.JSONDecodeError):
        return {}


def build_scheduler_kwargs(schedule_type: str, schedule_kwargs: dict[str, Any]) -> dict[str, Any]:
    kwargs = dict(schedule_kwargs)
    if schedule_type == "date":
        run_date = kwargs.get("run_date")
        if isinstance(run_date, str):
            kwargs["run_date"] = datetime.strptime(run_date, "%Y-%m-%d %H:%M:%S").replace(tzinfo=APP_TZ)
    elif schedule_type == "cron":
        kwargs["timezone"] = APP_TZ
        for key in ("hour", "minute", "second"):
            if key in kwargs and kwargs[key] is not None:
                kwargs[key] = int(kwargs[key])
    elif schedule_type == "interval":
        for key in ("weeks", "days", "hours", "minutes", "seconds"):
            if key in kwargs and kwargs[key] is not None:
                kwargs[key] = int(kwargs[key])
    return kwargs


def task_time_label(task: Task) -> str:
    kwargs = loads_schedule_kwargs(task.schedule_kwargs)
    if task.schedule_type == "date":
        run_date = kwargs.get("run_date")
        if not run_date:
            return "vaqt belgilanmagan"
        try:
            dt = datetime.strptime(run_date, "%Y-%m-%d %H:%M:%S")
            return dt.strftime("%d.%m.%Y %H:%M")
        except ValueError:
            return str(run_date)
    if task.schedule_type == "cron":
        hour = int(kwargs.get("hour", 0))
        minute = int(kwargs.get("minute", 0))
        return f"har kuni {hour:02d}:{minute:02d}"
    if task.schedule_type == "interval":
        parts = [f"{value} {key}" for key, value in kwargs.items() if value]
        return "har " + ", ".join(parts) if parts else "takroriy"
    return "vaqt belgilanmagan"


async def count_active_tasks(session: AsyncSession, user_id: int) -> int:
    result = await session.execute(
        select(func.count(Task.id)).where(Task.user_id == user_id, Task.status == ACTIVE_STATUS)
    )
    return int(result.scalar() or 0)


def reset_daily_tokens_if_needed(user: User) -> None:
    today = date.today()
    if user.daily_token_used_at != today:
        user.daily_tokens = 0
        user.daily_token_used_at = today


def consume_task_token(user: User) -> bool:
    reset_daily_tokens_if_needed(user)
    plan_daily_tokens = user.plan.daily_tokens if user.plan else 0
    if user.daily_tokens < plan_daily_tokens:
        user.daily_tokens += 1
        return True
    if user.general_tokens > 0:
        user.general_tokens -= 1
        return True
    return False


def has_task_tokens(user: User) -> bool:
    plan_daily_tokens = user.plan.daily_tokens if user.plan else 0
    daily_used = user.daily_tokens if user.daily_token_used_at == date.today() else 0
    return daily_used < plan_daily_tokens or user.general_tokens > 0


def remaining_tokens_text(user: User) -> str:
    reset_daily_tokens_if_needed(user)
    daily_total = user.plan.daily_tokens if user.plan else 0
    daily_left = max(daily_total - user.daily_tokens, 0)
    return f"kunlik {daily_left}/{daily_total}, umumiy {user.general_tokens}"


def schedule_task(bot: Bot, task: Task, session_factory: async_sessionmaker[AsyncSession]) -> None:
    if task.status != ACTIVE_STATUS:
        return

    scheduler.add_job(
        send_reminder_job,
        trigger=task.schedule_type,
        kwargs={
            "bot": bot,
            "user_id": task.user_id,
            "task_id": task.id,
            "task_name": task.name,
            "session_factory": session_factory,
        },
        id=task.job_id,
        replace_existing=True,
        misfire_grace_time=300,
        **build_scheduler_kwargs(task.schedule_type, loads_schedule_kwargs(task.schedule_kwargs)),
    )


async def restore_active_jobs(bot: Bot, session_factory: async_sessionmaker[AsyncSession]) -> int:
    restored = 0
    now = datetime.now(APP_TZ)
    async with session_factory() as session:
        result = await session.execute(select(Task).where(Task.status == ACTIVE_STATUS))
        tasks = result.scalars().all()
        for task in tasks:
            kwargs = loads_schedule_kwargs(task.schedule_kwargs)
            if task.schedule_type == "date" and kwargs.get("run_date"):
                try:
                    run_date = datetime.strptime(kwargs["run_date"], "%Y-%m-%d %H:%M:%S").replace(tzinfo=APP_TZ)
                except ValueError:
                    continue
                if run_date < now - timedelta(minutes=5):
                    task.status = DONE_STATUS
                    continue
            try:
                schedule_task(bot, task, session_factory)
                restored += 1
            except Exception as exc:
                print(f"Could not restore task {task.id}: {exc}")
        await session.commit()
    return restored


def render_task_list(tasks: list[Task]) -> str:
    lines = [f"🗂 {html.bold('Faol vazifalaringiz:')}", ""]
    for index, task in enumerate(tasks, start=1):
        priority = {1: "yuqori", 2: "oddiy", 3: "past"}.get(task.priority, "oddiy")
        lines.append(f"{index}. {html.bold(task.name)}")
        lines.append(f"   ⏰ {task_time_label(task)} | {priority}")
        if task.description:
            lines.append(f"   {html.quote(task.description)}")
        lines.append("")
    return "\n".join(lines).strip()

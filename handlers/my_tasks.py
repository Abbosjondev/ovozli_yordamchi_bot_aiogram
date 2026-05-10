from aiogram import F, Router
from aiogram.types import CallbackQuery, InlineKeyboardButton, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from database.models import Task
from utils.scheduler import scheduler
from utils.task_service import ACTIVE_STATUS, DONE_STATUS, render_task_list, task_time_label


router = Router()


def tasks_kb(tasks: list[Task]):
    builder = InlineKeyboardBuilder()
    for task in tasks:
        title = task.name[:24] + ("..." if len(task.name) > 24 else "")
        builder.row(
            InlineKeyboardButton(text=f"✅ {title}", callback_data=f"done_task_{task.id}"),
            InlineKeyboardButton(text="🗑", callback_data=f"del_task_{task.id}"),
        )
    builder.row(InlineKeyboardButton(text="➖ Yopish", callback_data="close_menu"))
    return builder.as_markup()


async def user_active_tasks(session: AsyncSession, user_id: int) -> list[Task]:
    res = await session.execute(
        select(Task).where(Task.user_id == user_id, Task.status == ACTIVE_STATUS).order_by(Task.created_at)
    )
    return list(res.scalars().all())


@router.message(F.text.in_(["/tasks", "📋 Vazifalarim"]))
async def my_tasks_dashboard(message: Message, session: AsyncSession):
    if not message.from_user:
        return
    tasks = await user_active_tasks(session, message.from_user.id)

    if not tasks:
        await message.answer("📭 Hozircha faol vazifalar yo'q.\n\nYangi qo'shishingiz mumkin:\nMasalan: 'Ertaga soat 09:00 da uchrashuvni eslat'.")
        return

    await message.answer(render_task_list(tasks), reply_markup=tasks_kb(tasks))


@router.callback_query(F.data.startswith("done_task_"))
async def mark_task_done(callback: CallbackQuery, session: AsyncSession):
    if not callback.data:
        return
    task_id = int(callback.data.split("_")[2])
    task = await session.get(Task, task_id)
    if not task or task.user_id != callback.from_user.id:
        await callback.answer("Vazifa topilmadi", show_alert=True)
        return

    task.status = DONE_STATUS
    if scheduler.get_job(task.job_id):
        scheduler.remove_job(task.job_id)
    await session.commit()
    await callback.answer("Vazifa bajarildi")

    tasks = await user_active_tasks(session, callback.from_user.id)
    if isinstance(callback.message, Message):
        if tasks:
            await callback.message.edit_text(render_task_list(tasks), reply_markup=tasks_kb(tasks))
        else:
            await callback.message.edit_text("📭 Barcha vazifalar bajarildi.")


@router.callback_query(F.data.startswith("del_task_"))
async def delete_task(callback: CallbackQuery, session: AsyncSession):
    if not callback.data:
        return
    task_id = int(callback.data.split("_")[2])
    task = await session.get(Task, task_id)
    if not task or task.user_id != callback.from_user.id:
        await callback.answer("Vazifa topilmadi", show_alert=True)
        return

    label = task_time_label(task)
    if scheduler.get_job(task.job_id):
        scheduler.remove_job(task.job_id)
    await session.delete(task)
    await session.commit()
    await callback.answer("Vazifa o'chirildi")

    tasks = await user_active_tasks(session, callback.from_user.id)
    if isinstance(callback.message, Message):
        if tasks:
            await callback.message.edit_text(render_task_list(tasks), reply_markup=tasks_kb(tasks))
        else:
            await callback.message.edit_text(f"🗑 Vazifa o'chirildi ({label}). Faol vazifalar qolmadi.")

from aiogram import F, Router, html
from aiogram.types import CallbackQuery, InlineKeyboardButton, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from database.models import User
from keyboards.reply_keyboards import get_main_menu
from utils.llm_parser import has_ai_client


router = Router()


def settings_text(user: User) -> str:
    notifications = "🔔 ovozli" if user.notifications_enabled else "🔕 jim"
    voice_replies = "yoqilgan" if user.voice_replies_enabled else "o'chirilgan"
    if user.ai_enabled and has_ai_client():
        ai_mode = "yoqilgan"
    elif user.ai_enabled:
        ai_mode = "yoqilgan (AI xizmati ulanmagan)"
    else:
        ai_mode = "oddiy rejim"
    return (
        f"⚙️ {html.bold('Sozlamalar')}\n\n"
        f"AI yordamchi: {html.bold(ai_mode)}\n"
        f"Bildirishnomalar: {html.bold(notifications)}\n"
        f"Ovozli javoblar: {html.bold(voice_replies)}\n"
        f"📌 Faol vazifalar limiti: {html.bold(str(user.task_limit))}\n\n"
        "Bildirishnoma jim rejimda ham yuboriladi, faqat telefonda bildirishnoma ovozi chiqmaydi. AI o'chirilsa yoki token tugasa, bot oddiy lokal rejimda ishlaydi."
    )


def settings_kb(user: User):
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(
            text=("AI ni o'chirish" if user.ai_enabled else "AI ni yoqish"),
            callback_data="settings_toggle_ai",
        )
    )
    builder.row(
        InlineKeyboardButton(
            text=("Jim rejimga o'tkazish" if user.notifications_enabled else "Ovozli bildirish"),
            callback_data="settings_toggle_notifications",
        )
    )
    builder.row(
        InlineKeyboardButton(
            text=("Ovozli javobni o'chirish" if user.voice_replies_enabled else "Ovozli javobni yoqish"),
            callback_data="settings_toggle_voice",
        )
    )
    builder.row(InlineKeyboardButton(text="➖ Yopish", callback_data="close_menu"))
    return builder.as_markup()


async def get_user(session: AsyncSession, telegram_id: int) -> User | None:
    result = await session.execute(select(User).where(User.telegram_id == telegram_id))
    return result.scalar_one_or_none()


@router.message(F.text.in_(["/settings", "⚙️ Sozlamalar"]))
async def settings_menu(message: Message, session: AsyncSession) -> None:
    if not message.from_user:
        return
    user = await get_user(session, message.from_user.id)
    if not user:
        await message.answer("Avval /start buyrug'ini yuboring.", reply_markup=get_main_menu())
        return
    await message.answer(settings_text(user), reply_markup=settings_kb(user))


@router.callback_query(F.data == "settings_toggle_notifications")
async def toggle_notifications(callback: CallbackQuery, session: AsyncSession) -> None:
    user = await get_user(session, callback.from_user.id)
    if not user:
        await callback.answer("Foydalanuvchi topilmadi", show_alert=True)
        return
    user.notifications_enabled = not user.notifications_enabled
    await session.commit()
    await callback.answer("Sozlama yangilandi")
    if isinstance(callback.message, Message):
        await callback.message.edit_text(settings_text(user), reply_markup=settings_kb(user))


@router.callback_query(F.data == "settings_toggle_ai")
async def toggle_ai(callback: CallbackQuery, session: AsyncSession) -> None:
    user = await get_user(session, callback.from_user.id)
    if not user:
        await callback.answer("Foydalanuvchi topilmadi", show_alert=True)
        return
    user.ai_enabled = not user.ai_enabled
    await session.commit()
    await callback.answer("AI sozlamasi yangilandi")
    if isinstance(callback.message, Message):
        await callback.message.edit_text(settings_text(user), reply_markup=settings_kb(user))


@router.callback_query(F.data == "settings_toggle_voice")
async def toggle_voice_replies(callback: CallbackQuery, session: AsyncSession) -> None:
    user = await get_user(session, callback.from_user.id)
    if not user:
        await callback.answer("Foydalanuvchi topilmadi", show_alert=True)
        return
    user.voice_replies_enabled = not user.voice_replies_enabled
    await session.commit()
    await callback.answer("Sozlama yangilandi")
    if isinstance(callback.message, Message):
        await callback.message.edit_text(settings_text(user), reply_markup=settings_kb(user))

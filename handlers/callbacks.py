from aiogram import Bot, Router, F, html
from aiogram.types import CallbackQuery, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder
from aiogram.types import InlineKeyboardButton
from aiogram.fsm.context import FSMContext
from sqlalchemy import select
from sqlalchemy.orm import joinedload
from sqlalchemy.ext.asyncio import AsyncSession


from database.models import Channel, Plan, Price, User
from keyboards.inline_keyboards import get_profile_kb, subscription_keyboard
from keyboards.reply_keyboards import get_main_menu
from utils import functions as utilfunc
from utils.task_service import remaining_tokens_text, reset_daily_tokens_if_needed


router = Router()

@router.callback_query(F.data == "close_menu")
async def process_buy(callback: CallbackQuery):
    if not isinstance(callback.message, Message):
        await callback.answer("Xatolik: Xabar topilmadi")
        return
    await callback.answer()
    if callback.message:
        await callback.message.delete()
        await callback.message.answer(html.bold("🏠 Asosiy menyu"), reply_markup=get_main_menu())


@router.callback_query(F.data == "plans")
async def show_plans(callback: CallbackQuery, session: AsyncSession):
    result = await session.execute(
        select(User).options(joinedload(User.plan)).where(User.telegram_id == callback.from_user.id)
    )
    user = result.scalar_one_or_none()
    
    plans_result = await session.execute(select(Plan).order_by(Plan.monthly_price))
    all_plans = plans_result.scalars().all()
    if not user:
        await callback.answer("Foydalanuvchi topilmadi!", show_alert=True)
        return
    if not all_plans:
        await callback.answer("Tariflar hali sozlanmagan.", show_alert=True)
        return

    current_plan = user.plan.name if user.plan else "Belgilanmagan"
    daily_tokens = user.plan.daily_tokens if user.plan else 0
    referral_bonus = user.plan.referral_bonus if user.plan else 0
    text = (
        f"💳 {html.bold('Sizning joriy tarifingiz:')} {current_plan}\n"
        f"🎁 Kunlik tokenlar: {daily_tokens}\n"
        f"👥 Referral bonus: {referral_bonus}\n\n"
        f"✨ {html.bold('Boshqa tariflar:')}\n"
        f"Quyidagi tugmalar orqali tariflar bilan tanishishingiz mumkin 👇"
    )

    builder = InlineKeyboardBuilder()
    for plan in all_plans:
        status = "✅ " if plan.id == user.plan_id else ""
        builder.row(InlineKeyboardButton(
            text=f"{status}{plan.name} - {plan.monthly_price:,.0f} so'm",
            callback_data=f"plan_info_{plan.id}")
        )

    builder.row(InlineKeyboardButton(text="⬅️ Orqaga", callback_data="cabinet_menu"))

    if isinstance(callback.message, Message):
        await callback.message.edit_text(text, reply_markup=builder.as_markup())

@router.callback_query(F.data.startswith("plan_info_"))
async def plan_detail(callback: CallbackQuery, session: AsyncSession):
    if callback.data:
        plan_id = int(callback.data.split("_")[2])
    else:
        return
    
    plan = await session.get(Plan, plan_id)
    user_res = await session.execute(select(User).where(User.telegram_id == callback.from_user.id))
    user = user_res.scalar_one_or_none()
    if not user:
        return await callback.answer("Foydalanuvchi topilmadi!", show_alert=True)

    if plan is None:
        return await callback.answer("Tarif topilmadi!", show_alert=True)

    text = (
        f"💎 {html.bold('Tarif:')} {plan.name}\n\n"
        f"💰 Narxi: {plan.monthly_price:,.0f} so'm\n"
        f"📅 Yangilanish: har oy\n"
        f"⚡️ Kunlik tokenlar: {plan.daily_tokens}\n"
        f"👥 Har bir referal uchun: {plan.referral_bonus} token\n\n"
        f"⚠️ {html.italic('Sotib olganingizda yangi tarif imkoniyatlari darhol ishga tushadi.')}"
    )

    builder = InlineKeyboardBuilder()
    
    if user.plan_id != plan.id:
        builder.row(InlineKeyboardButton(text="💳 Sotib olish", callback_data=f"buy_plan_{plan.id}"))
    
    builder.row(InlineKeyboardButton(text="⬅️ Ro'yxatga qaytish", callback_data="plans"))

    if isinstance(callback.message, Message):
        await callback.message.edit_text(text, reply_markup=builder.as_markup())

@router.callback_query(F.data.startswith("buy_plan_"))
async def buy_plan(callback: CallbackQuery, session: AsyncSession):
    if callback.data:
        plan_id = int(callback.data.split("_")[2])
    else:
        return
    
    user_res = await session.execute(select(User).where(User.telegram_id == callback.from_user.id))
    user = user_res.scalar_one_or_none()
    if not user:
        return await callback.answer("Foydalanuvchi topilmadi!", show_alert=True)
    plan = await session.get(Plan, plan_id)

    if plan is None:
        return await callback.answer("Tarif topilmadi!", show_alert=True)

    if plan.id == user.plan_id:
        return await callback.answer(
            "Ta'rif sizda allaqachon faollashtirilgan", 
            show_alert=True
        )


    if user.balance < plan.monthly_price:
        return await callback.answer(
            "❌ Mablag' yetarli emas!\nIltimos, balansingizni to'ldiring.", 
            show_alert=True
        )

    user.balance -= plan.monthly_price
    user.plan_id = plan.id
    
    user.daily_tokens = 0
    user.daily_token_used_at = None # type: ignore
    
    await session.commit()

    await callback.answer(f"✅ Tabriklaymiz! '{plan.name}' tarifi faollashtirildi!", show_alert=True)
    
    await show_plans(callback, session)

@router.callback_query(F.data == "cabinet_menu")
async def cabinet_menu_handler(callback: CallbackQuery, session: AsyncSession) -> None:
    user_data = callback.from_user 
    res = await session.execute(
        select(User)
        .options(joinedload(User.plan))
        .where(User.telegram_id == user_data.id)
    )
    user = res.scalar_one_or_none()
    
    if not user:
        await callback.answer("Foydalanuvchi topilmadi!", show_alert=True)
        return

    reset_daily_tokens_if_needed(user)
    plan_name = user.plan.name if user.plan else "Belgilanmagan"

    fulltext = (
        f"🗄 {html.bold('Kabinet')} | {html.link(user_data.full_name, f'tg://user?id={user_data.id}')}! ({html.code(str(user_data.id))})\n\n"
        f"{html.bold('To\'liq ism:')} {user.full_name}\n"
        f"{html.bold('Hisobdagi mablag\':')} {user.balance:,.0f} so'm\n"
        f"{html.bold('Tokenlar:')} {remaining_tokens_text(user)}\n"
        f"{html.bold('Joriy ta\'rif:')} {plan_name}\n\n"
        f"{html.bold('Qo\'shilish sanasi:')} {utilfunc.format_date_uz(user.created_at)}"
    )
    await session.commit()

    try:
        if isinstance(callback.message, Message):
            await callback.message.edit_text(fulltext, reply_markup=get_profile_kb(user_data.id))
    except Exception as e:
        await callback.answer()


@router.callback_query(F.data == "buy_token")
async def show_token_prices(callback: CallbackQuery, session: AsyncSession):
    result = await session.execute(select(Price).order_by(Price.tokens_count))
    prices = result.scalars().all()

    text = (
        f"🔑 {html.bold('Token sotib olish')}\n\n"
        f"Sotib olingan tokenlar sizning {html.italic('Umumiy tokenlaringiz')} balansiga qo'shiladi va muddatsiz hisoblanadi.\n\n"
        f"Kerakli paketni tanlang 👇"
    )

    builder = InlineKeyboardBuilder()
    for item in prices:
        builder.row(InlineKeyboardButton(
            text=f"💎 {item.tokens_count} token — {item.price:,.0f} so'm", 
            callback_data=f"confirm_token_{item.id}")
        )
    
    builder.row(InlineKeyboardButton(text="⬅️ Orqaga", callback_data="cabinet_menu"))
    
    if isinstance(callback.message, Message):
        await callback.message.edit_text(text, reply_markup=builder.as_markup())

@router.callback_query(F.data.startswith("confirm_token_"))
async def confirm_token_purchase(callback: CallbackQuery, session: AsyncSession):
    if not callback.data: return
    price_id = int(callback.data.split("_")[2])
    
    token_pack = await session.get(Price, price_id)
    if not token_pack:
        return await callback.answer("Paket topilmadi!", show_alert=True)

    text = (
        f"❓ {html.bold('Sotib olishni tasdiqlaysizmi?')}\n\n"
        f"📦 Paket: {token_pack.tokens_count} token\n"
        f"💰 Narxi: {token_pack.price:,.0f} so'm\n\n"
        f"Tasdiqlasangiz, ushbu miqdor balansingizdan chegiriladi."
    )

    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(text="✅ Ha, sotib olaman", callback_data=f"execute_token_buy_{token_pack.id}"),
        InlineKeyboardButton(text="❌ Yo'q", callback_data="buy_token")
    )

    if isinstance(callback.message, Message):
        await callback.message.edit_text(text, reply_markup=builder.as_markup())

@router.callback_query(F.data.startswith("execute_token_buy_"))
async def execute_token_purchase(callback: CallbackQuery, session: AsyncSession):
    if not callback.data: return
    price_id = int(callback.data.split("_")[3])
    
    user_res = await session.execute(select(User).where(User.telegram_id == callback.from_user.id))
    user = user_res.scalar_one_or_none()
    token_pack = await session.get(Price, price_id)

    if not user or not token_pack:
        return await callback.answer("Xatolik yuz berdi!", show_alert=True)

    if user.balance < token_pack.price:
        return await callback.answer(
            f"❌ Mablag' yetarli emas!\nSizga yana {(token_pack.price - user.balance):,.0f} so'm kerak.", 
            show_alert=True
        )

    user.balance -= token_pack.price
    user.general_tokens += token_pack.tokens_count
    
    await session.commit()

    await callback.answer(
        f"✅ Muvaffaqiyatli! {token_pack.tokens_count} token balansingizga qo'shildi.", 
        show_alert=True
    )
    
    await cabinet_menu_handler(callback, session)


@router.callback_query(F.data == "check_subs")
async def check_subs(call: CallbackQuery, bot: Bot, session):
    user_id = call.from_user.id

    channels = await session.execute(select(Channel).where(Channel.is_active == True))
    channels = channels.scalars().all()

    not_joined = await utilfunc.check_user_subscriptions(bot, user_id, channels)

    if not not_joined:
        if isinstance(call.message, Message):
            await call.answer("Obuna bo'lganingiz tasdiqlandi ✅")
            await call.message.delete()
            await call.message.answer(html.bold("🏠 Asosiy menyu"), reply_markup=get_main_menu())
    else:
        if isinstance(call.message, Message):
            try:
                await call.message.edit_reply_markup(
                    reply_markup=subscription_keyboard(not_joined)
                )
            except:
                pass
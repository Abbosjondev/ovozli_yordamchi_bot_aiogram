from dotenv import load_dotenv
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from aiogram import F, Router, html
from aiogram.filters import CommandObject, CommandStart
from aiogram.types import Message, ReplyKeyboardRemove
from sqlalchemy.orm import joinedload
from aiogram.fsm.context import FSMContext


from database.models import Config, Referral, User


from utils import functions as utilfunc
from utils import hashids
from keyboards.reply_keyboards import get_main_menu, get_phone_button
from keyboards.inline_keyboards import close_kb, get_profile_kb, get_referral_kb
from utils.states import SendContactState
from utils.task_service import remaining_tokens_text, reset_daily_tokens_if_needed

router = Router()

@router.message(CommandStart())
async def command_start_handler(message: Message, session: AsyncSession, config: Config, state: FSMContext, command: CommandObject) -> None:
    await state.clear()
    user_data = message.from_user
    if user_data is None:
        return
    if config is None:
        await message.answer("Bot sozlamalari topilmadi. Administrator config jadvalini sozlashi kerak.")
        return
    
    result = await session.execute(select(User).where(User.telegram_id == user_data.id))
    user = result.scalar_one_or_none()

    if not user:
        total_tokens = config.bonus_general_tokens
        referral_bonus_msg = ""

        user = User(
            telegram_id=user_data.id,
            full_name=user_data.full_name,
            general_tokens=total_tokens,
            plan_id=config.default_plan_id
        )
        session.add(user)
    
        await session.flush()
                
        if args := command.args:
            inviter_id = hashids.decode_id(args)
            
            if inviter_id:
                inviter_res = await session.execute(
                    select(User)
                    .options(joinedload(User.plan)) 
                    .where(User.telegram_id == inviter_id)
                )
                inviter = inviter_res.scalar_one_or_none()
                
                if inviter and inviter.telegram_id != user_data.id:
                    bonus_amount = inviter.plan.referral_bonus if inviter.plan else 0
                    
                    inviter.general_tokens += bonus_amount
                    total_tokens += config.bonus_tokens_for_referral_user
                    
                    user.general_tokens += config.bonus_tokens_for_referral_user
                    
                    referral_bonus_msg = f"\n\n🎁 Referral orqali kelganingiz uchun qo'shimcha {config.bonus_tokens_for_referral_user} ta token berildi!"
                    
                    new_referral = Referral(
                        inviter_id=inviter.telegram_id,
                        user_id=user_data.id
                    )
                    session.add(new_referral)
                    
                    try:
                        await message.bot.send_message( # type: ignore
                            inviter.telegram_id, 
                            f"🔔 Sizning havolangiz orqali yangi foydalanuvchi qo'shildi! Sizga {bonus_amount} token berildi."
                        )
                    except Exception:
                        pass

        await session.commit()
        
        greeting = (
            f"👋 Assalomu alaykum {html.link(html.bold(user.full_name), f'tg://user?id={user_data.id}')}!\n\n"
            f"Botimizga xush kelibsiz! 😊\n\n"
            f"Bu bot sizga vazifalarni {html.bold('tartiblash')}, {html.bold('boshqarish')} va samarali nazorat qilishda yordam beradi.\n\n"
            f"Sizga bonus sifatida {config.bonus_general_tokens} ta token taqdim etildi 🎁"
            f"{referral_bonus_msg}\n\n"
            f"Davom etish uchun quyidagi tugmalardan foydalanishingiz mumkin 👇"
        )
    else:
        if user.full_name != user_data.full_name:
            user.full_name = user_data.full_name
            await session.commit()
        if user.is_active == "passive":
            user.is_active = "active"
            await session.commit()
            
        greeting = (
            f"👋 Salom, {html.link(html.bold(user.full_name), f'tg://user?id={user_data.id}')}!\n"
            f"Siz asosiy menyudasiz.\n\n"
            f"Botdan foydalanish uchun quyidagi menyu tugmalarni ishlatishingiz mumkin 👇"
        )

    await message.answer(greeting, reply_markup=get_main_menu())

@router.message(F.text.in_(["/main_menu", "🔝 Asosiy menyuga qaytish"]))
async def main_menu(message: Message, state: FSMContext) -> None:
    await message.answer(html.bold("🏠 Asosiy menyu"), reply_markup=get_main_menu())
    await state.clear()


@router.message(F.text.in_(["/docs", "/help", "📘 Qo'llanma"]))
async def docs_handler(message: Message) -> None:
    docs_text = "\n".join(
        [
            "📘 " + html.bold("Eslate Bot qo'llanmasi"),
            "",
            html.bold("Nima qila oladi?"),
            "Bot siz bilan gaplashadi, matn yoki ovozli xabardan vazifa yaratadi, vaqt tanlashni taklif qiladi va belgilangan paytda eslatadi.",
            "",
            html.bold("Vazifa qo'shish"),
            "Shunchaki yozing: " + html.code("Ertaga soat 09:00 da uchrashuvni eslat"),
            "Agar vaqt yozmasangiz, bot qulay tugmalar chiqaradi: bugun 20:00, ertaga 09:00, 30 daqiqadan keyin yoki boshqa vaqt.",
            "",
            html.bold("Ovozli xabar"),
            "Ovozli xabar yuborsangiz, bot uni matnga aylantirib tahlil qiladi. Agar ovozli xabar ishlamayotgan bo'lsa, matn yozishingiz mumkin; bot oddiy rejimda ham vazifa qo'shadi.",
            "",
            html.bold("AI va oddiy rejim"),
            "AI yoqilgan bo'lsa, bot xabar mazmunini aqlliroq tushunadi. Token tugagan bo'lsa, bot avtomatik oddiy lokal rejimga o'tadi.",
            "",
            html.bold("Token qanday hisoblanadi?"),
            "Har bir AI orqali tahlil qilingan matn yoki ovozli xabar uchun 1 token ketadi. Avval kunlik tokenlardan yechiladi, keyin umumiy tokenlardan. Token tugasa, vazifa qo'shish oddiy rejimda davom etadi.",
            "",
            html.bold("Vazifalar"),
            "/tasks yoki 📋 Vazifalarim orqali faol vazifalarni ko'rasiz. Har bir vazifani bajarildi deb belgilash yoki o'chirish mumkin. Bir martalik eslatmalar vaqti kelgach bajarilgan holatga o'tadi.",
            "",
            html.bold("Sozlamalar"),
            "/settings orqali AI yordamchini, bildirishnomalarni va ovozli javoblarni yoqib/o'chirasiz.",
            "",
            html.bold("Kabinet"),
            "/cabinet token va tarif holatini ko'rsatadi. /referral orqali do'stlarni taklif qilib bonus token olishingiz mumkin.",
            "",
            html.bold("Buyruqlar"),
            "/start - botni ishga tushirish",
            "/main_menu - asosiy menyu",
            "/tasks - vazifalar ro'yxati",
            "/cabinet - kabinet",
            "/settings - sozlamalar",
            "/referral - referral havola",
            "/docs - qo'llanma",
        ]
    )
    await message.answer(docs_text, reply_markup=get_main_menu(), disable_web_page_preview=True)


@router.message(F.text.in_(["/cabinet", "👤 Kabinet"]))
async def profile_handler(message: Message, session: AsyncSession) -> None:
    user_data = message.from_user
    if user_data is None:
        return
    res = await session.execute(select(User).options(joinedload(User.plan)).where(User.telegram_id == user_data.id))
    user = res.scalar_one_or_none()
    if not user:
        return
    reset_daily_tokens_if_needed(user)
    plan_name = user.plan.name if user.plan else "Belgilanmagan"

    fulltext = (
        f"🗄 {html.bold('Kabinet')} | {html.link(user_data.full_name, f'tg://user?id={user_data.id}')}! ({html.code(str(user_data.id))})"
        f"\n\n{html.bold('To\'liq ism:')} {user_data.full_name}"
        f"\n{html.bold('Hisobdagi mablag\':')} {user.balance:,.0f} so'm"
        f"\n{html.bold('Tokenlar:')} {remaining_tokens_text(user)}"
        f"\n{html.bold('Joriy ta\'rif:')} {plan_name}"
        f"\n\n{html.bold('Qo\'shilish sanasi:')} {utilfunc.format_date_uz(user.created_at)}"
    )
    await session.commit()
    await message.answer(fulltext, reply_markup=get_profile_kb(user_data.id))

@router.message(F.text.in_(["/referral", "🔗 Do'stlar"]))
async def referral_message_handler(message: Message, session: AsyncSession, state: FSMContext) -> None:
    user_data = message.from_user
    if not user_data: 
        return

    query = select(User).options(joinedload(User.plan)).where(User.telegram_id == user_data.id)
    res = await session.execute(query)
    user = res.scalar_one_or_none()

    if not user or not user.phone_number:
        message_text = (
            "🚀 Referral yig'ishni boshlash uchun telefon raqamni ulashish talab qilinadi.\n\n"
            "Pastdagi tugma orqali telefon raqamingizni ulashing 👇"
        )
        await message.answer(message_text, reply_markup=get_phone_button())
        await state.set_state(SendContactState.wait_for_contact)
        return

    ref_count_query = select(func.count(Referral.id)).where(Referral.inviter_id == user_data.id)
    ref_count_res = await session.execute(ref_count_query)
    total_referrals = ref_count_res.scalar() or 0

    user_hash = hashids.encode_id(user_data.id)
    bot_info = await message.bot.get_me() # type: ignore
    ref_link = f"https://t.me/{bot_info.username}?start={user_hash}"

    bonus_per_ref = user.plan.referral_bonus if user.plan else 0

    message_text = (
        f"👤 {html.bold('Referral tizimi')}\n\n"
        f"🔗 Sizning referral havolangiz:\n{html.code(ref_link)}\n\n"
        f"🎁 Har bir taklif qilgan do'stingiz uchun sizga {html.bold(str(bonus_per_ref))} ta token beriladi.\n"
        f"👥 Taklif qilingan do'stlar soni: {html.bold(str(total_referrals))} ta\n\n"
        f"ℹ️ {html.italic('Do\'stingiz botga kirib ro\'yxatdan o\'tishi bilan bonus sizning balansingizga qo\'shiladi.')}"
    )

    await message.answer(
        message_text,
        reply_markup=get_referral_kb(ref_link),
        disable_web_page_preview=True
    )

@router.message(SendContactState.wait_for_contact)
async def get_contact_handler(message: Message, session: AsyncSession, state: FSMContext):
    contact = message.contact
    if not contact:
        await message.answer("Raqamingizni pastdagi tugma orqali yuboring 👇")
        return
        
    user_data = message.from_user
    if not user_data: 
        return
    
    contact_user_id = contact.user_id
    if contact_user_id != user_data.id:
        await message.answer("O'zingizni raqamingizni pastdagi tugmadan foydalangan holda yuboring.")
        return
    phone = contact.phone_number
    await session.execute(
        update(User)
        .where(User.telegram_id == user_data.id)
        .values(phone_number=phone)
    )
    await session.commit()

    user_hash = hashids.encode_id(user_data.id)
    bot_username = (await message.bot.get_me()).username # type: ignore
    ref_link = f"https://t.me/{bot_username}?start={user_hash}"
    await message.answer(f"Qabul qilindi✅", reply_markup=ReplyKeyboardRemove())
    await message.answer(
        f"Sizning referral havolangiz: {ref_link}",
        reply_markup=close_kb()
    )
    await state.clear()

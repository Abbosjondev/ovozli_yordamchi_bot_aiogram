import os
from dotenv import load_dotenv

from aiogram import F, Bot, Router, html
from aiogram.enums import ParseMode
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    CallbackQuery,
    Message,
)
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError, TelegramNotFound
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from database.models import User, Plan, Config, Price
from keyboards.inline_keyboards import (
    admin_cancel_kb,
    admin_main_kb,
    admin_user_kb,
    admin_plans_kb,
    admin_prices_kb,
    admin_config_kb,
)
from keyboards.reply_keyboards import get_main_menu
from utils import functions as utilfunc


load_dotenv()

router = Router()


def get_admin_ids() -> set[int]:
    raw_admins = os.getenv("ADMIN_IDS") or os.getenv("ADMIN_ID") or ""
    admin_ids: set[int] = set()

    for item in raw_admins.replace(" ", "").split(","):
        if item.isdigit():
            admin_ids.add(int(item))

    return admin_ids


ADMIN_IDS = get_admin_ids()


def is_admin(telegram_id: int | None) -> bool:
    if telegram_id is None:
        return False
    return telegram_id in ADMIN_IDS

class AdminState(StatesGroup):
    waiting_user_id = State()
    waiting_balance_value = State()
    waiting_message_to_copy = State()

    waiting_plan_data = State()
    waiting_price_data = State()
    waiting_config_value = State()

def user_full_info_text(user: User) -> str:
    plan_name = user.plan.name if user.plan else "Belgilanmagan"

    return (
        f"👤 {html.bold('Foydalanuvchi maʼlumotlari')}\n\n"
        f"{html.bold('DB ID:')} {html.code(str(user.id))}\n"
        f"{html.bold('Telegram ID:')} {html.code(str(user.telegram_id))}\n"
        f"{html.bold('To\'liq ism:')} {html.quote(user.full_name or '—')}\n"
        f"{html.bold('Telefon raqam:')} {html.quote(user.phone_number or '—')}\n"
        f"{html.bold('Holati:')} {html.quote(user.is_active or '—')}\n\n"
        f"💰 {html.bold('Balans:')} {user.balance or 0:,} so'm\n"
        f"🪙 {html.bold('Kunlik tokenlar:')} {user.daily_tokens or 0:,}\n"
        f"🎟 {html.bold('Umumiy tokenlar:')} {user.general_tokens or 0:,}\n\n"
        f"📦 {html.bold('Plan ID:')} {user.plan_id or '—'}\n"
        f"📌 {html.bold('Joriy tarif:')} {html.quote(plan_name)}\n\n"
        f"🕒 {html.bold('Qo\'shilgan sana:')} {utilfunc.format_date_uz(user.created_at)}\n"
        f"♻️ {html.bold('Yangilangan sana:')} {utilfunc.format_date_uz(user.updated_at)}"
    )


async def get_user_by_telegram_id(
    session: AsyncSession,
    telegram_id: int,
) -> User | None:
    res = await session.execute(
        select(User)
        .options(joinedload(User.plan))
        .where(User.telegram_id == telegram_id)
    )
    return res.scalar_one_or_none()


async def get_user_by_db_id(
    session: AsyncSession,
    user_id: int,
) -> User | None:
    res = await session.execute(
        select(User)
        .options(joinedload(User.plan))
        .where(User.id == user_id)
    )
    return res.scalar_one_or_none()


async def show_admin_panel(message: Message, state: FSMContext) -> None:
    await state.clear()

    text = (
        f"🛠 {html.bold('Admin panel')}\n\n"
        f"Kerakli amalni tanlang:"
    )

    await message.answer(
        text,
        reply_markup=admin_main_kb(),
        parse_mode=ParseMode.HTML,
    )


@router.message(Command("admin"))
async def admin_command_handler(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id if message.from_user else None):
        await message.answer("⛔ Sizda admin panelga kirish huquqi yo'q.")
        return

    await show_admin_panel(message, state)


@router.message(F.text == "🛠 Admin")
async def admin_text_handler(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id if message.from_user else None):
        await message.answer("⛔ Sizda admin panelga kirish huquqi yo'q.")
        return

    await show_admin_panel(message, state)


@router.callback_query(F.data == "admin:back")
async def admin_back_handler(callback: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer("Ruxsat yo'q", show_alert=True)
        return

    await state.clear()
    await callback.answer()

    if isinstance(callback.message, Message):
        await callback.message.edit_text(
            f"🛠 {html.bold('Admin panel')}\n\nKerakli amalni tanlang:",
            reply_markup=admin_main_kb(),
            parse_mode=ParseMode.HTML,
        )


@router.callback_query(F.data == "admin:close")
async def admin_close_handler(callback: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer("Ruxsat yo'q", show_alert=True)
        return

    await state.clear()
    await callback.answer("Admin panel yopildi")

    if isinstance(callback.message, Message):
        await callback.message.delete()
        await callback.message.answer(html.bold("🏠 Asosiy menyu"), reply_markup=get_main_menu())
    await state.clear()


@router.callback_query(F.data == "admin:search_user")
async def admin_search_user_handler(
    callback: CallbackQuery,
    state: FSMContext,
) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer("Ruxsat yo'q", show_alert=True)
        return

    await state.set_state(AdminState.waiting_user_id)
    await callback.answer()

    text = (
        f"🔍 {html.bold('Foydalanuvchini qidirish')}\n\n"
        f"Foydalanuvchining Telegram ID raqamini yuboring.\n\n"
        f"Masalan:\n"
        f"{html.code('123456789')}\n\n"
        f"Agar DB ID orqali qidirmoqchi bo'lsangiz:\n"
        f"{html.code('id:15')}"
    )

    if isinstance(callback.message, Message):
        await callback.message.edit_text(
            text,
            reply_markup=admin_cancel_kb(),
            parse_mode=ParseMode.HTML,
        )


@router.message(AdminState.waiting_user_id)
async def admin_get_user_id_handler(
    message: Message,
    session: AsyncSession,
    state: FSMContext,
) -> None:
    if not is_admin(message.from_user.id if message.from_user else None):
        await message.answer("⛔ Sizda admin panelga kirish huquqi yo'q.")
        await state.clear()
        return

    text = (message.text or "").strip().lower()

    user: User | None = None

    if text.startswith("id:"):
        db_id_text = text.replace("id:", "", 1).strip()

        if not db_id_text.isdigit():
            await message.answer(
                "❌ DB ID noto'g'ri formatda yuborildi.\n\n"
                "Masalan: `id:15`",
                parse_mode=ParseMode.MARKDOWN,
            )
            return

        user = await get_user_by_db_id(session, int(db_id_text))

    else:
        if not text.isdigit():
            await message.answer(
                "❌ Telegram ID faqat raqamlardan iborat bo'lishi kerak.\n\n"
                "Masalan: `123456789`",
                parse_mode=ParseMode.MARKDOWN,
            )
            return

        user = await get_user_by_telegram_id(session, int(text))

    if not user:
        await message.answer(
            "❌ Bunday foydalanuvchi topilmadi.",
            reply_markup=admin_cancel_kb(),
        )
        return

    await state.update_data(target_user_db_id=user.id)
    await state.clear()
    await state.update_data(target_user_db_id=user.id)

    await message.answer(
        user_full_info_text(user),
        reply_markup=admin_user_kb(),
        parse_mode=ParseMode.HTML,
    )


@router.callback_query(F.data == "admin:change_balance")
async def admin_change_balance_handler(
    callback: CallbackQuery,
    state: FSMContext,
) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer("Ruxsat yo'q", show_alert=True)
        return

    data = await state.get_data()
    target_user_db_id = data.get("target_user_db_id")

    if not target_user_db_id:
        await callback.answer("Avval foydalanuvchini qidiring", show_alert=True)
        return

    await state.set_state(AdminState.waiting_balance_value)
    await callback.answer()

    text = (
        f"💰 {html.bold('Balansni o\'zgartirish')}\n\n"
        f"Quyidagi formatlardan birida qiymat yuboring:\n\n"
        f"{html.code('50000')} — balansni 50 000 so'm qilib belgilaydi\n"
        f"{html.code('+10000')} — balansga 10 000 so'm qo'shadi\n"
        f"{html.code('-5000')} — balansdan 5 000 so'm ayiradi"
    )

    if isinstance(callback.message, Message):
        await callback.message.edit_text(
            text,
            reply_markup=admin_cancel_kb(),
            parse_mode=ParseMode.HTML,
        )


@router.message(AdminState.waiting_balance_value)
async def admin_set_balance_handler(
    message: Message,
    session: AsyncSession,
    state: FSMContext,
) -> None:
    if not is_admin(message.from_user.id if message.from_user else None):
        await message.answer("⛔ Sizda admin panelga kirish huquqi yo'q.")
        await state.clear()
        return

    data = await state.get_data()
    target_user_db_id = data.get("target_user_db_id")

    if not target_user_db_id:
        await message.answer("❌ Avval foydalanuvchini qidiring.")
        await state.clear()
        return

    raw_value = (message.text or "").replace(" ", "").strip()

    if not raw_value:
        await message.answer("❌ Qiymat yuboring.")
        return

    try:
        amount = int(raw_value)
    except ValueError:
        await message.answer(
            "❌ Noto'g'ri format.\n\n"
            "Masalan:\n"
            "`50000`\n"
            "`+10000`\n"
            "`-5000`",
            parse_mode=ParseMode.MARKDOWN,
        )
        return

    user = await get_user_by_db_id(session, int(target_user_db_id))

    if not user:
        await message.answer("❌ Foydalanuvchi topilmadi.")
        await state.clear()
        return

    old_balance = user.balance or 0

    if raw_value.startswith("+") or raw_value.startswith("-"):
        new_balance = old_balance + amount
        operation_text = "o'zgartirildi"
    else:
        new_balance = amount
        operation_text = "belgilandi"

    if new_balance < 0:
        await message.answer(
            "❌ Balans manfiy bo'lib qolmasligi kerak.\n\n"
            f"Hozirgi balans: {old_balance:,} so'm"
        )
        return

    user.balance = new_balance

    await session.commit()

    updated_user = await get_user_by_db_id(session, user.id)

    if not updated_user:
        await message.answer("❌ Yangilangan user ma'lumotini olishda xatolik.")
        await state.clear()
        return

    await state.clear()
    await state.update_data(target_user_db_id=updated_user.id)

    await message.answer(
        (
            f"✅ Balans muvaffaqiyatli {operation_text}.\n\n"
            f"{html.bold('Oldingi balans:')} {old_balance:,} so'm\n"
            f"{html.bold('Yangi balans:')} {new_balance:,} so'm\n\n"
            f"{user_full_info_text(updated_user)}"
        ),
        reply_markup=admin_user_kb(),
        parse_mode=ParseMode.HTML,
    )

@router.callback_query(F.data == "admin:send_message")
async def admin_send_message_handler(
    callback: CallbackQuery,
    session: AsyncSession,
    state: FSMContext,
) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer("Ruxsat yo'q", show_alert=True)
        return

    data = await state.get_data()
    target_user_db_id = data.get("target_user_db_id")

    if not target_user_db_id:
        await callback.answer("Avval foydalanuvchini qidiring", show_alert=True)
        return

    user = await get_user_by_db_id(session, int(target_user_db_id))

    if not user:
        await callback.answer("Foydalanuvchi topilmadi", show_alert=True)
        await state.clear()
        return

    await state.set_state(AdminState.waiting_message_to_copy)
    await callback.answer()

    text = (
        f"✉️ {html.bold('Foydalanuvchiga xabar yuborish')}\n\n"
        f"{html.bold('Qabul qiluvchi:')} "
        f"{html.link(user.full_name or str(user.telegram_id), f'tg://user?id={user.telegram_id}')}\n"
        f"{html.bold('Telegram ID:')} {html.code(str(user.telegram_id))}\n\n"
        f"Endi foydalanuvchiga yubormoqchi bo'lgan xabaringizni yuboring.\n\n"
    )

    if isinstance(callback.message, Message):
        await callback.message.edit_text(
            text,
            reply_markup=admin_cancel_kb(),
            parse_mode=ParseMode.HTML,
        )

@router.message(AdminState.waiting_message_to_copy)
async def admin_copy_message_to_user_handler(
    message: Message,
    bot: Bot,
    session: AsyncSession,
    state: FSMContext,
) -> None:
    if not is_admin(message.from_user.id if message.from_user else None):
        await message.answer("⛔ Sizda admin panelga kirish huquqi yo'q.")
        await state.clear()
        return

    data = await state.get_data()
    target_user_db_id = data.get("target_user_db_id")

    if not target_user_db_id:
        await message.answer("❌ Avval foydalanuvchini qidiring.")
        await state.clear()
        return

    user = await get_user_by_db_id(session, int(target_user_db_id))

    if not user:
        await message.answer("❌ Foydalanuvchi topilmadi.")
        await state.clear()
        return

    try:
        await bot.copy_message(
            chat_id=user.telegram_id,
            from_chat_id=message.chat.id,
            message_id=message.message_id,
        )

    except TelegramForbiddenError:
        await message.answer(
            "❌ Xabar yuborilmadi.\n\n"
            "Sabab: foydalanuvchi botni bloklagan bo'lishi mumkin.",
            reply_markup=admin_user_kb(),
        )
        await state.clear()
        await state.update_data(target_user_db_id=user.id)
        return

    except TelegramNotFound:
        await message.answer(
            "❌ Chat topilmadi.\n\n"
            "Sabab: foydalanuvchi hali botga /start yubormagan",
            reply_markup=admin_user_kb(),
        )
        await state.clear()
        await state.update_data(target_user_db_id=user.id)
        return

    except TelegramBadRequest as error:
        await message.answer(
            f"❌ Xabar yuborishda xatolik yuz berdi.\n\n"
            f"{html.bold('Xato:')} {html.code(str(error))}",
            reply_markup=admin_user_kb(),
            parse_mode=ParseMode.HTML,
        )
        await state.clear()
        await state.update_data(target_user_db_id=user.id)
        return

    await state.clear()
    await state.update_data(target_user_db_id=user.id)

    await message.answer(
        (
            f"✅ Xabar foydalanuvchiga yuborildi.\n\n"
            f"{html.bold('Qabul qiluvchi:')} "
            f"{html.link(user.full_name or str(user.telegram_id), f'tg://user?id={user.telegram_id}')}\n"
            f"{html.bold('Telegram ID:')} {html.code(str(user.telegram_id))}"
        ),
        reply_markup=admin_user_kb(),
        parse_mode=ParseMode.HTML,
    )



CONFIG_FIELD_LABELS = {
    "default_plan_id": "Default plan ID",
    "bonus_general_tokens": "Bonus general tokenlar",
    "bonus_tokens": "Bonus tokenlar",
    "bonus_tokens_for_referral_user": "Referral user bonus tokenlar",
}


def parse_positive_int(value: str) -> int | None:
    value = value.replace(" ", "").strip()

    if not value.isdigit():
        return None

    number = int(value)

    if number < 0:
        return None

    return number


def plan_text(plan: Plan) -> str:
    return (
        f"ID: {html.code(str(plan.id))}\n"
        f"Nomi: {html.bold(html.quote(plan.name))}\n"
        f"Referral bonus: {plan.referral_bonus:,}\n"
        f"Kunlik token: {plan.daily_tokens:,}\n"
        f"Oylik narx: {plan.monthly_price:,} so'm"
    )


def price_text(price: Price) -> str:
    return (
        f"ID: {html.code(str(price.id))} | "
        f"{price.tokens_count:,} token = {price.price:,} so'm"
    )


async def get_all_plans(session: AsyncSession) -> list[Plan]:
    res = await session.execute(select(Plan).order_by(Plan.id))
    return list(res.scalars().all())


async def get_all_prices(session: AsyncSession) -> list[Price]:
    res = await session.execute(select(Price).order_by(Price.tokens_count))
    return list(res.scalars().all())


async def get_plan_by_id(session: AsyncSession, plan_id: int) -> Plan | None:
    res = await session.execute(select(Plan).where(Plan.id == plan_id))
    return res.scalar_one_or_none()


async def get_config(session: AsyncSession) -> Config | None:
    res = await session.execute(select(Config).where(Config.id == 1))
    return res.scalar_one_or_none()


async def get_or_create_config(session: AsyncSession) -> Config | None:
    config = await get_config(session)

    if config:
        return config

    plans = await get_all_plans(session)

    if not plans:
        return None

    config = Config(
        id=1,
        default_plan_id=plans[0].id,
        bonus_general_tokens=0,
        bonus_tokens=0,
        bonus_tokens_for_referral_user=0,
    )

    session.add(config)
    await session.commit()
    await session.refresh(config)

    return config


async def plans_full_text(session: AsyncSession) -> str:
    plans = await get_all_plans(session)

    if not plans:
        return (
            f"📦 {html.bold('Planlar')}\n\n"
            f"Hozircha hech qanday plan mavjud emas."
        )

    plans_list = "\n\n".join(plan_text(plan) for plan in plans)

    return (
        f"📦 {html.bold('Planlar')}\n\n"
        f"{plans_list}"
    )


async def prices_full_text(session: AsyncSession) -> str:
    prices = await get_all_prices(session)

    if not prices:
        return (
            f"🪙 {html.bold('Token narxlari')}\n\n"
            f"Hozircha hech qanday narx mavjud emas."
        )

    prices_list = "\n".join(price_text(price) for price in prices)

    return (
        f"🪙 {html.bold('Token narxlari')}\n\n"
        f"{prices_list}"
    )


async def config_full_text(session: AsyncSession) -> str:
    config = await get_or_create_config(session)

    if not config:
        return (
            f"⚙️ {html.bold('Config')}\n\n"
            f"Config yaratish uchun avval kamida bitta plan yaratish kerak."
        )

    default_plan = await get_plan_by_id(session, config.default_plan_id)

    default_plan_text = (
        f"{default_plan.name} | ID: {default_plan.id}"
        if default_plan
        else f"Topilmadi | ID: {config.default_plan_id}"
    )

    return (
        f"⚙️ {html.bold('Config')}\n\n"
        f"{html.bold('Default plan:')} {html.quote(default_plan_text)}\n"
        f"{html.bold('Bonus general tokenlar:')} {config.bonus_general_tokens:,}\n"
        f"{html.bold('Bonus tokenlar:')} {config.bonus_tokens:,}\n"
        f"{html.bold('Referral user bonus tokenlar:')} "
        f"{config.bonus_tokens_for_referral_user:,}\n\n"
        f"{html.bold('Yangilangan vaqt:')} "
        f"{utilfunc.format_date_uz(config.updated_at)}"
    )


@router.callback_query(F.data == "admin:plans")
async def admin_plans_handler(
    callback: CallbackQuery,
    session: AsyncSession,
    state: FSMContext,
) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer("Ruxsat yo'q", show_alert=True)
        return

    await state.clear()
    await callback.answer()

    text = await plans_full_text(session)

    if isinstance(callback.message, Message):
        await callback.message.edit_text(
            text,
            reply_markup=admin_plans_kb(),
            parse_mode=ParseMode.HTML,
        )


@router.callback_query(F.data == "admin:create_plan")
async def admin_create_plan_handler(
    callback: CallbackQuery,
    state: FSMContext,
) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer("Ruxsat yo'q", show_alert=True)
        return

    await state.set_state(AdminState.waiting_plan_data)
    await callback.answer()

    text = (
        f"➕ {html.bold('Yangi plan yaratish')}\n\n"
        f"Quyidagi formatda yuboring:\n\n"
        f"{html.code('Nomi | referral_bonus | daily_tokens | monthly_price')}\n\n"
        f"Masalan:\n"
        f"{html.code('Premium | 100 | 5000 | 49000')}"
    )

    if isinstance(callback.message, Message):
        await callback.message.edit_text(
            text,
            reply_markup=admin_cancel_kb(),
            parse_mode=ParseMode.HTML,
        )


@router.message(AdminState.waiting_plan_data)
async def admin_save_plan_handler(
    message: Message,
    session: AsyncSession,
    state: FSMContext,
) -> None:
    if not is_admin(message.from_user.id if message.from_user else None):
        await message.answer("⛔ Sizda admin panelga kirish huquqi yo'q.")
        await state.clear()
        return

    raw_text = (message.text or "").strip()
    parts = [part.strip() for part in raw_text.split("|")]

    if len(parts) != 4:
        await message.answer(
            "❌ Format noto'g'ri.\n\n"
            "To'g'ri format:\n"
            "`Premium | 100 | 5000 | 49000`",
            parse_mode=ParseMode.MARKDOWN,
        )
        return

    name = parts[0]
    referral_bonus = parse_positive_int(parts[1])
    daily_tokens = parse_positive_int(parts[2])
    monthly_price = parse_positive_int(parts[3])

    if not name:
        await message.answer("❌ Plan nomi bo'sh bo'lmasligi kerak.")
        return

    if referral_bonus is None or daily_tokens is None or monthly_price is None:
        await message.answer(
            "❌ Referral bonus, daily tokens va monthly price faqat musbat raqam bo'lishi kerak."
        )
        return

    plan = Plan(
        name=name,
        referral_bonus=referral_bonus,
        daily_tokens=daily_tokens,
        monthly_price=monthly_price,
    )

    session.add(plan)
    await session.commit()
    await session.refresh(plan)

    await state.clear()

    await message.answer(
        (
            f"✅ Yangi plan yaratildi.\n\n"
            f"{plan_text(plan)}"
        ),
        reply_markup=admin_plans_kb(),
        parse_mode=ParseMode.HTML,
    )



@router.callback_query(F.data == "admin:prices")
async def admin_prices_handler(
    callback: CallbackQuery,
    session: AsyncSession,
    state: FSMContext,
) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer("Ruxsat yo'q", show_alert=True)
        return

    await state.clear()
    await callback.answer()

    text = await prices_full_text(session)

    if isinstance(callback.message, Message):
        await callback.message.edit_text(
            text,
            reply_markup=admin_prices_kb(),
            parse_mode=ParseMode.HTML,
        )


@router.callback_query(F.data == "admin:create_price")
async def admin_create_price_handler(
    callback: CallbackQuery,
    state: FSMContext,
) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer("Ruxsat yo'q", show_alert=True)
        return

    await state.set_state(AdminState.waiting_price_data)
    await callback.answer()

    text = (
        f"➕ {html.bold('Yangi token narxi yaratish')}\n\n"
        f"Quyidagi formatda yuboring:\n\n"
        f"{html.code('tokens_count | price')}\n\n"
        f"Masalan:\n"
        f"{html.code('10000 | 15000')}\n\n"
        f"Bu 10 000 token = 15 000 so'm degani."
    )

    if isinstance(callback.message, Message):
        await callback.message.edit_text(
            text,
            reply_markup=admin_cancel_kb(),
            parse_mode=ParseMode.HTML,
        )


@router.message(AdminState.waiting_price_data)
async def admin_save_price_handler(
    message: Message,
    session: AsyncSession,
    state: FSMContext,
) -> None:
    if not is_admin(message.from_user.id if message.from_user else None):
        await message.answer("⛔ Sizda admin panelga kirish huquqi yo'q.")
        await state.clear()
        return

    raw_text = (message.text or "").strip()
    parts = [part.strip() for part in raw_text.split("|")]

    if len(parts) != 2:
        await message.answer(
            "❌ Format noto'g'ri.\n\n"
            "To'g'ri format:\n"
            "`10000 | 15000`",
            parse_mode=ParseMode.MARKDOWN,
        )
        return

    tokens_count = parse_positive_int(parts[0])
    price_value = parse_positive_int(parts[1])

    if tokens_count is None or price_value is None:
        await message.answer(
            "❌ Token miqdori va narx faqat musbat raqam bo'lishi kerak."
        )
        return

    if tokens_count == 0 or price_value == 0:
        await message.answer("❌ Token miqdori va narx 0 bo'lmasligi kerak.")
        return

    price = Price(
        tokens_count=tokens_count,
        price=price_value,
    )

    session.add(price)
    await session.commit()
    await session.refresh(price)

    await state.clear()

    await message.answer(
        (
            f"✅ Yangi narx yaratildi.\n\n"
            f"{price_text(price)}"
        ),
        reply_markup=admin_prices_kb(),
        parse_mode=ParseMode.HTML,
    )


@router.callback_query(F.data == "admin:config")
async def admin_config_handler(
    callback: CallbackQuery,
    session: AsyncSession,
    state: FSMContext,
) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer("Ruxsat yo'q", show_alert=True)
        return

    await state.clear()
    await callback.answer()

    text = await config_full_text(session)

    if isinstance(callback.message, Message):
        await callback.message.edit_text(
            text,
            reply_markup=admin_config_kb(),
            parse_mode=ParseMode.HTML,
        )


@router.callback_query(F.data.startswith("admin:edit_config:"))
async def admin_edit_config_handler(
    callback: CallbackQuery,
    session: AsyncSession,
    state: FSMContext,
) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer("Ruxsat yo'q", show_alert=True)
        return

    field = callback.data.split(":")[-1] if callback.data else ""

    if field not in CONFIG_FIELD_LABELS:
        await callback.answer("Noma'lum config maydoni", show_alert=True)
        return

    config = await get_or_create_config(session)

    if not config:
        await callback.answer("Avval plan yarating", show_alert=True)
        return

    await state.set_state(AdminState.waiting_config_value)
    await state.update_data(config_field=field)
    await callback.answer()

    extra_text = ""

    if field == "default_plan_id":
        plans = await get_all_plans(session)

        if not plans:
            await callback.answer("Avval plan yarating", show_alert=True)
            await state.clear()
            return

        plans_text = "\n".join(
            f"ID: {plan.id} — {plan.name}"
            for plan in plans
        )

        extra_text = (
            f"\n\nMavjud planlar:\n"
            f"{html.code(plans_text)}"
        )

    current_value = getattr(config, field)

    text = (
        f"⚙️ {html.bold('Config qiymatini o\'zgartirish')}\n\n"
        f"{html.bold('Maydon:')} {html.quote(CONFIG_FIELD_LABELS[field])}\n"
        f"{html.bold('Hozirgi qiymat:')} {html.code(str(current_value))}\n\n"
        f"Yangi qiymatni raqam ko'rinishida yuboring."
        f"{extra_text}"
    )

    if isinstance(callback.message, Message):
        await callback.message.edit_text(
            text,
            reply_markup=admin_cancel_kb(),
            parse_mode=ParseMode.HTML,
        )


@router.message(AdminState.waiting_config_value)
async def admin_save_config_value_handler(
    message: Message,
    session: AsyncSession,
    state: FSMContext,
) -> None:
    if not is_admin(message.from_user.id if message.from_user else None):
        await message.answer("⛔ Sizda admin panelga kirish huquqi yo'q.")
        await state.clear()
        return

    data = await state.get_data()
    field = data.get("config_field")

    if field not in CONFIG_FIELD_LABELS:
        await message.answer("❌ Config maydoni topilmadi.")
        await state.clear()
        return

    raw_value = (message.text or "").strip()
    new_value = parse_positive_int(raw_value)

    if new_value is None:
        await message.answer("❌ Qiymat faqat musbat raqam bo'lishi kerak.")
        return

    config = await get_or_create_config(session)

    if not config:
        await message.answer(
            "❌ Config yaratilmadi. Avval kamida bitta plan yarating.",
            reply_markup=admin_config_kb(),
        )
        await state.clear()
        return

    if field == "default_plan_id":
        plan = await get_plan_by_id(session, new_value)

        if not plan:
            await message.answer(
                f"❌ ID {new_value} bo'lgan plan topilmadi.\n\n"
                f"Avval mavjud plan ID ni kiriting."
            )
            return

    old_value = getattr(config, field)
    setattr(config, field, new_value)

    await session.commit()
    await session.refresh(config)

    await state.clear()

    text = await config_full_text(session)

    await message.answer(
        (
            f"✅ Config yangilandi.\n\n"
            f"{html.bold('Maydon:')} {html.quote(CONFIG_FIELD_LABELS[field])}\n"
            f"{html.bold('Oldingi qiymat:')} {html.code(str(old_value))}\n"
            f"{html.bold('Yangi qiymat:')} {html.code(str(new_value))}\n\n"
            f"{text}"
        ),
        reply_markup=admin_config_kb(),
        parse_mode=ParseMode.HTML,
    )
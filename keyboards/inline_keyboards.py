from aiogram.utils.keyboard import InlineKeyboardBuilder
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, WebAppInfo

from database.models import Channel

def get_profile_kb(user_id):
    builder = InlineKeyboardBuilder()
    builder.row(InlineKeyboardButton(text="➕ Hisobni to'ldirish", web_app=WebAppInfo(url=f"https://pay.appl.uz/?pay_id={user_id}")))
    builder.row(
        InlineKeyboardButton(text="🔑 Token sotib olish", callback_data="buy_token"),
        InlineKeyboardButton(text="🗂 Ta'riflar", callback_data="plans")
    )
    builder.row(InlineKeyboardButton(text="➖ Yopish", callback_data="close_menu"))
    
    return builder.as_markup()

def close_kb():
    builder = InlineKeyboardBuilder()
    builder.row(InlineKeyboardButton(text="➖ Yopish", callback_data="close_menu"))
    
    return builder.as_markup()

def get_referral_kb(ref_link: str):
    builder = InlineKeyboardBuilder()
    builder.row(InlineKeyboardButton(
        text="🚀 Ulashish", 
        switch_inline_query=f"\nReferral havola orqali botga kiring va qo'shimcha bonusga ega bo'ling\n\n{ref_link}"
    ))
    builder.row(InlineKeyboardButton(text="➖ Yopish", callback_data="close_menu"))
    return builder.as_markup()



def admin_main_kb() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()

    builder.button(
        text="🔍 Foydalanuvchini qidirish",
        callback_data="admin:search_user",
    )
    builder.button(
        text="📦 Planlar",
        callback_data="admin:plans",
    )
    builder.button(
        text="🪙 Narxlar",
        callback_data="admin:prices",
    )
    builder.button(
        text="⚙️ Config",
        callback_data="admin:config",
    )
    builder.button(
        text="❌ Yopish",
        callback_data="admin:close",
    )

    builder.adjust(1, 2, 1, 1)
    return builder.as_markup()


def admin_user_kb() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()

    builder.button(
        text="💰 Balansni o'zgartirish",
        callback_data="admin:change_balance",
    )
    builder.button(
        text="✉️ Xabar yuborish",
        callback_data="admin:send_message",
    )
    builder.button(
        text="🔍 Boshqa user qidirish",
        callback_data="admin:search_user",
    )
    builder.button(
        text="⬅️ Admin panel",
        callback_data="admin:back",
    )

    builder.adjust(1)
    return builder.as_markup()


def admin_cancel_kb() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()

    builder.button(
        text="⬅️ Admin panel",
        callback_data="admin:back",
    )

    builder.adjust(1)
    return builder.as_markup()


def admin_plans_kb() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()

    builder.button(
        text="➕ Plan yaratish",
        callback_data="admin:create_plan",
    )
    builder.button(
        text="🔄 Yangilash",
        callback_data="admin:plans",
    )
    builder.button(
        text="⬅️ Admin panel",
        callback_data="admin:back",
    )

    builder.adjust(1)
    return builder.as_markup()


def admin_prices_kb() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()

    builder.button(
        text="➕ Narx yaratish",
        callback_data="admin:create_price",
    )
    builder.button(
        text="🔄 Yangilash",
        callback_data="admin:prices",
    )
    builder.button(
        text="⬅️ Admin panel",
        callback_data="admin:back",
    )

    builder.adjust(1)
    return builder.as_markup()


def admin_config_kb() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()

    builder.button(
        text="📦 Default plan",
        callback_data="admin:edit_config:default_plan_id",
    )
    builder.button(
        text="🎟 Bonus general token",
        callback_data="admin:edit_config:bonus_general_tokens",
    )
    builder.button(
        text="🪙 Bonus token",
        callback_data="admin:edit_config:bonus_tokens",
    )
    builder.button(
        text="👥 Referral user bonus",
        callback_data="admin:edit_config:bonus_tokens_for_referral_user",
    )
    builder.button(
        text="🔄 Yangilash",
        callback_data="admin:config",
    )
    builder.button(
        text="⬅️ Admin panel",
        callback_data="admin:back",
    )

    builder.adjust(1)
    return builder.as_markup()


def subscription_keyboard(channels: list[Channel]):
    buttons = []

    for ch in channels:
        buttons.append([
            InlineKeyboardButton(
                text=f"❌ {ch.username}",
                url=f"https://t.me/{ch.username.replace('@','')}"
            )
        ])

    buttons.append([
        InlineKeyboardButton(text="✅ Tekshirish", callback_data="check_subs")
    ])

    return InlineKeyboardMarkup(inline_keyboard=buttons)
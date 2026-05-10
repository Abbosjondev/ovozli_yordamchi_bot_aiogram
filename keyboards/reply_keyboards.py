from aiogram.utils.keyboard import ReplyKeyboardBuilder
from aiogram.types import KeyboardButton

def get_main_menu():
    builder = ReplyKeyboardBuilder()
    builder.row(KeyboardButton(text="📋 Vazifalarim"))
    builder.row(KeyboardButton(text="👤 Kabinet"), KeyboardButton(text="🔗 Do'stlar"))
    builder.row(KeyboardButton(text="⚙️ Sozlamalar"), KeyboardButton(text="📘 Qo'llanma"))
    
    return builder.as_markup(resize_keyboard=True, input_field_placeholder="Bo'limni tanlang...")

def get_phone_button():
    builder = ReplyKeyboardBuilder()
    builder.row(KeyboardButton(text="📞 Raqamni ulashish", request_contact=True))
    builder.row(KeyboardButton(text="🔝 Asosiy menyuga qaytish"))
    return builder.as_markup(resize_keyboard=True)
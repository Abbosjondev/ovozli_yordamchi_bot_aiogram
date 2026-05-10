from datetime import datetime

from aiogram import Bot

from database.models import Channel


def format_date_uz(_datetime):
    if isinstance(_datetime, datetime):
        dt_obj = _datetime
    else:
        try:
            dt_obj = datetime.strptime(str(_datetime), "%Y-%m-%d %H:%M:%S.%f")
        except ValueError:
            dt_obj = datetime.strptime(str(_datetime), "%Y-%m-%d %H:%M:%S")

    uz_months = {
        1: "yanvar", 2: "fevral", 3: "mart", 4: "aprel",
        5: "may", 6: "iyun", 7: "iyul", 8: "avgust",
        9: "sentabr", 10: "oktabr", 11: "noyabr", 12: "dekabr"
    }

    return f"{dt_obj.day}-{uz_months[dt_obj.month]}, {dt_obj.year}"


async def check_user_subscriptions(bot: Bot, user_id: int, channels: list[Channel]):
    not_joined = []

    for ch in channels:
        if not ch.is_active:
            continue
        try:
            member = await bot.get_chat_member(chat_id=ch.username, user_id=user_id)
            if member.status in ["left", "kicked"]:
                not_joined.append(ch)
        except:
            not_joined.append(ch)
    return not_joined
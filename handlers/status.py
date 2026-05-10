from aiogram import Router, types, html
from aiogram.filters.chat_member_updated import ChatMemberUpdatedFilter, MEMBER, KICKED
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from database.models import User

router = Router()

@router.my_chat_member(ChatMemberUpdatedFilter(member_status_changed=KICKED))
async def user_blocked_bot(event: types.ChatMemberUpdated, session: AsyncSession):
    user_id = event.from_user.id
    
    query = update(User).where(User.telegram_id == user_id).values(is_active="passive")
    await session.execute(query)
    await session.commit()

@router.my_chat_member(ChatMemberUpdatedFilter(member_status_changed=MEMBER))
async def user_unblocked_bot(event: types.ChatMemberUpdated, session: AsyncSession):
    user_id = event.from_user.id
    
    query = update(User).where(User.telegram_id == user_id).values(is_active="active")
    await session.execute(query)
    await session.commit()

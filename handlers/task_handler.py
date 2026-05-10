from io import BytesIO
import asyncio
from datetime import datetime, timedelta
import re
import uuid
import logging

from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import BufferedInputFile, CallbackQuery, InlineKeyboardButton, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import joinedload

from database.models import ProcessedMessage, Task, User
from utils.llm_parser import (
    has_ai_client,
    parse_task_locally,
    parse_task_with_groq,
    _looks_like_task,
    _has_time_hint,
)
from utils.task_service import (
    ACTIVE_STATUS,
    APP_TZ,
    consume_task_token,
    count_active_tasks,
    dumps_schedule_kwargs,
    has_task_tokens,
    remaining_tokens_text,
    render_task_list,
    schedule_task,
)
from utils.scheduler import scheduler
from utils.task_service import DONE_STATUS
from utils.uzbekvoice import speech_to_text, text_to_speech


router = Router()
logger = logging.getLogger(__name__)
MENU_TEXTS = {
    "📋 Vazifalarim",
    "👤 Kabinet",
    "🔗 Do'stlar",
    "⚙️ Sozlamalar",
    "📘 Qo'llanma",
    "🔝 Asosiy menyuga qaytish",
    "/admin"
}


def time_choice_kb():
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(text="Bugun 20:00", callback_data="task_time_today_20"),
        InlineKeyboardButton(text="Ertaga 09:00", callback_data="task_time_tomorrow_09"),
    )
    builder.row(
        InlineKeyboardButton(text="30 daqiqadan keyin", callback_data="task_time_30m"),
        InlineKeyboardButton(text="1 soatdan keyin", callback_data="task_time_1h"),
    )
    builder.row(InlineKeyboardButton(text="Boshqa vaqt yozaman", callback_data="task_time_custom"))
    return builder.as_markup()


def _choice_schedule(choice: str) -> tuple[str, dict, str]:
    now = datetime.now(APP_TZ)
    if choice == "today_20":
        run_dt = now.replace(hour=20, minute=0, second=0, microsecond=0)
        if run_dt <= now:
            run_dt += timedelta(days=1)
    elif choice == "tomorrow_09":
        run_dt = (now + timedelta(days=1)).replace(hour=9, minute=0, second=0, microsecond=0)
    elif choice == "30m":
        run_dt = now + timedelta(minutes=30)
    elif choice == "1h":
        run_dt = now + timedelta(hours=1)
    else:
        run_dt = now + timedelta(hours=1)
    return "date", {"run_date": run_dt.strftime("%Y-%m-%d %H:%M:%S")}, run_dt.strftime("%d.%m.%Y %H:%M")


async def _load_user(session: AsyncSession, telegram_id: int) -> User | None:
    result = await session.execute(
        select(User).options(joinedload(User.plan)).where(User.telegram_id == telegram_id)
    )
    return result.scalar_one_or_none()


async def _history(state: FSMContext) -> list[dict[str, str]]:
    data = await state.get_data()
    return list(data.get("chat_history") or [])


async def _remember(state: FSMContext, role: str, content: str) -> None:
    history = await _history(state)
    history.append({"role": role, "content": content[:1000]})
    await state.update_data(chat_history=history[-10:])


async def _claim_message(session: AsyncSession, message: Message) -> bool:
    processed = ProcessedMessage(chat_id=message.chat.id, message_id=message.message_id)
    session.add(processed)
    try:
        await session.commit()
        return True
    except IntegrityError:
        await session.rollback()
        return False


async def _send_reply(
    message: Message,
    text: str,
    user: User,
    *,
    voice_text: str | None = None,
    reply_markup=None,
) -> None:
    # Always send text immediately so user sees reply fast.
    await message.answer(text, reply_markup=reply_markup)

    # If voice replies enabled, generate TTS in background and send voice when ready.
    if not user.voice_replies_enabled:
        return

    spoken_text = voice_text or text

    async def _generate_and_send_voice(msg: Message, stext: str):
        try:
            audio = await text_to_speech(stext)
            if not audio:
                return
            audio_file = BufferedInputFile(audio.data, filename=audio.filename)
            await msg.answer_voice(audio_file)
        except Exception:
            logger.exception("Failed to generate/send TTS")

    # fire-and-forget background TTS send
    asyncio.create_task(_generate_and_send_voice(message, spoken_text))


async def _save_task(
    *,
    session: AsyncSession,
    session_factory: async_sessionmaker[AsyncSession],
    bot: Bot,
    user: User,
    parsed: dict,
) -> str | None:
    active_count = await count_active_tasks(session, user.telegram_id)
    if active_count >= (user.task_limit or 10):
        return f"Faol vazifalar limiti to'lgan: {active_count}/{user.task_limit or 10}. Keraksiz vazifani yakunlang yoki o'chiring."

    new_task = Task(
        user_id=user.telegram_id,
        name=parsed["task_name"],
        description=parsed.get("description"),
        status=ACTIVE_STATUS,
        priority=max(1, min(int(parsed.get("priority") or 2), 3)),
        schedule_type=parsed["schedule_type"],
        schedule_kwargs=dumps_schedule_kwargs(parsed["schedule_kwargs"]),
        job_id=str(uuid.uuid4()),
    )
    session.add(new_task)
    await session.flush()

    try:
        schedule_task(bot, new_task, session_factory)
    except Exception as exc:
        await session.rollback()
        return f"Vazifa vaqtini rejalashtirib bo'lmadi. Iltimos, vaqtni aniqroq yozing. Xato: {exc}"

    await session.commit()
    return None


async def _process_pending_queue(
    session: AsyncSession,
    session_factory: async_sessionmaker[AsyncSession],
    bot: Bot,
    state: FSMContext,
    user: User,
) -> None:
    data = await state.get_data()
    queue = data.get("pending_queue") or []
    if not queue:
        return
    await state.update_data(ai_processing=True, pending_queue=[])
    try:
        for item in queue:
            text = item.get("text")
            if not text:
                continue
            tasks_res = await session.execute(
                select(Task).where(Task.user_id == user.telegram_id, Task.status == ACTIVE_STATUS).order_by(Task.created_at)
            )
            tasks = tasks_res.scalars().all()
            tasks_context = render_task_list(list(tasks)) if tasks else "Faol vazifalar yo'q."
            history = await _history(state)
            use_ai = bool(user.ai_enabled and has_ai_client() and has_task_tokens(user))
            parsed, ai_success = await parse_task_with_groq(
                text, tasks_context, history, use_ai=use_ai, voice_mode=bool(user.voice_replies_enabled)
            )
            if use_ai and ai_success:
                consume_task_token(user)
            if not parsed.get("is_task"):
                if parsed.get("needs_time"):
                    reply = parsed.get("reply_text") or "Qachon eslatay?"
                    await bot.send_message(user.telegram_id, reply)
                    if user.voice_replies_enabled:
                        # send TTS in background for queued reply
                        async def _send_tts_for_chat(chat_id: int, text_to_speak: str):
                            try:
                                audio = await text_to_speech(text_to_speak)
                                if not audio:
                                    return
                                audio_file = BufferedInputFile(audio.data, filename=audio.filename)
                                await bot.send_voice(chat_id, audio_file)
                            except Exception:
                                logger.exception("Failed to send queued TTS")

                        asyncio.create_task(_send_tts_for_chat(user.telegram_id, parsed.get('voice_text') or reply))
                    continue
                reply = parsed.get("reply_text") or "Xabaringizni tushundim."
                await bot.send_message(user.telegram_id, reply)
                if user.voice_replies_enabled:
                    async def _send_tts_for_chat2(chat_id: int, text_to_speak: str):
                        try:
                            audio = await text_to_speech(text_to_speak)
                            if not audio:
                                return
                            audio_file = BufferedInputFile(audio.data, filename=audio.filename)
                            await bot.send_voice(chat_id, audio_file)
                        except Exception:
                            logger.exception("Failed to send queued TTS")

                    asyncio.create_task(_send_tts_for_chat2(user.telegram_id, parsed.get('voice_text') or reply))
                continue

            error = await _save_task(
                session=session,
                session_factory=session_factory,
                bot=bot,
                user=user,
                parsed=parsed,
            )
            if error:
                await bot.send_message(user.telegram_id, error)
                continue
            reply = f"{parsed['reply_text']}\n\nQolgan tokenlar: {remaining_tokens_text(user)}"
            await bot.send_message(user.telegram_id, parsed.get("reply_text") or reply)
            if user.voice_replies_enabled:
                async def _send_tts_for_chat3(chat_id: int, text_to_speak: str):
                    try:
                        audio = await text_to_speech(text_to_speak)
                        if not audio:
                            return
                        audio_file = BufferedInputFile(audio.data, filename=audio.filename)
                        await bot.send_voice(chat_id, audio_file)
                    except Exception:
                        logger.exception("Failed to send queued TTS")

                asyncio.create_task(_send_tts_for_chat3(user.telegram_id, parsed.get('voice_text') or parsed.get('reply_text') or reply))
        await session.commit()
    finally:
        await state.update_data(ai_processing=False)


async def process_task_text(
    message: Message,
    session: AsyncSession,
    session_factory: async_sessionmaker[AsyncSession],
    bot: Bot,
    state: FSMContext,
    text: str,
) -> None:
    if not message.from_user:
        return
    if not await _claim_message(session, message):
        return

    user = await _load_user(session, message.from_user.id)
    if not user:
        await message.answer("Avval /start buyrug'ini yuboring.")
        return

    data = await state.get_data()
    pending_task = data.get("pending_task")
    if pending_task and data.get("pending_custom_time"):
        parsed = parse_task_locally(f"{pending_task['task_name']} {text}", custom_mode=not user.ai_enabled)
        if parsed.get("needs_time") or not parsed.get("is_task"):
            await _send_reply(message, "Vaqtni aniqroq yozing. Masalan: bugun 18:30, ertaga 09:00 yoki 05.05 14:30.", user)
            return
        error = await _save_task(
            session=session,
            session_factory=session_factory,
            bot=bot,
            user=user,
            parsed=parsed,
        )
        if error:
            await _send_reply(message, error, user)
            return
        await state.update_data(pending_task=None, pending_custom_time=False)
        reply = f"{parsed['reply_text']}\n\nQolgan tokenlar: {remaining_tokens_text(user)}"
        await _remember(state, "assistant", reply)
        await _send_reply(message, reply, user, voice_text=parsed.get('voice_text') or parsed.get('reply_text'))
        return

    ai_disabled_until = data.get("ai_disabled_until")
    if ai_disabled_until:
        try:
            from datetime import datetime

            if isinstance(ai_disabled_until, str):
                blocked_ts = datetime.fromisoformat(ai_disabled_until)
            else:
                blocked_ts = ai_disabled_until
            if blocked_ts and blocked_ts > datetime.now():
                await message.answer(
                    "AI xizmat vaqtincha bloklandi. Iltimos, 5 daqiqadan keyin qayta urinib ko'ring."
                )
                return
        except Exception:
            pass

    if data.get("ai_processing"):
        pending_queue = data.get("pending_queue") or []
        pending_queue.append({"text": text, "ts": datetime.now().isoformat()})
        await state.update_data(pending_queue=pending_queue)
        await message.answer("Oldingi so'rovni qayta ishlayapman — xabaringiz navbatga olindi.")
        recent = [p for p in pending_queue if True]
        if len(recent) > 5:
            from datetime import datetime, timedelta

            blocked_until = (datetime.now() + timedelta(minutes=5)).isoformat()
            await state.update_data(ai_disabled_until=blocked_until, ai_processing=False, pending_queue=[])
            await message.answer("Xabarlar juda ko'p yuborildi. AI 5 daqiqa uchun bloklandi.")
        return

    tasks_res = await session.execute(
        select(Task).where(Task.user_id == user.telegram_id, Task.status == ACTIVE_STATUS).order_by(Task.created_at)
    )
    tasks = tasks_res.scalars().all()
    tasks_context = render_task_list(list(tasks)) if tasks else "Faol vazifalar yo'q." # type: ignore

    history = await _history(state)
    await _remember(state, "user", text)
    used_ai_token = False
    use_ai = bool(user.ai_enabled and has_ai_client() and has_task_tokens(user))
    def _split_possible_multi(text: str) -> list[str]:
        parts = [p.strip() for p in re.split(r"\n|;|,| va | and ", text) if p.strip()]
        if len(parts) <= 1:
            return [text]
        filtered = [p for p in parts if _looks_like_task(p.lower()) or _has_time_hint(p.lower())]
        return filtered if filtered else [text]

    segments = _split_possible_multi(text)
    if len(segments) > 1:
        await state.update_data(ai_processing=True)
        try:
            for seg in segments:
                history = await _history(state)
                parsed, ai_success = await parse_task_with_groq(
                    seg, tasks_context, history, use_ai=use_ai, voice_mode=bool(user.voice_replies_enabled)
                )
                if use_ai and ai_success:
                    used_ai_token = consume_task_token(user)

                if not parsed.get("is_task"):
                    if parsed.get("needs_time"):
                        await state.update_data(
                            pending_task={
                                "task_name": parsed.get("task_name") or seg,
                                "description": parsed.get("description"),
                                "priority": parsed.get("priority") or 2,
                            },
                            pending_custom_time=False,
                        )
                        if used_ai_token:
                            await session.commit()
                        reply = parsed.get("reply_text") or "Qachon eslatay?"
                        await _remember(state, "assistant", reply)
                        await message.answer(reply, reply_markup=time_choice_kb())
                        return
                    else:
                        if used_ai_token:
                            await session.commit()
                        reply = parsed.get("reply_text") or "Xabaringizni tushundim."
                        await _remember(state, "assistant", reply)
                        await _send_reply(message, reply, user)
                        continue

                error = await _save_task(
                    session=session,
                    session_factory=session_factory,
                    bot=bot,
                    user=user,
                    parsed=parsed,
                )
                if error:
                    await _remember(state, "assistant", error)
                    await _send_reply(message, error, user)
                    continue

                reply = f"{parsed['reply_text']}\n\nQolgan tokenlar: {remaining_tokens_text(user)}"
                await _remember(state, "assistant", reply)
                await _send_reply(message, reply, user, voice_text=parsed.get('voice_text') or parsed.get('reply_text'))

            await session.commit()
        finally:
            await state.update_data(ai_processing=False)
            await _process_pending_queue(session, session_factory, bot, state, user)
        return

    parsed, ai_success = await parse_task_with_groq(
        text, tasks_context, history, use_ai=use_ai, voice_mode=bool(user.voice_replies_enabled)
    )
    if use_ai and ai_success:
        used_ai_token = consume_task_token(user)

    action = (parsed or {}).get("action")
    if action:
        action = str(action).lower()
        if action in ("list", "show", "list_tasks"):
            reply = render_task_list(tasks) if tasks else "Faol vazifalar yo'q." # type: ignore
            if used_ai_token:
                await session.commit()
            await _remember(state, "assistant", reply)
            await _send_reply(message, reply, user)
            return

        target_ref = parsed.get("task_id") or parsed.get("job_id") or parsed.get("task_name")
        candidates = []
        if target_ref:
            if isinstance(target_ref, int) or (isinstance(target_ref, str) and target_ref.isdigit()):
                try:
                    tid = int(target_ref)
                    t = await session.get(Task, tid)
                    if t and t.user_id == user.telegram_id and t.status == ACTIVE_STATUS:
                        candidates = [t]
                except Exception:
                    candidates = []
            else:
                name_q = str(target_ref).lower()
                candidates = [t for t in tasks if name_q in (t.name or "").lower()]

        if not candidates:
            candidates = tasks

        if len(candidates) > 1:
            builder = InlineKeyboardBuilder()
            for t in candidates[:8]:
                builder.button(text=f"{t.name} — {t.created_at.date()}", callback_data=f"ai_act|choose|{action}|{t.id}")
            builder.button(text="Bekor qilish", callback_data="ai_act|cancel")
            await state.update_data(pending_action={"action": action})
            await _remember(state, "assistant", f"Iltimos, qaysi vazifaga {action} amalini bajarishni xohlaysiz?")
            await message.answer(f"Qaysi vazifaga {action} amalini bajaray?", reply_markup=builder.as_markup())
            if used_ai_token:
                await session.commit()
            return

        if len(candidates) == 1:
            target = candidates[0]
            builder = InlineKeyboardBuilder()
            builder.button(text="Tasdiqlayman", callback_data=f"ai_act|confirm|{action}|{target.id}")
            builder.button(text="Bekor qilish", callback_data="ai_act|cancel")
            await state.update_data(pending_action={"action": action, "task_id": target.id, "parsed": parsed})
            await _remember(state, "assistant", f"{action.capitalize()} uchun tasdiq so'ralmoqda: {target.name}")
            await message.answer(f"{action.capitalize()} vazifasi: {target.name} — tasdiqlaysizmi?", reply_markup=builder.as_markup())
            if used_ai_token:
                await session.commit()
            return

    if not parsed.get("is_task"):
        if parsed.get("needs_time"):
            await state.update_data(
                pending_task={
                    "task_name": parsed.get("task_name") or text,
                    "description": parsed.get("description"),
                    "priority": parsed.get("priority") or 2,
                },
                pending_custom_time=False,
            )
            if used_ai_token:
                await session.commit()
            reply = parsed.get("reply_text") or "Qachon eslatay?"
            await _remember(state, "assistant", reply)
            await message.answer(reply, reply_markup=time_choice_kb())
            return

        if used_ai_token:
            await session.commit()
        reply = parsed.get("reply_text") or "Xabaringizni tushundim."
        await _remember(state, "assistant", reply)
        await _send_reply(message, reply, user)
        return

    error = await _save_task(
        session=session,
        session_factory=session_factory,
        bot=bot,
        user=user,
        parsed=parsed,
    )
    if error:
        await _remember(state, "assistant", error)
        await _send_reply(message, error, user)
        return

    reply = f"{parsed['reply_text']}\n\nQolgan tokenlar: {remaining_tokens_text(user)}"
    await _remember(state, "assistant", reply)
    await _send_reply(message, reply, user, voice_text=parsed.get('voice_text') or parsed.get('reply_text'))


@router.message(F.voice)
async def handle_voice_task(
    message: Message,
    session: AsyncSession,
    session_factory: async_sessionmaker[AsyncSession],
    bot: Bot,
    state: FSMContext,
) -> None:
    if not message.voice:
        return

    file = await bot.get_file(message.voice.file_id)
    if not file.file_path:
        await message.answer("Ovozli faylni yuklab bo'lmadi. Iltimos, qayta urinib ko'ring.")
        return
    buffer = BytesIO()
    await bot.download_file(file.file_path, buffer)
    buffer.seek(0)
    text = await speech_to_text(buffer)
    if not text:
        await message.answer(
            "Ovozli xabarni tushuna olmadim. Matn qilib yozsangiz, vazifani qo'shib beraman."
        )
        return

    await process_task_text(message, session, session_factory, bot, state, F"Foydalanuvchi ovozli xabaridan olingan matn:\n{text}")


@router.message(F.text)
async def handle_smart_task(
    message: Message,
    session: AsyncSession,
    session_factory: async_sessionmaker[AsyncSession],
    bot: Bot,
    state: FSMContext,
) -> None:
    text = (message.text or "").strip()
    if not text or text in MENU_TEXTS or text.startswith("/"):
        return
    await process_task_text(message, session, session_factory, bot, state, text)


@router.callback_query(F.data.startswith("task_time_"))
async def choose_pending_task_time(
    callback: CallbackQuery,
    session: AsyncSession,
    session_factory: async_sessionmaker[AsyncSession],
    bot: Bot,
    state: FSMContext,
) -> None:
    data = await state.get_data()
    pending_task = data.get("pending_task")
    if not pending_task:
        await callback.answer("Kutilayotgan vazifa topilmadi", show_alert=True)
        return

    user = await _load_user(session, callback.from_user.id)
    if not user:
        await callback.answer("Foydalanuvchi topilmadi", show_alert=True)
        return

    choice = (callback.data or "").replace("task_time_", "")
    if choice == "custom":
        await state.update_data(pending_custom_time=True)
        await callback.answer()
        if isinstance(callback.message, Message):
            await callback.message.edit_text("Aniq vaqtni yozing. Masalan: bugun 18:30, ertaga 09:00 yoki 05.05 14:30.")
        return

    schedule_type, schedule_kwargs, time_label = _choice_schedule(choice)
    parsed = {
        "task_name": pending_task["task_name"],
        "description": pending_task.get("description"),
        "priority": pending_task.get("priority") or 2,
        "schedule_type": schedule_type,
        "schedule_kwargs": schedule_kwargs,
    }
    error = await _save_task(
        session=session,
        session_factory=session_factory,
        bot=bot,
        user=user,
        parsed=parsed,
    )
    if error:
        await callback.answer(error, show_alert=True)
        return

    await state.update_data(pending_task=None, pending_custom_time=False)
    await callback.answer("Vazifa qo'shildi")
    if isinstance(callback.message, Message):
        await callback.message.edit_text(
            f"Vazifa qabul qilindi: {pending_task['task_name']}.\n⏰ {time_label} da eslataman.\n\nQolgan tokenlar: {remaining_tokens_text(user)}"
        )


@router.callback_query(F.data.startswith("ai_act|"))
async def handle_ai_action_callback(
    callback: CallbackQuery,
    session: AsyncSession,
    session_factory: async_sessionmaker[AsyncSession],
    bot: Bot,
    state: FSMContext,
) -> None:
    data = callback.data or ""
    parts = data.split("|")
    if len(parts) >= 2 and parts[1] == "cancel":
        await state.update_data(pending_action=None)
        await callback.answer("Bekor qilindi.")
        return

    if len(parts) >= 4 and parts[1] == "choose":
        action = parts[2]
        try:
            task_id = int(parts[3])
        except Exception:
            await callback.answer("Notog'ri vazifa tanlandi", show_alert=True)
            return
        t = await session.get(Task, task_id)
        if not t or t.user_id != callback.from_user.id or t.status != ACTIVE_STATUS:
            await callback.answer("Vazifa topilmadi yoki ruxsat yo'q", show_alert=True)
            return
        builder = InlineKeyboardBuilder()
        builder.button(text="Tasdiqlayman", callback_data=f"ai_act|confirm|{action}|{task_id}")
        builder.button(text="Bekor qilish", callback_data="ai_act|cancel")
        await state.update_data(pending_action={"action": action, "task_id": task_id})
        if callback.message:
            await callback.message.answer(f"{action.capitalize()} vazifasi: {t.name} — tasdiqlaysizmi?", reply_markup=builder.as_markup())
        await callback.answer()
        return

    if len(parts) >= 4 and parts[1] == "confirm":
        action = parts[2]
        try:
            task_id = int(parts[3])
        except Exception:
            await callback.answer("Notog'ri vazifa", show_alert=True)
            return
        t = await session.get(Task, task_id)
        if not t or t.user_id != callback.from_user.id:
            await callback.answer("Vazifa topilmadi yoki ruxsat yo'q", show_alert=True)
            return

        data_state = await state.get_data()
        pending = data_state.get("pending_action") or {}
        parsed = pending.get("parsed") if isinstance(pending, dict) else None

        if action in ("delete", "remove", "delete_task") or action in ("complete", "done"):
            t.status = DONE_STATUS
            try:
                if t.job_id:
                    scheduler.remove_job(t.job_id)
            except Exception:
                logger.exception("Failed to remove scheduled job %s", t.job_id)
            await session.commit()
            if callback.message:
                await callback.message.answer(f"Vazifa o'chirildi: {t.name}")
            await callback.answer()
            await state.update_data(pending_action=None)
            return

        if action in ("update", "reschedule", "edit"):
            if parsed and parsed.get("schedule_type") and parsed.get("schedule_kwargs"):
                t.schedule_type = parsed["schedule_type"]
                t.schedule_kwargs = dumps_schedule_kwargs(parsed["schedule_kwargs"])
                t.job_id = str(uuid.uuid4())
                try:
                    schedule_task(bot, t, session_factory)
                except Exception:
                    logger.exception("Failed to reschedule task %s", t.id)
                await session.commit()
                if callback.message:
                    await callback.message.answer(f"Vazifa yangilandi: {t.name}")
                await callback.answer()
                await state.update_data(pending_action=None)
                return
            else:
                if callback.message:
                    await callback.message.answer("Yangilash uchun yangi vaqt yoki tafsilotni yuboring.")
                await callback.answer()
                return

    await callback.answer()

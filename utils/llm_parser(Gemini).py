import json
import logging
import os
import re
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from dotenv import load_dotenv
from google import genai

  
load_dotenv()
TIMEZONE = ZoneInfo("Asia/Tashkent")
GROQ_API_KEY = os.getenv("GROQ_API_KEY")
GROQ_MODEL = os.getenv("GROQ_MODEL", "")

logger = logging.getLogger(__name__)

GENAI_API_KEY = os.getenv("GENAI_API_KEY") or GROQ_API_KEY
client = None
if GENAI_API_KEY:
    try:
        client = genai.Client(api_key=GENAI_API_KEY)
    except Exception:
        logger.exception("Failed to initialize genai client")

GREETINGS = ("salom", "assalomu", "hayrli", "qalaysan", "yaxshimisan", "yaxshimisiz")

TASK_HINTS = (
    "eslat", "vazifa", "todo", "task", "remind", "deadline", "qilish", "qilaman",
    "olish", "borish", "uchrashuv", "topshiriq", "reja", "rejalashtir", "qo'sh",
    "kerak", "dori", "ichish", "to'lash", "tolash", "yuborish", "qo'ng'iroq",
    "qongiroq", "telefon qilish", "topshirish", "tayyorlash", "olib ket", "olib kel",
    "jo'nat", "jonat", "xabar ber", "uyg'ot", "uygot", "unutma", "qaytar",
    "tekshir", "ko'rish", "korish", "uchrash", "dars", "imtihon", "hisobot",
    "hisob", "to'lov", "tolov", "mashq", "sport", "dorini", "doktor", "shifokor",
)

TIME_HINTS = (
    "bugun", "ertaga", "indin", "soat", "har kuni", "every day", "tomorrow", "today",
    "daqiqa", "minut", "soatdan", "keyin", "hafta", "dushanba", "seshanba",
    "chorshanba", "payshanba", "juma", "shanba", "yakshanba", "ertalab", "tushda",
    "peshin", "kechqurun", "kechasi", "tunda", "hozir", "yarim soat", "bir soat",
    "haftada", "oyda", "every", "daily", "weekly",
)
WEEKDAYS = {
    "dushanba": 0,
    "seshanba": 1,
    "chorshanba": 2,
    "payshanba": 3,
    "juma": 4,
    "shanba": 5,
    "yakshanba": 6,
}
DAY_PARTS = {
    "ertalab": (9, 0),
    "tushda": (13, 0),
    "peshin": (13, 0),
    "kechqurun": (19, 0),
    "kechasi": (21, 0),
    "tunda": (21, 0),
}
NUMBER_WORDS = {
    "nol": 0,
    "bir": 1,
    "ikki": 2,
    "uch": 3,
    "to'rt": 4,
    "tort": 4,
    "besh": 5,
    "olti": 6,
    "yetti": 7,
    "sakkiz": 8,
    "to'qqiz": 9,
    "toqiz": 9,
    "o'n": 10,
    "on": 10,
    "o'n bir": 11,
    "on bir": 11,
    "o'n ikki": 12,
    "on ikki": 12,
}


def _base_response(reply: str, mode: str = "chat") -> dict:
    return {
        "mode": mode,
        "is_task": False,
        "needs_time": False,
        "task_name": "",
        "description": None,
        "schedule_type": None,
        "schedule_kwargs": {},
        "priority": 2,
        "conflict_detected": False,
        "reply_text": reply,
    }


def has_ai_client() -> bool:
    return client is not None


def chat_reply(user_text: str, custom_mode: bool = False) -> str:
    lowered = _normalize_text(user_text)
    prefix = "Oddiy rejimda ishlayapman. " if custom_mode else ""
    if "ai" in lowered and ("ishlay" in lowered or "yoniq" in lowered or "yoqilgan" in lowered):
        if custom_mode:
            return "AI sozlamasi yoqilgan bo'lishi mumkin, lekin hozir oddiy rejimda javob beryapman. Token tugagan bo'lishi mumkin."
        return "Ha, AI rejim ishlayapti. Agar Token tugasa, avtomatik oddiy rejimga o'taman va vazifalarni qabul qilaman."
    if lowered in {"nimani?", "nimani", "nima", "qanday"}:
        return prefix + "Matn va ovozli xabarlaringizni tushunishga harakat qilaman: eslatma qo'shaman, vaqt tanlashni taklif qilaman, vazifalarni ro'yxatlayman va rejalaringizni tartibli saqlayman."
    if any(word in lowered for word in GREETINGS):
        return prefix + "Ha, sizni tushunyapman. Xohlasangiz vazifalaringizni rejalashtirib beraman yoki shunchaki yozavering."
    if "tushunayabsan" in lowered or "tushunyapsan" in lowered or "meni tushun" in lowered:
        return prefix + "Ha, tushunyapman. Matn yoki ovozli xabar yuboring, kerak bo'lsa vazifa qilib rejalashtirib qo'yaman."
    if "nima qila olasan" in lowered or "yordam" in lowered:
        return prefix + "Vazifa qo'shish, eslatma belgilash, rejalaringizni tartiblash va faol vazifalarni boshqarishda yordam beraman."
    return prefix + "Xabaringizni tushundim. Vazifa qo'shmoqchi bo'lsangiz, vaqtini ham yozishingiz yoki tugmalardan vaqt tanlashingiz mumkin."


def _extract_json(text: str) -> dict | None:
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", text, flags=re.S)
        if not match:
            return None
        try:
            return json.loads(match.group(0))
        except json.JSONDecodeError:
            return None


def _looks_like_task(lowered: str) -> bool:
    return any(word in lowered for word in TASK_HINTS)


def _has_time_hint(lowered: str) -> bool:
    return any(word in lowered for word in TIME_HINTS) or bool(re.search(r"\b\d{1,2}([:.]\d{2})?\b", lowered))


def _normalize_text(text: str) -> str:
    lowered = text.lower().strip()
    lowered = lowered.replace("’", "'").replace("`", "'").replace("ʻ", "'")
    lowered = re.sub(r"\s+", " ", lowered)
    replacements = {
        "bugunmi": "bugun",
        "ertagami": "ertaga",
        "soatdan": "soat",
        "soatda": "soat",
        "sot": "soat",
        "saat": "soat",
        "eslatib qoy": "eslat",
        "eslatib qo'y": "eslat",
        "qongiroq": "qo'ng'iroq",
        "telefon qil": "qo'ng'iroq qil",
        "uygot": "uyg'ot",
        "jonat": "jo'nat",
        "tolov": "to'lov",
    }
    for old, new in replacements.items():
        lowered = lowered.replace(old, new)
    return lowered


def _next_weekday(now: datetime, weekday: int) -> datetime.date: # type: ignore
    days = (weekday - now.weekday()) % 7
    if days == 0:
        days = 7
    return (now + timedelta(days=days)).date()


def _extract_word_number(lowered: str) -> int | None:
    for word, value in sorted(NUMBER_WORDS.items(), key=lambda item: len(item[0]), reverse=True):
        if re.search(rf"\b{re.escape(word)}\b", lowered):
            return value
    return None


def _extract_time(lowered: str) -> tuple[int, int] | None:
    time_match = re.search(r"(?:soat\s*)?(\d{1,2})(?::|[.])(\d{2})", lowered)
    if time_match:
        return int(time_match.group(1)), int(time_match.group(2))

    time_match = re.search(r"\bsoat\s*(\d{1,2})(?:\s*da|da)?\b", lowered)
    if time_match:
        return int(time_match.group(1)), 0

    bare_time_match = re.search(r"\b(\d{1,2})\s*da\b", lowered)
    if bare_time_match and (_looks_like_task(lowered) or any(word in lowered for word in ("bugun", "ertaga", "indin", *WEEKDAYS.keys()))):
        return int(bare_time_match.group(1)), 0

    word_hour_match = re.search(r"\bsoat\s+([a-z' ]{2,12})(?:da)?\b", lowered)
    if word_hour_match:
        hour_text = word_hour_match.group(1).replace("da", "").strip()
        hour = _extract_word_number(hour_text)
        if hour is not None:
            return hour, 0

    for phrase, time_value in DAY_PARTS.items():
        if phrase in lowered:
            return time_value
    return None


def _clean_task_name(text: str) -> str:
    normalized = _normalize_text(text)
    cleaned = re.sub(
        r"\b(bugun|ertaga|indin|soatdan|soatn|soat|har kuni|every day|tomorrow|today|keyin|dan|da|daqiqa|minut|minute|hour|yarim|kerak|eslat|eslatib|ertalab|tushda|peshin|kechqurun|kechasi|tunda|dushanba|seshanba|chorshanba|payshanba|juma|shanba|yakshanba)\b",
        "",
        normalized,
        flags=re.I,
    )
    cleaned = re.sub(r"\b\d{1,2}\s*da\b", "", cleaned)
    cleaned = re.sub(r"\b\d{1,2}([:./-]\d{1,4}){0,2}\b", "", cleaned)
    cleaned = re.sub(r"\b(nol|bir|ikki|uch|to'rt|tort|besh|olti|yetti|sakkiz|to'qqiz|toqiz|o'n|on|o'n bir|on bir|o'n ikki|on ikki)\b", "", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned)
    cleaned = cleaned.strip(" ,.-")
    return (cleaned.capitalize() or "Eslatma")[:255]


def _missing_time_response(user_text: str, custom_mode: bool = False) -> dict:
    task_name = _clean_task_name(user_text)
    prefix = "Rejimda asosida. " if custom_mode else ""
    return {
        **_base_response(
            f"{prefix}{task_name} vazifasini qachon eslatay? Quyidagi vaqtlardan birini tanlang yoki aniq vaqt yozing.",
            mode="needs_time",
        ),
        "needs_time": True,
        "task_name": task_name,
        "priority": 1 if any(word in user_text.lower() for word in ("muhim", "shoshilinch", "urgent")) else 2,
    }


def parse_task_locally(user_text: str, custom_mode: bool = False) -> dict:
    text = user_text.strip()
    lowered = _normalize_text(text)

    if not _looks_like_task(lowered) and not _has_time_hint(lowered):
        return _base_response(chat_reply(text, custom_mode), mode="chat")

    if _looks_like_task(lowered) and not _has_time_hint(lowered):
        return _missing_time_response(text, custom_mode)

    now = datetime.now(TIMEZONE)
    target_date = now.date()
    if "ertaga" in lowered or "tomorrow" in lowered:
        target_date = (now + timedelta(days=1)).date()
    elif "indin" in lowered:
        target_date = (now + timedelta(days=2)).date()
    for day_name, day_index in WEEKDAYS.items():
        if day_name in lowered:
            target_date = _next_weekday(now, day_index)
            break

    if "hozir" in lowered and _looks_like_task(lowered):
        run_dt = now + timedelta(minutes=1)
        task_name = _clean_task_name(text)
        return {
            **_base_response(f"Vazifa qabul qilindi: {task_name}. 1 daqiqadan keyin eslataman.", mode="task"),
            "is_task": True,
            "task_name": task_name,
            "schedule_type": "date",
            "schedule_kwargs": {"run_date": run_dt.strftime("%Y-%m-%d %H:%M:%S")},
            "priority": 1,
        }

    hour_relative_match = re.search(r"(\d{1,2})\s*(soat|hour)\s*(keyin|dan)?", lowered)
    word_hour_relative = _extract_word_number(lowered) if "soat" in lowered and ("keyin" in lowered or "dan" in lowered) else None
    if hour_relative_match:
        relative_match = None
        minutes = int(hour_relative_match.group(1)) * 60
    elif word_hour_relative is not None:
        relative_match = None
        minutes = word_hour_relative * 60
    elif "yarim soat" in lowered:
        relative_match = None
        minutes = 30
    elif "bir soat" in lowered:
        relative_match = None
        minutes = 60
    else:
        relative_match = re.search(r"(\d{1,3})\s*(daqiqa|minut|minute|min)\s*(keyin|dan)?", lowered)
        minutes = int(relative_match.group(1)) if relative_match else 0
    if relative_match:
        run_dt = now + timedelta(minutes=minutes)
        task_name = _clean_task_name(text)
        return {
            **_base_response(f"Vazifa qabul qilindi: {task_name}. {minutes} daqiqadan keyin eslataman.", mode="task"),
            "is_task": True,
            "task_name": task_name,
            "schedule_type": "date",
            "schedule_kwargs": {"run_date": run_dt.strftime("%Y-%m-%d %H:%M:%S")},
            "priority": 1 if any(word in lowered for word in ("muhim", "shoshilinch", "urgent")) else 2,
        }
    if minutes:
        run_dt = now + timedelta(minutes=minutes)
        task_name = _clean_task_name(text)
        return {
            **_base_response(f"Vazifa qabul qilindi: {task_name}. {minutes} daqiqadan keyin eslataman.", mode="task"),
            "is_task": True,
            "task_name": task_name,
            "schedule_type": "date",
            "schedule_kwargs": {"run_date": run_dt.strftime("%Y-%m-%d %H:%M:%S")},
            "priority": 1 if any(word in lowered for word in ("muhim", "shoshilinch", "urgent")) else 2,
        }

    date_match = re.search(r"\b(\d{1,2})[./-](\d{1,2})(?:[./-](\d{2,4}))?\b", lowered)
    if date_match:
        day = int(date_match.group(1))
        month = int(date_match.group(2))
        year = int(date_match.group(3) or now.year)
        if year < 100:
            year += 2000
        try:
            target_date = datetime(year, month, day, tzinfo=TIMEZONE).date()
        except ValueError:
            return _missing_time_response(text, custom_mode)

    extracted_time = _extract_time(lowered)
    if not extracted_time:
        if _looks_like_task(lowered):
            return _missing_time_response(text, custom_mode)
        return _base_response(chat_reply(text, custom_mode), mode="chat")

    hour, minute = extracted_time
    if ("kechqurun" in lowered or "kechasi" in lowered or "tunda" in lowered) and 1 <= hour <= 11:
        hour += 12
    if hour > 23 or minute > 59:
        return _missing_time_response(text, custom_mode)

    task_name = _clean_task_name(text)
    priority = 1 if any(word in lowered for word in ("muhim", "shoshilinch", "urgent")) else 2
    prefix = "Oddiy rejimda: " if custom_mode else ""

    if "har kuni" in lowered or "every day" in lowered or "daily" in lowered:
        schedule_type = "cron"
        schedule_kwargs = {"hour": hour, "minute": minute}
        time_text = f"har kuni {hour:02d}:{minute:02d}"
    else:
        run_dt = datetime.combine(target_date, datetime.min.time(), tzinfo=TIMEZONE).replace(hour=hour, minute=minute)
        if run_dt <= now:
            run_dt += timedelta(days=1)
        schedule_type = "date"
        schedule_kwargs = {"run_date": run_dt.strftime("%Y-%m-%d %H:%M:%S")}
        time_text = run_dt.strftime("%d.%m.%Y %H:%M")

    return {
        **_base_response(f"{prefix}Vazifa qabul qilindi: {task_name}. {time_text} da eslataman.", mode="task"),
        "is_task": True,
        "task_name": task_name,
        "schedule_type": schedule_type,
        "schedule_kwargs": schedule_kwargs,
        "priority": priority,
    }


def _normalize_result(result: dict | None, user_text: str) -> dict:
    if not result:
        return parse_task_locally(user_text, custom_mode=True)

    if isinstance(result, list):
        for item in result:
            if isinstance(item, dict):
                result = item
                break
        else:
            if len(result) == 1 and isinstance(result[0], str):
                parsed = _extract_json(result[0])
                if isinstance(parsed, dict):
                    result = parsed
                else:
                    logger.warning("AI returned JSON list but no dict found; falling back to local parser")
                    return parse_task_locally(user_text, custom_mode=True)
            else:
                logger.warning("AI returned JSON list but no dict found; falling back to local parser")
                return parse_task_locally(user_text, custom_mode=True)

    mode = result.get("mode")
    if result.get("needs_time") or mode == "needs_time":
        task_name = str(result.get("task_name") or _clean_task_name(user_text)).strip()[:255]
        return {
            **_base_response(
                result.get("reply_text") or f"{task_name} vazifasini qachon eslatay?",
                mode="needs_time",
            ),
            "needs_time": True,
            "task_name": task_name,
            "description": result.get("description"),
            "voice_text": result.get("voice_text"),
            "priority": int(result.get("priority") or 2),
        }

    is_task = bool(result.get("is_task"))
    if not is_task:
        return {
            **_base_response(result.get("reply_text") or chat_reply(user_text), mode="chat"),
            "voice_text": result.get("voice_text"),
        }

    schedule_type = result.get("schedule_type")
    schedule_kwargs = result.get("schedule_kwargs") or {}
    task_name = str(result.get("task_name") or _clean_task_name(user_text)).strip()[:255]

    if schedule_type not in {"date", "cron", "interval"} or not isinstance(schedule_kwargs, dict):
        return parse_task_locally(user_text, custom_mode=True)

    if schedule_type == "date" and not schedule_kwargs.get("run_date"):
        return _missing_time_response(user_text)

    return {
        **_base_response(result.get("reply_text") or f"Vazifa qabul qilindi: {task_name}", mode="task"),
        "is_task": True,
        "task_name": task_name or "Eslatma",
        "description": result.get("description"),
        "voice_text": result.get("voice_text"),
        "schedule_type": schedule_type,
        "schedule_kwargs": schedule_kwargs,
        "priority": int(result.get("priority") or 2),
        "conflict_detected": bool(result.get("conflict_detected")),
    }


async def parse_task_with_groq(
    user_text: str,
    existing_tasks_text: str,
    chat_history: list | None = None,
    use_ai: bool = True,
    voice_mode: bool = False,
) -> tuple[dict, bool]:
    current_time = datetime.now(TIMEZONE).strftime("%A, %B %d, %Y %H:%M:%S")
    history_context = ""
    if chat_history:
        history_context = "\n".join([f"{h['role']}: {h['content']}" for h in chat_history[-8:]])

    voice_note = """If voice mode is enabled, include an additional field `voice_text` in the
output JSON: a very short, TTS-friendly Uzbek phrase meant only for speech synthesis.
Make `voice_text` concise, avoid digits and complex date formats; spell out dates in words.
For example, return "May the twelfth" instead of "12.05.2026". """

    system_prompt = f"""You are Eslate Bot — a concise, professional Uzbek Telegram productivity assistant.
Strictly manage tasks, reminders, and schedules. For unrelated queries, politely redirect to task management.

[CONTEXT]
Time: {current_time} (Asia/Tashkent)
Active User Tasks: {existing_tasks_text or "None"}
History: {history_context or "None"}

[RULES]
1. LANGUAGE: Reply in natural, brief Uzbek (match user's Latin/Cyrillic). Tolerate slang/typos.
2. MODES:
    - "chat": Greetings, asking about existing tasks, general Q&A, or unrelated topics.
    - "needs_time": User states a task intent (e.g., "dorimni ichishim kerak") but omits schedule.
    - "task": User provides task + usable schedule (e.g., "ertaga 9da eslat", "har kuni sport").
3. SCHEDULING (Tashkent Time):
    - Past times auto-shift to the next valid future date (tomorrow/next week).
    - Vague times: ertalab=09:00, tushda=13:00, peshin=13:00, kechqurun=19:00, kechasi=21:00.
    - Relative times ("30 daqiqadan keyin"): Calculate exact future "date". Do NOT use interval.
    - Recurring ("har kuni", "ish kunlari"): Use "cron".
4. DATA EXTRACTING:
    - task_name: Short, clean Uzbek. STRIP ALL time words ("ertaga 9da yugurish" -> "Yugurish").
    - priority: 1(urgent/tezda), 2(default), 3(low/keyinroq).
    - reply_text: Natural, brief confirmation or time request. NEVER mention JSON/AI/prompts.

[SCHEDULE TYPES]
- "date": One-time -> {{"run_date": "YYYY-MM-DD HH:MM:SS"}}
- "cron": Recurring -> {{"day_of_week": "mon-fri", "hour": 9, "minute": 0, "second": 0}}
- "interval": Repeating strictly by gap -> {{"hours": 2}}

[OUTPUT]
Return ONLY a valid JSON object. No markdown wrappers, no extra text.
{{
  "mode": "chat" | "needs_time" | "task",
  "is_task": boolean,
  "needs_time": boolean,
  "task_name": string,
  "description": string | null,
  "voice_text": string | null,
  "schedule_type": "date" | "cron" | "interval" | null,
  "schedule_kwargs": object | null,
  "priority": 1 | 2 | 3,
  "conflict_detected": boolean,
  "reply_text": string
}}"""

    if voice_mode:
        system_prompt = voice_note + "\n" + system_prompt

    if not use_ai or not client:
        return parse_task_locally(user_text, custom_mode=not use_ai), False

    try:
        response = client.models.generate_content(
            model="gemini-3-flash",
            contents=f"""
System:
{system_prompt}

User:
User message:
{user_text}

Analyze the message according to the rules and return only valid JSON.
""",
            config={
            "temperature": 0.25,
            "response_mime_type": "application/json",
            },
        )  
        result_str = getattr(response, "text", None) or str(response)

        return _normalize_result(
            _extract_json(result_str),
            user_text,
        ), True
    except Exception as exc:
        logger.exception("AI parsing failed: %s", exc)
        return parse_task_locally(user_text, custom_mode=True), False

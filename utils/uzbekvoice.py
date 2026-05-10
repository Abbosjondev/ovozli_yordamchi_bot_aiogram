import asyncio

import aiohttp
import io
import logging
import os
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()

UZBEKVOICE_API_KEY = os.getenv("UZBEKVOICE_API_KEY")
STT_URL = "https://uzbekvoice.ai/api/v1/stt"
TTS_URL = "https://uzbekvoice.ai/api/v1/tts"
logger = logging.getLogger(__name__)


@dataclass(slots=True)
class TTSResult:
    data: bytes
    filename: str
    content_type: str

    @property
    def is_ogg_voice(self) -> bool:
        return self.data.startswith(b"OggS") and b"OpusHead" in self.data[:512]


async def speech_to_text(audio_bytes: io.BytesIO) -> str | None:
    if not UZBEKVOICE_API_KEY:
        logger.warning("UzbekVoice STT requested but UZBEKVOICE_API_KEY is not configured")
        return None

    headers = {
        "Authorization": f"Bearer {UZBEKVOICE_API_KEY}"
    }
    
    data = aiohttp.FormData()
    data.add_field('file', audio_bytes, filename='voice.ogg', content_type='audio/ogg')
    data.add_field('return_offsets', 'false')
    data.add_field('run_diarization', 'false')
    data.add_field('language', 'uz')
    data.add_field('model', 'general')
    data.add_field('blocking', 'true')

    try:
        async with aiohttp.ClientSession() as session:
            async with session.post(STT_URL, headers=headers, data=data) as response:
                response_text = await response.text()
                
                if response.status == 200:
                    result_json = await response.json()
                    state = result_json.get("state") or result_json.get("status")

                    if state in ["done", "SUCCESS"]:
                        result_data = result_json.get("result", {})
                        text = result_data.get("text") or result_data.get("conversation_text") or ""
                        return text.strip()
                    
                    logger.warning("UzbekVoice STT incomplete response: %s", response_text)
                    return ""
                    
                logger.error("UzbekVoice STT error %s: %s", response.status, response_text)
                return None
    except Exception:
        logger.exception("UzbekVoice STT request failed")
        return None

def _tts_filename(content_type: str) -> str:
    if "ogg" in content_type:
        return "reply.ogg"
    if "mpeg" in content_type or "mp3" in content_type:
        return "reply.mp3"
    if "wav" in content_type:
        return "reply.wav"
    return "reply.audio"


async def text_to_speech(text: str, model: str = "lola") -> TTSResult | None:
    headers = {
        "Authorization": f"Bearer {UZBEKVOICE_API_KEY}",
        "Content-Type": "application/json"
    }
    payload = {
        "text": text,
        "model": model,
        "blocking": True
    }

    try:
        async with aiohttp.ClientSession() as session:
            async with session.post(TTS_URL, headers=headers, json=payload) as response:
                if response.status != 200:
                    logger.error("UzbekVoice TTS error %s", response.status)
                    return None
                
                res_data = await response.json()
                task_id = res_data.get("id")
                
                if res_data.get("status") == "SUCCESS":
                    return await _download_audio(session, res_data)
                
                return await _poll_task_status(session, task_id, headers)

    except Exception:
        logger.exception("UzbekVoice TTS request failed")
        return None

async def _poll_task_status(session, task_id, headers, max_attempts=10):
    poll_url = f"https://uzbekvoice.ai/api/v1/tasks?id={task_id}"
    
    for attempt in range(max_attempts):
        await asyncio.sleep(2)
        
        async with session.get(poll_url, headers=headers) as response:
            if response.status == 200:
                res_data = await response.json()
                status = res_data.get("status")
                
                if status == "SUCCESS":
                    logger.info("TTS Task %s finished successfully", task_id)
                    return await _download_audio(session, res_data)
                
                elif status == "ERROR":
                    logger.error("TTS Task %s failed on server", task_id)
                    return None
                
                logger.info("TTS Task %s still in progress... (attempt %s)", task_id, attempt+1)
    
    logger.error("TTS Polling timed out for task %s", task_id)
    return None

async def _download_audio(session, res_data) -> TTSResult | None:
    audio_url = res_data.get("result", {}).get("url")
    if not audio_url:
        logger.error("No audio URL in SUCCESS response")
        return None
        
    async with session.get(audio_url) as res:
        if res.status == 200:
            data = await res.read()
            content_type = res.headers.get("Content-Type", "audio/wav")
            return TTSResult(
                data=data, 
                filename=_tts_filename(content_type), 
                content_type=content_type
            )
    return None
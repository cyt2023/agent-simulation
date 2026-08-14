"""Researcher-only OpenAI Realtime proxy preflight helpers.

The preflight is deliberately separate from Study 1 sessions.  It lets the
researcher exercise the exact speech model, voice, VAD, and prompt before a
participant is invited, while keeping the resulting transcript out of formal
experiment exports.
"""

from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import uuid

import requests


DEFAULT_MODEL = "gpt-realtime-2.1"
DEFAULT_TRANSCRIPTION_MODEL = "gpt-4o-transcribe"
DEFAULT_VOICE = "marin"


def realtime_model() -> str:
    return (os.getenv("OPENAI_REALTIME_MODEL") or DEFAULT_MODEL).strip()


def realtime_voice() -> str:
    return (os.getenv("OPENAI_REALTIME_VOICE") or DEFAULT_VOICE).strip()


def build_proxy_test_session(language: str = "zh-CN") -> dict:
    chinese = str(language).lower().startswith("zh")
    language_instruction = (
        "始终使用自然、口语化的简体中文交流。只有研究者清楚、完整地说出‘请说英文’时才切换英文；"
        "不要因为含糊、残缺或误识别的片段切换语言。对‘啊’‘嗯’等填充音不要抢答；"
        "如果没听清，使用中文简短请对方重复。"
        if chinese
        else "Speak natural conversational English unless the researcher asks otherwise."
    )
    return {
        "type": "realtime",
        "model": realtime_model(),
        "instructions": (
            "You are X, the AI Proxy used in a three-person collaboration study. "
            "This is a researcher preflight, not a real experiment. "
            "Talk with the researcher naturally and respond to the latest meaningful utterance. "
            "Use one to three short conversational sentences. Do not repeatedly introduce yourself, "
            "recite instructions, or repeat an answer. If interrupted, respond to the new utterance "
            "instead of restarting the previous answer. Ask a brief relevant follow-up when useful. "
            + language_instruction
        ),
        "audio": {
            "input": {
                "format": {"type": "audio/pcm", "rate": 24000},
                "noise_reduction": {"type": "near_field"},
                "transcription": {
                    "model": (
                        os.getenv("OPENAI_REALTIME_TRANSCRIPTION_MODEL")
                        or DEFAULT_TRANSCRIPTION_MODEL
                    ),
                    "language": "zh" if chinese else "en",
                    "prompt": (
                        "以下是简体中文自然对话。请完整保留整句话，不要翻译成英文；"
                        "可能涉及 AI Proxy、Principal、T1、T2、Study 1、实验和团队讨论。"
                        if chinese
                        else "Natural English conversation about a collaboration study and an AI Proxy."
                    ),
                },
                "turn_detection": {
                    "type": "semantic_vad",
                    # Low eagerness gives Mandarin speakers enough time for
                    # natural mid-sentence pauses instead of fragmenting a
                    # single thought into several tiny turns.
                    "eagerness": "low",
                    "create_response": True,
                    "interrupt_response": True,
                },
            },
            "output": {
                "format": {"type": "audio/pcm", "rate": 24000},
                "voice": realtime_voice(),
            },
        },
    }


def exchange_realtime_sdp(sdp: str, language: str = "zh-CN") -> requests.Response:
    api_key = (os.getenv("OPENAI_API_KEY") or "").strip()
    if not api_key:
        raise RuntimeError("OPENAI_API_KEY is not configured")
    files = {
        # The unified WebRTC endpoint expects both values as multipart form
        # fields.  Giving the SDP a filename makes it a file upload, which the
        # endpoint does not recognize as its required `sdp` field.
        "sdp": (None, sdp, "application/sdp"),
        "session": (
            None,
            json.dumps(build_proxy_test_session(language), ensure_ascii=False),
            "application/json",
        ),
    }
    return requests.post(
        "https://api.openai.com/v1/realtime/calls",
        headers={"Authorization": f"Bearer {api_key}"},
        files=files,
        timeout=60,
    )


def save_proxy_test_transcript(payload: dict) -> dict:
    raw_test_id = str(payload.get("test_id") or "")
    try:
        test_id = str(uuid.UUID(raw_test_id))
    except (ValueError, TypeError, AttributeError):
        test_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc)
    record = {
        "test_id": test_id,
        "saved_at": now.isoformat().replace("+00:00", "Z"),
        "model": realtime_model(),
        "voice": realtime_voice(),
        "language": str(payload.get("language") or "zh-CN"),
        "started_at": payload.get("started_at"),
        "ended_at": payload.get("ended_at"),
        "entries": payload.get("entries") if isinstance(payload.get("entries"), list) else [],
    }
    root = Path(os.getenv("STUDY1_PROXY_TEST_LOG_DIR") or "/app/logs/proxy-tests")
    root.mkdir(parents=True, exist_ok=True)
    path = root / f"{now.strftime('%Y%m%dT%H%M%SZ')}-{test_id}.json"
    path.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"test_id": test_id, "saved": True, "filename": path.name}

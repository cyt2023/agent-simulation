"""Local-only microphone harness for the formal Study 1 Realtime provider.

Run with::

    OPENAI_API_KEY_FILE=/tmp/collabsync-openai-key \
      python -m uvicorn media_service.dev_realtime_harness:app \
      --host 127.0.0.1 --port 8765

This intentionally bypasses LiveKit and PostgreSQL, but uses the same persistent
OpenAI provider, prompt, application VAD, barge-in, and duplicate audio gate as
the formal media pipeline.
"""

from __future__ import annotations

import asyncio
from array import array
import os
from pathlib import Path
import uuid

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse

from media_service.app.pipeline import (
    _clean_proxy_response,
    _is_repeated_proxy_prefix,
    _is_repeated_proxy_response,
    _normalize_repetition_text,
    build_realtime_session_instructions,
)
from media_service.app.providers.openai_speech_realtime import (
    OpenAIRealtimeSpeechProvider,
)
from media_service.app.voice_activity import VoiceActivityBuffer


HERE = Path(__file__).resolve().parent
app = FastAPI(title="Study 1 formal Realtime local harness")


def _read_api_key() -> str:
    direct = os.getenv("OPENAI_API_KEY", "").strip()
    if direct:
        return direct
    key_file = Path(
        os.getenv("OPENAI_API_KEY_FILE", "/tmp/collabsync-openai-key")
    )
    if not key_file.is_file():
        raise RuntimeError(f"OpenAI API key file not found: {key_file}")
    key = key_file.read_text(encoding="utf-8").strip()
    if not key:
        raise RuntimeError(f"OpenAI API key file is empty: {key_file}")
    return key


def _instructions(authorized_context: dict) -> str:
    return build_realtime_session_instructions(
        authorized_context,
        prompt_version="local-formal-realtime-test",
    )


def _is_active_pcm(pcm: bytes, threshold: int = 350) -> bool:
    samples = array("h")
    samples.frombytes(pcm[: len(pcm) - (len(pcm) % 2)])
    if not samples:
        return False
    mean_square = sum(sample * sample for sample in samples) / len(samples)
    return mean_square >= threshold * threshold


@app.get("/")
async def index() -> FileResponse:
    return FileResponse(HERE / "dev_realtime_harness.html")


@app.websocket("/ws")
async def realtime_test(websocket: WebSocket) -> None:
    await websocket.accept()
    send_lock = asyncio.Lock()

    async def send_json(payload: dict) -> None:
        async with send_lock:
            await websocket.send_json(payload)

    async def send_audio(chunk: bytes) -> None:
        async with send_lock:
            await websocket.send_bytes(chunk)

    try:
        api_key = _read_api_key()
    except RuntimeError as error:
        await send_json({"type": "error", "message": str(error)})
        await websocket.close(code=1011)
        return

    try:
        first = await asyncio.wait_for(websocket.receive_json(), timeout=30)
        authorized_context = {
            "interface_language": "zh-CN",
            "proxy_config": {
                "authority_level": str(first.get("authority_level") or "share_only")
            },
            "principal_authorized_material": str(first.get("material") or "").strip(),
        }
    except Exception:
        await websocket.close(code=1003)
        return

    session_id = f"local-{uuid.uuid4()}"
    provider = OpenAIRealtimeSpeechProvider(
        model=os.getenv("OPENAI_REALTIME_MODEL", "gpt-realtime-2.1"),
        api_key=api_key,
        voice=os.getenv("OPENAI_REALTIME_VOICE", "marin"),
        audio_gate_ms=500,
    )
    provider.begin_session(session_id, instructions=_instructions(authorized_context))
    vad = VoiceActivityBuffer(
        sample_rate=48_000,
        threshold=350,
        min_speech_ms=250,
        end_silence_ms=600,
    )
    prior_proxy_texts: list[str] = []
    active_response: asyncio.Task | None = None
    interrupted = False

    async def respond(pcm: bytes) -> None:
        nonlocal interrupted

        def audio_gate(candidate: str, final: bool) -> str:
            cleaned = _clean_proxy_response(candidate)
            if not cleaned:
                return "publish" if final else "wait"
            if final:
                return (
                    "suppress"
                    if _is_repeated_proxy_response(
                        cleaned, [], prior_proxy_texts=prior_proxy_texts
                    )
                    else "publish"
                )
            if _is_repeated_proxy_prefix(cleaned, prior_proxy_texts):
                return "suppress"
            return (
                "publish"
                if len(_normalize_repetition_text(cleaned)) >= 40
                else "wait"
            )

        await send_json({"type": "thinking"})
        result = await provider.respond(
            session_id,
            pcm,
            speaker="researcher",
            on_audio=send_audio,
            audio_gate=audio_gate,
            interrupted_proxy_turn=interrupted,
        )
        interrupted = False
        proxy_text = _clean_proxy_response(result.assistant_text)
        if result.user_text:
            await send_json({"type": "user", "text": result.user_text})
        if result.suppressed:
            await send_json(
                {"type": "suppressed", "text": proxy_text or "重复回答已拦截"}
            )
        elif proxy_text:
            prior_proxy_texts.append(proxy_text)
            del prior_proxy_texts[:-8]
            await send_json(
                {
                    "type": "proxy",
                    "text": proxy_text,
                    "latency_ms": result.latency_ms,
                }
            )

    await send_json(
        {
            "type": "ready",
            "model": provider.model,
            "voice": provider.voice,
            "session_id": session_id,
        }
    )
    try:
        while True:
            message = await websocket.receive()
            if message.get("type") == "websocket.disconnect":
                break
            pcm = message.get("bytes")
            if not pcm:
                continue
            if _is_active_pcm(pcm) and active_response and not active_response.done():
                interrupted = True
                active_response.cancel()
                await send_json({"type": "interrupted"})
            for utterance in vad.feed(pcm):
                if active_response and not active_response.done():
                    active_response.cancel()
                    try:
                        await active_response
                    except asyncio.CancelledError:
                        pass
                active_response = asyncio.create_task(respond(utterance.pcm_s16le))
                active_response.add_done_callback(_consume_task_error)
    except WebSocketDisconnect:
        pass
    finally:
        if active_response and not active_response.done():
            active_response.cancel()
            try:
                await active_response
            except (asyncio.CancelledError, Exception):
                pass
        await provider.close_session(session_id)


def _consume_task_error(task: asyncio.Task) -> None:
    if task.cancelled():
        return
    try:
        task.result()
    except Exception:
        # The socket may already be gone. The browser receives provider errors
        # through the active request path when it is still connected.
        pass

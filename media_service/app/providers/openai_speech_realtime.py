from __future__ import annotations

import asyncio
from array import array
import base64
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
import json
import time
from typing import Any

import websockets


AudioCallback = Callable[[bytes], Awaitable[None]]
AudioGate = Callable[[str, bool], str]
WebSocketConnector = Callable[..., Any]


@dataclass(frozen=True)
class RealtimeSpeechResult:
    user_text: str
    assistant_text: str
    provider_version: str
    latency_ms: int
    suppressed: bool = False
    openai_session_id: str | None = None
    response_id: str | None = None


@dataclass
class _PersistentSession:
    instructions: str
    socket: Any | None = None
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    send_lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    openai_session_id: str | None = None
    active_response_id: str | None = None
    active_output_item_id: str | None = None
    published_audio_bytes: int = 0
    history: list[dict[str, str]] = field(default_factory=list)


class OpenAIRealtimeSpeechProvider:
    """Persistent OpenAI Realtime speech sessions for formal Study 1 rooms.

    LiveKit continues to own participant identity, recording, and application VAD.
    One OpenAI WebSocket is kept for the complete Proxy meeting so conversation
    state is not rebuilt from the authorized material on every utterance.
    """

    def __init__(
        self,
        model: str,
        api_key: str,
        *,
        voice: str = "marin",
        transcription_model: str = "gpt-4o-transcribe",
        language: str = "zh",
        connector: WebSocketConnector | None = None,
        audio_gate_ms: int = 500,
    ):
        self.model = model
        self.api_key = api_key
        self.voice = voice
        self.transcription_model = transcription_model
        self.language = language
        self.version = f"openai-realtime:{model}:{voice}"
        self.connector = connector or websockets.connect
        self.audio_gate_bytes = max(0, audio_gate_ms) * 48
        self.sessions: dict[str, _PersistentSession] = {}

    def begin_session(self, session_id: str, *, instructions: str) -> None:
        existing = self.sessions.get(session_id)
        if existing:
            existing.instructions = instructions
            return
        self.sessions[session_id] = _PersistentSession(instructions=instructions)

    async def close_session(self, session_id: str) -> None:
        state = self.sessions.pop(session_id, None)
        if not state or not state.socket:
            return
        socket, state.socket = state.socket, None
        try:
            await socket.close()
        except Exception:
            pass

    async def cancel_response(self, session_id: str) -> bool:
        state = self.sessions.get(session_id)
        if not state or not state.socket or not state.active_response_id:
            return False
        try:
            await self._send_cancel_and_truncate(state)
        except Exception:
            await self._discard_socket(state)
            return False
        return True

    async def respond(
        self,
        session_id: str,
        pcm_s16le_48khz: bytes,
        *,
        speaker: str,
        on_audio: AudioCallback,
        audio_gate: AudioGate | None = None,
        interrupted_proxy_turn: bool = False,
    ) -> RealtimeSpeechResult:
        pcm_24khz = _downsample_48k_to_24k(pcm_s16le_48khz)
        return await self._run_turn(
            session_id,
            on_audio=on_audio,
            speaker=speaker,
            pcm_24khz=pcm_24khz,
            audio_gate=audio_gate,
            interrupted_proxy_turn=interrupted_proxy_turn,
        )

    async def speak_text(
        self,
        session_id: str,
        text: str,
        *,
        on_audio: AudioCallback,
    ) -> RealtimeSpeechResult:
        return await self._run_turn(
            session_id,
            on_audio=on_audio,
            speaker="system",
            text=(
                "Speak the following introduction exactly once in a warm, natural voice. "
                "Do not add, repeat, translate, or explain anything:\n" + text
            ),
        )

    async def _run_turn(
        self,
        session_id: str,
        *,
        on_audio: AudioCallback,
        speaker: str,
        pcm_24khz: bytes | None = None,
        text: str | None = None,
        audio_gate: AudioGate | None = None,
        interrupted_proxy_turn: bool = False,
    ) -> RealtimeSpeechResult:
        state = self.sessions.get(session_id)
        if state is None:
            raise RuntimeError("OpenAI Realtime session was not initialized")
        started = time.monotonic()
        async with state.lock:
            socket = await self._ensure_socket(state)
            await self._send(
                state,
                self._session_update(
                    state,
                    current_speaker=speaker,
                    interrupted_proxy_turn=interrupted_proxy_turn,
                ),
            )
            if pcm_24khz is not None:
                for offset in range(0, len(pcm_24khz), 24_000):
                    await self._send(
                        state,
                        {
                            "type": "input_audio_buffer.append",
                            "audio": base64.b64encode(
                                pcm_24khz[offset : offset + 24_000]
                            ).decode("ascii"),
                        },
                    )
                await self._send(state, {"type": "input_audio_buffer.commit"})
            else:
                await self._send(
                    state,
                    {
                        "type": "conversation.item.create",
                        "item": {
                            "type": "message",
                            "role": "user",
                            "content": [{"type": "input_text", "text": text or ""}],
                        },
                    },
                )
            await self._send(state, {"type": "response.create"})

            user_text = text or ""
            assistant_text = ""
            response_done = False
            audio_buffer = bytearray()
            audio_released = audio_gate is None or self.audio_gate_bytes == 0
            suppressed = False
            response_id: str | None = None

            async def release_audio() -> None:
                nonlocal audio_released
                if audio_released or suppressed:
                    return
                audio_released = True
                if audio_buffer:
                    payload = bytes(audio_buffer)
                    audio_buffer.clear()
                    await on_audio(payload)
                    state.published_audio_bytes += len(payload)

            try:
                while not response_done:
                    raw = await asyncio.wait_for(socket.recv(), timeout=45)
                    event = json.loads(raw)
                    event_type = str(event.get("type") or "")
                    if event_type == "error":
                        detail = event.get("error") or {}
                        raise RuntimeError(
                            detail.get("message") or "OpenAI Realtime error"
                        )
                    if event_type in {"session.created", "session.updated"}:
                        session = event.get("session") or {}
                        state.openai_session_id = (
                            str(session.get("id"))
                            if session.get("id")
                            else state.openai_session_id
                        )
                    if event_type == "response.created":
                        response = event.get("response") or {}
                        response_id = str(response.get("id") or "") or response_id
                        state.active_response_id = response_id
                        state.active_output_item_id = None
                        state.published_audio_bytes = 0
                    if event_type == "response.output_item.added":
                        item = event.get("item") or {}
                        item_id = item.get("id")
                        if item_id:
                            state.active_output_item_id = str(item_id)
                    if (
                        "input_audio_transcription" in event_type
                        and event_type.endswith(".completed")
                    ):
                        user_text = _event_transcript(event) or user_text
                    if event_type in {
                        "response.output_audio.delta",
                        "response.audio.delta",
                    }:
                        audio = event.get("delta") or ""
                        if audio and not suppressed:
                            chunk = base64.b64decode(audio)
                            if audio_released:
                                await on_audio(chunk)
                                state.published_audio_bytes += len(chunk)
                            else:
                                audio_buffer.extend(chunk)
                                if len(audio_buffer) >= self.audio_gate_bytes:
                                    decision = audio_gate(assistant_text, False)
                                    if decision == "suppress":
                                        suppressed = True
                                        audio_buffer.clear()
                                        await self._send_cancel_and_truncate(state)
                                    else:
                                        await release_audio()
                    if (
                        event_type.startswith("response.")
                        and "audio_transcript" in event_type
                        and event_type.endswith(".delta")
                    ):
                        assistant_text += str(event.get("delta") or "")
                        if not audio_released and not suppressed and audio_gate:
                            decision = audio_gate(assistant_text, False)
                            if decision == "suppress":
                                suppressed = True
                                audio_buffer.clear()
                                await self._send_cancel_and_truncate(state)
                            elif decision == "publish":
                                await release_audio()
                    if (
                        event_type.startswith("response.")
                        and "audio_transcript" in event_type
                        and event_type.endswith(".done")
                    ):
                        assistant_text = _event_transcript(event) or assistant_text
                    if event_type == "response.done":
                        response = event.get("response") or {}
                        response_id = str(response.get("id") or "") or response_id
                        assistant_text = _response_transcript(event) or assistant_text
                        if not audio_released and not suppressed:
                            decision = (
                                audio_gate(assistant_text, True)
                                if audio_gate
                                else "publish"
                            )
                            if decision == "suppress":
                                suppressed = True
                                audio_buffer.clear()
                            else:
                                await release_audio()
                        response_done = True
            except asyncio.CancelledError:
                audio_buffer.clear()
                try:
                    await asyncio.shield(
                        self._cancel_and_drain(state, response_id)
                    )
                except Exception:
                    await self._discard_socket(state)
                raise
            except Exception:
                await self._discard_socket(state)
                raise
            finally:
                state.active_response_id = None
                state.active_output_item_id = None
                state.published_audio_bytes = 0

            clean_user = user_text.strip()
            clean_assistant = assistant_text.strip()
            if clean_user:
                state.history.append({"speaker": speaker, "text": clean_user})
            if clean_assistant and not suppressed:
                state.history.append({"speaker": "proxy", "text": clean_assistant})
            state.history[:] = state.history[-20:]
            return RealtimeSpeechResult(
                user_text=clean_user,
                assistant_text=clean_assistant,
                provider_version=self.version,
                latency_ms=round((time.monotonic() - started) * 1000),
                suppressed=suppressed,
                openai_session_id=state.openai_session_id,
                response_id=response_id,
            )

    async def _ensure_socket(self, state: _PersistentSession):
        if state.socket is not None:
            return state.socket
        recovering = bool(state.history)
        url = f"wss://api.openai.com/v1/realtime?model={self.model}"
        state.socket = await self.connector(
            url,
            additional_headers={"Authorization": f"Bearer {self.api_key}"},
            open_timeout=20,
            close_timeout=5,
            max_size=8 * 1024 * 1024,
        )
        await self._send(
            state,
            self._session_update(state, include_recovery_history=recovering),
        )
        return state.socket

    def _session_update(
        self,
        state: _PersistentSession,
        *,
        current_speaker: str | None = None,
        include_recovery_history: bool = False,
        interrupted_proxy_turn: bool = False,
    ) -> dict:
        instructions = state.instructions
        if state.history and include_recovery_history:
            instructions += "\nRecovered recent conversation after reconnect:\n" + json.dumps(
                state.history, ensure_ascii=False
            )
        if current_speaker:
            instructions += (
                "\nThe next committed audio utterance is spoken by "
                f"{current_speaker}. Address that participant's latest meaningful speech."
            )
        if interrupted_proxy_turn:
            instructions += (
                "\nYour previous audio response was interrupted. Address the latest speaker "
                "first and do not restart the interrupted answer from the beginning."
            )
        return {
            "type": "session.update",
            "session": {
                "type": "realtime",
                "model": self.model,
                "instructions": instructions,
                "audio": {
                    "input": {
                        "format": {"type": "audio/pcm", "rate": 24000},
                        "transcription": {
                            "model": self.transcription_model,
                            "language": self.language,
                            "prompt": (
                                "以下是简体中文团队讨论。请完整识别整句话，不要翻译成英文；"
                                "可能涉及 AI Proxy、Principal、T1、T2、实验和旅行方案。"
                                if self.language.startswith("zh")
                                else "Natural team discussion with an AI Proxy."
                            ),
                        },
                        "turn_detection": None,
                    },
                    "output": {
                        "format": {"type": "audio/pcm", "rate": 24000},
                        "voice": self.voice,
                    },
                },
            },
        }

    async def _send(self, state: _PersistentSession, payload: dict) -> None:
        if state.socket is None:
            raise RuntimeError("OpenAI Realtime socket is not connected")
        async with state.send_lock:
            await state.socket.send(json.dumps(payload, ensure_ascii=False))

    async def _cancel_and_drain(
        self, state: _PersistentSession, response_id: str | None
    ) -> None:
        """Cancel a turn and consume its terminal event before reusing the socket."""
        await self._send_cancel_and_truncate(state)
        if state.socket is None:
            return
        while True:
            raw = await asyncio.wait_for(state.socket.recv(), timeout=5)
            event = json.loads(raw)
            event_type = str(event.get("type") or "")
            if event_type == "error":
                detail = event.get("error") or {}
                code = str(detail.get("code") or "")
                if code in {"response_cancel_not_active", "invalid_request_error"}:
                    return
                raise RuntimeError(
                    detail.get("message") or "OpenAI Realtime cancellation failed"
                )
            if event_type != "response.done":
                continue
            completed = event.get("response") or {}
            completed_id = str(completed.get("id") or "") or None
            if response_id is None or completed_id in {None, response_id}:
                return

    async def _send_cancel_and_truncate(self, state: _PersistentSession) -> None:
        await self._send(state, {"type": "response.cancel"})
        if state.active_output_item_id:
            await self._send(
                state,
                {
                    "type": "conversation.item.truncate",
                    "item_id": state.active_output_item_id,
                    "content_index": 0,
                    "audio_end_ms": state.published_audio_bytes // 48,
                },
            )

    async def _discard_socket(self, state: _PersistentSession) -> None:
        socket, state.socket = state.socket, None
        if socket is None:
            return
        try:
            await socket.close()
        except Exception:
            pass


def _event_transcript(event: dict) -> str:
    item = event.get("item") or {}
    content = item.get("content") or []
    first = content[0] if content else {}
    return str(
        event.get("transcript")
        or item.get("transcript")
        or first.get("transcript")
        or ""
    )


def _response_transcript(event: dict) -> str:
    response = event.get("response") or {}
    parts: list[str] = []
    for item in response.get("output") or []:
        for content in item.get("content") or []:
            value = content.get("transcript") or content.get("text")
            if value:
                parts.append(str(value))
    return " ".join(parts).strip()


def _downsample_48k_to_24k(pcm_s16le: bytes) -> bytes:
    """Portable mono s16le 2:1 downsample with a two-sample box filter."""
    samples = array("h")
    samples.frombytes(pcm_s16le[: len(pcm_s16le) - (len(pcm_s16le) % 2)])
    output = array("h")
    for index in range(0, len(samples) - 1, 2):
        output.append(round((int(samples[index]) + int(samples[index + 1])) / 2))
    return output.tobytes()

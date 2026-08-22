from __future__ import annotations

import base64
import asyncio
import json

import pytest

from media_service.app.providers.openai_speech_realtime import (
    OpenAIRealtimeSpeechProvider,
)


class FakeRealtimeSocket:
    def __init__(self, replies):
        self.replies = list(replies)
        self.events = []
        self.sent = []
        self.response_count = 0
        self.closed = False

    async def send(self, raw):
        payload = json.loads(raw)
        self.sent.append(payload)
        if payload["type"] != "response.create":
            return
        self.response_count += 1
        reply = self.replies[self.response_count - 1]
        response_id = f"response-{self.response_count}"
        self.events.extend(
            [
                {
                    "type": "response.created",
                    "response": {"id": response_id},
                },
                {
                    "type": "response.output_item.added",
                    "item": {"id": f"item-{self.response_count}"},
                },
                {
                    "type": "conversation.item.input_audio_transcription.completed",
                    "transcript": reply["user"],
                },
                {
                    "type": "response.output_audio_transcript.delta",
                    "delta": reply["assistant"],
                },
                {
                    "type": "response.output_audio.delta",
                    "delta": base64.b64encode(reply["audio"]).decode("ascii"),
                },
                {
                    "type": "response.done",
                    "response": {
                        "id": response_id,
                        "output": [
                            {
                                "content": [
                                    {"transcript": reply["assistant"]}
                                ]
                            }
                        ],
                    },
                },
            ]
        )

    async def recv(self):
        return json.dumps(self.events.pop(0), ensure_ascii=False)

    async def close(self):
        self.closed = True


class InterruptibleRealtimeSocket(FakeRealtimeSocket):
    def __init__(self):
        super().__init__(
            [{"user": "继续", "assistant": "新的回答", "audio": b"new"}]
        )
        self.first_started = asyncio.Event()

    async def send(self, raw):
        payload = json.loads(raw)
        self.sent.append(payload)
        if payload["type"] == "response.create" and self.response_count == 0:
            self.response_count = 1
            self.events.append(
                {"type": "response.created", "response": {"id": "response-1"}}
            )
            self.events.append(
                {"type": "response.output_item.added", "item": {"id": "item-1"}}
            )
            self.first_started.set()
            return
        if payload["type"] == "response.cancel":
            self.events.append(
                {"type": "response.done", "response": {"id": "response-1"}}
            )
            return
        if payload["type"] == "response.create":
            self.response_count = 1
            reply = self.replies[0]
            self.events.extend(
                [
                    {
                        "type": "conversation.item.input_audio_transcription.completed",
                        "transcript": reply["user"],
                    },
                    {
                        "type": "response.output_audio_transcript.delta",
                        "delta": reply["assistant"],
                    },
                    {
                        "type": "response.output_audio.delta",
                        "delta": base64.b64encode(reply["audio"]).decode("ascii"),
                    },
                    {
                        "type": "response.done",
                        "response": {
                            "id": "response-2",
                            "output": [
                                {"content": [{"transcript": reply["assistant"]}]}
                            ],
                        },
                    },
                ]
            )

    async def recv(self):
        while not self.events:
            await asyncio.sleep(0)
        return json.dumps(self.events.pop(0), ensure_ascii=False)


@pytest.mark.asyncio
async def test_formal_meeting_reuses_one_realtime_websocket_across_turns():
    socket = FakeRealtimeSocket(
        [
            {"user": "先看交通。", "assistant": "P 更看重交通时间。", "audio": b"one"},
            {"user": "预算呢？", "assistant": "P 希望控制住宿预算。", "audio": b"two"},
        ]
    )
    connections = []

    async def connect(*args, **kwargs):
        connections.append((args, kwargs))
        return socket

    provider = OpenAIRealtimeSpeechProvider(
        "gpt-realtime-2.1",
        "test-key",
        connector=connect,
    )
    provider.begin_session("session-1", instructions="Authorized context once.")
    published = []

    async def publish(chunk):
        published.append(chunk)

    first = await provider.respond(
        "session-1", b"\x01\x00" * 8, speaker="teammate_1", on_audio=publish
    )
    second = await provider.respond(
        "session-1", b"\x02\x00" * 8, speaker="teammate_2", on_audio=publish
    )

    assert len(connections) == 1
    assert socket.response_count == 2
    assert published == [b"one", b"two"]
    assert first.response_id == "response-1"
    assert second.response_id == "response-2"
    assert provider.sessions["session-1"].history == [
        {"speaker": "teammate_1", "text": "先看交通。"},
        {"speaker": "proxy", "text": "P 更看重交通时间。"},
        {"speaker": "teammate_2", "text": "预算呢？"},
        {"speaker": "proxy", "text": "P 希望控制住宿预算。"},
    ]

    await provider.close_session("session-1")
    assert socket.closed is True


@pytest.mark.asyncio
async def test_duplicate_audio_is_suppressed_before_livekit_publish():
    socket = FakeRealtimeSocket(
        [
            {
                "user": "嗯。",
                "assistant": "根据授权材料，三个旅行选项包括附近城市和自然度假地。",
                "audio": b"must-not-play",
            }
        ]
    )

    async def connect(*_args, **_kwargs):
        return socket

    provider = OpenAIRealtimeSpeechProvider(
        "gpt-realtime-2.1",
        "test-key",
        connector=connect,
        audio_gate_ms=500,
    )
    provider.begin_session("session-1", instructions="Do not repeat.")
    published = []

    async def publish(chunk):
        published.append(chunk)

    result = await provider.respond(
        "session-1",
        b"\x01\x00" * 8,
        speaker="teammate_1",
        on_audio=publish,
        audio_gate=lambda text, _final: (
            "suppress" if "三个旅行选项" in text else "wait"
        ),
    )

    assert result.suppressed is True
    assert published == []
    assert any(row["type"] == "response.cancel" for row in socket.sent)
    truncate = next(
        row for row in socket.sent if row["type"] == "conversation.item.truncate"
    )
    assert truncate["audio_end_ms"] == 0


@pytest.mark.asyncio
async def test_interrupted_turn_is_drained_before_reusing_persistent_socket():
    socket = InterruptibleRealtimeSocket()

    async def connect(*_args, **_kwargs):
        return socket

    provider = OpenAIRealtimeSpeechProvider(
        "gpt-realtime-2.1", "test-key", connector=connect
    )
    provider.begin_session("session-1", instructions="Keep context.")

    async def publish(_chunk):
        pass

    first = asyncio.create_task(
        provider.respond(
            "session-1",
            b"\x01\x00" * 8,
            speaker="teammate_1",
            on_audio=publish,
        )
    )
    await socket.first_started.wait()
    while provider.sessions["session-1"].active_response_id is None:
        await asyncio.sleep(0)
    first.cancel()
    with pytest.raises(asyncio.CancelledError):
        await first

    published = []

    async def publish_second(chunk):
        published.append(chunk)

    result = await provider.respond(
        "session-1",
        b"\x02\x00" * 8,
        speaker="teammate_2",
        on_audio=publish_second,
        interrupted_proxy_turn=True,
    )

    assert result.response_id == "response-2"
    assert published == [b"new"]
    assert any(row["type"] == "response.cancel" for row in socket.sent)
    assert any(
        row["type"] == "conversation.item.truncate" for row in socket.sent
    )

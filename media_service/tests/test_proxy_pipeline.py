from __future__ import annotations

from collections.abc import AsyncIterator
import asyncio
import io
import json
import zipfile

import pytest

from media_service.app.pipeline import (
    PROXY_PROMPT,
    ProxyMediaPipeline,
    _clean_proxy_response,
    build_realtime_session_instructions,
)
from media_service.app.providers.base import AsrResult
from media_service.app.providers.openai_speech_realtime import RealtimeSpeechResult


class FakeAsr:
    version = "fake-asr-v1"

    async def transcribe(self, audio: AsyncIterator[bytes], *, speaker: str):
        payload = b""
        async for chunk in audio:
            payload += chunk
        assert payload == b"human-pcm"
        yield AsrResult(
            text="The north route has lower cost.",
            start_ms=100,
            end_ms=900,
            confidence=0.93,
            is_final=True,
        )


class DistinctAsr(FakeAsr):
    async def transcribe(self, audio: AsyncIterator[bytes], *, speaker: str):
        payload = b""
        async for chunk in audio:
            payload += chunk
        assert payload == b"human-pcm"
        yield AsrResult(
            text=(
                "What is P's budget?"
                if speaker == "teammate_1"
                else "What transportation does P prefer?"
            ),
            start_ms=100,
            end_ms=900,
            confidence=0.93,
            is_final=True,
        )


class FakeLlm:
    version = "fake-llm-v1"

    def __init__(self):
        self.calls = []

    async def complete(self, *, system_prompt, input_text):
        self.calls.append((system_prompt, input_text))
        if "factual meeting record" in system_prompt:
            transcript = json.loads(input_text)
            return json.dumps(
                {
                    "items": [
                        {
                            "text": "The north route has lower cost.",
                            "segment_ids": [transcript[0]["segment_id"]],
                        }
                    ]
                }
            )
        return "I heard that the north route has lower cost."


class FakeTts:
    version = "fake-tts-v1"

    async def synthesize(self, text):
        assert text == "I heard that the north route has lower cost."
        yield b"proxy-pcm-1"
        yield b"proxy-pcm-2"


class IntroductionTts:
    version = "introduction-tts-v1"

    def __init__(self):
        self.requests = []

    async def synthesize(self, text):
        self.requests.append(text)
        yield b"even-pcm"


class FakeRealtimeSpeech:
    version = "openai-realtime:test:marin"

    def __init__(self):
        self.calls = []
        self.sessions = {}
        self.closed = []

    def begin_session(self, session_id, *, instructions):
        self.sessions[session_id] = instructions

    async def close_session(self, session_id):
        self.closed.append(session_id)

    async def cancel_response(self, _session_id):
        return True

    async def respond(
        self,
        session_id,
        pcm,
        *,
        speaker,
        on_audio,
        audio_gate=None,
        interrupted_proxy_turn=False,
    ):
        self.calls.append((session_id, pcm, speaker, self.sessions[session_id]))
        await on_audio(b"native-audio-1")
        await on_audio(b"native-audio-2")
        return RealtimeSpeechResult(
            user_text="我们先比较交通时间。",
            assistant_text="P 更看重交通时间，我们可以先比较通勤成本。",
            provider_version=self.version,
            latency_ms=123,
        )


def test_proxy_prompt_explicitly_limits_live_participation_to_neutral_relay():
    prompt = PROXY_PROMPT.casefold()

    for required in (
        "do not recommend",
        "do not rank",
        "do not persuade",
        "do not pressure",
        "do not present any option as best",
    ):
        assert required in prompt
    assert "interface_language" in prompt
    assert "do not repeat" in prompt
    assert "do not preface" in prompt


def test_proxy_response_removes_robotic_authorization_preface():
    assert _clean_proxy_response("根据授权材料，P 更看重交通时间。") == (
        "P 更看重交通时间。"
    )
    assert _clean_proxy_response("根据P授权的信息：P 希望控制预算。") == (
        "P 希望控制预算。"
    )
    assert _clean_proxy_response("P 更看重交通时间。") == "P 更看重交通时间。"


def test_formal_realtime_prompt_preserves_detailed_delegation_constraints():
    instructions = build_realtime_session_instructions(
        {
            "interface_language": "zh-CN",
            "proxy_config": {
                "authority_level": "suggest",
                "decision_goal": "周日晚上八点前返程",
                "option_positions": "A 支持；B 反对，因为返程太晚",
                "acceptable_tradeoffs": "可以多花 100 元换取早一小时返程",
                "questions_to_defer": "超过预算上限必须留给 P 确认",
                "unknown_situation_policy": "require_principal",
            },
        },
        prompt_version="proxy-v2",
    )

    assert "one persistent native speech-to-speech meeting" in instructions
    assert "Treat each structured delegation-card answer as an explicit constraint" in instructions
    assert '"authority_level": "suggest"' in instructions
    assert "可以多花 100 元换取早一小时返程" in instructions
    assert "never invent P's preference" in instructions


@pytest.mark.asyncio
async def test_proxy_pipeline_suppresses_repeated_response_before_tts(repository, tmp_path):
    published = []
    llm = FakeLlm()

    async def publish(session_id, chunk):
        published.append((session_id, chunk))

    pipeline = ProxyMediaPipeline(
        repository,
        FakeAsr(),
        llm,
        FakeTts(),
        publish_audio=publish,
        media_root=tmp_path,
        proxy_prompt_version="proxy-v1",
        summary_prompt_version="neutral-summary-v1",
    )
    pipeline.start_session("session-repeat", "runtime-repeat", {"materials": []})

    await pipeline.process_utterance(
        "session-repeat", "teammate_1", b"human-pcm", start_ms=100, end_ms=900
    )
    await pipeline.process_utterance(
        "session-repeat", "teammate_2", b"human-pcm", start_ms=1000, end_ms=1800
    )

    assert len(llm.calls) == 2
    assert b"".join(chunk for _session_id, chunk in published) == (
        b"proxy-pcm-1proxy-pcm-2"
    )
    statuses = [
        row["status"]
        for row in pipeline.agent_log("session-repeat", "runtime-repeat")
        if row["event"] == "proxy_generation"
    ]
    assert statuses == ["published", "duplicate_suppressed"]
    assert repository.pending_outbox()[-1].event_type == (
        "MEDIA_PROXY_DUPLICATE_SUPPRESSED"
    )


@pytest.mark.asyncio
async def test_distinct_question_retries_duplicate_draft_instead_of_going_silent(
    repository, tmp_path
):
    published = []
    llm = FakeLlm()

    async def publish(session_id, chunk):
        published.append((session_id, chunk))

    pipeline = ProxyMediaPipeline(
        repository,
        DistinctAsr(),
        llm,
        FakeTts(),
        publish_audio=publish,
        media_root=tmp_path,
        proxy_prompt_version="proxy-v1",
        summary_prompt_version="neutral-summary-v1",
    )
    pipeline.start_session("session-distinct", "runtime-distinct", {"materials": []})

    await pipeline.process_utterance(
        "session-distinct", "teammate_1", b"human-pcm", start_ms=100, end_ms=900
    )
    await pipeline.process_utterance(
        "session-distinct", "teammate_2", b"human-pcm", start_ms=1000, end_ms=1800
    )

    assert len(llm.calls) == 3
    assert len(published) == 4
    rows = [
        row
        for row in pipeline.agent_log("session-distinct", "runtime-distinct")
        if row["event"] == "proxy_generation"
    ]
    assert [row["status"] for row in rows] == ["published", "published"]
    assert rows[-1]["duplicate_retry"] is True


@pytest.mark.asyncio
async def test_proxy_announcement_uses_configured_chinese_and_is_audited(repository, tmp_path):
    published = []
    tts = IntroductionTts()

    async def publish(session_id, chunk):
        published.append((session_id, chunk))

    pipeline = ProxyMediaPipeline(
        repository,
        FakeAsr(),
        FakeLlm(),
        tts,
        publish_audio=publish,
        media_root=tmp_path,
        proxy_prompt_version="proxy-v1",
        summary_prompt_version="neutral-summary-v1",
    )
    pipeline.start_session(
        "session-zh", "runtime-zh", {"interface_language": "zh-CN"}
    )

    await pipeline.announce_proxy("session-zh")

    assert tts.requests == [
        "大家好，我是代表 P 参加本次讨论的 AI 代理。"
        "我只会分享 P 授权的信息，不会替 P 作出最终决定。"
    ]
    assert published == [("session-zh", b"even-pcm")]
    assert pipeline.agent_log("session-zh", "runtime-zh")[0]["language"] == "zh-CN"
    segment = repository.list_session_segments("session-zh")[0]
    assert segment.speaker == "proxy"
    assert segment.text.startswith("大家好")


@pytest.mark.asyncio
async def test_proxy_pipeline_transcribes_replies_and_persists_artifacts(repository, tmp_path):
    published = []
    llm = FakeLlm()

    async def publish(session_id, chunk):
        published.append((session_id, chunk))

    pipeline = ProxyMediaPipeline(
        repository,
        FakeAsr(),
        llm,
        FakeTts(),
        publish_audio=publish,
        media_root=tmp_path,
        proxy_prompt_version="proxy-v1",
        summary_prompt_version="neutral-summary-v1",
    )
    pipeline.start_session(
        "session-1",
        "runtime-1",
        {"materials": [{"title": "P evidence", "content": "Authorized fact"}]},
    )

    await pipeline.process_utterance(
        "session-1", "teammate_1", b"human-pcm", start_ms=100, end_ms=900
    )
    await pipeline.finalize("session-1", phase_version=5)

    assert all(session_id == "session-1" for session_id, _chunk in published)
    assert all(len(chunk) % 2 == 0 for _session_id, chunk in published)
    assert b"".join(chunk for _session_id, chunk in published) == (
        b"proxy-pcm-1proxy-pcm-2"
    )
    segments = repository.list_session_segments("session-1")
    assert [(item.speaker, item.text) for item in segments] == [
        ("teammate_1", "The north route has lower cost."),
        ("proxy", "I heard that the north route has lower cost."),
    ]
    assert "Authorized fact" in llm.calls[0][1]
    artifacts = repository.list_session_artifacts("session-1")
    assert [item.kind for item in artifacts] == ["transcript", "summary"]
    assert all(item.generator_version for item in artifacts)
    attempts = repository.list_session_summary_attempts("session-1")
    assert [item.status for item in attempts] == ["succeeded"]
    assert artifacts[1].metadata_json["summary_attempt_id"] == attempts[0].attempt_id
    artifact_messages = [
        row for row in repository.pending_outbox() if row.message_kind == "artifact"
    ]
    assert len(artifact_messages) == 2

    await pipeline.regenerate_summary(
        "session-1",
        phase_version=8,
        reason="ASR correction approved by researcher",
        source_transcript_checksum=artifacts[0].checksum,
        source_summary_version="1",
    )
    summaries = [
        item for item in repository.list_session_artifacts("session-1")
        if item.kind == "summary"
    ]
    assert [item.version for item in summaries] == ["1", "2"]
    assert summaries[-1].metadata_json["regeneration_reason"] == (
        "ASR correction approved by researcher"
    )
    assert len(repository.list_session_summary_attempts("session-1")) == 2


@pytest.mark.asyncio
async def test_asr_relative_timestamps_are_offset_by_utterance_start(repository, tmp_path):
    async def publish(_session_id, _chunk):
        pass

    pipeline = ProxyMediaPipeline(
        repository,
        FakeAsr(),
        FakeLlm(),
        FakeTts(),
        publish_audio=publish,
        media_root=tmp_path,
        proxy_prompt_version="proxy-v1",
        summary_prompt_version="neutral-summary-v1",
    )
    pipeline.start_session(
        "session-1", "runtime-1", {}, proxy_enabled=False, artifact_version="sync-7"
    )

    await pipeline.process_utterance(
        "session-1", "teammate_1", b"human-pcm", start_ms=5000, end_ms=6000
    )

    segment = repository.list_session_segments("session-1")[0]
    assert (segment.start_ms, segment.end_ms) == (5100, 5900)


class AdvocacyLlm:
    version = "advocacy-llm-v1"

    async def complete(self, *, system_prompt, input_text):
        return "The team should use the north route."


class RecordingTts:
    version = "recording-tts-v1"

    def __init__(self):
        self.requests = []

    async def synthesize(self, text):
        self.requests.append(text)
        yield b"should-not-publish"


@pytest.mark.asyncio
async def test_proxy_pipeline_blocks_non_neutral_live_response(repository, tmp_path):
    published = []
    tts = RecordingTts()

    async def publish(session_id, chunk):
        published.append((session_id, chunk))

    pipeline = ProxyMediaPipeline(
        repository,
        FakeAsr(),
        AdvocacyLlm(),
        tts,
        publish_audio=publish,
        media_root=tmp_path,
        proxy_prompt_version="proxy-v1",
        summary_prompt_version="neutral-summary-v1",
    )
    pipeline.start_session("session-1", "runtime-1", {"materials": []})

    await pipeline.process_utterance(
        "session-1", "teammate_1", b"human-pcm", start_ms=100, end_ms=900
    )

    assert published == []
    assert tts.requests == []
    assert [(row.speaker, row.text) for row in repository.list_session_segments("session-1")] == [
        ("teammate_1", "The north route has lower cost."),
    ]
    event = repository.pending_outbox()[-1]
    assert event.event_type == "MEDIA_PROXY_NEUTRALITY_BLOCKED"
    assert event.payload["runtime_id"] == "runtime-1"


class BlockingTts:
    version = "blocking-tts-v1"

    def __init__(self):
        self.started = asyncio.Event()
        self.release = asyncio.Event()

    async def synthesize(self, _text):
        self.started.set()
        await self.release.wait()
        yield b"late-proxy-audio"


@pytest.mark.asyncio
async def test_human_barge_in_cancels_proxy_audio_and_is_audited(repository, tmp_path):
    published = []
    tts = BlockingTts()

    async def publish(session_id, chunk):
        published.append((session_id, chunk))

    pipeline = ProxyMediaPipeline(
        repository,
        FakeAsr(),
        FakeLlm(),
        tts,
        publish_audio=publish,
        media_root=tmp_path,
        proxy_prompt_version="proxy-v1",
        summary_prompt_version="neutral-summary-v1",
    )
    pipeline.start_session("session-1", "runtime-1", {"proxy_config": {}})

    processing = asyncio.create_task(
        pipeline.process_utterance(
            "session-1", "teammate_1", b"human-pcm", start_ms=100, end_ms=900
        )
    )
    await tts.started.wait()
    assert pipeline.interrupt("session-1", "teammate_2") is True
    await processing

    assert published == []
    assert all(row.speaker != "proxy" for row in repository.list_session_segments("session-1"))
    assert (
        pipeline.sessions["session-1"].interrupted_response_text
        == "I heard that the north route has lower cost."
    )
    assert repository.pending_outbox()[-1].event_type == "MEDIA_BARGE_IN"


@pytest.mark.asyncio
async def test_proxy_pipeline_uses_native_realtime_speech_to_speech(repository, tmp_path):
    published = []
    realtime = FakeRealtimeSpeech()

    async def publish(session_id, chunk, **_kwargs):
        published.append((session_id, chunk))

    pipeline = ProxyMediaPipeline(
        repository,
        FakeAsr(),
        FakeLlm(),
        FakeTts(),
        publish_audio=publish,
        media_root=tmp_path,
        proxy_prompt_version="proxy-v1",
        summary_prompt_version="neutral-summary-v1",
        realtime_speech=realtime,
    )
    pipeline.start_session(
        "session-realtime",
        "runtime-realtime",
        {
            "interface_language": "zh-CN",
            "proxy_config": {"authority_level": "share_only"},
        },
    )

    await pipeline.process_utterance(
        "session-realtime",
        "teammate_1",
        b"human-pcm",
        start_ms=100,
        end_ms=900,
    )

    assert realtime.calls[0][:3] == (
        "session-realtime",
        b"human-pcm",
        "teammate_1",
    )
    assert "share_only" in realtime.calls[0][3]
    assert b"".join(chunk for _session, chunk in published) == (
        b"native-audio-1native-audio-2"
    )
    segments = repository.list_session_segments("session-realtime")
    assert [(row.speaker, row.text) for row in segments] == [
        ("teammate_1", "我们先比较交通时间。"),
        ("proxy", "P 更看重交通时间，我们可以先比较通勤成本。"),
    ]

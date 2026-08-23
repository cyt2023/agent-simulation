from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
import hashlib
import inspect
import json
from pathlib import Path
from typing import Any
import uuid
import wave

from .audio import PcmWaveRecorder
from .pipeline import ProxyMediaPipeline
from .room_policy import stable_room_name
from .timeline import RoomClock, recording_track_manifest
from .voice_activity import VoiceActivityBuffer


@dataclass
class RouterSession:
    runtime_id: str
    artifact_version: str
    room_name: str
    room_clock: RoomClock
    accepting_input: bool = True
    pipeline_failed: bool = False


class AudioPipelineRouter:
    def __init__(
        self,
        pipeline: ProxyMediaPipeline,
        media_root: str | Path,
        *,
        publish_audio: Callable[[str, bytes], Awaitable[None]] | None = None,
        begin_proxy_audio: Callable[[str, str], Any] | None = None,
        interrupt_proxy_audio: Callable[[str], Awaitable[Any]] | None = None,
        vad_threshold: int = 350,
        vad_min_speech_ms: int = 250,
        vad_end_silence_ms: int = 600,
        barge_in_min_speech_ms: int = 450,
    ):
        self.pipeline = pipeline
        self.media_root = Path(media_root)
        self.publish_audio = publish_audio
        self.begin_proxy_audio_callback = begin_proxy_audio
        self.interrupt_proxy_audio_callback = interrupt_proxy_audio
        self.vad_threshold = vad_threshold
        self.vad_min_speech_ms = vad_min_speech_ms
        self.vad_end_silence_ms = vad_end_silence_ms
        self.barge_in_min_speech_ms = barge_in_min_speech_ms
        self._publish_accepts_generation = _accepts_keyword(
            publish_audio, "generation"
        )
        self.sessions: dict[str, RouterSession] = {}
        self.detectors: dict[tuple[str, str, str], VoiceActivityBuffer] = {}
        self.barge_in_started: set[tuple[str, str, str]] = set()
        self.recorders: dict[tuple[str, str, str], PcmWaveRecorder] = {}
        self.recording_track_starts: dict[tuple[str, str, str], int] = {}
        self.tasks: dict[str, set[asyncio.Task]] = {}

    async def start_session(
        self,
        session_id: str,
        runtime_id: str,
        context: dict,
        *,
        proxy_enabled: bool,
        artifact_version: str,
    ) -> None:
        self.pipeline.start_session(
            session_id,
            runtime_id,
            context,
            proxy_enabled=proxy_enabled,
            artifact_version=artifact_version,
        )
        room_name, room_clock = _resolve_room_timeline(
            self.pipeline, session_id, runtime_id
        )
        self.sessions.setdefault(
            session_id,
            RouterSession(
                runtime_id=runtime_id,
                artifact_version=artifact_version,
                room_name=room_name,
                room_clock=room_clock,
            ),
        )
        self.tasks.setdefault(session_id, set())

    async def announce_proxy(self, session_id: str) -> None:
        await self.pipeline.announce_proxy(session_id)

    def _recorder(
        self, session_id: str, speaker: str, *, sample_rate: int
    ) -> PcmWaveRecorder:
        state = self.sessions[session_id]
        key = (session_id, state.runtime_id, speaker)
        recorder = self.recorders.get(key)
        if not recorder:
            recorder = PcmWaveRecorder(
                self.media_root
                / session_id
                / f"{state.runtime_id}-{speaker}.wav",
                sample_rate=sample_rate,
            )
            self.recorders[key] = recorder
            room_start_ms = state.room_clock.now_room_ms()
            self.recording_track_starts[key] = room_start_ms
            self.pipeline.repository.recording_track_started(
                track_id=recorder.path.name,
                session_id=session_id,
                runtime_id=state.runtime_id,
                participant_id=speaker,
                role=speaker,
                room_name=state.room_name,
                clock_id=state.room_clock.clock_id,
                room_start_ms=room_start_ms,
                started_at=state.room_clock.to_utc(room_start_ms),
                codec="pcm_s16le",
                sample_rate_hz=sample_rate,
                content_type="audio/wav",
                consent_scope="study1_audio_recording_and_research_export",
            )
        return recorder

    async def handle_frame(self, session_id: str, speaker: str, frame) -> None:
        state = self.sessions.get(session_id)
        if (
            not state
            or not state.accepting_input
            or speaker not in ("principal", "teammate_1", "teammate_2")
        ):
            return
        pcm = bytes(frame.data)
        self._recorder(
            session_id, speaker, sample_rate=frame.sample_rate
        ).write(pcm)
        # Continue recording after a provider failure, but fail closed for Proxy
        # generation. This prevents a silent fallback to the legacy model chain.
        if state.pipeline_failed:
            return
        key = (session_id, state.runtime_id, speaker)
        detector = self.detectors.setdefault(
            key,
            VoiceActivityBuffer(
                sample_rate=frame.sample_rate,
                threshold=self.vad_threshold,
                min_speech_ms=self.vad_min_speech_ms,
                end_silence_ms=self.vad_end_silence_ms,
            ),
        )
        utterances = detector.feed(pcm)
        # Do not cancel Proxy speech on a single loud frame: laptop fan noise,
        # key clicks, and echo were previously interpreted as interruptions.
        # Require a deliberate sustained utterance before barge-in. This remains
        # separate from utterance VAD so short replies can still be transcribed
        # without clicks, bumps, breaths, or brief echo cancelling Proxy audio.
        if (
            detector.speech_ms >= self.barge_in_min_speech_ms
            and key not in self.barge_in_started
        ):
            self.barge_in_started.add(key)
            interrupt = getattr(self.pipeline, "interrupt", None)
            if interrupt:
                interrupted = interrupt(session_id, speaker)
                if interrupted:
                    await self.interrupt_proxy_audio(session_id)
        for utterance in utterances:
            self.barge_in_started.discard(key)
            task = asyncio.create_task(
                self.pipeline.process_utterance(
                    session_id,
                    speaker,
                    utterance.pcm_s16le,
                    start_ms=utterance.start_ms,
                    end_ms=utterance.end_ms,
                )
            )
            self.tasks[session_id].add(task)
            task.add_done_callback(
                lambda completed, current_session=session_id: self._task_completed(
                    current_session, completed
                )
            )
        if detector.start_ms is None:
            self.barge_in_started.discard(key)

    def begin_proxy_playback(self, session_id: str, turn_id: str):
        if not self.begin_proxy_audio_callback:
            return None
        return self.begin_proxy_audio_callback(session_id, turn_id)

    async def interrupt_proxy_audio(self, session_id: str):
        if not self.interrupt_proxy_audio_callback:
            return False
        return await _maybe_await(self.interrupt_proxy_audio_callback(session_id))

    def _task_completed(self, session_id: str, task: asyncio.Task) -> None:
        self.tasks.get(session_id, set()).discard(task)
        if task.cancelled():
            return
        error = task.exception()
        if error is None:
            return
        state = self.sessions.get(session_id)
        if not state or state.pipeline_failed:
            return
        state.pipeline_failed = True
        runtime = self.pipeline.repository.active_runtime(session_id)
        self.pipeline.repository.enqueue_event(
            session_id,
            runtime.phase_version if runtime else 0,
            "MEDIA_ERROR",
            {
                "error_code": "OPENAI_REALTIME_SESSION_FAILED",
                "runtime_id": state.runtime_id,
                "error_type": type(error).__name__,
                "message": str(error),
                "fallback": "disabled",
            },
        )
        if self.interrupt_proxy_audio_callback:
            asyncio.create_task(self.interrupt_proxy_audio(session_id))

    async def publish_proxy_audio(
        self, session_id: str, pcm_s16le: bytes, *, generation=None
    ) -> bool:
        if session_id not in self.sessions:
            return False
        if self.publish_audio:
            if generation is not None and self._publish_accepts_generation:
                published = await self.publish_audio(
                    session_id, pcm_s16le, generation=generation
                )
            else:
                published = await self.publish_audio(session_id, pcm_s16le)
            if published is False:
                return False
        self._recorder(session_id, "proxy", sample_rate=24000).write(pcm_s16le)
        return True

    async def finalize(self, session_id: str, phase_version: int) -> None:
        state = self.sessions.get(session_id)
        if not state:
            return
        state.accepting_input = False
        first_error: BaseException | None = None
        recording_rows: list[dict] = []

        def remember(error: BaseException) -> None:
            nonlocal first_error
            if first_error is None:
                first_error = error

        try:
            for (current_session, runtime_id, speaker), detector in list(
                self.detectors.items()
            ):
                if current_session != session_id or runtime_id != state.runtime_id:
                    continue
                try:
                    for utterance in detector.flush():
                        task = asyncio.create_task(
                            self.pipeline.process_utterance(
                                session_id,
                                speaker,
                                utterance.pcm_s16le,
                                start_ms=utterance.start_ms,
                                end_ms=utterance.end_ms,
                            )
                        )
                        self.tasks.setdefault(session_id, set()).add(task)
                except BaseException as error:
                    remember(error)
                finally:
                    self.detectors.pop((current_session, runtime_id, speaker), None)

            pending = list(self.tasks.pop(session_id, set()))
            if pending:
                try:
                    results = await asyncio.gather(*pending, return_exceptions=True)
                    for result in results:
                        if isinstance(result, BaseException):
                            remember(result)
                except BaseException as error:
                    remember(error)

            try:
                recording_rows = self._close_recorders(
                    session_id, state.runtime_id
                )
            except BaseException as error:
                remember(error)

            try:
                await self._recover_missing_human_transcripts(
                    session_id, state.runtime_id, recording_rows
                )
            except BaseException as error:
                remember(error)

            try:
                await self.pipeline.finalize(session_id, phase_version)
            except BaseException as error:
                remember(error)

            try:
                self._create_manifests(
                    session_id, phase_version, state, recording_rows
                )
            except BaseException as error:
                remember(error)
        finally:
            self.sessions.pop(session_id, None)
            self.tasks.pop(session_id, None)
            for key in [key for key in self.detectors if key[0] == session_id]:
                self.detectors.pop(key, None)
            for key, recorder in list(self.recorders.items()):
                if key[0] != session_id:
                    continue
                self.recorders.pop(key, None)
                self.recording_track_starts.pop(key, None)
                try:
                    recorder.close()
                except BaseException as error:
                    remember(error)
            try:
                self.pipeline.cancel_session(session_id)
            except BaseException as error:
                remember(error)

        if first_error is not None:
            raise first_error

    async def _recover_missing_human_transcripts(
        self, session_id: str, runtime_id: str, recordings: list[dict]
    ) -> None:
        """Transcribe complete human tracks when realtime VAD produced no segments.

        This is deliberately a finalize-time fallback: it preserves the low-latency VAD
        path, but prevents quiet microphones or a missing silence tail from producing an
        empty transcript. Fallback transcription never generates a late Proxy response.
        """
        existing_speakers = {
            row.speaker
            for row in self.pipeline.repository.list_session_segments(session_id)
            if row.runtime_id == runtime_id and row.is_final and row.text.strip()
        }
        for recording in recordings:
            speaker = str(recording.get("role") or "")
            if (
                speaker not in ("principal", "teammate_1", "teammate_2")
                or speaker in existing_speakers
            ):
                continue
            storage_uri = str(recording.get("storage_uri") or "")
            path = (self.media_root / storage_uri).resolve()
            if not storage_uri or self.media_root.resolve() not in path.parents:
                continue
            for pcm, start_ms, end_ms in _wave_chunks(path):
                await self.pipeline.process_utterance(
                    session_id,
                    speaker,
                    pcm,
                    start_ms=int(recording.get("room_start_ms") or 0) + start_ms,
                    end_ms=int(recording.get("room_start_ms") or 0) + end_ms,
                    generate_proxy=False,
                )

    async def cancel(self, session_id: str) -> None:
        state = self.sessions.pop(session_id, None)
        if not state:
            return
        state.accepting_input = False
        tasks = list(self.tasks.pop(session_id, set()))
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        for key in [key for key in self.detectors if key[0] == session_id]:
            self.detectors.pop(key, None)
        self._close_recorders(session_id, state.runtime_id)
        self.pipeline.cancel_session(session_id)

    def _close_recorders(self, session_id: str, runtime_id: str) -> list[dict]:
        rows: list[dict] = []
        first_error: BaseException | None = None
        state = self.sessions.get(session_id)
        for key, recorder in list(self.recorders.items()):
            if key[:2] != (session_id, runtime_id):
                continue
            self.recorders.pop(key, None)
            try:
                recorder.close()
                payload = recorder.path.read_bytes()
                duration_ms = _wave_duration_ms(recorder.path)
                room_start_ms = self.recording_track_starts.pop(key, 0)
                room_end_ms = room_start_ms + duration_ms
                clock = state.room_clock if state else RoomClock.start(session_id)
                track = self.pipeline.repository.recording_track_finished(
                    recorder.path.name,
                    room_end_ms=room_end_ms,
                    ended_at=clock.to_utc(room_end_ms),
                    checksum=hashlib.sha256(payload).hexdigest(),
                    storage_uri=f"{session_id}/{recorder.path.name}",
                    size_bytes=len(payload),
                    duration_ms=duration_ms,
                )
                rows.append(recording_track_manifest(track))
            except BaseException as error:
                if first_error is None:
                    first_error = error
        if first_error is not None:
            raise first_error
        return sorted(rows, key=lambda row: row["role"])

    def _create_manifests(
        self,
        session_id: str,
        phase_version: int,
        state: RouterSession,
        recordings: list[dict],
    ) -> None:
        agent_log = [
            {
                "segment_id": row.segment_id,
                "start_ms": row.start_ms,
                "end_ms": row.end_ms,
                "text": row.text,
                "provider_version": row.provider_version,
            }
            for row in self.pipeline.repository.list_session_segments(session_id)
            if row.runtime_id == state.runtime_id and row.speaker == "proxy"
        ]
        pipeline_log = getattr(self.pipeline, "agent_log", None)
        if pipeline_log:
            agent_log.extend(pipeline_log(session_id, state.runtime_id))
        for kind, value in (
            ("recording_manifest", recordings),
            ("agent_log_manifest", agent_log),
        ):
            content = json.dumps(value, ensure_ascii=False, sort_keys=True)
            self.pipeline.repository.create_artifact_and_enqueue(
                phase_version=phase_version,
                artifact_id=str(uuid.uuid4()),
                session_id=session_id,
                kind=kind,
                version=state.artifact_version,
                content=content,
                storage_uri=None,
                checksum=hashlib.sha256(content.encode("utf-8")).hexdigest(),
                generator_version="study1-media-runtime-v1",
                metadata={"runtime_id": state.runtime_id},
            )
    async def regenerate_summary(
        self, session_id: str, phase_version: int, payload: dict
    ) -> None:
        await self.pipeline.regenerate_summary(
            session_id,
            phase_version=phase_version,
            reason=str(payload["reason"]),
            source_transcript_checksum=str(payload["source_transcript_checksum"]),
            source_summary_version=str(payload["source_summary_version"]),
        )


def _wave_duration_ms(path: Path) -> int:
    with wave.open(str(path), "rb") as stream:
        frame_rate = stream.getframerate()
        return round(stream.getnframes() * 1000 / frame_rate) if frame_rate else 0


def _wave_chunks(path: Path, *, max_chunk_ms: int = 240_000):
    """Yield bounded mono PCM chunks so fallback ASR stays below provider limits."""
    with wave.open(str(path), "rb") as stream:
        if stream.getnchannels() != 1 or stream.getsampwidth() != 2:
            return
        frame_rate = stream.getframerate()
        if frame_rate <= 0:
            return
        frames_per_chunk = max(1, frame_rate * max_chunk_ms // 1000)
        start_frame = 0
        while True:
            pcm = stream.readframes(frames_per_chunk)
            if not pcm:
                return
            frame_count = len(pcm) // 2
            start_ms = round(start_frame * 1000 / frame_rate)
            end_ms = max(start_ms + 1, round((start_frame + frame_count) * 1000 / frame_rate))
            yield pcm, start_ms, end_ms
            start_frame += frame_count


def _resolve_room_timeline(pipeline, session_id: str, runtime_id: str):
    repository = pipeline.repository
    runtime = repository.active_runtime(session_id)
    room_name = runtime.room_name if runtime else stable_room_name(session_id)
    clock_payload = None
    if runtime and runtime.runtime_id == runtime_id:
        clock_payload = (runtime.runtime_config or {}).get("room_clock")
    if clock_payload:
        return room_name, RoomClock.from_snapshot(clock_payload)
    clock = RoomClock.start(session_id)
    if runtime and runtime.runtime_id == runtime_id:
        repository.patch_runtime_config(runtime_id, {"room_clock": clock.snapshot()})
    return room_name, clock


def _accepts_keyword(callback, keyword: str) -> bool:
    if not callback:
        return False
    try:
        signature = inspect.signature(callback)
    except (TypeError, ValueError):
        return False
    return any(
        parameter.kind is inspect.Parameter.VAR_KEYWORD
        or parameter.name == keyword
        for parameter in signature.parameters.values()
    )


async def _maybe_await(result):
    if inspect.isawaitable(result):
        return await result
    return result

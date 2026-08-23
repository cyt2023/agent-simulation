# Study 1 Media Service (B)

This service owns audio meeting infrastructure only: LiveKit rooms, microphone
audio, per-track recording, one persistent server-side OpenAI Realtime Proxy,
transcript and neutral-summary artifacts, callbacks, and media export.
It does not own Session roles, experiment phases, voting, questionnaires, or
the primary Study 1 database.

## Local stack

Set unique values in `.env` for `STUDY1_INTERNAL_API_KEY`,
`A_TO_B_SERVICE_TOKEN`, `MEDIA_DATABASE_PASSWORD`, `LIVEKIT_API_KEY`, and
`LIVEKIT_API_SECRET`, then run:

The two service tokens and `LIVEKIT_API_SECRET` must each be at least 32
characters. Placeholder values are rejected at startup, and Compose has no
fallback media credentials.

```powershell
docker compose up --build postgres livekit media-service backend frontend
```

If the PostgreSQL volume predates B, the init script will not run again. Create
the `study1_media` role/schema manually or recreate only the local development
volume when its contents are disposable.

Use `MEDIA_PROVIDER=mock` only for deterministic local integration tests. A
frozen formal release requires `MEDIA_PROVIDER=openai`, `OPENAI_API_KEY`, and
`OPENAI_REALTIME_ENABLED=true`; it refuses to start with Mock, Azure, a missing
key, or the legacy ASR/LLM/TTS Proxy chain. For Azure development set
`MEDIA_PROVIDER=azure`, `AZURE_OPENAI_ENDPOINT`, `AZURE_OPENAI_API_KEY`, and the
deployment environment variables in `.env.example`.

Formal Realtime defaults:

```dotenv
MEDIA_PROVIDER=openai
OPENAI_REALTIME_ENABLED=true
OPENAI_REALTIME_MODEL=gpt-realtime-2.1
OPENAI_REALTIME_VOICE=marin
OPENAI_REALTIME_TRANSCRIPTION_MODEL=gpt-4o-transcribe
OPENAI_ASR_LANGUAGE=zh
FORMAL_VAD_THRESHOLD=350
FORMAL_VAD_MIN_SPEECH_MS=250
FORMAL_VAD_END_SILENCE_MS=600
FORMAL_BARGE_IN_MIN_SPEECH_MS=450
```

The Proxy keeps one server-to-server WebSocket for the full meeting. Application
VAD commits each utterance, barge-in cancels and truncates active output, and a
short audio gate suppresses exact or near-duplicate answers before playback.
The local harness in `media_service/dev_realtime_harness.py` uses the same prompt
builder and provider for microphone preflight without PostgreSQL or LiveKit.

See the root README section **从 GitHub 部署当前正式 Realtime 版本** for the
fast-forward update, required release identity, Compose commands, and post-deploy
smoke checks.

## Production RTC

`LIVEKIT_PUBLIC_URL` must be a browser-reachable `wss://` endpoint. Terminate
TLS at a reverse proxy/load balancer and configure LiveKit's advertised IP plus
TURN for networks that cannot reach the UDP range. Do not expose B's port 8000;
only A and B share the service token. B's PostgreSQL user must retain access to
`study1_media` only and must not gain access to `humanagent_collab`.

The Sync room includes a hidden subscribe-only B recorder. It receives
P/T1/T2 microphone tracks for per-runtime WAV recording and ASR but cannot
publish media. Neutral summaries are rendered with transcript segment
citations; invalid or persuasive output is retried once under the same frozen
conditions and then fails closed.

## Verification

```powershell
python -m pytest -p no:cacheprovider media_service\tests -q
$env:PYTHONPATH=(Resolve-Path 'backend').Path
python -m pytest -p no:cacheprovider backend\tests\study1 -q
npm --prefix frontend test -- --run
npm --prefix frontend run build
docker compose config --quiet
```

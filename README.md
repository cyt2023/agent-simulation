# CollabSync · Study 1

CollabSync is a research platform for studying how people delegate participation in a team discussion to a voice-based LLM proxy and rejoin the team after an explicit handoff. Study 1 uses a Hidden Profile task, in which three participants receive different private materials about the same decision. The platform records the discussion, captures individual judgments and decisions across phases, and exports the study data for analysis.

## Quick start

Install Docker with Docker Compose v2 and use a browser with microphone access. Run the following commands from the repository root.

```bash
git clone https://github.com/cyt2023/agent-simulation.git
cd agent-simulation
cp .env.example .env
```

On Windows PowerShell, use `Copy-Item .env.example .env` for the last command.

Set the following values in `.env`. Keep `MEDIA_PROVIDER=mock` and leave the release ID and checksum empty for the local walkthrough. In this mode, LiveKit still carries and records meeting audio, while the media service uses a deterministic mock provider. You can try the workflow without an external model API key.

| Variable | Local setup |
| --- | --- |
| `FLASK_SECRET_KEY` | Generate a long random signing secret. |
| `STUDY1_RESEARCHER_KEY` | Choose a secret to sign in to the researcher console. |
| `STUDY1_INTERNAL_API_KEY` | Generate a random secret of at least 32 characters for media callbacks. |
| `A_TO_B_SERVICE_TOKEN` | Generate a different random secret of at least 32 characters for requests to the media service. |
| `POSTGRES_PASSWORD` | Set a password for the bundled PostgreSQL instance. |
| `MEDIA_DATABASE_PASSWORD` | Set a separate password for the media database role. A random hex string works in the Compose database URL. |
| `LIVEKIT_API_KEY` | Set a non-placeholder LiveKit API key. |
| `LIVEKIT_API_SECRET` | Generate a random secret of at least 32 characters. |

```bash
docker compose config --quiet
docker compose up --build -d
docker compose ps
```

Open the [researcher console](http://localhost:8080/researcher/study1) and sign in with `STUDY1_RESEARCHER_KEY`. Create a test session with sample materials and copy the three role-specific invitation links when they appear. Open each invitation in a separate browser tab, profile, or device to keep the participant sessions separate. Once everyone has completed setup, select **Start** in the researcher console.

Use `docker compose logs --tail=100 postgres livekit media-service backend frontend` to inspect startup and `docker compose down` to stop the stack. The named database and media volumes persist after shutdown.

## Study workflow

| Role | Responsibilities |
| --- | --- |
| Principal (P) | Reads private materials, sets the proxy's mandate, explicitly authorizes materials, reviews the delegated discussion, and rejoins the team after handoff. |
| Teammates (T1 and T2) | Read their own private materials, discuss the task with the proxy, submit tentative decisions, and continue the discussion with P. |
| Proxy (X) | Represents P's authorized position in the proxy meeting. Its mandate governs which materials it can use and which questions it must defer to P. Voting and phase control belong to human roles. |
| Researcher | Creates sessions, assigns materials, controls phases and meetings, monitors their status, records incidents, and exports data. |

1. **Prepare the session.** The researcher assigns private materials to P, T1, and T2 and distributes one-time invitations. Participants complete setup, read their role-specific materials, and submit individual judgments and confidence ratings.
2. **Delegate the discussion.** P configures and authorizes X, then waits in isolation from the proxy room. T1 and T2 discuss the task with X and submit their tentative decisions.
3. **Review and measure comprehension.** P reports delegation expectations before review opens. P reads a neutral summary, can expand the timestamped transcript, and completes a comprehension measure. The platform records review activity and can enforce a minimum reading time.
4. **Hand off to the principal.** The researcher initiates handoff. Once X has stopped and the required device checks pass, P, T1, and T2 discuss the task in the sync meeting.
5. **Complete and export.** Participants submit final decisions, a follow-up collaboration task, and individual surveys. The researcher downloads the session export.

The researcher starts each session and explicitly advances phases. The server checks prerequisites such as submissions, summary availability, and handoff completion. Media events update status and satisfy prerequisites for the next researcher action. See the [researcher SOP](docs/study1-researcher-sop.md) for phase-by-phase operation and incident handling.

## Architecture

```mermaid
flowchart LR
    UI["Vue browser client"] -->|"REST and Socket.IO"| A["A · Flask study platform"]
    UI <-->|"Meeting audio"| LK["LiveKit"]
    A -->|"Media commands and access requests"| B["B · FastAPI media service"]
    B -->|"Artifact and status callbacks"| A
    B <-->|"Proxy and recording audio"| LK
    A --> ADB[("PostgreSQL · humanagent_collab")]
    B --> BDB[("PostgreSQL · study1_media")]
    B <-->|"Persistent Realtime session in formal mode"| OAI["OpenAI Realtime"]
```

- **Study platform (A)** owns session state, roles, private materials, submissions, review gates, audit events, and the final export.
- **Media service (B)** manages short-lived LiveKit access, the proxy and sync rooms, recording, the proxy runtime, transcripts, and neutral summaries. It reports status and artifacts to A through authenticated callbacks and uses a separate PostgreSQL role and schema.
- **LiveKit** carries browser audio. During the proxy meeting, room access is limited to X, T1, and T2. After handoff, the sync room is available to P, T1, and T2, with a service-side participant for recording.

The browser obtains its meeting token through A and connects directly to LiveKit. See the [integration guide](docs/study1-integration-guide.md) and [A/B media contract](contracts/study1-media-contract.md) for routes, authentication, and message schemas.

| Path | Contents |
| --- | --- |
| [`frontend/`](frontend/) | Vue researcher console and participant views |
| [`backend/study1/`](backend/study1/) | Flask workflow, permissions, submissions, and export |
| [`media_service/`](media_service/) | LiveKit integration, recording, proxy runtime, and media artifacts |
| [`contracts/`](contracts/) | Protocol and service contracts |
| [`docs/`](docs/) | Research operations, release, and data documentation |
| [`tests/acceptance/`](tests/acceptance/) | Study data reconstruction and acceptance tests |

The repository also contains the original platform's routes at `/login`, `/participant`, and `/researcher`. Study 1 uses `/study1/join/{token}`, `/study1/participant`, and `/researcher/study1`.

## Formal Study 1 deployment

Formal proxy meetings use one persistent OpenAI Realtime speech-to-speech session per meeting. The media service uses LiveKit for room access, audio transport, and recording.

Use the [environment template](.env.example) when configuring the server. Set `MEDIA_PROVIDER=openai`, `OPENAI_REALTIME_ENABLED=true`, and a server-side `OPENAI_API_KEY`. The template lists the project's configured model, voice, transcription model, language, and voice activity settings. Check model access with the deployment account before a pilot.

Follow the [release freeze procedure](docs/study1-release-freeze.md) to create and verify the release manifest and configure a matching `STUDY1_RELEASE_ID` and `STUDY1_RELEASE_CHECKSUM` for A and B. A frozen release requires the OpenAI media provider, enabled Realtime, and an API key.

Serve the browser UI over HTTPS and set `LIVEKIT_PUBLIC_URL` to a browser-reachable `wss://` endpoint. Keep the media service's port 8000 on the private network. The bundled LiveKit configuration uses port 7880 for signaling, TCP 7881 for fallback, and UDP 50000–50100 for media. See the [media service documentation](media_service/README.md) for configuration and database setup.

On the server, validate and rebuild the stack from the repository root.

```bash
docker compose config --quiet
docker compose up --build -d
docker compose ps
```

After deployment, run the [pilot checklist](docs/study1-pilot-checklist.md) and [formal acceptance procedure](docs/study1-formal-acceptance.md) to verify device setup, proxy audio and interruption, review, handoff, and export.

## Data and export

The researcher console downloads a versioned ZIP. The root contains session metadata, participants, phase transitions, submissions, review events, incidents, material assignments, the artifact manifest, and schema metadata. The `media/` directory can contain recordings, timestamped transcripts, neutral summaries, and runtime logs. Its contents depend on what was captured during the session.

Use the [data dictionary](docs/study1-data-dictionary.md) to interpret export fields and the [privacy runbook](docs/study1-privacy-runbook.md) to manage recordings, materials, and other sensitive study data. Store credentials and research exports outside Git.

## Development and tests

The [acceptance workflow](.github/workflows/study1-acceptance.yml) uses Python 3.11 and Node.js 20. Run these commands from the repository root in an activated Python virtual environment.

```bash
python -m pip install -r backend/requirements.txt
python -m pip install -e media_service
npm --prefix frontend ci

python -m pytest -p no:cacheprovider backend/tests/study1 -q
python -m pytest -p no:cacheprovider media_service/tests -q
python -m pytest -p no:cacheprovider tests/acceptance -q
npm --prefix frontend test -- --run
npm --prefix frontend run build
```

For frontend development, run `npm --prefix frontend run dev` with the backend available at `http://localhost:5000`. Use the Vite URL shown in the terminal. The Compose frontend uses port 8080 by default.

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| Compose cannot find its configuration | Run the command from the directory containing `docker-compose.yml`. |
| PostgreSQL port 5432 is already in use | Set `POSTGRES_PORT=5433` in `.env` and restart the stack. Containers still use `postgres:5432`. |
| Media service rejects a credential | Check the lengths, placeholder values, and distinct A-to-B and B-to-A credentials against the setup table. |
| Media schema is missing on an existing database | Follow the [media database setup instructions](media_service/README.md). PostgreSQL runs the Compose initialization scripts when it first creates a database volume. |
| The browser cannot use the microphone or join a room | Check site and OS microphone permissions, and verify that the browser can reach the public LiveKit URL. Remote sessions require HTTPS and WSS. |
| Phase advancement is unavailable or returns HTTP 409 | Check `missing_prerequisites` in the researcher console for pending participant submissions or media events. |

## Upstream research

Study 1 extends the research platform described by Yao et al. in *Through the Lens of Human-Human Collaboration: A Configurable Research Platform for Exploring Human-Agent Collaboration*. [Paper and citation](https://arxiv.org/abs/2509.18008)

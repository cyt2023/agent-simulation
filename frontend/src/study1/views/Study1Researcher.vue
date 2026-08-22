<script setup>
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { ArrowLeft, ArrowRight, CalendarDays, Download, FlaskConical, Headphones, Plus } from '@lucide/vue'
import PhaseHeader from '../components/PhaseHeader.vue'
import ResearcherProgressBoard from '../components/ResearcherProgressBoard.vue'
import Study1FilePicker from '../components/Study1FilePicker.vue'
import MediaHealthPanel from '../components/MediaHealthPanel.vue'
import ProtocolIntegrityPanel from '../components/ProtocolIntegrityPanel.vue'
import ResearcherReplayList from '../components/ResearcherReplayList.vue'
import SummaryQaPanel from '../components/SummaryQaPanel.vue'
import ProxyRealtimeTest from '../components/ProxyRealtimeTest.vue'
import {
  addStudy1Incident,
  addTranscriptCorrection,
  controlStudy1Session,
  cloneStudy1Session,
  createTaskDefinition,
  createMarker,
  createProtocolIntervention,
  createReplayPlan,
  createStudy1Session,
  fetchMarkers,
  fetchQualitySnapshot,
  fetchReplayPlans,
  fetchResearcherDashboard,
  getStudy1Identity,
  listStudy1Sessions,
  researcherLogin,
  submitSummaryQa,
  issueStudy1MediaCommand,
  completeMockMedia,
  exportStudy1Data,
  fetchMediaStatus,
  transitionPhase,
  uploadStudy1Materials,
  validateTaskDefinition,
} from '../services/study1Api.js'
import {
  buildSummaryRetryPayload,
  canEndMeeting,
  startCommandForPhase,
} from '../services/mediaControls.js'
import { ADVANCE_LABELS, PHASE_LABELS } from '../services/study1Flow.js'
import { getStudy1Locale, translateStudy1Text } from '../i18n.js'
import {
  joinStudy1Session,
  leaveStudy1Session,
  offStudy1Event,
  onStudy1Event,
} from '../services/study1Socket.js'

const authenticated = ref(getStudy1Identity()?.role === 'researcher')
const ACTIVE_SESSION_KEY = 'study1_researcher_active_session_id'
const appOrigin = window.location.origin
const researcherKey = ref('')
const sessionName = ref('')
const minimumReviewSeconds = ref(0)
const taskInstanceId = ref('study1-default')
const selectedTaskDefinitionId = ref('resync-weekend-trip')
const proxyModelVersion = ref('gpt-realtime-2.1')
const phaseDurations = ref({
  SETUP: 0,
  MATERIAL_READING: 600,
  PRE_VOTE: 300,
  PROXY_CONFIGURATION: 300,
  PROXY_MEETING: 900,
  TENTATIVE_DECISION: 300,
  DELEGATION_EXPECTATION: 180,
  REVIEW: 600,
  COMPREHENSION_MEASUREMENT: 300,
  HANDOFF: 120,
  SYNC_MEETING: 900,
  FINAL_DECISION: 300,
  FOLLOWUP_TASK: 600,
  POST_SURVEY: 600,
  COMPLETED: 0,
})
const uiText = value => translateStudy1Text(value, getStudy1Locale())
const materialText = ref({ principal: '', teammate_1: '', teammate_2: '' })
const materialFiles = ref({ principal: [], teammate_1: [], teammate_2: [] })
const sessionList = ref([])
const selectedSessionId = ref('')
const researcherView = ref('history')
const dashboard = ref(null)
const mediaStatus = ref(null)
const qualitySnapshot = ref(null)
const markers = ref([])
const replayPlans = ref([])
const invites = ref([])
const busy = ref(false)
const exportBusy = ref(false)
const exportNotice = ref('')
const error = ref('')
let refreshTimer = null

const nextPhase = computed(() => dashboard.value?.next_phase || null)
const sortedSessions = computed(() => [...sessionList.value].sort((left, right) => (
  String(right.created_at || right.phase_started_at || '').localeCompare(
    String(left.created_at || left.phase_started_at || ''),
  )
)))
const completedSessionCount = computed(() => sessionList.value.filter(item => (
  item.status === 'completed' || item.phase === 'COMPLETED'
)).length)
const activeSessionCount = computed(() => sessionList.value.filter(item => (
  item.status !== 'completed' && item.phase !== 'COMPLETED' && item.status !== 'terminated'
)).length)
const setupOnlineCount = computed(() => (
  dashboard.value?.participants?.filter(participant => participant.online).length || 0
))
const setupConsentCount = computed(() => (
  dashboard.value?.participants?.filter(participant => (
    participant.completed_actions?.includes(`consent:${participant.role}`)
  )).length || 0
))
const readableMissing = computed(() => (
  (dashboard.value?.not_submitted || []).map(item => {
    const [action, role] = item.split(':')
    const labels = {
      consent: 'save consent',
      material_ack: 'finish material reading',
      pre_individual: 'submit initial judgment',
      proxy_config: 'submit Proxy configuration',
      proxy_ready: 'confirm Proxy readiness',
      tentative_individual: 'submit tentative choice',
      tentative_decision: 'submit tentative choice',
      delegation_expectation: 'submit delegation expectations',
      summary_artifact_ready: 'wait for the summary',
      review_opened: 'open the meeting review',
      review_reading_recorded: 'finish reading the review',
      minimum_review_time_met: 'finish the required review time',
      comprehension_measurement: 'submit the understanding check',
      handoff_complete: 'join the handoff room',
      sync_meeting_ended: 'end the three-person meeting',
      final_individual: 'submit private final choice',
      final_decision: 'submit final choice',
      team_final_locked: 'confirm the shared final decision',
      followup_task_locked: 'confirm the shared team plan',
      post_survey: 'submit the final questionnaire',
    }
    return `${role?.replaceAll('_', ' ') || 'session'}: ${labels[action] || action.replaceAll('_', ' ')}`
  })
))
const nextActionLabel = computed(() => (
  ADVANCE_LABELS[nextPhase.value] || `Continue to ${PHASE_LABELS[nextPhase.value] || 'next step'}`
))
const mediaActionLabel = computed(() => ({
  PRE_VOTE: 'Start kickoff audio room',
  PROXY_MEETING: 'Start AI proxy discussion',
  HANDOFF: 'Start secure handoff',
  SYNC_MEETING: 'Start three-person meeting',
}[dashboard.value?.phase] || 'Start audio'))
const endMeetingLabel = computed(() => ({
  PRE_VOTE: 'End kickoff discussion',
  PROXY_MEETING: 'End AI proxy discussion',
  SYNC_MEETING: 'End three-person meeting',
}[dashboard.value?.phase] || 'End current meeting'))
const allInitialChoicesSaved = computed(() => {
  const participants = dashboard.value?.participants || []
  return participants.length === 3 && participants.every(participant => (
    participant.completed_actions?.some(action => (
      action === `pre_individual:${participant.role}` || action === `pre_vote:${participant.role}`
    ))
  ))
})
const kickoffNeedsClosing = computed(() => (
  dashboard.value?.phase === 'PRE_VOTE'
  && allInitialChoicesSaved.value
  && dashboard.value?.not_submitted?.includes('kickoff_meeting_ended')
))

async function login() {
  busy.value = true
  error.value = ''
  try {
    await researcherLogin(researcherKey.value)
    authenticated.value = true
    sessionStorage.removeItem(ACTIVE_SESSION_KEY)
    researcherKey.value = ''
    await loadSessions()
  } catch (reason) {
    error.value = reason.message
  } finally {
    busy.value = false
  }
}

async function loadSessions() {
  const sessionResult = await listStudy1Sessions()
  sessionList.value = sessionResult.sessions
  if (selectedSessionId.value) return

  const savedSessionId = sessionStorage.getItem(ACTIVE_SESSION_KEY) || ''
  const savedSessionStillExists = sessionList.value.some(
    session => session.session_id === savedSessionId,
  )
  const navigationEntry = window.performance?.getEntriesByType?.('navigation')?.[0]
  const isReload = navigationEntry?.type === 'reload'
    || window.performance?.navigation?.type === 1
  if (savedSessionStillExists && isReload) {
    researcherView.value = 'session'
    selectedSessionId.value = savedSessionId
    await selectSession()
  } else if (savedSessionId) {
    sessionStorage.removeItem(ACTIVE_SESSION_KEY)
  }
}

function formatSessionDate(value) {
  if (!value) return uiText('Date unavailable')
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return uiText('Date unavailable')
  return new Intl.DateTimeFormat(getStudy1Locale() === 'zh-CN' ? 'zh-CN' : 'en-US', {
    year: 'numeric', month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit',
  }).format(date)
}

function sessionStatusLabel(item) {
  if (item.status === 'completed' || item.phase === 'COMPLETED') return 'Completed'
  if (item.status === 'terminated') return 'Terminated'
  if (item.status === 'waiting') return 'Not started'
  if (item.status === 'paused') return 'Paused'
  return 'In progress'
}

function sessionStatusKey(item) {
  if (item.status === 'completed' || item.phase === 'COMPLETED') return 'completed'
  if (item.status === 'terminated') return 'terminated'
  if (item.status === 'waiting') return 'waiting'
  if (item.status === 'paused') return 'paused'
  return 'running'
}

function openCreateSession() {
  researcherView.value = 'create'
  invites.value = []
}

function openProxyTest() {
  researcherView.value = 'proxy-test'
  dashboard.value = null
}

function closeProxyTest() {
  researcherView.value = 'history'
}

function cancelCreateSession() {
  researcherView.value = 'history'
  invites.value = []
}

async function openHistoricalSession(sessionId) {
  selectedSessionId.value = sessionId
  researcherView.value = 'session'
  await selectSession()
}

const FORMATIVE_TASK = Object.freeze({
  task_definition_id: 'resync-weekend-trip',
  task_version: '1.0',
  title: 'Three-person weekend celebration trip',
  candidate_ids: ['nearby_city', 'nature_retreat', 'culture_weekend'],
  facts: [
    {
      fact_id: 'shared-nearby-city', candidate_id: 'nearby_city',
      text: 'A nearby city can support a two-day, one-night trip with short travel time.',
      valence: 'neutral', information_type: 'shared',
      visible_to_roles: ['principal', 'teammate_1', 'teammate_2'],
    },
    {
      fact_id: 'shared-nature-retreat', candidate_id: 'nature_retreat',
      text: 'A nature retreat offers outdoor activities but requires more travel planning.',
      valence: 'neutral', information_type: 'shared',
      visible_to_roles: ['principal', 'teammate_1', 'teammate_2'],
    },
    {
      fact_id: 'shared-culture-weekend', candidate_id: 'culture_weekend',
      text: 'A culture-focused weekend offers food and cultural activities with varied lodging costs.',
      valence: 'neutral', information_type: 'shared',
      visible_to_roles: ['principal', 'teammate_1', 'teammate_2'],
    },
  ],
})

async function ensureFormativeTask() {
  try {
    await createTaskDefinition(FORMATIVE_TASK)
  } catch {
    // Creation is idempotent at the console level; validation below confirms
    // that the registered immutable version actually exists.
  }
  await validateTaskDefinition(FORMATIVE_TASK.task_definition_id, FORMATIVE_TASK.task_version)
  return FORMATIVE_TASK.task_definition_id
}

async function createSession() {
  busy.value = true
  error.value = ''
  try {
    const taskDefinitionId = selectedTaskDefinitionId.value === 'resync-weekend-trip'
      ? await ensureFormativeTask()
      : selectedTaskDefinitionId.value
    const taskVersion = taskDefinitionId === FORMATIVE_TASK.task_definition_id
      ? FORMATIVE_TASK.task_version
      : '2.0'
    const materialsByRole = Object.fromEntries(
      Object.entries(materialText.value).map(([role, content]) => [
        role,
        content.trim() ? [{ title: `${role.replaceAll('_', ' ')} material`, content: content.trim() }] : [],
      ]),
    )
    const result = await createStudy1Session({
      session_name: sessionName.value,
      minimum_review_seconds: Number(minimumReviewSeconds.value) || 0,
      materials_by_role: materialsByRole,
      experiment_config: {
        task_version: taskVersion,
        task_instance_id: taskInstanceId.value.trim() || 'study1-default',
        summary_template_version: 'study1-five-section-v1',
        transcript_access_policy: 'principal_after_delegation',
        proxy_model_version: proxyModelVersion.value.trim() || 'gpt-realtime-2.1',
        consent_version: 'study1-consent-v1',
        role_assignment_mode: 'randomized',
        require_consent: true,
        structured_instruments: true,
        phase_durations_seconds: Object.fromEntries(
          Object.entries(phaseDurations.value).map(([phase, seconds]) => [phase, Number(seconds) || 0]),
        ),
      },
      task_definition_id: taskDefinitionId || undefined,
    })
    invites.value = result.invites
    selectedSessionId.value = result.session.session_id
    for (const role of ['principal', 'teammate_1', 'teammate_2']) {
      if (materialFiles.value[role].length) {
        await uploadStudy1Materials(
          selectedSessionId.value,
          role,
          materialFiles.value[role],
        )
      }
    }
    await loadSessions()
    await selectSession()
  } catch (reason) {
    error.value = reason.message
  } finally {
    busy.value = false
  }
}

async function selectSession() {
  if (!selectedSessionId.value) {
    leaveStudy1Session()
    window.clearInterval(refreshTimer)
    sessionStorage.removeItem(ACTIVE_SESSION_KEY)
    dashboard.value = null
    mediaStatus.value = null
    qualitySnapshot.value = null
    markers.value = []
    replayPlans.value = []
    return
  }
  sessionStorage.setItem(ACTIVE_SESSION_KEY, selectedSessionId.value)
  researcherView.value = 'session'
  leaveStudy1Session()
  await refreshDashboard()
  joinStudy1Session(selectedSessionId.value, refreshDashboard)
  window.clearInterval(refreshTimer)
  refreshTimer = window.setInterval(refreshDashboard, 5000)
}

function returnToSessionList() {
  selectedSessionId.value = ''
  selectSession()
  researcherView.value = 'history'
  loadSessions().catch(reason => { error.value = reason.message })
}

async function refreshDashboard() {
  if (!selectedSessionId.value) return
  try {
    const [dashboardResult, mediaResult, qualityResult, markerResult, replayResult] = await Promise.all([
      fetchResearcherDashboard(selectedSessionId.value),
      fetchMediaStatus(selectedSessionId.value).catch(reason => ({
        service_status: 'unavailable',
        error: reason.message,
      })),
      fetchQualitySnapshot(selectedSessionId.value).catch(reason => ({
        rtc: {
          status: 'unknown',
          fresh_participant_count: 0,
          stale_participant_count: 0,
        },
        components: {},
        error: reason.message,
      })),
      fetchMarkers(selectedSessionId.value).catch(reason => ({
        markers: [],
        error: reason.message,
      })),
      fetchReplayPlans(selectedSessionId.value).catch(reason => ({
        replay_plans: [],
        error: reason.message,
      })),
    ])
    dashboard.value = dashboardResult
    mediaStatus.value = mediaResult
    qualitySnapshot.value = qualityResult
    markers.value = markerResult.markers || []
    replayPlans.value = replayResult.replay_plans || []
  } catch (reason) {
    error.value = reason.message
  }
}

async function control(action, payload = {}) {
  busy.value = true
  error.value = ''
  try {
    await controlStudy1Session(selectedSessionId.value, action, payload)
    await refreshDashboard()
  } catch (reason) {
    error.value = reason.message
  } finally {
    busy.value = false
  }
}

async function advance(force = false) {
  if (!nextPhase.value) return
  let reason = null
  if (force) {
    reason = window.prompt(uiText('Reason for force advance (required):'))?.trim()
    if (!reason) return
  }
  busy.value = true
  try {
    await transitionPhase(selectedSessionId.value, nextPhase.value, {
      override: force,
      reason,
    })
    await refreshDashboard()
  } catch (failure) {
    error.value = failure.message
  } finally {
    busy.value = false
  }
}

function extendPhase() {
  const seconds = Number(window.prompt(uiText('Extension in seconds:'), '300'))
  if (seconds <= 0) return
  const reason = window.prompt(uiText('Reason for extending this phase (required):'))?.trim()
  if (reason) control('extend', { seconds, reason })
}

async function cloneSelectedSession() {
  if (!selectedSessionId.value) return
  const name = window.prompt(uiText('New session label for the cloned locked configuration:'))?.trim()
  if (!name) return
  busy.value = true
  try {
    const result = await cloneStudy1Session(selectedSessionId.value, name)
    invites.value = result.invites
    selectedSessionId.value = result.session.session_id
    await loadSessions()
    await selectSession()
  } catch (failure) {
    error.value = failure.message
  } finally {
    busy.value = false
  }
}

function auditedControl(action) {
  const reason = window.prompt(uiText(`Reason for ${action} (required):`))?.trim()
  if (reason) control(action, { reason })
}

async function addIncident() {
  const description = window.prompt(uiText('Incident description:'))?.trim()
  if (!description) return
  try {
    await addStudy1Incident(selectedSessionId.value, {
      category: 'researcher_note',
      severity: 'warning',
      description,
    })
    await refreshDashboard()
  } catch (reason) {
    error.value = reason.message
  }
}

async function sendIntervention(interventionType) {
  const text = interventionType === 'change_card'
    ? uiText('Change Card: the original lodging option is no longer available. Revisit the plan while preserving P\'s stated boundaries and mark anything requiring P confirmation.')
    : uiText('Before concluding, explicitly list what is decided, what remains open, what X committed to, and what P must confirm.')
  busy.value = true
  error.value = ''
  try {
    await createProtocolIntervention(selectedSessionId.value, {
      intervention_type: interventionType,
      content: text,
      audience: ['teammate_1', 'teammate_2'],
    })
  } catch (reason) {
    error.value = reason.message
  } finally {
    busy.value = false
  }
}

async function submitResearcherMarker(payload) {
  if (!selectedSessionId.value) return
  busy.value = true
  error.value = ''
  try {
    await createMarker(selectedSessionId.value, payload)
    await refreshDashboard()
  } catch (failure) {
    error.value = failure.message
  } finally {
    busy.value = false
  }
}

async function submitReplayPlan(payload) {
  if (!selectedSessionId.value) return
  busy.value = true
  error.value = ''
  try {
    await createReplayPlan(selectedSessionId.value, payload)
    await refreshDashboard()
  } catch (failure) {
    error.value = failure.message
  } finally {
    busy.value = false
  }
}

async function submitSummaryQaForm(payload) {
  if (!selectedSessionId.value) return
  busy.value = true
  error.value = ''
  try {
    await submitSummaryQa(
      selectedSessionId.value,
      payload.summary_artifact_id,
      payload.ratings,
    )
    await refreshDashboard()
  } catch (failure) {
    error.value = failure.message
  } finally {
    busy.value = false
  }
}

async function correctTranscript() {
  const segmentId = window.prompt(uiText('Transcript segment ID:'))?.trim()
  if (!segmentId) return
  const correctedText = window.prompt(uiText('Corrected transcript text:'))?.trim()
  if (!correctedText) return
  const reason = window.prompt(uiText('Correction reason (required):'))?.trim()
  if (!reason) return
  busy.value = true
  try {
    await addTranscriptCorrection(selectedSessionId.value, {
      segment_id: segmentId,
      corrected_text: correctedText,
      reason,
    })
    await refreshDashboard()
  } catch (failure) {
    error.value = failure.message
  } finally {
    busy.value = false
  }
}

async function startMedia() {
  const command = startCommandForPhase(dashboard.value?.phase)
  if (!command) return
  await runMediaCommand(command, command === 'START_PROXY_MEETING'
    ? { interface_language: getStudy1Locale() }
    : {})
}

async function runMediaCommand(command, payload = {}) {
  busy.value = true
  error.value = ''
  try {
    await issueStudy1MediaCommand(selectedSessionId.value, command, payload)
    await refreshDashboard()
  } catch (reason) {
    error.value = reason.message
  } finally {
    busy.value = false
  }
}

function endMeeting() {
  runMediaCommand('END_CURRENT_MEETING')
}

async function finishKickoffAndAdvance() {
  busy.value = true
  error.value = ''
  try {
    await issueStudy1MediaCommand(selectedSessionId.value, 'END_CURRENT_MEETING', {})
    for (let attempt = 0; attempt < 30; attempt += 1) {
      const latest = await fetchResearcherDashboard(selectedSessionId.value)
      dashboard.value = latest
      if (latest.ready_to_advance && latest.next_phase === 'PROXY_CONFIGURATION') {
        await transitionPhase(selectedSessionId.value, 'PROXY_CONFIGURATION', {
          override: false,
          reason: null,
        })
        await refreshDashboard()
        return
      }
      await new Promise(resolve => window.setTimeout(resolve, 500))
    }
    error.value = uiText('The discussion is still closing. Please wait a moment and try again.')
  } catch (reason) {
    error.value = reason.message
  } finally {
    busy.value = false
  }
}

function regenerateSummary() {
  const reason = window.prompt(uiText('Reason for summary regeneration (required):'))
  if (reason == null) return
  try {
    runMediaCommand(
      'REGENERATE_SUMMARY',
      buildSummaryRetryPayload(reason, mediaStatus.value),
    )
  } catch (failure) {
    error.value = failure.message
  }
}

async function confirmMockComplete() {
  try {
    await completeMockMedia(selectedSessionId.value)
    await refreshDashboard()
  } catch (reason) {
    error.value = reason.message
  }
}

async function exportData() {
  if (!selectedSessionId.value || exportBusy.value) return
  exportBusy.value = true
  exportNotice.value = ''
  error.value = ''
  try {
    const blob = await exportStudy1Data(selectedSessionId.value)
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = `study1-${selectedSessionId.value}.zip`
    document.body.appendChild(link)
    link.click()
    link.remove()
    window.setTimeout(() => URL.revokeObjectURL(url), 1000)
    exportNotice.value = uiText('The experiment files have been downloaded.')
  } catch (reason) {
    error.value = reason.message
  } finally {
    exportBusy.value = false
  }
}

function handleStudyEvent(event) {
  if (event?.session_id === selectedSessionId.value) refreshDashboard()
}

onMounted(() => {
  for (const event of [
    'study1_phase_updated',
    'study1_readiness_updated',
    'study1_participant_status_updated',
    'study1_artifact_ready',
    'study1_incident_created',
    'study1_session_terminated',
  ]) onStudy1Event(event, handleStudyEvent)
  if (authenticated.value) loadSessions().catch(reason => { error.value = reason.message })
})

onUnmounted(() => {
  window.clearInterval(refreshTimer)
  leaveStudy1Session()
  for (const event of [
    'study1_phase_updated',
    'study1_readiness_updated',
    'study1_participant_status_updated',
    'study1_artifact_ready',
    'study1_incident_created',
    'study1_session_terminated',
  ]) offStudy1Event(event, handleStudyEvent)
})
</script>

<template>
  <main class="researcher-shell">
    <h1 v-if="!dashboard && researcherView === 'create'">Create a new experiment</h1>
    <p v-if="error" class="error">{{ error }}</p>

    <section v-if="!authenticated" class="panel login login-centered">
      <h2>Researcher sign in</h2>
      <label>Researcher key<input v-model="researcherKey" type="password" @keyup.enter="login" /></label>
      <button :disabled="busy || !researcherKey" @click="login">Sign in</button>
    </section>

    <template v-else>
      <section v-if="!dashboard && researcherView === 'history'" class="history-home">
        <header class="history-hero">
          <div>
            <h1>Experiment history</h1>
            <p>Review previous sessions or continue an experiment already in progress.</p>
          </div>
          <div class="history-hero__actions">
            <button class="proxy-test-button" type="button" @click="openProxyTest">
              <Headphones :size="20" /> 测试 Proxy
            </button>
            <button class="new-session-button" type="button" @click="openCreateSession">
              <Plus :size="20" stroke-width="2.5" /> New experiment
            </button>
          </div>
        </header>

        <div class="history-summary" aria-label="Experiment summary">
          <div><strong>{{ sessionList.length }}</strong><span>Total experiments</span></div>
          <div><strong>{{ activeSessionCount }}</strong><span>Active or pending</span></div>
          <div><strong>{{ completedSessionCount }}</strong><span>Completed</span></div>
        </div>

        <section class="history-list" aria-labelledby="history-list-title">
          <div class="history-list__heading">
            <h2 id="history-list-title">Previous experiments</h2>
            <span>{{ sessionList.length }} records</span>
          </div>
          <div v-if="!sortedSessions.length" class="history-empty">
            <FlaskConical :size="36" />
            <h3>No experiments yet</h3>
            <p>Create the first experiment to generate participant invitations.</p>
            <button type="button" @click="openCreateSession"><Plus :size="18" /> New experiment</button>
          </div>
          <div v-else class="history-rows">
            <article v-for="item in sortedSessions" :key="item.session_id" class="history-row">
              <div class="history-row__main">
                <div class="experiment-icon"><FlaskConical :size="21" /></div>
                <div>
                  <h3>{{ item.session_name || item.session_id }}</h3>
                  <p><CalendarDays :size="15" /> {{ formatSessionDate(item.created_at || item.phase_started_at) }}</p>
                </div>
              </div>
              <div class="history-row__phase">
                <span>Current stage</span>
                <strong>{{ PHASE_LABELS[item.phase] || item.phase }}</strong>
              </div>
              <span class="session-status" :class="`session-status--${sessionStatusKey(item)}`">{{ sessionStatusLabel(item) }}</span>
              <button class="continue-button" type="button" @click="openHistoricalSession(item.session_id)">
                {{ item.status === 'completed' || item.phase === 'COMPLETED' ? 'View record' : 'Continue experiment' }}
                <ArrowRight :size="17" />
              </button>
            </article>
          </div>
        </section>
      </section>

      <ProxyRealtimeTest
        v-if="!dashboard && researcherView === 'proxy-test'"
        @close="closeProxyTest"
      />

      <section v-if="!dashboard && researcherView === 'create'" class="panel create">
        <button class="back-to-history" type="button" @click="cancelCreateSession"><ArrowLeft :size="17" /> Back to experiment history</button>
        <h2>Create Study 1 session</h2>
        <div class="grid">
          <label>Session label<input v-model="sessionName" /></label>
          <label>Minimum review seconds<input v-model.number="minimumReviewSeconds" type="number" min="0" /></label>
          <label>Task instance ID<input v-model="taskInstanceId" /></label>
          <label>Study protocol
            <input value="ReSync formative weekend trip" disabled>
          </label>
          <label>Proxy model/version<input v-model="proxyModelVersion" /></label>
        </div>
        <details>
          <summary>Locked phase durations</summary>
          <div class="grid duration-grid">
            <label v-for="(_, phase) in phaseDurations" :key="phase">
              {{ phase.replaceAll('_', ' ') }} seconds
              <input v-model.number="phaseDurations[phase]" type="number" min="0" max="86400">
            </label>
          </div>
        </details>
        <label v-for="role in ['principal', 'teammate_1', 'teammate_2']" :key="role">
          {{ role.replaceAll('_', ' ') }} private material
          <textarea v-model="materialText[role]" rows="3" />
          <Study1FilePicker
            :input-id="`study1-material-${role}`"
            @files-change="materialFiles[role] = $event"
          />
        </label>
        <button :disabled="busy || !sessionName.trim()" @click="createSession">Create session and invitations</button>
      </section>

      <section v-if="invites.length" class="panel invites">
        <h2>One-time invitation links</h2>
        <p>These raw tokens are shown once and are not stored in plaintext.</p>
        <div v-for="invite in invites" :key="invite.invite_id" class="invite">
          <strong>{{ invite.role }}</strong>
          <code>{{ `${appOrigin}${invite.join_path}` }}</code>
        </div>
      </section>

      <template v-if="dashboard">
        <div class="active-session-bar">
          <div>
            <span>Current session</span>
            <strong>{{ dashboard.session_name || selectedSessionId }}</strong>
          </div>
          <button type="button" @click="returnToSessionList">Back to experiment history</button>
        </div>
        <PhaseHeader
          :phase="dashboard.phase"
          :status="dashboard.status"
          :ready="dashboard.ready_to_advance"
          :remaining-seconds="dashboard.remaining_seconds"
        />
        <section class="researcher-status" :class="dashboard.ready_to_advance ? 'researcher-status--ready' : 'researcher-status--working'">
          <div class="status-symbol">{{ dashboard.ready_to_advance ? '✓' : '…' }}</div>
          <div>
            <span>{{ dashboard.ready_to_advance ? 'EVERY REQUIRED TASK IS COMPLETE' : 'PARTICIPANTS ARE WORKING' }}</span>
            <h2>{{ dashboard.ready_to_advance ? `Ready: ${nextActionLabel}` : `Current stage: ${PHASE_LABELS[dashboard.phase] || dashboard.phase}` }}</h2>
            <p v-if="dashboard.ready_to_advance">Review the progress below, then use the highlighted action button.</p>
            <p v-else-if="kickoffNeedsClosing"><strong>All three answers are saved.</strong> End the kickoff discussion below to continue automatically.</p>
            <p v-else>{{ readableMissing.length ? `Waiting for ${readableMissing.join(' · ')}` : 'This stage is still in progress. Keep the session open.' }}</p>
          </div>
        </section>
        <ResearcherProgressBoard :dashboard="dashboard" />
        <section
          class="completion-download"
          :class="{ 'completion-download--snapshot': dashboard.phase !== 'COMPLETED' && dashboard.status !== 'completed' }"
          aria-labelledby="completion-download-title"
        >
          <div class="completion-download__icon" aria-hidden="true"><Download :size="28" /></div>
          <div class="completion-download__copy">
            <span>{{ uiText(
              dashboard.phase === 'COMPLETED' || dashboard.status === 'completed'
                ? 'EXPERIMENT COMPLETE'
                : 'CURRENT EXPERIMENT SNAPSHOT'
            ) }}</span>
            <h2 id="completion-download-title">{{ uiText('Download this experiment’s files') }}</h2>
            <p>{{ uiText(
              dashboard.phase === 'COMPLETED' || dashboard.status === 'completed'
                ? 'One ZIP file includes participant responses, decisions, event logs, transcript, summary, and available audio recordings.'
                : 'The ZIP includes every record available so far. Unfinished phases, pending artifacts, and active audio may be absent.'
            ) }}</p>
            <p v-if="exportNotice" class="completion-download__notice" role="status">{{ exportNotice }}</p>
          </div>
          <button
            class="completion-download__button"
            data-test="download-session-files"
            :disabled="exportBusy"
            @click="exportData"
          >
            <Download :size="20" />
            {{ exportBusy ? uiText('Preparing files...') : uiText('Download experiment files (.zip)') }}
          </button>
        </section>
        <section class="metrics compact-metrics">
          <div><span>Audio system</span><strong>{{ dashboard.media_service_status }}</strong></div>
          <div><span>Meeting record</span><strong>{{ dashboard.artifacts.summary }} / {{ dashboard.artifacts.transcript }}</strong></div>
          <div><span>Issues recorded</span><strong>{{ dashboard.incident_count }}</strong></div>
        </section>
        <section v-if="dashboard.phase === 'SETUP'" class="panel setup-guide">
          <h2>Start checklist</h2>
          <div class="setup-checks">
            <div :class="{ complete: setupOnlineCount === 3 }"><strong>{{ setupOnlineCount }}/3</strong><span>participants online</span></div>
            <div :class="{ complete: setupConsentCount === 3 }"><strong>{{ setupConsentCount }}/3</strong><span>consents saved</span></div>
            <div :class="{ complete: dashboard.ready_to_advance }"><strong>{{ dashboard.ready_to_advance ? 'Ready' : 'Waiting' }}</strong><span>session start</span></div>
          </div>
          <p v-if="!dashboard.ready_to_advance" class="start-help">
            Start Session unlocks after all three participants press <strong>Save consent and lock</strong>.
          </p>
        </section>
        <details class="advanced-tools">
          <summary>Advanced monitoring and research tools</summary>
          <MediaHealthPanel
            :media-status="mediaStatus"
            :quality-snapshot="qualitySnapshot"
          />
          <ResearcherReplayList
            :busy="busy"
            :markers="markers"
            :replay-plans="replayPlans"
            @create-marker="submitResearcherMarker"
            @create-replay-plan="submitReplayPlan"
          />
          <SummaryQaPanel
            :busy="busy"
            @submit="submitSummaryQaForm"
          />
          <ProtocolIntegrityPanel :dashboard="dashboard" />
        </details>
        <section class="controls" aria-label="Session controls">
          <div class="primary-controls">
            <button
              v-if="dashboard.status === 'waiting'"
              class="control-button control-button--major"
              :disabled="busy || dashboard.status !== 'waiting' || !dashboard.ready_to_advance"
              @click="control('start')"
            >
              Start the study
            </button>
            <button
              v-else-if="dashboard.phase !== 'COMPLETED' && dashboard.status !== 'completed'"
              v-show="!kickoffNeedsClosing"
              class="control-button control-button--major control-button--advance"
              :disabled="busy || !nextPhase || !dashboard.ready_to_advance"
              @click="advance(false)"
            >
              {{ nextActionLabel }}
            </button>
            <button
              v-if="['PRE_VOTE','PROXY_MEETING','HANDOFF','SYNC_MEETING'].includes(dashboard.phase)"
              v-show="!kickoffNeedsClosing"
              class="control-button control-button--major control-button--media"
              :disabled="busy"
              @click="startMedia"
            >
              {{ mediaStatus?.mode === 'mock' ? 'Simulate audio step' : mediaActionLabel }}
            </button>
            <button
              v-if="['PRE_VOTE','PROXY_MEETING','HANDOFF','SYNC_MEETING'].includes(dashboard.phase)"
              v-show="mediaStatus?.mode === 'mock'"
              class="control-button control-button--major control-button--media"
              :disabled="busy || mediaStatus?.mode !== 'mock'"
              @click="confirmMockComplete"
            >
              Confirm Mock Complete
            </button>
            <button
              v-if="kickoffNeedsClosing && mediaStatus?.mode !== 'mock'"
              class="control-button control-button--major control-button--next"
              :disabled="busy"
              @click="finishKickoffAndAdvance"
            >
              End kickoff and enter AI setup
            </button>
            <button
              v-else-if="canEndMeeting(dashboard.phase) && mediaStatus?.mode !== 'mock'"
              class="control-button control-button--major control-button--media"
              :disabled="busy"
              @click="endMeeting"
            >
              {{ endMeetingLabel }}
            </button>
          </div>

          <details class="supporting-controls">
            <summary>More controls</summary>
            <div class="supporting-controls__body">
            <div class="secondary-controls">
              <button :disabled="busy || dashboard.status !== 'running'" @click="auditedControl('pause')">Pause</button>
              <button :disabled="busy || dashboard.status !== 'paused'" @click="auditedControl('resume')">Resume</button>
              <button :disabled="busy" @click="extendPhase">Extend Phase</button>
              <button :disabled="busy" @click="addIncident">Add Incident</button>
              <button
                v-if="dashboard.phase === 'PROXY_MEETING' && dashboard.task_definition_id === 'resync-weekend-trip'"
                :disabled="busy"
                @click="sendIntervention('change_card')"
              >Send Change Card</button>
              <button
                v-if="dashboard.phase === 'PROXY_MEETING' && dashboard.task_definition_id === 'resync-weekend-trip'"
                :disabled="busy"
                @click="sendIntervention('question_reminder')"
              >Send decision reminder</button>
              <button
                v-if="dashboard.phase === 'REVIEW'"
                :disabled="busy"
                @click="correctTranscript"
              >
                Record ASR Correction
              </button>
              <button
                v-if="dashboard.phase === 'REVIEW' && mediaStatus?.mode !== 'mock'"
                :disabled="busy || !mediaStatus?.summary_version"
                @click="regenerateSummary"
              >
                Regenerate Summary
              </button>
              <button :disabled="busy || exportBusy" @click="exportData">Export Data</button>
            </div>
            <div class="safety-controls">
              <button
                class="danger"
                :disabled="busy || ['terminated','completed'].includes(dashboard.status)"
                @click="auditedControl('terminate')"
              >
                Terminate
              </button>
              <button class="danger" :disabled="busy || !nextPhase" @click="advance(true)">Force Advance</button>
            </div>
            </div>
          </details>
        </section>
      </template>
    </template>
  </main>
</template>

<style scoped>
.researcher-shell { width:min(1080px, calc(100% - 2rem)); margin:2rem auto; color:#263746; font-family:Inter,ui-sans-serif,system-ui,sans-serif; }
.history-home { display:grid; gap:1.25rem; }
.history-hero { display:flex; align-items:center; justify-content:space-between; gap:2rem; padding:1.1rem 0 .4rem; }
.history-hero h1 { margin:0; color:#172f42; font-size:clamp(1.9rem,4vw,2.65rem); letter-spacing:-.035em; }
.history-hero p { margin:.55rem 0 0; color:#627484; font-size:1rem; }
.history-hero__actions { display:flex; align-items:center; gap:.7rem; }
.new-session-button { display:flex; align-items:center; justify-content:center; gap:.5rem; min-width:175px; padding:.8rem 1.05rem; background:#176b58; box-shadow:0 7px 18px rgba(23,107,88,.2); }
.new-session-button:not(:disabled):hover { background:#125746; }
.proxy-test-button { display:flex; align-items:center; justify-content:center; gap:.5rem; min-width:145px; padding:.8rem 1.05rem; border:1px solid #9cb9db; background:#edf5ff; color:#1f568e; box-shadow:none; }
.proxy-test-button:not(:disabled):hover { background:#dcecff; }
.history-summary { display:grid; grid-template-columns:repeat(3,1fr); overflow:hidden; border:1px solid #d8e2e8; border-radius:13px; background:#fff; }
.history-summary div { display:grid; gap:.25rem; padding:1rem 1.2rem; border-right:1px solid #e3e9ed; }
.history-summary div:last-child { border-right:0; }
.history-summary strong { color:#173b63; font-size:1.5rem; }
.history-summary span { color:#667786; font-size:.78rem; font-weight:650; }
.history-list { overflow:hidden; border:1px solid #d8e2e8; border-radius:14px; background:#fff; box-shadow:0 12px 32px rgba(28,53,71,.06); }
.history-list__heading { display:flex; align-items:center; justify-content:space-between; padding:1.1rem 1.25rem; border-bottom:1px solid #e5ebef; }
.history-list__heading h2 { margin:0; color:#172f42; font-size:1.12rem; }
.history-list__heading span { color:#71818e; font-size:.78rem; }
.history-rows { display:grid; }
.history-row { display:grid; grid-template-columns:minmax(260px,1.5fr) minmax(130px,.65fr) auto auto; align-items:center; gap:1rem; padding:1rem 1.25rem; border-bottom:1px solid #e8edf0; transition:background-color .15s ease; }
.history-row:last-child { border-bottom:0; }
.history-row:hover { background:#f8fbfd; }
.history-row__main { display:flex; align-items:center; gap:.85rem; min-width:0; }
.experiment-icon { flex:0 0 42px; width:42px; height:42px; display:grid; place-items:center; border-radius:11px; background:#e8f3fc; color:#17649b; }
.history-row h3 { overflow:hidden; margin:0; color:#20394c; font-size:.95rem; text-overflow:ellipsis; white-space:nowrap; }
.history-row p { display:flex; align-items:center; gap:.35rem; margin:.3rem 0 0; color:#758592; font-size:.75rem; }
.history-row__phase { display:grid; gap:.2rem; }
.history-row__phase span { color:#758592; font-size:.7rem; }
.history-row__phase strong { color:#304b60; font-size:.82rem; }
.session-status { padding:.35rem .58rem; border-radius:999px; background:#e8f3fc; color:#185f91; font-size:.7rem; font-weight:750; white-space:nowrap; }
.session-status--completed { background:#e5f5ec; color:#19603d; }
.session-status--waiting { background:#fff2d4; color:#78540d; }
.session-status--terminated { background:#f7e8e8; color:#8a3434; }
.continue-button { display:flex; align-items:center; justify-content:center; gap:.35rem; min-width:150px; background:#eef4f8; color:#234a68; box-shadow:none; }
.continue-button:not(:disabled):hover { background:#dfeaf2; }
.history-empty { display:grid; place-items:center; padding:3.5rem 1rem; color:#688092; text-align:center; }
.history-empty h3 { margin:.8rem 0 .25rem; color:#29465b; }
.history-empty p { margin:0 0 1rem; }
.history-empty button,.back-to-history { display:flex; align-items:center; gap:.4rem; width:auto; }
.back-to-history { margin:0 0 1rem; padding:.4rem 0; background:transparent; color:#315f82; box-shadow:none; }
.back-to-history:not(:disabled):hover { background:transparent; color:#173b63; }
.active-session-bar { display:flex; align-items:center; justify-content:space-between; gap:18px; margin-bottom:14px; padding:12px 16px; border:1px solid #bfd3ea; border-radius:12px; background:#f3f8fe; }
.active-session-bar div { display:grid; gap:2px; }
.active-session-bar span { color:#58708b; font-size:12px; font-weight:700; text-transform:uppercase; }
.active-session-bar strong { color:#173b63; }
.active-session-bar button { width:auto; margin:0; }
.panel { background:#f9fbfc; border:1px solid #dce3e9; border-radius:12px; padding:1.25rem; margin:1.25rem 0; }
.login { max-width:460px; }
.login-centered { box-sizing:border-box; width:min(460px,100%); margin:1.25rem auto; }
.grid,.metrics { display:grid; grid-template-columns:repeat(auto-fit,minmax(210px,1fr)); gap:1rem; }
label { display:grid; gap:.4rem; margin:.8rem 0; font-weight:650; }
input,textarea,select { padding:.65rem; border:1px solid #bac6d0; border-radius:7px; font:inherit; }
button { border:0; border-radius:7px; padding:.65rem .9rem; background:#265f8c; color:white; font-weight:700; cursor:pointer; transition:background-color .15s ease,box-shadow .15s ease,transform .15s ease; }
button:not(:disabled):hover { background:#1f5278; }
button:focus-visible { outline:3px solid rgba(38,95,140,.28); outline-offset:2px; }
button:disabled { opacity:.42; cursor:not-allowed; box-shadow:none; }
.danger { border:1px solid #c98585; background:#fff7f7; color:#8d2f2f; }
.danger:not(:disabled):hover { background:#fbe8e8; color:#792424; }
.error { background:#fff0f0; color:#922; padding:.75rem; border-radius:7px; }
.invite { display:grid; grid-template-columns:120px 1fr; gap:1rem; padding:.5rem 0; }
code { overflow-wrap:anywhere; }
.metrics { margin:1.25rem 0; }
.metrics div { display:grid; gap:.35rem; background:#edf3f7; border-radius:9px; padding:1rem; }
.metrics span { color:#667786; font-size:.78rem; text-transform:uppercase; }
.researcher-status { display:grid; grid-template-columns:54px 1fr; gap:1rem; align-items:center; margin:1rem 0; padding:1rem 1.15rem; border:1px solid; border-radius:12px; }
.researcher-status--ready { border-color:#82bea0; background:#eaf8f0; color:#194e35; }
.researcher-status--working { border-color:#d9bc73; background:#fff8e7; color:#634a14; }
.status-symbol { width:50px; height:50px; display:grid; place-items:center; border-radius:12px; background:#fff; font-size:1.7rem; font-weight:900; }
.researcher-status span { font-size:.7rem; font-weight:850; letter-spacing:.07em; }
.researcher-status h2 { margin:.18rem 0; font-size:1.16rem; }
.researcher-status p { margin:0; color:inherit; opacity:.82; font-size:.84rem; }
.compact-metrics { grid-template-columns:repeat(3,1fr); }
.completion-download { display:grid; grid-template-columns:auto minmax(0,1fr) auto; gap:1rem; align-items:center; margin:1.25rem 0; padding:1.25rem; border:1px solid #80b99f; border-radius:14px; background:linear-gradient(135deg,#eaf8f0 0%,#f7fcf9 100%); box-shadow:0 10px 24px rgba(23,107,88,.08); }
.completion-download__icon { display:grid; place-items:center; width:54px; height:54px; border-radius:14px; background:#176b58; color:#fff; }
.completion-download__copy span { color:#176b58; font-size:.72rem; font-weight:850; letter-spacing:.08em; }
.completion-download__copy h2 { margin:.2rem 0 .35rem; color:#173b35; font-size:1.3rem; }
.completion-download__copy p { max-width:650px; margin:0; color:#526d64; font-size:.88rem; line-height:1.55; }
.completion-download__copy .completion-download__notice { margin-top:.4rem; color:#176b58; font-weight:750; }
.completion-download__button { display:flex; align-items:center; justify-content:center; gap:.5rem; min-width:235px; min-height:3.25rem; background:#176b58; box-shadow:0 6px 16px rgba(23,107,88,.22); }
.completion-download__button:not(:disabled):hover { background:#125746; }
.completion-download--snapshot { border-color:#9cb9db; background:linear-gradient(135deg,#edf5ff 0%,#f8fbff 100%); }
.completion-download--snapshot .completion-download__icon,.completion-download--snapshot .completion-download__button { background:#245f99; }
.completion-download--snapshot .completion-download__copy span { color:#245f99; }
.controls { display:grid; gap:.85rem; margin:1.25rem 0 3rem; padding:1rem; border:1px solid #dce3e9; border-radius:12px; background:#f9fbfc; }
.primary-controls,.secondary-controls,.safety-controls { display:flex; flex-wrap:wrap; gap:.65rem; }
.primary-controls { align-items:stretch; }
.control-button--major { min-height:3.25rem; padding:.85rem 1.25rem; font-size:1.02rem; box-shadow:0 5px 12px rgba(38,95,140,.16); }
.control-button--advance { background:#176b58; }
.control-button--advance:not(:disabled):hover { background:#125746; }
.control-button--media { background:#5a4a91; }
.control-button--media:not(:disabled):hover { background:#493b78; }
.control-button--next { background:#176b58; box-shadow:0 6px 16px rgba(23,107,88,.24); }
.control-button--next:not(:disabled):hover { background:#125746; }
.setup-checks { display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:.75rem; }
.setup-checks div { display:grid; gap:.2rem; padding:.85rem; border:1px solid #e0b4b4; border-radius:8px; background:#fff6f6; }
.setup-checks div.complete { border-color:#9dcab7; background:#eef9f4; }
.setup-checks strong { font-size:1.1rem; }
.setup-checks span { color:#667786; }
.start-help { margin-bottom:0; color:#8a3d06; }
.advanced-tools { margin:1rem 0; padding:.85rem 1rem; border:1px solid #dce3e9; border-radius:10px; background:#f9fbfc; }
.advanced-tools>summary,.supporting-controls>summary { cursor:pointer; font-weight:750; color:#42586a; }
.supporting-controls { padding-top:.85rem; border-top:1px solid #dce3e9; }
.supporting-controls__body { display:flex; align-items:center; justify-content:space-between; gap:.85rem; padding-top:.85rem; }
.secondary-controls button,.safety-controls button { padding:.48rem .7rem; font-size:.86rem; font-weight:650; }
@media (max-width:720px) {
  .history-hero { align-items:stretch; flex-direction:column; gap:1rem; }
  .history-hero__actions { align-items:stretch; flex-direction:column; }
  .new-session-button,.proxy-test-button { width:100%; }
  .history-summary { grid-template-columns:1fr; }
  .history-summary div { border-right:0; border-bottom:1px solid #e3e9ed; }
  .history-summary div:last-child { border-bottom:0; }
  .history-row { grid-template-columns:1fr auto; }
  .history-row__main { grid-column:1 / -1; }
  .history-row__phase { grid-column:1; }
  .continue-button { grid-column:1 / -1; width:100%; }
  .active-session-bar { align-items:stretch; flex-direction:column; }
  .active-session-bar button { width:100%; }
  .primary-controls { display:grid; grid-template-columns:1fr; }
  .control-button--major { width:100%; }
  .supporting-controls__body { align-items:flex-start; flex-direction:column; }
  .setup-checks { grid-template-columns:1fr; }
  .compact-metrics { grid-template-columns:1fr; }
  .researcher-status { grid-template-columns:1fr; }
  .completion-download { grid-template-columns:1fr; }
  .completion-download__button { width:100%; }
}

</style>

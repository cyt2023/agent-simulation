import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, expect, it, vi } from 'vitest'

import Study1FilePicker from '../components/Study1FilePicker.vue'
import Study1Researcher from './Study1Researcher.vue'
import {
  createStudy1Session,
  createMarker,
  createReplayPlan,
  exportStudy1Data,
  fetchMarkers,
  fetchQualitySnapshot,
  fetchReplayPlans,
  fetchResearcherDashboard,
  fetchMediaStatus,
  getStudy1Identity,
  issueStudy1MediaCommand,
  listStudy1Sessions,
  submitSummaryQa,
  transitionPhase,
} from '../services/study1Api.js'


vi.mock('../services/study1Api.js', () => ({
  addStudy1Incident: vi.fn(),
  completeMockMedia: vi.fn(),
  controlStudy1Session: vi.fn(),
  createStudy1Session: vi.fn(),
  createTaskDefinition: vi.fn(),
  createMarker: vi.fn(),
  createReplayPlan: vi.fn(),
  exportStudy1Data: vi.fn(),
  fetchMarkers: vi.fn(),
  fetchQualitySnapshot: vi.fn(),
  fetchReplayPlans: vi.fn(),
  fetchMediaStatus: vi.fn(),
  fetchResearcherDashboard: vi.fn(),
  getStudy1Identity: vi.fn(),
  issueStudy1MediaCommand: vi.fn(),
  listStudy1Sessions: vi.fn(),
  researcherLogin: vi.fn(),
  submitSummaryQa: vi.fn(),
  transitionPhase: vi.fn(),
  uploadStudy1Materials: vi.fn(),
  validateTaskDefinition: vi.fn(),
}))

vi.mock('../services/study1Socket.js', () => ({
  joinStudy1Session: vi.fn(),
  leaveStudy1Session: vi.fn(),
  offStudy1Event: vi.fn(),
  onStudy1Event: vi.fn(),
}))

beforeEach(() => {
  vi.clearAllMocks()
  sessionStorage.clear()
})

async function continueFirstExperiment(wrapper) {
  const button = wrapper.findAll('button').find(item => item.text().includes('Continue experiment'))
  expect(button).toBeTruthy()
  await button.trigger('click')
  await flushPromises()
}

it('restores the active session after a researcher page refresh', async () => {
  const navigationSpy = vi.spyOn(window.performance, 'getEntriesByType')
    .mockReturnValue([{ type: 'reload' }])
  sessionStorage.setItem('study1_researcher_active_session_id', 'session-active')
  getStudy1Identity.mockReturnValue({ role: 'researcher' })
  listStudy1Sessions.mockResolvedValue({
    sessions: [{ session_id: 'session-active', session_name: 'Active study', phase: 'REVIEW' }],
  })
  fetchResearcherDashboard.mockResolvedValue({
    session_name: 'Active study',
    phase: 'REVIEW',
    status: 'running',
    ready_to_advance: false,
    remaining_seconds: 120,
    phase_started_at: '2026-08-13T00:00:00Z',
    media_service_status: 'ready',
    artifacts: { summary: 'ready', transcript: 'ready' },
    incident_count: 0,
    participants: [],
    not_submitted: [],
  })
  fetchMediaStatus.mockResolvedValue({})
  fetchQualitySnapshot.mockResolvedValue({})
  fetchMarkers.mockResolvedValue({ markers: [] })
  fetchReplayPlans.mockResolvedValue({ replay_plans: [] })

  const wrapper = mount(Study1Researcher)
  await flushPromises()

  expect(fetchResearcherDashboard).toHaveBeenCalledWith('session-active')
  expect(wrapper.text()).toContain('Active study')
  expect(wrapper.text()).not.toContain('Create Study 1 session')
  expect(wrapper.text()).toContain('Back to experiment history')
  wrapper.unmount()
  navigationSpy.mockRestore()
})

it('ends a completed kickoff and automatically enters AI setup', async () => {
  const navigationSpy = vi.spyOn(window.performance, 'getEntriesByType')
    .mockReturnValue([{ type: 'reload' }])
  sessionStorage.setItem('study1_researcher_active_session_id', 'session-kickoff')
  getStudy1Identity.mockReturnValue({ role: 'researcher' })
  listStudy1Sessions.mockResolvedValue({
    sessions: [{ session_id: 'session-kickoff', session_name: 'Kickoff', phase: 'PRE_VOTE' }],
  })
  const participants = ['principal', 'teammate_1', 'teammate_2'].map(role => ({
    role,
    participant_id: role,
    online: true,
    completed_actions: [`pre_individual:${role}`],
  }))
  const pendingDashboard = {
    session_name: 'Kickoff', phase: 'PRE_VOTE', status: 'running',
    ready_to_advance: false, next_phase: 'PROXY_CONFIGURATION', remaining_seconds: 60,
    phase_started_at: '2026-08-13T00:00:00Z', media_service_status: 'ready',
    artifacts: { summary: 'pending', transcript: 'pending' }, incident_count: 0,
    participants, not_submitted: ['kickoff_meeting_ended'],
  }
  const readyDashboard = {
    ...pendingDashboard, ready_to_advance: true, not_submitted: [],
  }
  const nextDashboard = {
    ...pendingDashboard, phase: 'PROXY_CONFIGURATION', ready_to_advance: false,
    next_phase: 'PROXY_MEETING', not_submitted: ['proxy_config:principal'],
  }
  fetchResearcherDashboard
    .mockResolvedValueOnce(pendingDashboard)
    .mockResolvedValueOnce(readyDashboard)
    .mockResolvedValue(nextDashboard)
  fetchMediaStatus.mockResolvedValue({ mode: 'http' })
  fetchQualitySnapshot.mockResolvedValue({})
  fetchMarkers.mockResolvedValue({ markers: [] })
  fetchReplayPlans.mockResolvedValue({ replay_plans: [] })
  issueStudy1MediaCommand.mockResolvedValue({})
  transitionPhase.mockResolvedValue({})

  const wrapper = mount(Study1Researcher)
  await flushPromises()

  const finishButton = wrapper.findAll('button').find(button => (
    button.text().includes('End kickoff and enter AI setup')
  ))
  expect(finishButton).toBeTruthy()
  expect(wrapper.text()).toContain('All three answers are saved.')
  await finishButton.trigger('click')
  await flushPromises()

  expect(issueStudy1MediaCommand).toHaveBeenCalledWith(
    'session-kickoff', 'END_CURRENT_MEETING', {},
  )
  expect(transitionPhase).toHaveBeenCalledWith('session-kickoff', 'PROXY_CONFIGURATION', {
    override: false,
    reason: null,
  })
  wrapper.unmount()
  navigationSpy.mockRestore()
})

it('forgets a saved session that no longer exists', async () => {
  sessionStorage.setItem('study1_researcher_active_session_id', 'deleted-session')
  getStudy1Identity.mockReturnValue({ role: 'researcher' })
  listStudy1Sessions.mockResolvedValue({ sessions: [] })

  const wrapper = mount(Study1Researcher)
  await flushPromises()

  expect(sessionStorage.getItem('study1_researcher_active_session_id')).toBeNull()
  expect(wrapper.text()).toContain('Experiment history')
  wrapper.unmount()
})

it('opens on experiment history and lets the researcher continue a prior session', async () => {
  getStudy1Identity.mockReturnValue({ role: 'researcher' })
  listStudy1Sessions.mockResolvedValue({ sessions: [{
    session_id: 'history-1', session_name: 'August pilot', phase: 'REVIEW',
    status: 'running', created_at: '2026-08-12T09:30:00Z',
  }] })
  fetchResearcherDashboard.mockResolvedValue({
    session_name: 'August pilot', phase: 'REVIEW', status: 'running',
    ready_to_advance: false, remaining_seconds: 120, media_service_status: 'ready',
    artifacts: { summary: 'ready', transcript: 'ready' }, incident_count: 0,
    participants: [], not_submitted: ['review_reading_recorded:principal'],
  })
  fetchMediaStatus.mockResolvedValue({})
  fetchQualitySnapshot.mockResolvedValue({})
  fetchMarkers.mockResolvedValue({ markers: [] })
  fetchReplayPlans.mockResolvedValue({ replay_plans: [] })

  const wrapper = mount(Study1Researcher)
  await flushPromises()

  expect(wrapper.text()).toContain('Experiment history')
  expect(wrapper.text()).toContain('August pilot')
  expect(wrapper.text()).toContain('Continue experiment')
  expect(fetchResearcherDashboard).not.toHaveBeenCalled()
  const continueButton = wrapper.findAll('button').find(button => button.text().includes('Continue experiment'))
  await continueButton.trigger('click')
  await flushPromises()

  expect(fetchResearcherDashboard).toHaveBeenCalledWith('history-1')
  expect(wrapper.text()).toContain('Back to experiment history')
  wrapper.unmount()
})

it('marks the unauthenticated sign-in card as centered', () => {
  getStudy1Identity.mockReturnValue(null)
  const wrapper = mount(Study1Researcher)

  expect(wrapper.get('.login').classes()).toContain('login-centered')
  wrapper.unmount()
})

it('uses three English custom material uploaders', async () => {
  getStudy1Identity.mockReturnValue({ role: 'researcher' })
  listStudy1Sessions.mockResolvedValue({ sessions: [] })
  const wrapper = mount(Study1Researcher)
  await flushPromises()

  await wrapper.findAll('button').find(button => button.text().includes('New experiment')).trigger('click')
  await flushPromises()
  expect(wrapper.findAllComponents(Study1FilePicker)).toHaveLength(3)
  expect(wrapper.text()).toContain('Choose files')
  wrapper.unmount()
})

it('submits durations for every formative protocol phase', async () => {
  getStudy1Identity.mockReturnValue({ role: 'researcher' })
  listStudy1Sessions.mockResolvedValue({ sessions: [] })
  createStudy1Session.mockResolvedValue({
    session: { session_id: 'session-formative' },
    invites: [],
  })
  fetchResearcherDashboard.mockResolvedValue({
    phase: 'SETUP',
    status: 'waiting',
    ready_to_advance: false,
    remaining_seconds: 0,
    phase_started_at: null,
    media_service_status: 'ok',
    artifacts: { summary: 'pending', transcript: 'pending' },
    incident_count: 0,
    participants: [],
    not_submitted: [],
  })
  fetchMediaStatus.mockResolvedValue({})
  fetchQualitySnapshot.mockResolvedValue({})
  fetchMarkers.mockResolvedValue({ markers: [] })
  fetchReplayPlans.mockResolvedValue({ replay_plans: [] })
  const wrapper = mount(Study1Researcher)
  await flushPromises()

  await wrapper.findAll('button').find(button => button.text().includes('New experiment')).trigger('click')
  await flushPromises()
  await wrapper.get('input').setValue('formative-test')
  const sessionLabel = wrapper.findAll('label').find(label => label.text().includes('Session label'))
  await sessionLabel.get('input').setValue('formative-test')
  const createButton = wrapper.findAll('button').find(button => button.text().includes('Create session and invitations'))
  await createButton.trigger('click')
  await flushPromises()

  const config = createStudy1Session.mock.calls[0][0].experiment_config
  expect(Object.keys(config.phase_durations_seconds)).toEqual([
    'SETUP',
    'MATERIAL_READING',
    'PRE_VOTE',
    'PROXY_CONFIGURATION',
    'PROXY_MEETING',
    'TENTATIVE_DECISION',
    'DELEGATION_EXPECTATION',
    'REVIEW',
    'COMPREHENSION_MEASUREMENT',
    'HANDOFF',
    'SYNC_MEETING',
    'FINAL_DECISION',
    'FOLLOWUP_TASK',
    'POST_SURVEY',
    'COMPLETED',
  ])
  wrapper.unmount()
})

it('shows markers, replay, and quality controls after selecting a session', async () => {
  getStudy1Identity.mockReturnValue({ role: 'researcher' })
  listStudy1Sessions.mockResolvedValue({
    sessions: [{ session_id: 'session-1', session_name: 'Alpha', phase: 'REVIEW' }],
  })
  fetchResearcherDashboard.mockResolvedValue({
    phase: 'REVIEW',
    status: 'running',
    ready_to_advance: false,
    remaining_seconds: 240,
    phase_started_at: '2026-07-31T09:00:00Z',
    media_service_status: 'ok',
    artifacts: { summary: 'ready', transcript: 'ready' },
    incident_count: 1,
    participants: [],
    not_submitted: [],
  })
  fetchMediaStatus.mockResolvedValue({
    service_status: 'ok',
    runtime_state: 'READY',
    room_kind: 'proxy_meeting',
    room_name: 'session-1',
    components: {
      recorder: { status: 'healthy' },
      asr: { status: 'healthy' },
      llm: { status: 'healthy' },
      tts: { status: 'healthy' },
      proxy: { status: 'healthy' },
    },
  })
  fetchQualitySnapshot.mockResolvedValue({
    rtc: {
      status: 'ok',
      fresh_participant_count: 3,
      stale_participant_count: 0,
      p50_rtt_ms: 120,
      p95_rtt_ms: 240,
    },
    components: {
      recorder: { status: 'healthy' },
      asr: { status: 'healthy' },
      llm: { status: 'healthy' },
      tts: { status: 'healthy' },
      proxy: { status: 'healthy' },
    },
  })
  fetchMarkers.mockResolvedValue({ markers: [] })
  fetchReplayPlans.mockResolvedValue({ replay_plans: [] })

  const wrapper = mount(Study1Researcher)
  await flushPromises()
  await continueFirstExperiment(wrapper)

  expect(fetchResearcherDashboard).toHaveBeenCalledWith('session-1')
  expect(fetchMediaStatus).toHaveBeenCalledWith('session-1')
  expect(fetchQualitySnapshot).toHaveBeenCalledWith('session-1')
  expect(wrapper.text()).toContain('Markers and replay')
  expect(wrapper.text()).toContain('p95 RTT 240 ms')
  wrapper.unmount()
})

it('submits a researcher marker from the audit panel', async () => {
  getStudy1Identity.mockReturnValue({ role: 'researcher' })
  listStudy1Sessions.mockResolvedValue({
    sessions: [{ session_id: 'session-1', session_name: 'Alpha', phase: 'REVIEW' }],
  })
  fetchResearcherDashboard.mockResolvedValue({
    phase: 'REVIEW',
    status: 'running',
    ready_to_advance: false,
    remaining_seconds: 240,
    phase_started_at: '2026-07-31T09:00:00Z',
    media_service_status: 'ok',
    artifacts: { summary: 'ready', transcript: 'ready' },
    incident_count: 1,
    participants: [],
    not_submitted: [],
  })
  fetchMediaStatus.mockResolvedValue({
    service_status: 'ok',
    runtime_state: 'READY',
    room_kind: 'proxy_meeting',
    room_name: 'session-1',
    components: {
      recorder: { status: 'healthy' },
      asr: { status: 'healthy' },
      llm: { status: 'healthy' },
      tts: { status: 'healthy' },
      proxy: { status: 'healthy' },
    },
  })
  fetchQualitySnapshot.mockResolvedValue({
    rtc: {
      status: 'ok',
      fresh_participant_count: 3,
      stale_participant_count: 0,
      p50_rtt_ms: 120,
      p95_rtt_ms: 240,
    },
    components: {
      recorder: { status: 'healthy' },
      asr: { status: 'healthy' },
      llm: { status: 'healthy' },
      tts: { status: 'healthy' },
      proxy: { status: 'healthy' },
    },
  })
  fetchMarkers.mockResolvedValue({ markers: [] })
  fetchReplayPlans.mockResolvedValue({ replay_plans: [] })

  const wrapper = mount(Study1Researcher)
  await flushPromises()
  await continueFirstExperiment(wrapper)

  await wrapper.get('[data-test="researcher-marker-type"]').setValue('technical')
  await wrapper.get('[data-test="researcher-marker-start"]').setValue(12)
  await wrapper.get('[data-test="researcher-marker-end"]').setValue(14)
  await wrapper.get('[data-test="researcher-marker-reason"]').setValue('ASR briefly dropped.')
  await wrapper.get('form.audit-form').trigger('submit')
  await flushPromises()

  expect(createMarker).toHaveBeenCalledWith('session-1', {
    type: 'technical',
    start_ms: 12000,
    end_ms: 14000,
    reason: 'ASR briefly dropped.',
    participant_visible: false,
  })
  wrapper.unmount()
})

it('submits a replay plan from selected markers', async () => {
  getStudy1Identity.mockReturnValue({ role: 'researcher' })
  listStudy1Sessions.mockResolvedValue({
    sessions: [{ session_id: 'session-1', session_name: 'Alpha', phase: 'REVIEW' }],
  })
  fetchResearcherDashboard.mockResolvedValue({
    phase: 'REVIEW',
    status: 'running',
    ready_to_advance: false,
    remaining_seconds: 240,
    phase_started_at: '2026-07-31T09:00:00Z',
    media_service_status: 'ok',
    artifacts: { summary: 'ready', transcript: 'ready' },
    incident_count: 1,
    participants: [],
    not_submitted: [],
  })
  fetchMediaStatus.mockResolvedValue({
    service_status: 'ok',
    runtime_state: 'READY',
    room_kind: 'proxy_meeting',
    room_name: 'session-1',
    components: {
      recorder: { status: 'healthy' },
      asr: { status: 'healthy' },
      llm: { status: 'healthy' },
      tts: { status: 'healthy' },
      proxy: { status: 'healthy' },
    },
  })
  fetchQualitySnapshot.mockResolvedValue({
    rtc: {
      status: 'ok',
      fresh_participant_count: 3,
      stale_participant_count: 0,
      p50_rtt_ms: 120,
      p95_rtt_ms: 240,
    },
    components: {
      recorder: { status: 'healthy' },
      asr: { status: 'healthy' },
      llm: { status: 'healthy' },
      tts: { status: 'healthy' },
      proxy: { status: 'healthy' },
    },
  })
  fetchMarkers.mockResolvedValue({
    markers: [
      { marker_id: 'marker-1', type: 'technical', start_ms: 10_000, end_ms: 12_000, reason: 'A' },
      { marker_id: 'marker-2', type: 'unexpected', start_ms: 15_000, end_ms: 18_000, reason: 'B' },
    ],
  })
  fetchReplayPlans.mockResolvedValue({ replay_plans: [] })

  const wrapper = mount(Study1Researcher)
  await flushPromises()
  await continueFirstExperiment(wrapper)

  await wrapper.get('[data-test="researcher-replay-marker-ids"]').setValue('marker-1, marker-2')
  await wrapper.get('[data-test="researcher-replay-context"]').setValue(8)
  await wrapper.get('form.replay-form').trigger('submit')
  await flushPromises()

  expect(createReplayPlan).toHaveBeenCalledWith('session-1', {
    marker_ids: ['marker-1', 'marker-2'],
    context_seconds: 8,
  })
  wrapper.unmount()
})

it('submits summary QA ratings from the audit panel', async () => {
  getStudy1Identity.mockReturnValue({ role: 'researcher' })
  listStudy1Sessions.mockResolvedValue({
    sessions: [{ session_id: 'session-1', session_name: 'Alpha', phase: 'REVIEW' }],
  })
  fetchResearcherDashboard.mockResolvedValue({
    phase: 'REVIEW',
    status: 'running',
    ready_to_advance: false,
    remaining_seconds: 240,
    phase_started_at: '2026-07-31T09:00:00Z',
    media_service_status: 'ok',
    artifacts: { summary: 'ready', transcript: 'ready' },
    incident_count: 1,
    participants: [],
    not_submitted: [],
  })
  fetchMediaStatus.mockResolvedValue({
    service_status: 'ok',
    runtime_state: 'READY',
    room_kind: 'proxy_meeting',
    room_name: 'session-1',
    components: {
      recorder: { status: 'healthy' },
      asr: { status: 'healthy' },
      llm: { status: 'healthy' },
      tts: { status: 'healthy' },
      proxy: { status: 'healthy' },
    },
  })
  fetchQualitySnapshot.mockResolvedValue({
    rtc: {
      status: 'ok',
      fresh_participant_count: 3,
      stale_participant_count: 0,
      p50_rtt_ms: 120,
      p95_rtt_ms: 240,
    },
    components: {
      recorder: { status: 'healthy' },
      asr: { status: 'healthy' },
      llm: { status: 'healthy' },
      tts: { status: 'healthy' },
      proxy: { status: 'healthy' },
    },
  })
  fetchMarkers.mockResolvedValue({ markers: [] })
  fetchReplayPlans.mockResolvedValue({ replay_plans: [] })

  const wrapper = mount(Study1Researcher)
  await flushPromises()
  await continueFirstExperiment(wrapper)

  await wrapper.get('[data-test="summary-qa-artifact-id"]').setValue('summary-1')
  await wrapper.get('[data-test="summary-qa-omission"]').setValue(true)
  await wrapper.get('[data-test="summary-qa-note"]').setValue('Missed a disagreement.')
  await wrapper.get('form.summary-qa-form').trigger('submit')
  await flushPromises()

  expect(submitSummaryQa).toHaveBeenCalledWith('session-1', 'summary-1', {
    omission_error: true,
    misattribution_error: false,
    hallucination_error: false,
    decision_status_error: false,
    action_item_error: false,
    note: 'Missed a disagreement.',
  })
  wrapper.unmount()
})

it('shows a plain-language setup checklist before advanced tools', async () => {
  getStudy1Identity.mockReturnValue({ role: 'researcher' })
  listStudy1Sessions.mockResolvedValue({
    sessions: [{ session_id: 'session-setup', session_name: 'Setup', phase: 'SETUP' }],
  })
  fetchResearcherDashboard.mockResolvedValue({
    phase: 'SETUP', status: 'waiting', ready_to_advance: false, remaining_seconds: 0,
    phase_started_at: null, media_service_status: 'ok', artifacts: { summary: 'pending', transcript: 'pending' },
    incident_count: 0, next_phase: 'MATERIAL_READING',
    participants: [
      { participant_id: 'p', role: 'principal', online: true, completed_actions: ['consent:principal'] },
      { participant_id: 't1', role: 'teammate_1', online: true, completed_actions: [] },
      { participant_id: 't2', role: 'teammate_2', online: false, completed_actions: [] },
    ],
    not_submitted: ['consent:teammate_1', 'consent:teammate_2'],
  })
  fetchMediaStatus.mockResolvedValue({})
  fetchQualitySnapshot.mockResolvedValue({})
  fetchMarkers.mockResolvedValue({ markers: [] })
  fetchReplayPlans.mockResolvedValue({ replay_plans: [] })

  const wrapper = mount(Study1Researcher)
  await flushPromises()
  await continueFirstExperiment(wrapper)

  expect(wrapper.get('.setup-guide').text()).toContain('2/3')
  expect(wrapper.get('.setup-guide').text()).toContain('1/3')
  expect(wrapper.text()).toContain('teammate 1: save consent')
  expect(wrapper.get('.advanced-tools').attributes('open')).toBeUndefined()
  wrapper.unmount()
})

it('offers a prominent ZIP download when the experiment is complete', async () => {
  const navigationSpy = vi.spyOn(window.performance, 'getEntriesByType')
    .mockReturnValue([{ type: 'reload' }])
  const originalCreateObjectURL = URL.createObjectURL
  const originalRevokeObjectURL = URL.revokeObjectURL
  URL.createObjectURL = vi.fn(() => 'blob:study-export')
  URL.revokeObjectURL = vi.fn()
  const clickSpy = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})

  sessionStorage.setItem('study1_researcher_active_session_id', 'session-complete')
  getStudy1Identity.mockReturnValue({ role: 'researcher' })
  listStudy1Sessions.mockResolvedValue({
    sessions: [{ session_id: 'session-complete', session_name: 'Completed study', phase: 'COMPLETED', status: 'completed' }],
  })
  fetchResearcherDashboard.mockResolvedValue({
    session_name: 'Completed study', phase: 'COMPLETED', status: 'completed', ready_to_advance: false,
    remaining_seconds: 0, phase_started_at: '2026-08-13T00:00:00Z', next_phase: null,
    media_service_status: 'ready', artifacts: { summary: 'ready', transcript: 'ready' },
    incident_count: 0, participants: [], not_submitted: [],
  })
  fetchMediaStatus.mockResolvedValue({})
  fetchQualitySnapshot.mockResolvedValue({})
  fetchMarkers.mockResolvedValue({ markers: [] })
  fetchReplayPlans.mockResolvedValue({ replay_plans: [] })
  exportStudy1Data.mockResolvedValue(new Blob(['zip'], { type: 'application/zip' }))

  const wrapper = mount(Study1Researcher)
  await flushPromises()

  const downloadButton = wrapper.get('[data-test="download-session-files"]')
  expect(downloadButton.text()).toContain('Download experiment files')
  expect(wrapper.text()).not.toContain('Continue to next step')
  await downloadButton.trigger('click')
  await flushPromises()

  expect(exportStudy1Data).toHaveBeenCalledWith('session-complete')
  expect(clickSpy).toHaveBeenCalled()

  wrapper.unmount()
  clickSpy.mockRestore()
  navigationSpy.mockRestore()
  URL.createObjectURL = originalCreateObjectURL
  URL.revokeObjectURL = originalRevokeObjectURL
})

it('offers a prominent ZIP snapshot download while the experiment is incomplete', async () => {
  const navigationSpy = vi.spyOn(window.performance, 'getEntriesByType')
    .mockReturnValue([{ type: 'reload' }])
  const originalCreateObjectURL = URL.createObjectURL
  const originalRevokeObjectURL = URL.revokeObjectURL
  URL.createObjectURL = vi.fn(() => 'blob:study-export-in-progress')
  URL.revokeObjectURL = vi.fn()
  const clickSpy = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})

  sessionStorage.setItem('study1_researcher_active_session_id', 'session-in-progress')
  getStudy1Identity.mockReturnValue({ role: 'researcher' })
  listStudy1Sessions.mockResolvedValue({
    sessions: [{
      session_id: 'session-in-progress',
      session_name: 'In-progress study',
      phase: 'PROXY_MEETING',
      status: 'active',
    }],
  })
  fetchResearcherDashboard.mockResolvedValue({
    session_name: 'In-progress study', phase: 'PROXY_MEETING', status: 'active',
    ready_to_advance: false, remaining_seconds: 120,
    phase_started_at: '2026-08-21T00:00:00Z', next_phase: 'TENTATIVE_DECISION',
    media_service_status: 'ready', artifacts: { summary: 'pending', transcript: 'pending' },
    incident_count: 0, participants: [], not_submitted: [],
  })
  fetchMediaStatus.mockResolvedValue({ mode: 'live' })
  fetchQualitySnapshot.mockResolvedValue({})
  fetchMarkers.mockResolvedValue({ markers: [] })
  fetchReplayPlans.mockResolvedValue({ replay_plans: [] })
  exportStudy1Data.mockResolvedValue(new Blob(['partial zip'], { type: 'application/zip' }))

  const wrapper = mount(Study1Researcher)
  await flushPromises()

  expect(wrapper.text()).toContain('CURRENT EXPERIMENT SNAPSHOT')
  expect(wrapper.text()).toContain('The ZIP includes every record available so far')
  const downloadButton = wrapper.get('[data-test="download-session-files"]')
  await downloadButton.trigger('click')
  await flushPromises()

  expect(exportStudy1Data).toHaveBeenCalledWith('session-in-progress')
  expect(clickSpy).toHaveBeenCalled()

  wrapper.unmount()
  clickSpy.mockRestore()
  navigationSpy.mockRestore()
  URL.createObjectURL = originalCreateObjectURL
  URL.revokeObjectURL = originalRevokeObjectURL
})

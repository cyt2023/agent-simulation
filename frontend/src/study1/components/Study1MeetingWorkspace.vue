<script setup>
import { computed } from 'vue'

import ParticipantSeat from './ParticipantSeat.vue'
import Study1VoiceRoom from './Study1VoiceRoom.vue'
import StudyTaskPanel from './StudyTaskPanel.vue'

const props = defineProps({
  sessionId: { type: String, required: true },
  phase: { type: String, required: true },
  phaseVersion: { type: Number, required: true },
  role: { type: String, required: true },
  audioSession: { type: Object, required: true },
  taskTitle: { type: String, default: 'Current study step' },
  taskDescription: { type: String, default: '' },
  remainingSeconds: { type: Number, default: 0 },
})
const emit = defineEmits(['error'])

const delegated = computed(() => props.phase === 'PROXY_MEETING')
const bridgePhases = new Set([
  'TENTATIVE_DECISION',
  'DELEGATION_EXPECTATION',
  'REVIEW',
  'COMPREHENSION_MEASUREMENT',
])
const bridgeWaiting = computed(() => (
  ['teammate_1', 'teammate_2'].includes(props.role)
  && bridgePhases.has(props.phase)
))
const seats = computed(() => (
  delegated.value
    ? [
        { role: 'teammate_1', label: 'T1' },
        { role: 'proxy', label: 'AI Proxy for P', proxy: true },
        { role: 'teammate_2', label: 'T2' },
      ]
    : bridgeWaiting.value
      ? [
          { role: 'teammate_1', label: 'T1' },
          {
            role: 'bridge_placeholder',
            label: 'Meeting transition',
            placeholder: true,
          },
          { role: 'teammate_2', label: 'T2' },
        ]
      : [
        { role: 'principal', label: 'P' },
        { role: 'teammate_1', label: 'T1' },
        { role: 'teammate_2', label: 'T2' },
      ]
))
const formattedTime = computed(() => {
  const seconds = Math.max(0, Number(props.remainingSeconds) || 0)
  return `${String(Math.floor(seconds / 60)).padStart(2, '0')}:${String(seconds % 60).padStart(2, '0')}`
})

function valueOf(source, fallback) {
  if (source && typeof source === 'object' && 'value' in source) return source.value
  return source ?? fallback
}

const connectionState = computed(() => valueOf(props.audioSession.connectionState, 'disconnected'))
const reconnectSeconds = computed(() => valueOf(props.audioSession.reconnectSecondsRemaining, 0))
const muted = computed(() => Boolean(valueOf(props.audioSession.muted, false)))
const remotes = computed(() => valueOf(props.audioSession.remoteIdentities, new Set()))
const active = computed(() => valueOf(props.audioSession.activeIdentities, new Set()))
const taskSteps = computed(() => {
  if (props.phase === 'PRE_VOTE') {
    return [
      { title: 'Join the audio room', description: 'Connect with P, T1, and T2 for the kickoff.' },
      { title: 'Discuss your preferences', description: 'Share your priorities and listen to the team.' },
      { title: 'Submit your judgment', description: 'Record your own choice after the discussion.' },
    ]
  }
  if (props.phase === 'PROXY_MEETING') {
    return [
      { title: 'Join the audio room', description: 'Connect with T1, T2, and the AI Proxy.' },
      { title: 'Discuss the task', description: 'Use only the information available in this stage.' },
      { title: 'Wait for the next step', description: 'The researcher will advance the session.' },
    ]
  }
  return [
    { title: 'Keep audio connected', description: 'Stay available while the study continues.' },
    { title: props.taskTitle, description: props.taskDescription },
    { title: 'Follow the researcher', description: 'Continue when the next stage appears.' },
  ]
})

function seatState(seat) {
  if (seat.placeholder) return 'unavailable'
  if (connectionState.value !== 'connected') return 'waiting'
  if (seat.role === props.role || remotes.value.has(seat.role)) return 'connected'
  return 'waiting'
}
</script>

<template>
  <section class="meeting-workspace" :data-phase="phase">
    <div class="workspace-top">
      <div class="meeting-stage">
        <header class="meeting-heading">
          <div>
            <span>{{ delegated ? 'Delegated discussion' : bridgeWaiting ? 'Connection held' : 'Team audio room' }}</span>
            <h2>{{ delegated ? 'T1, the AI Proxy, and T2' : bridgeWaiting ? 'T1 and T2 remain connected' : 'P, T1, and T2' }}</h2>
            <p>{{ taskDescription }}</p>
          </div>
          <div class="meeting-meta">
            <strong class="connection-badge" :data-state="connectionState">{{ connectionState.replace('_', ' ') }}</strong>
            <strong class="meeting-clock">{{ remainingSeconds > 0 ? formattedTime : 'Audio only' }}</strong>
          </div>
        </header>
        <div class="seat-grid">
          <ParticipantSeat
            v-for="seat in seats"
            :key="seat.role"
            :role="seat.role"
            :label="seat.label"
            :proxy="seat.proxy"
            :placeholder="seat.placeholder"
            :local="seat.role === role"
            :muted="seat.role === role && muted"
            :active="!seat.placeholder && active.has(seat.role)"
            :state="seatState(seat)"
          />
        </div>
        <Study1VoiceRoom
          :session-id="sessionId"
          :phase="phase"
          :phase-version="phaseVersion"
          :role="role"
          :audio-session="audioSession"
          :show-roster="false"
          embedded
          @error="emit('error', $event)"
        />
      </div>
      <StudyTaskPanel
        :title="taskTitle"
        :description="taskDescription"
        :steps="taskSteps"
        note="Your private material and judgment are not shown to teammates."
      />
    </div>
    <div class="workspace-content">
      <slot />
    </div>
    <p v-if="connectionState === 'reconnecting'" class="sr-status" role="status">
      Reconnecting audio - {{ reconnectSeconds }}s
    </p>
  </section>
</template>

<style scoped>
.meeting-workspace { display:grid; gap:1rem; }
.workspace-top { display:grid; grid-template-columns:minmax(0,1.8fr) minmax(290px,.8fr); gap:1rem; align-items:stretch; }
.meeting-stage { min-width:0; overflow:hidden; border:1px solid #d8e0e7; border-radius:12px; background:#fff; box-shadow:0 8px 24px rgba(34,58,78,.055); }
.meeting-heading { display:flex; align-items:flex-start; justify-content:space-between; gap:1rem; padding:1.2rem 1.3rem .75rem; }
.meeting-heading span { color:#27669a; font-size:.72rem; font-weight:800; letter-spacing:.04em; text-transform:uppercase; }
.meeting-heading h2 { margin:.25rem 0 0; font-size:1.2rem; color:#172b3d; }
.meeting-heading p { max-width:560px; margin:.35rem 0 0; color:#667785; font-size:.84rem; line-height:1.45; }
.meeting-meta { flex:none; display:flex; align-items:center; gap:.45rem; }
.connection-badge,.meeting-clock { min-height:30px; display:inline-flex; align-items:center; border-radius:6px; padding:.3rem .55rem; background:#eef2f5; color:#526471; font-size:.76rem; text-transform:capitalize; }
.connection-badge[data-state='connected'] { background:#e3f5ee; color:#167054; }
.meeting-clock { color:#205a87; background:#e9f2f8; font-variant-numeric:tabular-nums; }
.seat-grid { display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:.75rem; padding:.5rem 1.3rem 1rem; }
.workspace-content { min-width:0; }
.sr-status { position:absolute; width:1px; height:1px; overflow:hidden; clip:rect(0,0,0,0); }
@media (max-width:920px) { .workspace-top { grid-template-columns:1fr; } }
@media (max-width:680px) { .seat-grid { grid-template-columns:1fr; padding:.5rem .9rem .9rem; } .meeting-heading { padding:1rem .9rem .7rem; } .meeting-meta { align-items:flex-end; flex-direction:column; } }
</style>

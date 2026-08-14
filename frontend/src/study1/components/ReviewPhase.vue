<script setup>
import { computed, nextTick, onMounted, onUnmounted, ref } from 'vue'
import { getStudy1Locale, translateStudy1Text } from '../i18n.js'
import { createReviewTelemetry } from '../composables/useReviewTelemetry.js'
import {
  fetchReview,
  fetchStudy1Recording,
  logReviewUiEvent,
  sendReviewEventBatch,
} from '../services/study1Api.js'

const props = defineProps({ sessionId: { type: String, required: true } })
const loading = ref(true)
const error = ref('')
const summary = ref(null)
const transcript = ref(null)
const recordings = ref([])
const decisions = ref([])
const replayUrl = ref('')
const replayingId = ref('')
const transcriptExpanded = ref(false)
const readyToRejoin = ref(false)
const maxDepth = ref(0)
const visitId = `review-${Date.now()}-${Math.random().toString(36).slice(2)}`
const telemetry = createReviewTelemetry({
  sessionId: props.sessionId,
  visitId,
  sendBatch: sendReviewEventBatch,
})
let heartbeatTimer = null
let scrollTimer = null

const transcriptSegments = computed(() => {
  const content = transcript.value?.content || ''
  try {
    const parsed = JSON.parse(content)
    if (Array.isArray(parsed)) {
      return parsed.map((segment, index) => {
        const sourceId = String(segment.segment_id || index + 1)
        return {
          id: `segment-${sourceId.replace(/[^A-Za-z0-9_-]/g, '-')}`,
          sourceId,
          text: `[${formatTime(segment.start_ms)}] ${roleLabel(segment.speaker)}: ${segment.text || ''}`,
        }
      })
    }
  } catch {
    // Older A artifacts stored one already-rendered segment per line.
  }
  return content.split(/\r?\n/).filter(Boolean).map((text, index) => ({
    id: `segment-${index + 1}`,
    sourceId: `legacy-${index + 1}`,
    text,
  }))
})

const transcriptBySourceId = computed(() => new Map(
  transcriptSegments.value.map(segment => [segment.sourceId, segment]),
))

const summarySections = computed(() => parseSummary(summary.value?.content || ''))

const decisionComparison = computed(() => {
  const choices = [...new Set(decisions.value.map(item => item.candidate_id).filter(Boolean))]
  if (!decisions.value.length) return null
  if (choices.length > 1) {
    return {
      tone: 'unresolved',
      title: 'Different preferences remain',
      text: `The teammates recorded different choices: ${choices.map(candidateLabel).join(' and ')}. No shared outcome should be assumed yet.`,
    }
  }
  return {
    tone: 'aligned',
    title: 'Recorded preferences currently align',
    text: `Both teammate records point to ${candidateLabel(choices[0])}. This is still not P’s final decision.`,
  }
})

function candidateLabel(candidateId) {
  return {
    nearby_city: 'Nearby city',
    nature_retreat: 'Nature retreat',
    culture_weekend: 'Culture-focused weekend',
  }[candidateId] || String(candidateId || 'No option recorded').replaceAll('_', ' ')
}

function statusLabel(status) {
  return {
    open: 'Open',
    tentative: 'Tentative',
    settled: 'Settled',
  }[status] || String(status || 'Open').replaceAll('_', ' ')
}

function parseSummary(content) {
  const value = String(content || '').trim()
  if (!value) return []
  const blocks = value.split(/(?=^##\s+)/m).filter(Boolean)
  const parsed = blocks.map((block, blockIndex) => {
    const heading = block.match(/^##\s*(?:\d+\.\s*)?([^\r\n]+)\r?\n([\s\S]*)$/)
    const title = heading?.[1]?.trim() || (blockIndex === 0 ? 'Discussion overview' : `Section ${blockIndex + 1}`)
    const body = heading?.[2]?.trim() || block.trim()
    const empty = body === 'No transcript-supported content.'
    const items = empty ? [] : body.split(/\r?\n/).filter(Boolean).map((line, itemIndex) => {
      const match = line.match(/^-\s+(.+?)\s+stated:\s*([\s\S]*?)\s*\[((?:segment:[^\]]+))\]\s*$/)
      if (!match) {
        return { id: `${blockIndex}-${itemIndex}`, speaker: 'Discussion record', text: line.replace(/^-\s*/, ''), evidence: [] }
      }
      const evidenceIds = match[3].split(',').map(value => value.replace(/^segment:/, '').trim()).filter(Boolean)
      const evidence = evidenceIds.map(id => transcriptBySourceId.value.get(id)).filter(Boolean)
      const evidenceRoles = [...new Set(evidence.map(item => item.text.split(':', 1)[0]))]
      return {
        id: `${blockIndex}-${itemIndex}`,
        speaker: match[1].includes('/') ? 'Supported by multiple speakers' : match[1],
        text: match[2].trim(),
        evidence,
        evidenceRoles,
      }
    })
    return { title, items }
  })
  return parsed
}

async function confirmReadyToRejoin() {
  await log('review_ready_to_rejoin', { decision_count: decisions.value.length })
  readyToRejoin.value = true
}

function formatTime(value) {
  const milliseconds = Math.max(0, Number(value) || 0)
  const minutes = Math.floor(milliseconds / 60000)
  const seconds = Math.floor((milliseconds % 60000) / 1000)
  const remainder = Math.floor(milliseconds % 1000)
  return `${String(minutes).padStart(2, '0')}:${String(seconds).padStart(2, '0')}.${String(remainder).padStart(3, '0')}`
}

function roleLabel(role) {
  return {
    principal: 'Human - Principal (P)',
    teammate_1: 'Human - Teammate 1 (T1)',
    teammate_2: 'Human - Teammate 2 (T2)',
    proxy: 'AI Proxy (X)',
  }[role] || role || 'Unknown'
}

function log(eventType, payload = {}) {
  return logReviewUiEvent(props.sessionId, eventType, payload).catch(() => {})
}

function markCritical(targetType, targetId) {
  const note = window.prompt(
    translateStudy1Text('Optional note for this critical marker:', getStudy1Locale()),
    '',
  ) ?? ''
  log('critical_marker', { target_type: targetType, target_id: targetId, note })
}

async function replay(recordingId) {
  if (replayUrl.value) URL.revokeObjectURL(replayUrl.value)
  const blob = await fetchStudy1Recording(props.sessionId, recordingId)
  replayUrl.value = URL.createObjectURL(blob)
  replayingId.value = recordingId
  await telemetry.replayRange({ recording_id: recordingId, start_ms: 0, end_ms: 0 })
  await log('recording_replay', { recording_id: recordingId, action: 'play' })
  await nextTick()
  document.querySelector('[data-study1-replay]')?.play()
}

function toggleTranscript() {
  transcriptExpanded.value = !transcriptExpanded.value
  telemetry.transcriptToggle(transcriptExpanded.value)
  log(transcriptExpanded.value ? 'transcript_expand' : 'transcript_collapse')
}

function handleScroll() {
  if (scrollTimer) return
  scrollTimer = window.setTimeout(() => {
    scrollTimer = null
    const element = document.documentElement
    const available = Math.max(1, element.scrollHeight - window.innerHeight)
    maxDepth.value = Math.max(maxDepth.value, Math.min(1, window.scrollY / available))
    const visible = transcriptExpanded.value
      ? transcriptSegments.value
          .filter(segment => {
            const node = document.getElementById(segment.id)
            if (!node) return false
            const rect = node.getBoundingClientRect()
            return rect.bottom >= 0 && rect.top <= window.innerHeight
          })
          .map(segment => segment.sourceId)
      : []
    telemetry.scroll({ max_depth: maxDepth.value, visible_segments: visible })
    log('scroll_depth', { max_depth: maxDepth.value, visible_segments: visible })
  }, 750)
}

function handleVisibilityChange() {
  telemetry.visibility(document.visibilityState === 'hidden' ? 'hidden' : 'visible')
}

function handleFocus() {
  telemetry.focus(true)
}

function handleBlur() {
  telemetry.focus(false)
}

onMounted(async () => {
  telemetry.enter()
  heartbeatTimer = window.setInterval(() => telemetry.heartbeat(), 5000)
  window.addEventListener('scroll', handleScroll, { passive: true })
  document.addEventListener('visibilitychange', handleVisibilityChange)
  window.addEventListener('focus', handleFocus)
  window.addEventListener('blur', handleBlur)
  try {
    const result = await fetchReview(props.sessionId)
    summary.value = result.summary
    transcript.value = result.transcript
    decisions.value = result.decision_list || []
    try {
      recordings.value = JSON.parse(result.recording_manifest?.content || '[]')
    } catch {
      recordings.value = []
    }
    if (summary.value) await log('summary_visible')
  } catch (reason) {
    error.value = reason?.message || 'Review is not available.'
  } finally {
    loading.value = false
  }
})

onUnmounted(() => {
  window.removeEventListener('scroll', handleScroll)
  document.removeEventListener('visibilitychange', handleVisibilityChange)
  window.removeEventListener('focus', handleFocus)
  window.removeEventListener('blur', handleBlur)
  if (heartbeatTimer) window.clearInterval(heartbeatTimer)
  if (scrollTimer) window.clearTimeout(scrollTimer)
  telemetry.leave()
  log('active_reading_time', {
    client_active_seconds: telemetry.activeSeconds(),
    max_depth: maxDepth.value,
  })
  log('review_page_leave')
  if (replayUrl.value) URL.revokeObjectURL(replayUrl.value)
})
</script>

<template>
  <section>
    <h2>Review the delegated discussion</h2>
    <p v-if="loading">Loading the authorized artifact...</p>
    <p v-else-if="error" class="error">{{ error }}</p>
    <template v-else>
      <article class="summary">
        <div class="artifact-heading">
          <h3>Neutral summary</h3>
          <button class="marker" @click="markCritical('summary', summary?.artifact_id || 'summary')">Mark critical</button>
        </div>
        <p class="summary-scope">This summary reflects the audio discussion only. Individual post-meeting judgments are compared separately below.</p>
        <div v-if="summarySections.length" class="summary-sections">
          <section v-for="section in summarySections" :key="section.title" class="summary-section">
            <h4>{{ section.title }}</h4>
            <p v-if="!section.items.length" class="empty-section">No relevant point was recorded in the audio for this section.</p>
            <article v-for="item in section.items" :key="item.id" class="summary-item">
              <strong>{{ item.speaker }}</strong>
              <p>{{ item.text }}</p>
              <details v-if="item.evidence.length" class="evidence">
                <summary>Show supporting transcript ({{ item.evidence.length }})</summary>
                <p v-for="evidence in item.evidence" :key="evidence.sourceId">{{ evidence.text }}</p>
              </details>
            </article>
          </section>
        </div>
        <p v-else>The summary artifact is not ready yet.</p>
      </article>
      <section class="decision-list">
        <h3>Decision list</h3>
        <p>Use this list to identify settled, tentative, and unresolved points before rejoining.</p>
        <div v-if="decisionComparison" class="decision-comparison" :class="`decision-comparison--${decisionComparison.tone}`">
          <strong>{{ decisionComparison.title }}</strong>
          <span>{{ decisionComparison.text }}</span>
        </div>
        <article v-for="decision in decisions" :key="`${decision.role}-${decision.candidate_id}`">
          <div class="decision-heading">
            <strong>{{ roleLabel(decision.role) }}</strong>
            <span class="status-pill">{{ statusLabel(decision.decision_status) }}</span>
          </div>
          <strong class="candidate-label">{{ candidateLabel(decision.candidate_id) }}</strong>
          <span v-if="decision.rationale" class="decision-rationale">Reason recorded: {{ decision.rationale }}</span>
        </article>
        <p v-if="!decisions.length">No teammate decisions have been submitted yet.</p>
        <button :disabled="readyToRejoin" @click="confirmReadyToRejoin">
          {{ readyToRejoin ? 'Ready to rejoin ✓' : 'I am ready to rejoin' }}
        </button>
      </section>
      <button class="transcript-toggle" :disabled="!transcript" @click="toggleTranscript">
        {{ transcriptExpanded ? 'Collapse transcript' : 'Expand transcript' }}
      </button>
      <div v-if="transcriptExpanded" class="transcript">
        <p
          v-for="segment in transcriptSegments"
          :id="segment.id"
          :key="segment.id"
          @mouseenter="telemetry.segmentVisible(segment.sourceId); log('transcript_segment_view', { segment_id: segment.sourceId })"
        >
          {{ segment.text }}
          <button class="marker" @click="markCritical('transcript_segment', segment.sourceId)">Mark</button>
        </p>
      </div>
      <section v-if="recordings.length" class="recordings">
        <h3>Audio replay</h3>
        <button v-for="recording in recordings" :key="recording.recording_id" @click="replay(recording.recording_id)">
          Replay {{ roleLabel(recording.role || recording.speaker || recording.participant_id) }} ({{ Math.round((recording.duration_ms || 0) / 1000) }}s)
        </button>
        <audio
          v-if="replayUrl"
          data-study1-replay
          controls
          :src="replayUrl"
          @play="log('recording_replay', { recording_id: replayingId, action: 'playback_started' })"
        />
      </section>
    </template>
  </section>
</template>

<style scoped>
.summary { border-left:4px solid #5486ad; padding:1rem 1.15rem; background:#f2f7fa; }
.summary-scope { margin:.35rem 0 1rem; color:#526575; }
.summary-sections { display:grid; gap:.8rem; }
.summary-section { padding:.85rem 1rem; border:1px solid #dbe6ed; border-radius:10px; background:#fff; }
.summary-section h4 { margin:0 0 .65rem; color:#263746; }
.summary-item { padding:.65rem 0; border-top:1px solid #edf2f5; }
.summary-item:first-of-type { border-top:0; }
.summary-item p { margin:.3rem 0; line-height:1.55; }
.empty-section { margin:0; color:#6a7884; font-style:italic; }
.evidence { margin-top:.45rem; color:#40596d; }
.evidence summary { cursor:pointer; font-weight:650; }
.evidence p { margin:.45rem 0 0; padding:.5rem .65rem; border-left:3px solid #b9cad6; background:#f7fafc; font-size:.9rem; }
.decision-list { margin-top:1rem; padding:1rem; border:1px solid #dbe3e9; border-radius:9px; background:#fff; }
.decision-list article { display:grid; gap:.25rem; margin:.65rem 0; padding:.65rem; background:#f5f7f8; border-radius:7px; }
.decision-comparison { display:grid; gap:.25rem; margin:.9rem 0; padding:.8rem 1rem; border-radius:8px; text-align:left; }
.decision-comparison--unresolved { border:1px solid #e4bf73; background:#fff8e8; color:#674b16; }
.decision-comparison--aligned { border:1px solid #91c6ad; background:#edf8f2; color:#285b43; }
.decision-heading { display:flex; justify-content:space-between; gap:1rem; align-items:center; }
.status-pill { padding:.2rem .55rem; border-radius:999px; background:#e3ebf1; color:#344c5f; font-size:.78rem; font-weight:700; }
.candidate-label { color:#243d51; }
.decision-rationale { color:#536674; }
.artifact-heading { display:flex; align-items:center; justify-content:space-between; gap:1rem; }
.artifact-heading h3 { margin-bottom:.25rem; }
.transcript-toggle { margin-top:1rem; }
.transcript { margin-top:1rem; border:1px solid #dbe3e9; border-radius:9px; padding:1rem; background:white; }
.transcript p { line-height:1.6; border-bottom:1px solid #edf0f2; padding-bottom:.65rem; }
.marker { float:right; padding:.3rem .55rem; font-size:.75rem; background:#63788a; }
.recordings { display:grid; gap:.65rem; margin-top:1rem; }
.recordings button { width:max-content; }
.recordings audio { width:100%; }
.error { color:#9b2828; }
</style>

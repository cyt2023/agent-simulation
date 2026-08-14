<script setup>
import { computed } from 'vue'
import { Check, Circle, Eye, LoaderCircle, Wifi, WifiOff } from '@lucide/vue'
import { PHASE_LABELS, ROLE_LABELS, STUDY_PHASES, participantPhaseState } from '../services/study1Flow.js'

const props = defineProps({ dashboard: { type: Object, required: true } })
const participants = computed(() => [...(props.dashboard.participants || [])].sort((a, b) => (
  ['principal', 'teammate_1', 'teammate_2'].indexOf(a.role) - ['principal', 'teammate_1', 'teammate_2'].indexOf(b.role)
)))
function state(participant, phase) {
  return participantPhaseState(participant, phase, props.dashboard.phase, props.dashboard.completion || {})
}
function stateLabel(value) {
  return { completed: 'Complete', current: 'Working now', observing: 'Waiting in current stage', upcoming: 'Not started' }[value]
}
</script>

<template>
  <section class="progress-board" aria-labelledby="participant-progress-title">
    <header>
      <div><h2 id="participant-progress-title">Participant progress</h2><p>Live view of what each person has finished and what they are doing now.</p></div>
      <div class="legend" aria-label="Progress legend"><span class="done">Complete</span><span class="now">In progress</span><span class="wait">Waiting</span><span class="later">Not started</span></div>
    </header>
    <div class="progress-scroll">
      <div class="progress-grid" :style="{ '--phase-count': STUDY_PHASES.length }">
        <div class="corner">Participant</div>
        <div v-for="phase in STUDY_PHASES" :key="`head-${phase}`" class="phase-head" :class="{ active: phase === dashboard.phase }">{{ PHASE_LABELS[phase] }}</div>
        <template v-for="participant in participants" :key="participant.participant_id">
          <div class="participant-name">
            <strong>{{ ROLE_LABELS[participant.role] }}</strong>
            <span :class="participant.online ? 'online' : 'offline'"><Wifi v-if="participant.online" :size="13"/><WifiOff v-else :size="13"/>{{ participant.online ? 'Online' : 'Offline' }}</span>
          </div>
          <div v-for="phase in STUDY_PHASES" :key="`${participant.participant_id}-${phase}`" class="phase-cell" :class="state(participant, phase)" :title="`${ROLE_LABELS[participant.role]} · ${PHASE_LABELS[phase]} · ${stateLabel(state(participant, phase))}`">
            <Check v-if="state(participant, phase) === 'completed'" :size="16" stroke-width="3" />
            <LoaderCircle v-else-if="state(participant, phase) === 'current'" :size="16" />
            <Eye v-else-if="state(participant, phase) === 'observing'" :size="16" />
            <Circle v-else :size="13" />
            <span class="sr-only">{{ stateLabel(state(participant, phase)) }}</span>
          </div>
        </template>
      </div>
    </div>
  </section>
</template>

<style scoped>
.progress-board{margin:1rem 0;padding:1.25rem;border:1px solid #d8e2e8;border-radius:14px;background:#fff;box-shadow:0 10px 30px rgba(28,53,71,.06)}
header{display:flex;align-items:flex-start;justify-content:space-between;gap:1rem;margin-bottom:1rem}h2{margin:0;color:#172f42;font-size:1.2rem}header p{margin:.25rem 0 0;color:#657684;font-size:.84rem}.legend{display:flex;gap:.45rem;flex-wrap:wrap}.legend span{padding:.3rem .55rem;border-radius:999px;font-size:.7rem;font-weight:750}.done{background:#dcf3e6;color:#17633c}.now{background:#dceeff;color:#155b91}.wait{background:#fff0cd;color:#76520b}.later{background:#eef1f3;color:#697781}.progress-scroll{overflow-x:auto;padding-bottom:.35rem}.progress-grid{min-width:1210px;display:grid;grid-template-columns:190px repeat(var(--phase-count),minmax(62px,1fr));border:1px solid #e0e7ec;border-radius:10px;overflow:hidden}.corner,.phase-head,.participant-name,.phase-cell{border-right:1px solid #e5ebef;border-bottom:1px solid #e5ebef}.corner,.phase-head{min-height:58px;display:grid;place-items:center;padding:.45rem;background:#f7f9fb;color:#506371;font-size:.7rem;font-weight:800;text-align:center}.phase-head.active{background:#e8f3fc;color:#145b8f;box-shadow:inset 0 -3px #2b78b4}.participant-name{min-height:58px;display:flex;align-items:flex-start;justify-content:center;flex-direction:column;padding:.55rem .75rem;background:#fbfcfd}.participant-name strong{font-size:.8rem;color:#263e50}.participant-name span{display:flex;align-items:center;gap:.25rem;margin-top:.25rem;font-size:.68rem}.online{color:#28764f}.offline{color:#8b5b5b}.phase-cell{min-height:58px;display:grid;place-items:center}.phase-cell.completed{background:#e8f7ee;color:#1d7549}.phase-cell.current{background:#e4f2ff;color:#17649b}.phase-cell.current svg{animation:pulse 1.5s ease-in-out infinite}.phase-cell.observing{background:#fff6df;color:#8a620d}.phase-cell.upcoming{background:#f4f6f7;color:#a1abb2}.sr-only{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0,0,0,0)}@keyframes pulse{50%{opacity:.45;transform:scale(.9)}}@media(max-width:700px){header{flex-direction:column}.progress-board{padding:1rem}}
</style>

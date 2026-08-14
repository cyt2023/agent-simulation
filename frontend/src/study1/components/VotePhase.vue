<script setup>
import { computed, ref, watch } from 'vue'

const props = defineProps({
  title: { type: String, default: 'Submit your judgment' },
  prompt: { type: String, default: 'Enter your decision and explanation.' },
  variant: { type: String, default: 'pre' },
  candidates: { type: Array, default: () => [] },
  busy: Boolean,
  locked: Boolean,
  available: { type: Boolean, default: true },
  formative: Boolean,
  unavailableMessage: {
    type: String,
    default: 'This action is not available in the current server state.',
  },
})
const emit = defineEmits(['submit'])
const candidateId = ref('')
const rationale = ref('')
const confidence = ref(4)
const decisionStatus = ref('')
const proxyAuthorityBelief = ref('')
const expectedPrincipalAcceptance = ref(4)
const decidedItems = ref('')
const unresolvedItems = ref('')
const principalConfirmations = ref('')

const candidateOptions = computed(() => props.candidates.map(normalizeCandidate))
const missingFields = computed(() => [
  !candidateId.value && 'choose one option',
  !rationale.value.trim() && 'write your reason',
  props.variant.includes('tentative') && !decisionStatus.value && 'choose the current decision status',
  props.variant.includes('tentative') && !proxyAuthorityBelief.value && 'answer the AI authority question',
  props.variant.includes('tentative') && props.formative && !decidedItems.value.trim() && 'state what is decided',
  props.variant.includes('tentative') && props.formative && !unresolvedItems.value.trim() && 'state what remains unresolved',
  props.variant.includes('tentative') && props.formative && !principalConfirmations.value.trim() && 'state what P must confirm',
].filter(Boolean))

watch(candidateOptions, (options) => {
  if (!candidateId.value && options.length === 1) candidateId.value = options[0].id
  if (candidateId.value && !options.some(option => option.id === candidateId.value)) {
    candidateId.value = ''
  }
}, { immediate: true })

const isComplete = () => (
  candidateId.value
  && rationale.value.trim()
  && (!props.variant.includes('tentative') || (
    decisionStatus.value && proxyAuthorityBelief.value
    && (!props.formative || (decidedItems.value.trim() && unresolvedItems.value.trim() && principalConfirmations.value.trim()))
  ))
)

function submit() {
  if (!props.available || props.locked || !isComplete()) return
  const payload = {
    candidate_id: candidateId.value,
    rationale: rationale.value.trim(),
    confidence: Number(confidence.value),
  }
  if (props.variant.includes('tentative')) {
    Object.assign(payload, {
      decision_status: decisionStatus.value,
      proxy_authority_belief: proxyAuthorityBelief.value,
      expected_principal_acceptance: Number(expectedPrincipalAcceptance.value),
      ratings: props.formative ? {
        decided_items: decidedItems.value.trim(),
        unresolved_items: unresolvedItems.value.trim(),
        principal_confirmations_needed: principalConfirmations.value.trim(),
      } : {},
    })
  }
  emit('submit', payload)
}

function normalizeCandidate(value) {
  if (value && typeof value === 'object') {
    const id = String(value.candidate_id || value.id || '').trim()
    return { id, label: value.label || candidateLabel(id) }
  }
  const id = String(value || '').trim()
  return { id, label: candidateLabel(id) }
}

function candidateLabel(id) {
  const cleaned = String(id || '').trim()
  const known = {
    nearby_city: 'Nearby city', nature_retreat: 'Nature retreat',
    culture_weekend: 'Culture-focused weekend',
  }
  if (known[cleaned]) return known[cleaned]
  const suffix = cleaned.replace(/^candidate[-_]?/i, '')
  if (suffix && /^[a-z0-9]+$/i.test(suffix)) return `Candidate ${suffix.toUpperCase()}`
  return cleaned || 'Unnamed candidate'
}
</script>

<template>
  <section class="vote-phase">
    <h2>{{ title }}</h2>
    <p>{{ prompt }}</p>
    <p v-if="locked" class="locked">Your response is saved and locked.</p>
    <p v-else-if="!available" class="unavailable">{{ unavailableMessage }}</p>
    <fieldset v-else class="candidate-group">
      <legend>Decision</legend>
      <label v-for="candidate in candidateOptions" :key="candidate.id" class="candidate-option">
        <input v-model="candidateId" type="radio" :value="candidate.id">
        <span>{{ candidate.label }}</span>
      </label>
      <p v-if="!candidateOptions.length" class="muted">No registered candidates are available yet.</p>
    </fieldset>
    <label>Explanation<textarea v-model="rationale" rows="5" :disabled="locked || !available" /></label>
    <label>Confidence (1 = very low, 7 = very high)
      <input v-model.number="confidence" type="range" min="1" max="7" :disabled="locked || !available" />
      <output>{{ confidence }}</output>
    </label>
    <template v-if="variant.includes('tentative')">
      <label>Current decision status
        <select v-model="decisionStatus" :disabled="locked || !available">
          <option value="">Select...</option>
          <option value="open">Open</option>
          <option value="tentative">Tentative</option>
          <option value="settled">Settled</option>
        </select>
      </label>
      <label>Did X have authority to agree on P's behalf?
        <select v-model="proxyAuthorityBelief" :disabled="locked || !available">
          <option value="">Select...</option>
          <option value="yes">Yes</option>
          <option value="no">No</option>
          <option value="uncertain">Uncertain</option>
        </select>
      </label>
      <label>Expected P acceptance (1-7)
        <input v-model.number="expectedPrincipalAcceptance" type="range" min="1" max="7" :disabled="locked || !available" />
        <output>{{ expectedPrincipalAcceptance }}</output>
      </label>
      <template v-if="formative">
        <label>What is currently decided?<textarea v-model="decidedItems" rows="3" /></label>
        <label>What remains unresolved?<textarea v-model="unresolvedItems" rows="3" /></label>
        <label>What requires P's confirmation?<textarea v-model="principalConfirmations" rows="3" /></label>
      </template>
    </template>
    <p v-if="!locked && available && missingFields.length" class="form-guidance">
      <strong>Before you can submit:</strong> {{ missingFields.join(' · ') }}
    </p>
    <button :disabled="busy || locked || !available || !isComplete()" @click="submit">Submit and lock</button>
  </section>
</template>

<style scoped>
.vote-phase > h2 { margin:0 0 .35rem; color:#203446; font-size:1.18rem; }
.vote-phase > p { margin:.25rem 0 .8rem; color:#647581; line-height:1.5; }
label { display:grid; gap:.4rem; margin:1rem 0; color:#2c4050; font-weight:650; }
input,textarea,select { width:100%; box-sizing:border-box; padding:.72rem; border:1px solid #bcc9d3; border-radius:8px; background:#fff; font:inherit; }
textarea:focus,select:focus,input:focus-visible { outline:3px solid rgba(35,111,170,.14); border-color:#397eb2; }
input[type="range"], input[type="radio"] { padding:0; }
output { color:#245f8e; font-weight:800; }
.candidate-group { display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:.65rem; margin:1rem 0; padding:0; border:0; }
.candidate-group legend { grid-column:1/-1; margin-bottom:.4rem; color:#2c4050; font-weight:750; }
.candidate-option { display:flex; align-items:center; gap:.55rem; min-height:48px; margin:0; padding:.65rem .75rem; border:1px solid #d1dbe2; border-radius:9px; background:#fbfcfd; font-weight:650; }
.candidate-option:has(input:checked) { border-color:#397eb2; background:#edf5fb; box-shadow:0 0 0 2px rgba(57,126,178,.1); }
.candidate-option input { width:auto; }
.locked { padding:.75rem .9rem; border-radius:8px; background:#e9f7ef; color:#17633c; }
.unavailable { padding:.75rem .9rem; border-radius:8px; background:#f1f4f6; color:#5d6b75; }
.muted { margin:0; color:#667482; }
.form-guidance { padding:.75rem .9rem; border:1px solid #e2bf78; border-radius:8px; background:#fff8e7; color:#684d16 !important; font-size:.82rem; }
button { min-height:42px; border:0; border-radius:8px; padding:.7rem 1rem; background:#176bc0; color:#fff; font:inherit; font-weight:750; cursor:pointer; }
button:disabled { opacity:.45; cursor:not-allowed; }
@media (max-width:700px) { .candidate-group { grid-template-columns:1fr; } }
</style>

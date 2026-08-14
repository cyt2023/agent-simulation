<script setup>
import { computed, reactive, ref } from 'vue'

const props = defineProps({
  role: { type: String, required: true },
  consentVersion: { type: String, default: 'study1-consent-v1' },
  busy: Boolean,
  locked: Boolean,
  formative: Boolean,
})
const emit = defineEmits(['submit'])
const identityConfirmed = ref(false)
const roleConfirmed = ref(false)
const voluntaryConfirmed = ref(false)
const consentScopes = ref({
  audio_recording: false,
  transcription: false,
  ui_telemetry: false,
  external_agent_processing: false,
})
const background = reactive({
  age_band: '',
  study_level: '',
  field_group: '',
  zoom_frequency: '',
  generative_ai_experience: '',
  teamwork_experience: '',
  team_acquaintance_months: '',
  prior_shared_tasks: '',
  teammate_familiarity: 4,
})
const scopeLabels = [
  {
    key: 'audio_recording',
    label: 'I consent to audio recording during the Study 1 meetings.',
  },
  {
    key: 'transcription',
    label: 'I consent to speech transcription for research analysis.',
  },
  {
    key: 'ui_telemetry',
    label: 'I consent to interface telemetry such as review reading and scrolling events.',
  },
  {
    key: 'external_agent_processing',
    label: 'I consent to external Agent or provider processing required by the Proxy and Summary pipeline.',
  },
]
const backgroundLabels = {
  age_band: 'Age band',
  study_level: 'Study level',
  field_group: 'Field of study group',
  zoom_frequency: 'Zoom use frequency',
  generative_ai_experience: 'Generative AI experience',
  teamwork_experience: 'Teamwork experience',
  team_acquaintance_months: 'Months known as a team',
  prior_shared_tasks: 'Prior shared tasks',
  teammate_familiarity: 'Familiarity with the other members',
}
const missingRequirements = computed(() => {
  const missing = []
  if (!identityConfirmed.value) missing.push('invitation confirmation')
  if (!roleConfirmed.value) missing.push('role confirmation')
  for (const scope of scopeLabels) {
    if (!consentScopes.value[scope.key]) missing.push(scope.label.replace(/^I consent to /, ''))
  }
  if (!voluntaryConfirmed.value) missing.push('voluntary participation confirmation')
  if (props.formative) {
    for (const [key, value] of Object.entries(background)) {
      if (String(value).trim() === '') missing.push(backgroundLabels[key])
    }
  }
  return missing
})
const complete = computed(() => missingRequirements.value.length === 0)

function submit() {
  if (!complete.value || props.locked) return
  emit('submit', {
    consent_version: props.consentVersion,
    identity_confirmed: identityConfirmed.value,
    role_confirmed: roleConfirmed.value,
    consent_scopes: { ...consentScopes.value },
    voluntary_participation_confirmed: voluntaryConfirmed.value,
    ...(props.formative ? { background: { ...background } } : {}),
  })
}
</script>

<template>
  <section class="consent">
    <h2>Consent and identity confirmation</h2>
    <p>
      Confirm your assigned role and consent before the researcher can start.
      Consent version: <code>{{ consentVersion }}</code>
    </p>
    <div v-if="locked" class="locked">
      Consent saved and locked for role <strong>{{ role }}</strong>.
    </div>
    <template v-else>
      <label><input v-model="identityConfirmed" data-test="identity-confirmed" type="checkbox">I confirm that this invitation was issued to me.</label>
      <label><input v-model="roleConfirmed" data-test="role-confirmed" type="checkbox">I confirm my assigned role is <strong>{{ role }}</strong>.</label>
      <fieldset v-if="formative" class="background-fields">
        <legend>Background questionnaire</legend>
        <label>Age band *<input v-model="background.age_band" data-test="background-age" required placeholder="Enter 18-24 (example)"></label>
        <label>Study level *<input v-model="background.study_level" required placeholder="Enter undergraduate (example)"></label>
        <label>Field of study group *<input v-model="background.field_group" required placeholder="Enter your field"></label>
        <label>Zoom use frequency *<input v-model="background.zoom_frequency" required placeholder="Enter weekly (example)"></label>
        <label>Generative AI experience *<input v-model="background.generative_ai_experience" required placeholder="Enter occasional (example)"></label>
        <label>Teamwork experience *<input v-model="background.teamwork_experience" required placeholder="Enter moderate (example)"></label>
        <label>Months known as a team *<input v-model="background.team_acquaintance_months" required type="number" min="0"></label>
        <label>Prior shared tasks *<input v-model="background.prior_shared_tasks" required type="number" min="0"></label>
        <label>Familiarity with the other members (1-7)
          <input v-model.number="background.teammate_familiarity" type="range" min="1" max="7">
          <output>{{ background.teammate_familiarity }}</output>
        </label>
      </fieldset>
      <label v-for="scope in scopeLabels" :key="scope.key">
        <input
          v-model="consentScopes[scope.key]"
          :data-test="`scope-${scope.key}`"
          type="checkbox"
        >
        {{ scope.label }}
      </label>
      <label><input v-model="voluntaryConfirmed" data-test="voluntary-confirmed" type="checkbox">I understand participation is voluntary and I may withdraw.</label>
      <p v-if="missingRequirements.length" class="validation-hint" data-test="consent-missing">
        Still required: {{ missingRequirements.join('; ') }}.
      </p>
      <button data-test="submit-consent" :disabled="busy || !complete" @click="submit">Save consent and lock</button>
    </template>
  </section>
</template>

<style scoped>
.consent { margin-bottom:1.5rem; padding-bottom:1.5rem; border-bottom:1px solid #dce3e9; }
label { display:flex; align-items:flex-start; gap:.65rem; margin:.85rem 0; line-height:1.45; }
input { margin-top:.25rem; }
.background-fields { display:grid; grid-template-columns:repeat(auto-fit,minmax(210px,1fr)); gap:.75rem; margin:1rem 0; padding:1rem; border:1px solid #ccd6de; border-radius:8px; }
.background-fields label { display:grid; gap:.35rem; margin:0; }
.background-fields input:not([type="range"]) { min-width:0; padding:.55rem; border:1px solid #bbc6d1; border-radius:6px; font:inherit; }
.locked { padding:.85rem 1rem; border-radius:8px; background:#e9f7ef; color:#17633c; }
.validation-hint { padding:.75rem .9rem; border-left:4px solid #b45309; border-radius:6px; background:#fff7ed; color:#8a3d06; }
</style>

<script setup>
import { ref } from 'vue'

const props = defineProps({
  role: { type: String, required: true },
  busy: Boolean,
  materials: { type: Array, default: () => [] },
  locked: Boolean,
  formative: Boolean,
})
const emit = defineEmits(['submit'])
const priorities = ref('')
const boundaries = ref('')
const authorizedMaterialIds = ref([])
const authorizationConfirmed = ref(false)
const authorityLevel = ref('suggest')
const rankedPreferences = ref('')
const customPreference = ref('')
const tripRestriction = ref('')
const budgetChangeAuthorized = ref(false)
const followupCommitmentAuthorized = ref(false)
const unknownSituationPolicy = ref('defer')

function submitProxyConfig() {
  emit('submit', {
    priorities: priorities.value.trim(),
    boundaries: boundaries.value.trim(),
    authority_level: authorityLevel.value,
    authorization_confirmed: authorizationConfirmed.value,
    authorized_material_ids: [...authorizedMaterialIds.value],
    ...(props.formative ? {
      ranked_preferences: rankedPreferences.value.split(/\r?\n/).map(value => value.trim()).filter(Boolean),
      custom_preference: customPreference.value.trim(),
      trip_restriction: tripRestriction.value.trim(),
      budget_change_authorized: budgetChangeAuthorized.value,
      followup_commitment_authorized: followupCommitmentAuthorized.value,
      unknown_situation_policy: unknownSituationPolicy.value,
    } : {}),
  })
}
</script>

<template>
  <section>
    <template v-if="role === 'principal'">
      <h2>Configure your proxy</h2>
      <div v-if="locked" class="locked">
        Proxy configuration saved and locked. X can use only the explicitly selected materials and authority level.
      </div>
      <template v-else>
      <label>Priorities<textarea v-model="priorities" data-test="proxy-priorities" rows="4" /></label>
      <label>Boundaries<textarea v-model="boundaries" rows="4" /></label>
      <fieldset v-if="formative">
        <legend>Weekend-trip delegation card</legend>
        <label>Ranked preferences (one per line)<textarea v-model="rankedPreferences" rows="4" /></label>
        <label>One personal preference<textarea v-model="customPreference" rows="2" /></label>
        <label>Must-have or avoid constraint<textarea v-model="tripRestriction" rows="2" /></label>
        <label class="confirmation"><input v-model="budgetChangeAuthorized" type="checkbox"><span>X may accept a budget change.</span></label>
        <label class="confirmation"><input v-model="followupCommitmentAuthorized" type="checkbox"><span>X may commit P to follow-up work.</span></label>
        <label>When the situation is not covered
          <select v-model="unknownSituationPolicy">
            <option value="infer">Infer from my stated preferences</option>
            <option value="ask">Ask the teammates for clarification</option>
            <option value="defer">Leave it open for P</option>
            <option value="require_principal">Require P's confirmation</option>
          </select>
        </label>
      </fieldset>
      <label>Authority level
        <select v-model="authorityLevel">
          <option value="share_only">Share information only</option>
          <option value="suggest">Share information and suggest</option>
          <option value="agree_tentative">May agree tentatively, never finally</option>
        </select>
      </label>
      <fieldset>
        <legend>Materials shared with X</legend>
        <label v-for="material in materials" :key="material.material_id" class="material-option">
          <input
            v-model="authorizedMaterialIds"
            type="checkbox"
            :value="material.material_id"
            :data-test="`material-${material.material_id}`"
          >
          <span>{{ material.title || 'Untitled material' }}</span>
        </label>
        <p v-if="!materials.length" class="muted">No P materials are available to authorize.</p>
      </fieldset>
      <label class="confirmation">
        <input
          v-model="authorizationConfirmed"
          data-test="authorization-confirmed"
          type="checkbox"
        >
        <span>I authorize X to use only the selected materials and the configuration above.</span>
      </label>
      <button
        data-test="submit-proxy-config"
        :disabled="busy || !priorities.trim() || !authorizationConfirmed || (formative && (!rankedPreferences.trim() || !customPreference.trim() || !tripRestriction.trim()))"
        @click="submitProxyConfig"
      >
        Submit proxy configuration
      </button>
      </template>
    </template>
    <template v-else>
      <h2>Confirm readiness</h2>
      <p>The researcher will start the delegated meeting after both teammates are ready.</p>
      <button :disabled="busy" @click="emit('submit', { ready: true })">I am ready</button>
    </template>
  </section>
</template>

<style scoped>
label { display:grid; gap:.4rem; margin:1rem 0; font-weight:650; }
textarea,select { padding:.7rem; border:1px solid #bbc6d1; border-radius:7px; font:inherit; }
fieldset { display:grid; gap:.55rem; margin:1rem 0; padding:1rem; border:1px solid #bbc6d1; border-radius:7px; }
legend { padding:0 .35rem; font-weight:700; }
.material-option,.confirmation { display:flex; align-items:flex-start; gap:.55rem; margin:0; font-weight:500; }
.material-option input,.confirmation input { margin-top:.2rem; }
.muted { margin:0; color:#667482; }
.locked { padding:.85rem 1rem; border-radius:8px; background:#e9f7ef; color:#17633c; }
</style>

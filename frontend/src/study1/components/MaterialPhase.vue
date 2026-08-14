<script setup>
import { computed, reactive } from 'vue'

const props = defineProps({ materials: { type: Array, default: () => [] }, busy: Boolean, formative: Boolean })
const emit = defineEmits(['acknowledge'])
const preferenceOptions = [
  'low_budget', 'comfortable_lodging', 'short_travel_time', 'food', 'nature',
  'culture', 'nightlife', 'relaxed_pace', 'minimal_walking', 'avoid_risk',
]
const profile = reactive({
  preference_1: '', preference_2: '', preference_3: '', custom_preference: '',
  restriction_type: 'must_satisfy', restriction: '',
})
const profileComplete = computed(() => {
  if (!props.formative) return true
  const ranked = [profile.preference_1, profile.preference_2, profile.preference_3]
  return ranked.every(Boolean) && new Set(ranked).size === 3 && profile.custom_preference.trim() && profile.restriction.trim()
})
const selectedPreferences = computed(() => new Set([
  profile.preference_1, profile.preference_2, profile.preference_3,
].filter(Boolean)))

function optionUnavailable(option, rank) {
  return selectedPreferences.value.has(option) && profile[`preference_${rank}`] !== option
}

function acknowledge() {
  if (!profileComplete.value) return
  emit('acknowledge', props.formative ? {
    acknowledged: true,
    preference_profile: {
      ranked_preferences: [profile.preference_1, profile.preference_2, profile.preference_3],
      custom_preference: profile.custom_preference.trim(),
      restriction_type: profile.restriction_type,
      restriction: profile.restriction.trim(),
    },
  } : { acknowledged: true })
}
</script>

<template>
  <section>
    <h2>Your assigned material</h2>
    <p class="neutral">Only the information assigned to your study role is shown here.</p>
    <article v-for="material in materials" :key="material.material_id" class="material">
      <h3>{{ material.title }}</h3>
      <p v-if="material.content" class="content">{{ material.content }}</p>
      <a v-else-if="material.storage_uri" :href="material.storage_uri" target="_blank" rel="noopener">
        Open assigned document
      </a>
    </article>
    <p v-if="!materials.length">No material has been assigned yet.</p>
    <fieldset v-if="formative" class="preference-card">
      <legend>Your private preference card</legend>
      <div class="instructions">
        <h3>How to complete this card</h3>
        <p><strong>Why:</strong> This records what matters to you before the group discussion. There is no correct answer.</p>
        <ol>
          <li>Choose three different decision priorities. Preference 1 is most important; Preference 3 is third most important.</li>
          <li>In Personal preference, state which trip option you currently favor and why.</li>
          <li>Choose Must satisfy for a hard requirement, or Should avoid for something undesirable but negotiable.</li>
          <li>Write one specific restriction from your assigned material or real preference.</li>
        </ol>
        <p class="example"><strong>Example only:</strong> short travel time → food → culture; “I currently favor the nearby city”; Must satisfy: “Return before 6 PM Sunday.”</p>
      </div>
      <label v-for="rank in [1,2,3]" :key="rank">
        Preference {{ rank }} {{ rank === 1 ? '(most important)' : '' }}
        <select v-model="profile[`preference_${rank}`]">
          <option value="">Select...</option>
          <option
            v-for="option in preferenceOptions"
            :key="option"
            :value="option"
            :disabled="optionUnavailable(option, rank)"
          >{{ option.replaceAll('_', ' ') }}</option>
        </select>
      </label>
      <label>Personal preference and reason<textarea v-model="profile.custom_preference" rows="2" placeholder="Which trip option do you currently favor, and why?" /></label>
      <label>Restriction type
        <select v-model="profile.restriction_type">
          <option value="must_satisfy">Must satisfy</option>
          <option value="should_avoid">Should avoid</option>
        </select>
      </label>
      <label>Specific restriction<textarea v-model="profile.restriction" rows="2" placeholder="Example: I must return before 6 PM Sunday." /></label>
      <p class="neutral">This card is private unless you choose to disclose it during discussion.</p>
    </fieldset>
    <button :disabled="busy || (!materials.length && !formative) || !profileComplete" @click="acknowledge">
      I have finished reading
    </button>
  </section>
</template>

<style scoped>
.neutral { color:#5c6976; }
.material { border:1px solid #dde4eb; border-radius:10px; padding:1rem; margin:1rem 0; background:#fff; }
.content { white-space:pre-wrap; line-height:1.65; }
.preference-card { display:grid; gap:.8rem; margin:1rem 0; padding:1rem; border:1px solid #ccd6de; border-radius:9px; }
.preference-card label { display:grid; gap:.35rem; font-weight:650; }
.preference-card select,.preference-card textarea { padding:.65rem; border:1px solid #bbc6d1; border-radius:7px; font:inherit; }
.instructions { padding:.9rem 1rem; border-left:4px solid #3b6ea8; border-radius:7px; background:#f1f7fd; }
.instructions h3 { margin:.1rem 0 .5rem; }
.instructions p { margin:.45rem 0; line-height:1.55; }
.instructions ol { margin:.5rem 0; padding-left:1.35rem; line-height:1.6; }
.example { color:#526779; }
</style>

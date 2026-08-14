<script setup>
import { computed } from 'vue'
import { CheckCircle2, Info, LockKeyhole } from '@lucide/vue'
import { PARTICIPANT_GUIDANCE, ROLE_LABELS } from '../services/study1Flow.js'
const props = defineProps({ phase: { type: String, required: true }, role: { type: String, required: true }, completed: Boolean })
const guidance = computed(() => PARTICIPANT_GUIDANCE[props.phase] || PARTICIPANT_GUIDANCE.SETUP)
</script>
<template>
  <section class="action-guide" :class="{ completed }" aria-live="polite">
    <div class="action-icon"><CheckCircle2 v-if="completed" :size="28"/><Info v-else :size="28"/></div>
    <div class="action-copy">
      <span>{{ completed ? 'YOUR PART IS COMPLETE' : `NOW · ${ROLE_LABELS[role] || role}` }}</span>
      <h2>{{ completed ? 'Saved successfully — wait for the researcher' : guidance.title }}</h2>
      <p>{{ completed ? 'Keep this page open. The next task will appear automatically.' : guidance.detail }}</p>
      <strong v-if="!completed"><LockKeyhole :size="16"/>{{ guidance.accent }}</strong>
    </div>
  </section>
</template>
<style scoped>
.action-guide{display:grid;grid-template-columns:50px 1fr;gap:1rem;margin:.85rem 0 1.1rem;padding:1.15rem 1.25rem;border:1px solid #9bc6e6;border-left:6px solid #2478b5;border-radius:12px;background:#eef7ff;color:#173b56;box-shadow:0 8px 22px rgba(31,95,139,.08)}.action-guide.completed{border-color:#91c7a9;border-left-color:#278158;background:#edf9f2;color:#1d5138}.action-icon{width:46px;height:46px;display:grid;place-items:center;border-radius:12px;background:#fff;color:#2478b5}.completed .action-icon{color:#278158}.action-copy span{font-size:.7rem;font-weight:850;letter-spacing:.08em;color:#3174a4}.completed .action-copy span{color:#287651}.action-copy h2{margin:.2rem 0 .35rem;font-size:1.3rem;line-height:1.2}.action-copy p{margin:0;color:#506c7f;line-height:1.5}.action-copy strong{display:flex;align-items:center;gap:.4rem;margin-top:.7rem;color:#174f78;font-size:.82rem}@media(max-width:600px){.action-guide{grid-template-columns:1fr}.action-icon{display:none}.action-copy h2{font-size:1.15rem}}
</style>

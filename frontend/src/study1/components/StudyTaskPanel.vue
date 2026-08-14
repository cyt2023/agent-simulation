<script setup>
defineProps({
  eyebrow: { type: String, default: 'Current task' },
  title: { type: String, default: 'Follow the current study step' },
  description: { type: String, default: '' },
  steps: { type: Array, default: () => [] },
  note: { type: String, default: '' },
})
</script>

<template>
  <aside class="task-panel" aria-labelledby="study-task-title">
    <span class="eyebrow">{{ eyebrow }}</span>
    <h2 id="study-task-title">{{ title }}</h2>
    <p v-if="description">{{ description }}</p>
    <ol v-if="steps.length" class="task-steps">
      <li v-for="(step, index) in steps" :key="`${index}-${step.title}`">
        <span class="step-number">{{ index + 1 }}</span>
        <div>
          <strong>{{ step.title }}</strong>
          <small v-if="step.description">{{ step.description }}</small>
        </div>
      </li>
    </ol>
    <p v-if="note" class="privacy-note">{{ note }}</p>
    <div v-if="$slots.default" class="task-content"><slot /></div>
  </aside>
</template>

<style scoped>
.task-panel { min-width:0; padding:1.2rem; border:1px solid #d8e0e7; border-radius:12px; background:#fff; box-shadow:0 8px 24px rgba(34,58,78,.055); }
.eyebrow { color:#27669a; font-size:.72rem; font-weight:800; letter-spacing:.04em; text-transform:uppercase; }
h2 { margin:.35rem 0 .4rem; font-size:1.08rem; color:#1f303a; }
p { margin:0 0 .9rem; color:#65747e; font-size:.82rem; line-height:1.45; }
.task-steps { display:grid; gap:.95rem; margin:1rem 0; padding:0; list-style:none; }
.task-steps li { display:grid; grid-template-columns:30px 1fr; gap:.7rem; align-items:start; }
.step-number { width:28px; height:28px; display:grid; place-items:center; border-radius:50%; background:#e8f2fa; color:#1767a3; font-size:.76rem; font-weight:800; }
.task-steps strong,.task-steps small { display:block; }
.task-steps strong { color:#24394a; font-size:.84rem; }
.task-steps small { margin-top:.2rem; color:#6f7e89; font-size:.75rem; line-height:1.35; }
.privacy-note { margin:1rem 0 0; padding-top:.9rem; border-top:1px solid #e4e9ed; color:#60717d; font-size:.75rem; }
.task-content { min-width:0; }
</style>

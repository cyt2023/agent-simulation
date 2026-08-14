<script setup>
import { computed } from 'vue'
import { setStudy1Locale, study1Locale } from '../i18n.js'

const chinese = computed(() => study1Locale.value === 'zh-CN')
</script>

<template>
  <div class="language-toggle" role="group" aria-label="Language / 语言">
    <button
      type="button"
      :class="{ active: !chinese }"
      :aria-pressed="!chinese"
      @click="setStudy1Locale('en')"
    >
      EN
    </button>
    <button
      type="button"
      :class="{ active: chinese }"
      :aria-pressed="chinese"
      @click="setStudy1Locale('zh-CN')"
    >
      中文
    </button>
  </div>
</template>

<style scoped>
.language-toggle {
  position: fixed;
  top: 14px;
  right: 18px;
  z-index: 10000;
  display: inline-flex;
  gap: 3px;
  padding: 4px;
  border: 1px solid #cad5e2;
  border-radius: 999px;
  background: rgba(255, 255, 255, .96);
  box-shadow: 0 5px 18px rgba(21, 42, 70, .12);
  backdrop-filter: blur(8px);
}

button {
  min-width: 44px;
  min-height: 34px;
  padding: 5px 11px;
  border: 0;
  border-radius: 999px;
  background: transparent;
  color: #4b5d73;
  font: 700 13px/1 system-ui, sans-serif;
  cursor: pointer;
}

button.active {
  background: #245fa8;
  color: #fff;
}

button:focus-visible {
  outline: 3px solid rgba(36, 95, 168, .28);
  outline-offset: 2px;
}

@media (max-width: 680px) {
  .language-toggle { top: 8px; right: 8px; }
  button { min-height: 32px; min-width: 40px; padding-inline: 8px; }
}
</style>

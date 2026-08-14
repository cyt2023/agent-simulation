<script setup>
import { Bot, Headphones, MicOff, UserRound } from '@lucide/vue'

defineProps({
  role: { type: String, required: true },
  label: { type: String, required: true },
  state: { type: String, default: 'waiting' },
  active: Boolean,
  local: Boolean,
  muted: Boolean,
  proxy: Boolean,
  placeholder: Boolean,
})
</script>

<template>
  <article
    class="participant-seat"
    data-participant-seat
    :data-role="role"
    :data-state="state"
    :data-placeholder="placeholder ? 'true' : undefined"
    :class="{ active: active && !placeholder, proxy, placeholder }"
  >
    <div class="avatar" aria-hidden="true">
      <Headphones v-if="placeholder" :size="30" />
      <Bot v-else-if="proxy" :size="30" />
      <UserRound v-else :size="30" />
    </div>
    <div class="seat-copy">
      <strong>{{ label }}</strong>
      <span v-if="local" class="local-label">You</span>
      <small>{{ placeholder ? 'Not in the room' : active ? 'Speaking' : state === 'connected' ? 'Listening' : 'Waiting to join' }}</small>
    </div>
    <MicOff v-if="local && muted" class="seat-state" :size="18" aria-label="Microphone muted" />
    <Headphones v-else class="seat-state" :size="18" aria-hidden="true" />
  </article>
</template>

<style scoped>
.participant-seat { min-width:0; min-height:128px; display:grid; grid-template-rows:1fr auto; justify-items:center; align-items:center; gap:.55rem; padding:1rem; border:1px solid #d7e0e7; border-radius:10px; background:#fbfcfd; color:#203446; }
.participant-seat.active { border-color:#2c9a7b; box-shadow:0 0 0 3px rgba(44,154,123,.12); }
.participant-seat.proxy { background:#f2faf7; border-color:#b8ded2; }
.participant-seat.placeholder { border-style:dashed; background:#f6f8fa; color:#74838e; }
.avatar { width:54px; height:54px; display:grid; place-items:center; border-radius:50%; background:#e5edf4; color:#526b7d; }
.active .avatar { background:#d9f2ea; color:#167054; }
.proxy .avatar { background:#dff3ec; color:#28735f; }
.placeholder .avatar { background:#e9edf0; color:#83919a; }
.seat-copy { min-width:0; display:grid; justify-items:center; gap:.2rem; text-align:center; }
.seat-copy strong { max-width:100%; font-size:.96rem; overflow-wrap:anywhere; }
.seat-copy small { color:#70808b; font-size:.76rem; }
.local-label { padding:.1rem .35rem; border-radius:4px; background:#e4f0f9; color:#216796; font-size:.68rem; font-weight:700; text-transform:uppercase; }
.seat-state { position:absolute; justify-self:end; align-self:start; color:#84939d; }
.participant-seat { position:relative; }
@media (max-width:680px) { .participant-seat { min-height:132px; grid-template-columns:52px 1fr auto; grid-template-rows:1fr; justify-items:start; text-align:left; } .avatar { width:52px; height:52px; } .seat-copy { justify-items:start; text-align:left; } .seat-state { position:static; } }
</style>

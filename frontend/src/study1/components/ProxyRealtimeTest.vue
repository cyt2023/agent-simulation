<script setup>
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { Download, Mic, PhoneOff, Radio, RotateCcw } from '@lucide/vue'
import { createProxyTestRealtimeCall, saveProxyTestTranscript } from '../services/study1Api.js'
import { getStudy1Locale } from '../i18n.js'

const emit = defineEmits(['close'])

const status = ref('idle')
const error = ref('')
const entries = ref([])
const partialUser = ref('')
const partialProxy = ref('')
const testId = ref('')
const startedAt = ref(null)
const savedFilename = ref('')
const remoteAudio = ref(null)
const microphones = ref([])
const selectedMicrophone = ref('')
let peer = null
let dataChannel = null
let localStream = null

const connected = computed(() => status.value === 'connected')
const statusText = computed(() => ({
  idle: '尚未连接',
  connecting: '正在连接 Realtime…',
  connected: '已连接，可以直接说话',
  stopping: '正在保存转录…',
  stopped: '测试已结束，转录已保存',
  error: '连接失败',
}[status.value] || status.value))

async function refreshMicrophones() {
  if (!navigator.mediaDevices?.enumerateDevices) return
  const devices = await navigator.mediaDevices.enumerateDevices()
  microphones.value = devices.filter(device => device.kind === 'audioinput')
  if (!selectedMicrophone.value && microphones.value.length) {
    selectedMicrophone.value = microphones.value[0].deviceId
  }
}

function appendEntry(speaker, text) {
  const clean = String(text || '').trim()
  if (!clean) return
  const previous = entries.value.at(-1)
  if (previous?.speaker === speaker && previous.text === clean) return
  entries.value.push({
    speaker,
    text: clean,
    timestamp: new Date().toISOString(),
  })
}

function readTranscript(event, fallback = '') {
  return String(
    event.transcript
    || event.item?.transcript
    || event.item?.content?.[0]?.transcript
    || event.item?.formatted?.transcript
    || fallback
    || '',
  ).trim()
}

function handleRealtimeEvent(message) {
  let event
  try { event = JSON.parse(message.data) } catch { return }
  const type = String(event.type || '')
  if (type === 'error') {
    error.value = event.error?.message || 'Realtime 返回错误'
    return
  }
  if (type.includes('input_audio_transcription') && type.endsWith('.delta')) {
    partialUser.value += String(event.delta || '')
  }
  if (type.includes('input_audio_transcription') && type.endsWith('.completed')) {
    appendEntry('researcher', readTranscript(event, partialUser.value))
    partialUser.value = ''
  }
  if (type.startsWith('response.') && type.includes('audio_transcript') && type.endsWith('.delta')) {
    partialProxy.value += String(event.delta || '')
  }
  if (type.startsWith('response.') && type.includes('audio_transcript') && type.endsWith('.done')) {
    appendEntry('proxy', readTranscript(event, partialProxy.value))
    partialProxy.value = ''
  }
  if (type === 'response.done' && partialProxy.value.trim()) {
    appendEntry('proxy', partialProxy.value)
    partialProxy.value = ''
  }
}

async function start() {
  if (status.value === 'connecting' || connected.value) return
  error.value = ''
  savedFilename.value = ''
  status.value = 'connecting'
  testId.value = crypto.randomUUID()
  startedAt.value = new Date().toISOString()
  try {
    localStream = await navigator.mediaDevices.getUserMedia({
      audio: {
        deviceId: selectedMicrophone.value ? { exact: selectedMicrophone.value } : undefined,
        channelCount: 1,
        echoCancellation: true,
        noiseSuppression: true,
        autoGainControl: true,
      },
    })
    await refreshMicrophones()
    selectedMicrophone.value = localStream.getAudioTracks()[0]?.getSettings()?.deviceId || selectedMicrophone.value
    peer = new RTCPeerConnection({ iceServers: [{ urls: 'stun:stun.l.google.com:19302' }] })
    peer.ontrack = event => {
      const [stream] = event.streams
      if (remoteAudio.value && stream) {
        remoteAudio.value.srcObject = stream
        remoteAudio.value.play().catch(() => {})
      }
    }
    peer.onconnectionstatechange = () => {
      if (['failed', 'disconnected'].includes(peer?.connectionState) && connected.value) {
        error.value = 'Realtime 连接已断开，请结束后重新测试。'
      }
    }
    localStream.getAudioTracks().forEach(track => peer.addTrack(track, localStream))
    dataChannel = peer.createDataChannel('oai-events')
    dataChannel.onmessage = handleRealtimeEvent
    dataChannel.onopen = () => { status.value = 'connected' }
    const offer = await peer.createOffer()
    await peer.setLocalDescription(offer)
    const answer = await createProxyTestRealtimeCall(
      offer.sdp,
      getStudy1Locale() === 'zh-CN' ? 'zh-CN' : 'en',
    )
    await peer.setRemoteDescription({ type: 'answer', sdp: answer })
  } catch (reason) {
    error.value = reason?.message || '无法连接 Realtime'
    status.value = 'error'
    cleanupConnection()
  }
}

function cleanupConnection() {
  try { dataChannel?.close() } catch {}
  try { peer?.close() } catch {}
  localStream?.getTracks().forEach(track => track.stop())
  if (remoteAudio.value) remoteAudio.value.srcObject = null
  dataChannel = null
  peer = null
  localStream = null
}

async function stop() {
  if (!['connected', 'connecting', 'error'].includes(status.value)) return
  status.value = 'stopping'
  cleanupConnection()
  try {
    const result = await saveProxyTestTranscript({
      test_id: testId.value,
      language: getStudy1Locale(),
      started_at: startedAt.value,
      ended_at: new Date().toISOString(),
      entries: entries.value,
    })
    savedFilename.value = result.filename
    status.value = 'stopped'
  } catch (reason) {
    error.value = `对话已结束，但服务器保存失败：${reason.message}`
    status.value = 'stopped'
  }
}

function reset() {
  cleanupConnection()
  entries.value = []
  partialUser.value = ''
  partialProxy.value = ''
  error.value = ''
  savedFilename.value = ''
  status.value = 'idle'
}

function downloadTranscript() {
  const lines = entries.value.map(item => (
    `[${item.timestamp}] ${item.speaker === 'proxy' ? 'AI Proxy' : 'Researcher'}: ${item.text}`
  ))
  const blob = new Blob([lines.join('\n\n')], { type: 'text/plain;charset=utf-8' })
  const url = URL.createObjectURL(blob)
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = `proxy-realtime-test-${testId.value || 'transcript'}.txt`
  anchor.click()
  URL.revokeObjectURL(url)
}

onMounted(() => refreshMicrophones().catch(() => {}))
onUnmounted(() => cleanupConnection())
</script>

<template>
  <section class="proxy-test-shell">
    <header class="proxy-test-header">
      <div>
        <h1>测试 AI Proxy</h1>
        <p>正式实验前，先与 Realtime Proxy 对话并检查中文识别、声音、打断和转录效果。</p>
      </div>
      <button class="secondary" type="button" @click="emit('close')">返回实验记录</button>
    </header>

    <div class="proxy-test-status" :class="`is-${status}`">
      <Radio :size="22" />
      <div><strong>{{ statusText }}</strong><span>模型：GPT Realtime · 中文语音 · 自动判断发言结束</span></div>
    </div>
    <p v-if="error" class="proxy-test-error">{{ error }}</p>

    <div class="proxy-test-grid">
      <section class="conversation-panel">
        <div v-if="!entries.length && !partialUser && !partialProxy" class="conversation-empty">
          <Mic :size="38" />
          <strong v-if="connected">正在监听，请直接和 Proxy 说话</strong>
          <strong v-else>点击“开始测试”，允许麦克风，然后直接和 Proxy 说话</strong>
          <span v-if="connected">你的话和 Proxy 的回答会实时显示在这里。</span>
          <span v-else>建议测试：连续追问、说到一半停顿、打断 AI、讨论一个简单选择。</span>
        </div>
        <div v-for="(entry, index) in entries" :key="`${entry.timestamp}-${index}`" class="turn" :class="entry.speaker">
          <span>{{ entry.speaker === 'proxy' ? 'AI Proxy' : '你' }}</span>
          <p>{{ entry.text }}</p>
        </div>
        <div v-if="partialUser" class="turn researcher partial"><span>你 · 识别中</span><p>{{ partialUser }}</p></div>
        <div v-if="partialProxy" class="turn proxy partial"><span>AI Proxy · 回答中</span><p>{{ partialProxy }}</p></div>
      </section>

      <aside class="test-guide">
        <h2>检查这四项</h2>
        <ol>
          <li><strong>中文识别</strong><span>你说的话是否准确出现在左侧。</span></li>
          <li><strong>自然程度</strong><span>声音、停顿和语速是否像正常对话。</span></li>
          <li><strong>打断处理</strong><span>AI 说话时插话，看它是否停止并回应新内容。</span></li>
          <li><strong>不重复</strong><span>连续追问时不应反复念同一句材料。</span></li>
        </ol>
      </aside>
    </div>

    <footer class="proxy-test-controls">
      <label class="microphone-picker">
        <span>麦克风</span>
        <select v-model="selectedMicrophone" :disabled="connected || status === 'connecting'">
          <option v-for="(device, index) in microphones" :key="device.deviceId" :value="device.deviceId">
            {{ device.label || `麦克风 ${index + 1}` }}
          </option>
        </select>
      </label>
      <button v-if="!connected" class="primary" type="button" :disabled="status === 'connecting' || status === 'stopping'" @click="start">
        <Mic :size="19" /> {{ status === 'stopped' || status === 'error' ? '重新连接' : '开始测试' }}
      </button>
      <button v-else class="danger" type="button" @click="stop"><PhoneOff :size="19" /> 结束并保存转录</button>
      <button type="button" class="secondary" :disabled="!entries.length" @click="downloadTranscript"><Download :size="18" /> 下载转录</button>
      <button type="button" class="secondary" :disabled="connected" @click="reset"><RotateCcw :size="18" /> 清空</button>
      <span v-if="savedFilename">服务器已保存：{{ savedFilename }}</span>
    </footer>
    <audio ref="remoteAudio" autoplay />
  </section>
</template>

<style scoped>
.proxy-test-shell { max-width: 1180px; margin: 32px auto 70px; color: #17263a; }
.proxy-test-header { display: flex; justify-content: space-between; gap: 24px; align-items: flex-start; margin-bottom: 24px; }
.proxy-test-header h1 { margin: 0 0 8px; font-size: 2rem; }
.proxy-test-header p { margin: 0; color: #607086; font-size: 1.05rem; }
.proxy-test-status { display: flex; gap: 14px; align-items: center; padding: 18px 22px; border: 1px solid #cbd7e6; border-radius: 14px; background: #f5f8fc; }
.proxy-test-status div { display: flex; flex-direction: column; gap: 3px; }
.proxy-test-status span { color: #69798c; font-size: .9rem; }
.proxy-test-status.is-connected { border-color: #83c3a3; background: #eaf7f0; color: #17683f; }
.proxy-test-status.is-connecting { border-color: #8eb1e3; background: #edf4ff; color: #245fa8; }
.proxy-test-error { padding: 12px 16px; border-radius: 10px; background: #fff0ef; color: #a02d25; }
.proxy-test-grid { display: grid; grid-template-columns: minmax(0, 1fr) 300px; gap: 20px; margin-top: 20px; }
.conversation-panel, .test-guide { border: 1px solid #d5deea; border-radius: 16px; background: white; }
.conversation-panel { min-height: 460px; max-height: 620px; padding: 24px; overflow-y: auto; }
.conversation-empty { min-height: 410px; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 14px; text-align: center; color: #5c6c80; }
.conversation-empty strong { color: #263b55; font-size: 1.08rem; }
.turn { width: min(82%, 680px); margin-bottom: 18px; }
.turn span { display: block; margin: 0 8px 6px; color: #6b7a8c; font-size: .82rem; font-weight: 700; }
.turn p { margin: 0; padding: 13px 16px; border-radius: 14px; line-height: 1.65; background: #eef3f8; }
.turn.researcher { margin-left: auto; }
.turn.researcher span { text-align: right; }
.turn.researcher p { background: #326bc0; color: white; }
.turn.partial { opacity: .65; }
.test-guide { padding: 24px; }
.test-guide h2 { margin: 0 0 20px; font-size: 1.25rem; }
.test-guide ol { margin: 0; padding-left: 22px; }
.test-guide li { margin-bottom: 20px; padding-left: 5px; }
.test-guide li strong, .test-guide li span { display: block; }
.test-guide li span { margin-top: 4px; color: #69798c; line-height: 1.45; }
.proxy-test-controls { display: flex; flex-wrap: wrap; align-items: center; gap: 12px; margin-top: 20px; }
.microphone-picker { display: flex; align-items: center; gap: 8px; min-width: min(100%, 360px); color: #52667d; font-weight: 700; }
.microphone-picker select { min-width: 240px; min-height: 44px; padding: 0 10px; border: 1px solid #c4cfdd; border-radius: 10px; background: white; color: #263b55; font: inherit; }
.proxy-test-controls button, .proxy-test-header button { display: inline-flex; align-items: center; gap: 8px; min-height: 44px; padding: 0 18px; border-radius: 10px; font: inherit; font-weight: 700; cursor: pointer; }
.primary { border: 1px solid #326bc0; background: #326bc0; color: white; }
.danger { border: 1px solid #b43d36; background: #b43d36; color: white; }
.secondary { border: 1px solid #c4cfdd; background: white; color: #30445d; }
button:disabled { opacity: .45; cursor: not-allowed; }
.proxy-test-controls > span { color: #4e6a5a; font-size: .9rem; }
audio { display: none; }
@media (max-width: 820px) {
  .proxy-test-header { flex-direction: column; }
  .proxy-test-grid { grid-template-columns: 1fr; }
  .conversation-panel { min-height: 390px; }
  .test-guide { order: -1; }
}
</style>

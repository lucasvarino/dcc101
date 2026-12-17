<script setup lang="ts">
import type { Event as DashMessage, MediaPlayerClass, TrackChangeRenderedEvent } from 'dashjs'
import { Captions, Headphones, RadioTower } from 'lucide-vue-next'
import type { DashEvent, DashObservation } from '~/types/project'

const scheme = 'urn:project:audio-description:2026'
const props = defineProps<{ manifest: string; poster?: string }>()
const emit = defineEmits<{ time: [number]; received: [DashObservation]; resetEvents: []; triggered: [DashObservation] }>()
const { url } = useApi()
const video = ref<HTMLVideoElement>()
const ready = ref(false)
const error = ref('')
const narrationError = ref('')
const captions = ref(true)
const rate = ref(1)
const mode = ref<'original' | 'mixed' | 'events'>('original')
const eventText = ref('')
const received = new Map<string, DashEvent>()
let player: MediaPlayerClass | undefined
let narration: HTMLAudioElement | undefined
let activeId: string | undefined
let lastTriggeredId: string | undefined
let buffering = true
let originalRendered = false
let frame = 0
let generation = 0

function isEvent(value: Partial<DashEvent>): value is DashEvent {
  return typeof value.id === 'string' && Number.isSafeInteger(value.start_ms)
    && Number.isSafeInteger(value.duration_ms) && Number(value.duration_ms) > 0
    && typeof value.text === 'string' && typeof value.audio_url === 'string'
    && /^\/api\/projects\/[a-f0-9]+\/files\/narrations\/[a-f0-9]+\.wav$/.test(value.audio_url)
}

async function connect() {
  const run = ++generation
  player?.destroy()
  player = undefined
  narratorStop()
  ready.value = false
  error.value = ''
  narrationError.value = ''
  originalRendered = false
  received.clear()
  lastTriggeredId = undefined
  emit('resetEvents')
  try {
    const { MediaPlayer } = await import('dashjs')
    if (run !== generation || !video.value) return
    const instance = MediaPlayer().create()
    player = instance
    instance.initialize()
    instance.setAutoPlay(false)
    instance.setInitialMediaSettingsFor('audio', { role: 'main' })
    instance.on(MediaPlayer.events.STREAM_INITIALIZED, () => {
      ready.value = true
      originalRendered = String(instance.getCurrentTrackFor('audio')?.id) === '1'
      selectTrack()
    })
    instance.on(MediaPlayer.events.TRACK_CHANGE_RENDERED, (event) => {
      const change = event as TrackChangeRenderedEvent
      if (change.mediaType === 'audio') {
        originalRendered = String(change.newMediaInfo.id) === '1'
        synchronize()
      }
    })
    instance.on(scheme, (event) => {
      const payload = (event as unknown as { event: DashMessage }).event?.messageData
      if (typeof payload !== 'string') return
      try {
        const item = JSON.parse(payload) as Partial<DashEvent>
        if (!isEvent(item) || received.has(item.id)) return
        received.set(item.id, item)
        emit('received', { ...item, observed_ms: Math.round((video.value?.currentTime || 0) * 1000) })
        synchronize()
      } catch {
        narrationError.value = 'Um evento DASH contém dados inválidos.'
      }
    }, undefined, { mode: MediaPlayer.events.EVENT_MODE_ON_RECEIVE })
    instance.on(MediaPlayer.events.ERROR, (event) => {
      error.value = typeof event.error === 'object' ? event.error.message : 'Falha na reprodução MPEG-DASH.'
    })
    instance.attachView(video.value)
    video.value.playbackRate = rate.value
    instance.attachSource(props.manifest)
  } catch {
    error.value = 'O player MPEG-DASH não pôde ser inicializado neste navegador.'
  }
}

function selectTrack() {
  if (!player || !ready.value) return
  narratorStop()
  lastTriggeredId = undefined
  narrationError.value = ''
  const desired = mode.value === 'mixed' ? '2' : '1'
  const source = player.getTracksFor('audio').find(track => String(track.id) === desired)
  if (!source) {
    error.value = 'A faixa de áudio selecionada não está disponível.'
    return
  }
  if (String(player.getCurrentTrackFor('audio')?.id) !== desired) {
    originalRendered = false
    player.setCurrentTrack(source)
  }
  synchronize()
}

function narratorStop() {
  if (!activeId) return
  narration?.pause()
  narration?.removeAttribute('src')
  narration?.load()
  activeId = undefined
}

function synchronize() {
  const element = video.value
  if (!element) return
  const time = element.currentTime * 1000
  const item = [...received.values()].find(event => event.start_ms <= time && time < event.start_ms + event.duration_ms)
  eventText.value = captions.value && item ? item.text : ''
  if (!item || mode.value !== 'events' || !originalRendered || element.seeking || !narration) {
    narratorStop()
    if (!item) lastTriggeredId = undefined
    return
  }
  if (activeId !== item.id) {
    narration.src = url(item.audio_url)
    activeId = item.id
  }
  narration.playbackRate = element.playbackRate
  narration.volume = element.volume
  narration.muted = element.muted
  const position = (time - item.start_ms) / 1000
  if (narration.readyState && Math.abs(narration.currentTime - position) > 0.12) {
    narration.currentTime = Math.min(position, narration.duration || position)
  }
  if (element.paused || buffering || element.ended) narration.pause()
  else if (narration.paused && !narration.ended) {
    const id = item.id
    void narration.play().then(() => {
      if (activeId === id && lastTriggeredId !== id) {
        lastTriggeredId = id
        emit('triggered', { ...item, observed_ms: Math.round(element.currentTime * 1000) })
      }
    }).catch((cause: DOMException) => {
      if (cause.name === 'AbortError') return
      if (activeId === id) narrationError.value = 'A narração por eventos não pôde ser reproduzida.'
    })
  }
}

function updateClock() {
  if (video.value) emit('time', Math.round(video.value.currentTime * 1000))
  synchronize()
}

function playing() {
  buffering = false
  cancelAnimationFrame(frame)
  const tick = () => {
    synchronize()
    if (!video.value?.paused && !buffering) frame = requestAnimationFrame(tick)
  }
  tick()
}

function waiting() {
  buffering = true
  cancelAnimationFrame(frame)
  synchronize()
}

function seek(ms: number) {
  if (video.value && Number.isFinite(video.value.duration)) video.value.currentTime = Math.min(ms / 1000, video.value.duration)
}
defineExpose({ seek })

onMounted(() => {
  narration = new Audio()
  narration.preload = 'auto'
  narration.addEventListener('loadedmetadata', synchronize)
  void connect()
})
watch(() => props.manifest, connect)
watch(mode, selectTrack)
watch(captions, synchronize)
watch(rate, (value) => { if (video.value) video.value.playbackRate = value })
onUnmounted(() => {
  generation++
  cancelAnimationFrame(frame)
  narratorStop()
  narration?.removeEventListener('loadedmetadata', synchronize)
  player?.destroy()
})
</script>

<template>
  <section class="panel player-panel" aria-labelledby="player-heading">
    <header class="panel-header">
      <div class="heading-icon"><RadioTower :size="18" aria-hidden="true" /><h2 id="player-heading">Reprodução</h2></div>
      <span class="badge">MPEG-DASH</span>
    </header>
    <div class="video-shell">
      <video ref="video" controls playsinline :poster="poster" aria-label="Vídeo do projeto"
        @timeupdate="updateClock" @playing="playing" @waiting="waiting" @pause="waiting" @ended="waiting"
        @seeking="waiting" @seeked="updateClock" @ratechange="rate = video?.playbackRate || 1; synchronize()" @volumechange="synchronize" />
    </div>
    <p v-if="error" class="alert player-error" role="alert">{{ error }}</p>
    <div class="player-toolbar">
      <label class="player-control"><Headphones :size="17" aria-hidden="true" /> Faixa de áudio
        <select v-model="mode" class="player-select" :disabled="!ready">
          <option value="original">Original</option>
          <option value="mixed">Com audiodescrição</option>
          <option value="events">Por eventos (experimental)</option>
        </select>
      </label>
      <label class="player-control">Velocidade
        <select v-model.number="rate" class="player-select speed-select" :disabled="!ready">
          <option :value="0.75">0,75×</option><option :value="1">1×</option>
          <option :value="1.25">1,25×</option><option :value="1.5">1,5×</option><option :value="2">2×</option>
        </select>
      </label>
      <label class="check-label"><Captions :size="17" aria-hidden="true" /><input v-model="captions" type="checkbox"> Exibir descrições</label>
    </div>
    <p v-if="narrationError" class="alert player-error" role="alert">{{ narrationError }}</p>
    <div v-if="captions" class="caption-bar" aria-live="off">{{ eventText || 'As descrições aparecem aqui durante a reprodução.' }}</div>
  </section>
</template>

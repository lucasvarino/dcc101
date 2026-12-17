<script setup lang="ts">
import { Layers3 } from 'lucide-vue-next'
import type { Description, Interval, Scene } from '~/types/project'
import { timestamp } from '~/utils/copy'

const props = defineProps<{ duration: number; position: number; scenes: Scene[]; speech: Interval[]; windows: Interval[]; descriptions: Description[] }>()
const emit = defineEmits<{ seek: [number] }>()
const tracks = computed(() => [
  { name: 'Cenas', key: 'scene', blocks: props.scenes.map((row, i) => ({ ...row, label: `Cena ${i + 1}` })) },
  { name: 'Fala detectada', key: 'speech', blocks: props.speech.map(row => ({ ...row, label: 'Fala detectada' })) },
  { name: 'Janelas livres', key: 'window', blocks: props.windows.map(row => ({ ...row, label: 'Janela livre' })) },
  { name: 'Narrações', key: 'voice', blocks: props.descriptions.flatMap(row =>
    row.playback_start_ms == null || row.playback_end_ms == null ? []
      : [{ start_ms: row.playback_start_ms, end_ms: row.playback_end_ms, label: row.description }]) },
])
const ratio = (ms: number) => `${Math.min(100, 100 * ms / Math.max(1, props.duration))}%`
</script>

<template>
  <section class="panel panel-pad timeline" aria-labelledby="timeline-heading">
    <div class="panel-title">
      <div class="heading-icon"><Layers3 :size="18" aria-hidden="true" /><h2 id="timeline-heading">Timeline</h2></div>
      <span class="time-readout">{{ timestamp(position, true) }}</span>
    </div>
    <div class="timeline-grid">
      <template v-for="track in tracks" :key="track.key">
        <span class="track-label">{{ track.name }}</span>
        <div class="track" :data-track="track.key">
          <button v-for="(block, index) in track.blocks" :key="index" type="button" class="track-block"
            :title="`${block.label} · ${timestamp(block.start_ms, true)}–${timestamp(block.end_ms, true)}`"
            :aria-label="`${block.label}, ir para ${timestamp(block.start_ms, true)}`"
            :style="{ left: ratio(block.start_ms), width: ratio(block.end_ms - block.start_ms) }"
            @click="emit('seek', block.start_ms)" />
          <span class="playhead" :style="{ left: ratio(position) }" aria-hidden="true" />
        </div>
      </template>
      <label for="timeline-range" class="track-label">Posição</label>
      <div>
        <input id="timeline-range" type="range" :max="duration" min="0" step="1" :value="position"
          :aria-valuetext="timestamp(position, true)" @input="emit('seek', Number(($event.target as HTMLInputElement).value))">
        <div class="ruler"><span>00:00</span><span>{{ timestamp(duration) }}</span></div>
      </div>
    </div>
  </section>
</template>

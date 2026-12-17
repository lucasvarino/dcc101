<script setup lang="ts">
import { Code2, Download, RadioTower, RotateCw } from 'lucide-vue-next'
import type { Artifact, DashEvent, DashObservation, Metrics, Project } from '~/types/project'
import { stages, timestamp } from '~/utils/copy'

const props = defineProps<{
  project: Project; metrics: Metrics | null; artifacts: Artifact[]; planned: DashEvent[];
  received: DashObservation[]; triggered: DashObservation[]; busy: boolean
}>()
const emit = defineEmits<{ repackage: [] }>()
const { url, request } = useApi()
const source = ref('')
const sourceError = ref(false)
const manifest = computed(() => `/api/projects/${props.project.id}/manifest.mpd`)

watch(() => props.artifacts, () => { source.value = ''; sourceError.value = false })

async function readManifest(event: Event) {
  if (!(event.target as HTMLDetailsElement).open || source.value) return
  sourceError.value = false
  try {
    source.value = await request<string>(manifest.value, { responseType: 'text' })
  } catch {
    sourceError.value = true
  }
}

const labels: Record<string, string> = {
  described_video: 'Vídeo com audiodescrição', narration_audio: 'Faixa de narração',
  original_audio: 'Faixa original', described_audio: 'Faixa mixada', descriptions: 'Descrições em JSON',
}
const metadata = computed(() => {
  const video = props.project.video_metadata
  return [
    ['Resolução', video.width ? `${video.width} × ${video.height}` : '—'],
    ['Quadros por segundo', video.frame_rate ?? '—'],
    ['Codec de vídeo', video.video_codec ?? '—'],
    ['Codec de áudio', video.audio_codec ?? 'Sem faixa original'],
    ['Canais de áudio', video.audio_channels ?? '—'],
    ['Amostragem de áudio', video.audio_sample_rate ? `${video.audio_sample_rate} Hz` : '—'],
    ['Análise visual', props.project.settings_used.vision ?? '—'],
    ['Detecção de fala', props.project.settings_used.vad ?? '—'],
    ['Voz', props.project.settings_used.voice ?? '—'],
    ['Velocidade da voz', props.project.settings_used.speech_speed ?? '—'],
  ]
})
</script>

<template>
  <section class="panel panel-pad">
    <div class="panel-title"><div class="heading-icon"><Code2 :size="18" aria-hidden="true" /><h2>Detalhes técnicos</h2></div></div>
    <dl class="key-grid">
      <div v-for="[key, value] in metadata" :key="key"><dt>{{ key }}</dt><dd>{{ value }}</dd></div>
    </dl>
    <div v-if="metrics" class="technical-block">
      <h3>Métricas automáticas</h3>
      <dl class="key-grid">
        <div><dt>Cenas</dt><dd>{{ metrics.scenes }}</dd></div>
        <div><dt>Descrições geradas</dt><dd>{{ metrics.generated }}</dd></div>
        <div><dt>Descrições usadas</dt><dd>{{ metrics.used }}</dd></div>
        <div><dt>Descrições descartadas</dt><dd>{{ metrics.discarded }}</dd></div>
        <div><dt>Tempo de narração</dt><dd>{{ timestamp(metrics.narrated_ms, true) }}</dd></div>
        <div><dt>Cobertura do vídeo</dt><dd>{{ metrics.coverage_percent.toLocaleString('pt-BR') }}%</dd></div>
        <div><dt>Sobreposição com fala</dt><dd>{{ metrics.speech_overlap_percent.toLocaleString('pt-BR') }}%</dd></div>
        <div><dt>Atraso médio</dt><dd>{{ timestamp(metrics.mean_delay_ms, true) }}</dd></div>
        <div><dt>Processamento total</dt><dd>{{ timestamp(metrics.total_processing_ms, true) }}</dd></div>
        <div><dt>Requisições à IA externa</dt><dd>{{ metrics.ai_requests }}</dd></div>
      </dl>
      <details class="disclosure"><summary>Tempo por etapa</summary>
        <dl class="key-grid"><div v-for="(length, key) in metrics.stage_times_ms" :key="key">
          <dt>{{ stages[key] }}</dt><dd>{{ timestamp(length, true) }}</dd>
        </div></dl>
      </details>
      <details v-if="metrics.delays_ms.length" class="disclosure"><summary>Atrasos por narração</summary>
        <ol class="event-list"><li v-for="(delay, index) in metrics.delays_ms" :key="index">{{ timestamp(delay, true) }}</li></ol>
      </details>
      <p class="subtle">A precisão, a relevância visual e a qualidade percebida dependem de avaliação humana.</p>
    </div>
    <div class="technical-block">
      <div class="heading-icon"><RadioTower :size="17" aria-hidden="true" /><h3>Event Streams</h3></div>
      <p class="subtle">Esquema experimental <code>urn:project:audio-description:2026</code>.</p>
      <details class="disclosure"><summary>Eventos no manifesto ({{ planned.length }})</summary>
        <ol class="event-list"><li v-for="event in planned" :key="event.id">
          <time>{{ timestamp(event.start_ms, true) }}</time> {{ event.text }}
        </li></ol>
      </details>
      <details open class="disclosure"><summary>Recebidos pelo player ({{ received.length }})</summary>
        <p v-if="!received.length" class="subtle">Nenhum evento recebido.</p>
        <ol v-else class="event-list">
          <li v-for="event in received" :key="event.id">
            <time>{{ timestamp(event.start_ms, true) }}</time> {{ event.text }}
            <span class="subtle">Recebido na posição {{ timestamp(event.observed_ms, true) }}</span>
          </li>
        </ol>
      </details>
      <details class="disclosure"><summary>Narrações acionadas por eventos ({{ triggered.length }})</summary>
        <ol class="event-list"><li v-for="(event, index) in triggered" :key="index">
          <time>{{ timestamp(event.observed_ms, true) }}</time> {{ event.text }}
        </li></ol>
      </details>
    </div>
    <div v-if="project.has_output" class="technical-block">
      <details class="disclosure" @toggle="readManifest"><summary>Manifesto MPD</summary>
        <p v-if="sourceError" class="alert">Falha ao carregar o manifesto.</p>
        <pre v-else>{{ source || 'Carregando…' }}</pre>
      </details>
      <div class="actions">
        <template v-for="item in artifacts" :key="item.type">
          <UiButton v-if="labels[item.type]" variant="outline" as-child>
            <a :href="url(item.url + '?download=true')"><Download :size="15" aria-hidden="true" /> {{ labels[item.type] }}</a>
          </UiButton>
        </template>
        <UiButton variant="outline" :disabled="busy" @click="emit('repackage')"><RotateCw :size="15" aria-hidden="true" /> Reempacotar</UiButton>
      </div>
    </div>
  </section>
</template>

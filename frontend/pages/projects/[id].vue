<script setup lang="ts">
import { TabsContent, TabsList, TabsRoot, TabsTrigger } from 'reka-ui'
import { ArrowLeft, Check, Circle, CircleAlert, Clapperboard, ListChecks, LoaderCircle, Play, RotateCw, Trash2 } from 'lucide-vue-next'
import type { Artifact, DashEvent, DashObservation, Description, Interval, Metrics, Project, Scene, Stage } from '~/types/project'
import { dateLabel, errorMessage, projectStatus, stageStatus, stages, timestamp } from '~/utils/copy'

const { request, url } = useApi()
const route = useRoute()
const prefix = `/api/projects/${String(route.params.id)}`
const project = ref<(Project & { stages: Stage[] })>()
const scenes = ref<Scene[]>([])
const speech = ref<Interval[]>([])
const windows = ref<Interval[]>([])
const descriptions = ref<Description[]>([])
const metrics = ref<Metrics | null>(null)
const artifacts = ref<Artifact[]>([])
const planned = ref<DashEvent[]>([])
const received = ref<DashObservation[]>([])
const triggered = ref<DashObservation[]>([])
const selected = ref('descriptions')
const showStages = ref(false)
const position = ref(0)
const error = ref('')
const initialLoad = ref(true)
const acting = ref(false)
const player = ref<{ seek: (ms: number) => void }>()
const active = computed(() => ['uploading', 'queued', 'running'].includes(project.value?.status || ''))
const editable = computed(() => !acting.value && project.value?.status === 'complete')
const manifest = computed(() => {
  const artifact = artifacts.value.find(item => item.type === 'manifest')
  return artifact ? url(artifact.url) : ''
})

let timer: ReturnType<typeof setTimeout>
let stopped = false
let loading = false
let loadedVersion = ''
let loadedStatus = ''
useHead({ title: computed(() => project.value?.name || 'Projeto') })

async function load() {
  if (loading || stopped) return
  loading = true
  try {
    const latest = await request<Project & { stages: Stage[] }>(prefix + '/status')
    if (stopped) return
    project.value = latest
    if ((latest.status === 'complete' && latest.updated_at !== loadedVersion)
        || (latest.status === 'failed' && loadedStatus !== latest.updated_at)) {
      const results = await Promise.all([
        request<Scene[]>(prefix + '/scenes'), request<Interval[]>(prefix + '/speech-intervals'),
        request<Interval[]>(prefix + '/windows'), request<Description[]>(prefix + '/descriptions'),
        request<Metrics>(prefix + '/metrics'), request<Artifact[]>(prefix + '/artifacts'),
        latest.has_output ? request<DashEvent[]>(prefix + '/events') : Promise.resolve([]),
      ])
      if (stopped) return
      ;[scenes.value, speech.value, windows.value, descriptions.value, metrics.value, artifacts.value, planned.value] = results
      if (latest.status === 'complete') loadedVersion = latest.updated_at
      loadedStatus = latest.updated_at
    }
    error.value = ''
  } catch (cause) {
    error.value = errorMessage(cause)
  } finally {
    initialLoad.value = false
    loading = false
  }
}

async function poll() {
  if (stopped) return
  await load()
  if (!stopped) timer = setTimeout(poll, active.value ? 1000 : 3000)
}
onMounted(poll)
onUnmounted(() => { stopped = true; clearTimeout(timer) })

async function action(path: string, method: 'POST' | 'DELETE' | 'PATCH', body?: object) {
  if (acting.value) return
  acting.value = true
  error.value = ''
  try {
    await request(path, { method, body })
    if (path === prefix && method === 'DELETE') await navigateTo('/')
    else await load()
  } catch (cause) {
    error.value = errorMessage(cause)
  } finally {
    acting.value = false
  }
}

function seek(ms: number) {
  player.value?.seek(ms)
}
function resetEvents() {
  received.value = []
  triggered.value = []
  position.value = 0
}
</script>

<template>
  <NuxtLink to="/" class="breadcrumb"><ArrowLeft :size="17" aria-hidden="true" /> Voltar aos projetos</NuxtLink>
  <p v-if="initialLoad" class="panel state" role="status">Carregando projeto…</p>
  <div v-else-if="!project" class="panel state">
    <p role="alert">{{ error || 'Projeto indisponível.' }}</p>
    <UiButton variant="outline" @click="load">Tentar novamente</UiButton>
  </div>
  <template v-else>
    <section class="intro detail-intro">
      <div>
        <h1>{{ project.name }}</h1>
        <div class="detail-meta">
          <span class="badge" :data-status="project.status">{{ projectStatus[project.status] }}</span>
          <span v-if="project.duration_ms">{{ timestamp(project.duration_ms) }}</span>
          <span>{{ dateLabel(project.created_at) }}</span>
        </div>
      </div>
      <div class="actions">
      <UiButton v-if="project.has_output && !active && project.status !== 'failed'" variant="outline"
        :aria-expanded="showStages" aria-controls="processing-stages" @click="showStages = !showStages">
        <ListChecks :size="16" aria-hidden="true" /> Etapas
      </UiButton>
      <ConfirmAction title="Excluir projeto?" description="O vídeo e todos os arquivos gerados serão removidos."
        :disabled="active || acting" @confirm="action(prefix, 'DELETE')">
        <Trash2 :size="16" aria-hidden="true" /> Excluir projeto
      </ConfirmAction>
      </div>
    </section>
    <p v-if="error" class="alert page-alert" role="alert">{{ error }}</p>
    <div v-if="project.settings_used.mode === 'demo'" class="demo-note">
      Descrições genéricas, narrações em tom de teste e detecção de fala simulada.
    </div>

    <section v-if="showStages || !project.has_output || active || project.status === 'failed'"
      id="processing-stages" class="panel panel-pad progress-panel">
      <div class="panel-title">
        <div class="heading-icon"><ListChecks :size="18" aria-hidden="true" /><h2>Processamento</h2></div>
        <UploadDialog v-if="!project.has_video && !active" :project="project" @uploaded="load" />
        <UiButton v-else-if="project.status === 'uploaded'" :disabled="acting" @click="action(prefix + '/process', 'POST')">
          <Play :size="16" aria-hidden="true" /> Processar
        </UiButton>
        <UiButton v-else-if="project.status === 'failed'" :disabled="acting" @click="action(prefix + '/process', 'POST')">
          <RotateCw :size="16" aria-hidden="true" /> Reexecutar etapa
        </UiButton>
      </div>
      <div class="progress-meta">
        <span>{{ (project.current_stage && stages[project.current_stage]) || projectStatus[project.status] }}</span>
        <strong>{{ project.progress }}%</strong>
      </div>
      <progress :value="project.progress" max="100" aria-label="Progresso do processamento" />
      <p v-if="project.error_message" role="alert" class="alert">{{ project.error_message }}</p>
      <ol class="stage-list">
        <li v-for="row in project.stages" :key="row.name">
          <span :data-status="row.status" class="stage-icon">
            <Check v-if="row.status === 'complete'" :size="16" aria-hidden="true" />
            <LoaderCircle v-else-if="row.status === 'running'" :size="16" aria-hidden="true" />
            <CircleAlert v-else-if="row.status === 'failed'" :size="16" aria-hidden="true" />
            <Circle v-else :size="13" aria-hidden="true" />
          </span>
          <span>{{ stages[row.name] }}</span><span class="badge" :data-status="row.status">{{ stageStatus[row.status] }}</span>
        </li>
      </ol>
    </section>

    <div v-if="project.has_output && manifest" class="workspace-grid">
      <div class="workspace-column">
        <DashPlayer ref="player" :manifest="manifest" :poster="project.thumbnail_url ? url(project.thumbnail_url) : undefined"
          @time="position = $event" @received="received.push($event)" @triggered="triggered.push($event)" @reset-events="resetEvents" />
        <ProjectTimeline :duration="project.duration_ms || 0" :position="position" :scenes="scenes" :speech="speech"
          :windows="windows" :descriptions="descriptions" @seek="seek" />
      </div>

      <TabsRoot v-model="selected" class="workspace-column">
        <TabsList class="tab-list" aria-label="Informações do projeto">
          <TabsTrigger value="descriptions">Audiodescrições</TabsTrigger>
          <TabsTrigger value="scenes">Cenas</TabsTrigger>
          <TabsTrigger value="technical">Técnico</TabsTrigger>
        </TabsList>
        <TabsContent value="descriptions">
          <DescriptionPanel :descriptions="descriptions" :editable="editable" @seek="seek"
            @edit="(id, description, priority) => action(`/api/descriptions/${id}`, 'PATCH', { description, priority })"
            @regenerate="id => action(`/api/descriptions/${id}/regenerate`, 'POST')"
            @remove="id => action(`/api/descriptions/${id}`, 'DELETE')" />
        </TabsContent>
        <TabsContent value="scenes">
          <section class="panel panel-pad">
            <div class="panel-title"><div class="heading-icon"><Clapperboard :size="18" aria-hidden="true" /><h2>Cenas identificadas</h2></div></div>
            <p v-if="!scenes.length" class="muted">Nenhuma cena identificada.</p>
            <ol class="scene-list">
              <li v-for="(scene, index) in scenes" :key="scene.id">
                <button type="button" class="scene-row" @click="seek(scene.start_ms)">
                  <img :src="url(scene.thumbnail_url)" alt="" loading="lazy">
                  <span><strong>Cena {{ index + 1 }}</strong><small>{{ timestamp(scene.start_ms, true) }} – {{ timestamp(scene.end_ms, true) }}</small></span>
                  <Play :size="16" aria-hidden="true" />
                </button>
              </li>
            </ol>
          </section>
        </TabsContent>
        <TabsContent value="technical">
          <TechnicalPanel :project="project" :metrics="metrics" :artifacts="artifacts" :planned="planned" :received="received"
            :triggered="triggered" :busy="!editable" @repackage="action(prefix + '/repackage', 'POST')" />
        </TabsContent>
      </TabsRoot>
    </div>
  </template>
</template>

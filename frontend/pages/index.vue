<script setup lang="ts">
import { ArrowUpRight, Clapperboard, Film, FolderOpen } from 'lucide-vue-next'
import type { Project } from '~/types/project'
import { dateLabel, errorMessage, projectStatus, timestamp } from '~/utils/copy'

useHead({ title: 'Projetos' })
const { request, url } = useApi()
const projects = ref<Project[]>([])
const loading = ref(true)
const error = ref('')
let timer: ReturnType<typeof setInterval>

async function load() {
  try {
    projects.value = await request<Project[]>('/api/projects')
    error.value = ''
  } catch (cause) {
    error.value = errorMessage(cause)
  } finally {
    loading.value = false
  }
}
onMounted(() => {
  void load()
  timer = setInterval(() => {
    if (projects.value.some(project => ['running', 'queued', 'uploading'].includes(project.status))) void load()
  }, 2500)
})
onUnmounted(() => clearInterval(timer))
</script>

<template>
  <section class="intro">
    <div>
      <div class="section-label"><Clapperboard :size="16" aria-hidden="true" /> Estúdio de audiodescrição</div>
      <h1>Projetos</h1>
      <p>Envie seus vídeos, acompanhe a geração de audiodescrições e revise a sincronização.</p>
    </div>
    <UploadDialog />
  </section>
  <p v-if="loading" role="status" class="panel state">Carregando projetos…</p>
  <div v-else-if="error" class="panel state">
    <p role="alert">{{ error }}</p>
    <UiButton variant="outline" @click="load">Tentar novamente</UiButton>
  </div>
  <div v-else-if="!projects.length" class="panel empty-state">
    <div class="empty-art"><FolderOpen :size="32" :stroke-width="1.55" aria-hidden="true" /></div>
    <h2>Nenhum projeto ainda</h2>
    <p>Adicione um vídeo MP4 para começar.</p>
    <UploadDialog />
  </div>
  <div v-else class="project-grid">
    <NuxtLink v-for="project in projects" :key="project.id" :to="`/projects/${project.id}`" class="project-card panel">
      <div class="project-image">
        <img v-if="project.thumbnail_url" :src="url(project.thumbnail_url)" alt="" loading="lazy">
        <Film v-else :size="34" :stroke-width="1.5" aria-hidden="true" />
        <span v-if="project.duration_ms" class="duration">{{ timestamp(project.duration_ms) }}</span>
      </div>
      <div class="project-meta">
        <h2>{{ project.name }}</h2><ArrowUpRight :size="17" aria-hidden="true" />
        <span class="badge" :data-status="project.status">{{ projectStatus[project.status] }}</span>
        <span class="project-date">{{ dateLabel(project.created_at) }}</span>
      </div>
    </NuxtLink>
  </div>
</template>

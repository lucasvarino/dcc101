<script setup lang="ts">
import { DialogClose, DialogContent, DialogDescription, DialogOverlay, DialogPortal, DialogRoot, DialogTitle, DialogTrigger } from 'reka-ui'
import { FileVideo, Plus, UploadCloud, X } from 'lucide-vue-next'
import type { Project } from '~/types/project'
import { errorMessage } from '~/utils/copy'

const props = defineProps<{ project?: Project }>()
const { request } = useApi()
const open = ref(false)
const name = ref('')
const input = ref<HTMLInputElement>()
const file = ref<File>()
const created = ref<Project>()
const uploading = ref(false)
const error = ref('')
const dragging = ref(false)

function select(item?: File) {
  if (!item) return
  if (!/\.mp4$/i.test(item.name)) {
    error.value = 'Selecione um arquivo com extensão .mp4.'
    return
  }
  error.value = ''
  file.value = item
  if (!name.value) name.value = item.name.replace(/\.mp4$/i, '').slice(0, 120)
}

async function submit() {
  if (!file.value || uploading.value) return
  uploading.value = true
  error.value = ''
  try {
    let project = props.project || created.value
    if (!project) {
      project = await request<Project>('/api/projects', { method: 'POST', body: { name: name.value } })
      created.value = project
    }
    const base = `/api/projects/${project.id}`
    if (!project.has_video) {
      const form = new FormData()
      form.append('file', file.value)
      project = await request<Project>(base + '/upload', { method: 'POST', body: form })
      created.value = project
    }
    await request(base + '/process', { method: 'POST' })
    open.value = false
    if (props.project) emit('uploaded')
    else await navigateTo(`/projects/${project.id}`)
  } catch (cause) {
    error.value = errorMessage(cause)
  } finally {
    uploading.value = false
  }
}

const emit = defineEmits<{ uploaded: [] }>()
</script>

<template>
  <DialogRoot v-model:open="open">
    <DialogTrigger as-child>
      <UiButton><Plus :size="18" aria-hidden="true" /> {{ project ? 'Enviar vídeo' : 'Adicionar vídeo' }}</UiButton>
    </DialogTrigger>
    <DialogPortal>
      <DialogOverlay class="dialog-overlay" />
      <DialogContent class="dialog" @escape-key-down="uploading && $event.preventDefault()" @interact-outside="uploading && $event.preventDefault()">
        <DialogClose class="icon-button dialog-close" aria-label="Fechar" :disabled="uploading"><X :size="20" /></DialogClose>
        <DialogTitle as="h2">{{ project ? 'Enviar vídeo' : 'Adicionar vídeo' }}</DialogTitle>
        <DialogDescription>Selecione um vídeo MP4 para gerar audiodescrições.</DialogDescription>
        <form class="form-stack" @submit.prevent="submit">
          <input ref="input" class="sr-only" type="file" accept=".mp4,video/mp4" tabindex="-1"
            aria-label="Arquivo MP4" :disabled="uploading" @change="select(($event.target as HTMLInputElement).files?.[0])">
          <button type="button" class="dropzone" :class="{ dragging }" :disabled="uploading || created?.has_video"
            @click="input?.click()" @dragover.prevent="dragging = true" @dragleave.prevent="dragging = false"
            @drop.prevent="dragging = false; if (!uploading && !created?.has_video) select($event.dataTransfer?.files[0])">
            <span class="tile-icon"><component :is="file ? FileVideo : UploadCloud" :size="23" aria-hidden="true" /></span>
            <strong>{{ file?.name || 'Clique para selecionar ou arraste o vídeo' }}</strong>
            <small>{{ file ? `${(file.size / 1_000_000).toFixed(2)} MB` : 'Arquivo MP4' }}</small>
          </button>
          <label v-if="!project" class="field">Nome do projeto
            <input v-model="name" required maxlength="120" :disabled="uploading || !!created" placeholder="Ex. Curta de demonstração">
          </label>
          <p v-if="error" class="alert" role="alert">{{ error }}</p>
          <div class="dialog-actions">
            <DialogClose as-child><UiButton variant="outline" :disabled="uploading">Cancelar</UiButton></DialogClose>
            <UiButton type="submit" :disabled="!file || (!project && !name.trim()) || uploading">
              {{ uploading ? 'Enviando…' : 'Enviar e processar' }}
            </UiButton>
          </div>
        </form>
      </DialogContent>
    </DialogPortal>
  </DialogRoot>
</template>

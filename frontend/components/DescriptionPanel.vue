<script setup lang="ts">
import { MessageSquareText, Pencil, RefreshCw, Trash2 } from 'lucide-vue-next'
import type { Description } from '~/types/project'
import { descriptionStatus, priorities, timestamp } from '~/utils/copy'

defineProps<{ descriptions: Description[]; editable: boolean }>()
const emit = defineEmits<{
  edit: [id: number, description: string, priority: Description['priority']]
  regenerate: [id: number]
  remove: [id: number]
  seek: [ms: number]
}>()
const { url } = useApi()
const editing = ref<number>()
const text = ref('')
const priority = ref<Description['priority']>('medium')

function start(item: Description) {
  editing.value = item.id
  text.value = item.description
  priority.value = item.priority
}

function save(id: number) {
  if (!text.value.trim()) return
  emit('edit', id, text.value, priority.value)
  editing.value = undefined
}
</script>

<template>
  <section class="panel panel-pad">
    <div class="panel-title">
      <div class="heading-icon"><MessageSquareText :size="18" aria-hidden="true" /><h2>Audiodescrições</h2></div>
      <span class="badge">{{ descriptions.length }}</span>
    </div>
    <p v-if="!descriptions.length" class="muted">Nenhuma audiodescrição disponível.</p>
    <ol v-else class="description-list">
      <li v-for="item in descriptions" :key="item.id" class="description-row">
        <div class="description-meta">
          <UiButton v-if="item.playback_start_ms != null" variant="ghost" class="time-button"
            @click="emit('seek', item.playback_start_ms)">
            {{ timestamp(item.playback_start_ms, true) }} – {{ timestamp(item.playback_end_ms, true) }}
          </UiButton>
          <span v-else class="time-readout">Cena em {{ timestamp(item.source_start_ms, true) }}</span>
          <span class="badge" :data-status="item.status">{{ descriptionStatus[item.status] }}</span>
          <span class="badge">Prioridade {{ priorities[item.priority].toLowerCase() }}</span>
          <span v-if="item.audio_duration_ms" class="subtle">{{ (item.audio_duration_ms / 1000).toLocaleString('pt-BR') }} s</span>
        </div>
        <form v-if="editing === item.id" class="form-stack description-form" @submit.prevent="save(item.id)">
          <label class="field">Texto da narração<textarea v-model="text" rows="3" required maxlength="500" /></label>
          <label class="field">Prioridade
            <select v-model="priority"><option v-for="(label, key) in priorities" :key="key" :value="key">{{ label }}</option></select>
          </label>
          <div class="actions">
            <UiButton type="submit" :disabled="!editable || !text.trim()">Salvar revisão</UiButton>
            <UiButton variant="outline" @click="editing = undefined">Cancelar</UiButton>
          </div>
        </form>
        <template v-else>
          <p class="description-content">{{ item.description }}</p>
          <p v-if="item.rejection_reason" class="subtle">{{ item.rejection_reason }}</p>
          <audio v-if="item.audio_url" controls preload="none" :src="url(item.audio_url)"
            :aria-label="`Ouvir narração em ${timestamp(item.playback_start_ms, true)}`" />
          <div class="actions">
            <UiButton variant="outline" :disabled="!editable" @click="start(item)"><Pencil :size="15" aria-hidden="true" /> Editar</UiButton>
            <UiButton variant="outline" :disabled="!editable" @click="emit('regenerate', item.id)"><RefreshCw :size="15" aria-hidden="true" /> Regenerar</UiButton>
            <ConfirmAction title="Excluir audiodescrição?" description="A narração e seu evento serão removidos do resultado publicado."
              :disabled="!editable" @confirm="emit('remove', item.id)"><Trash2 :size="15" aria-hidden="true" /> Excluir</ConfirmAction>
          </div>
        </template>
      </li>
    </ol>
  </section>
</template>

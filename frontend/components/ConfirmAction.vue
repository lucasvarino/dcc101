<script setup lang="ts">
import {
  AlertDialogAction, AlertDialogCancel, AlertDialogContent, AlertDialogDescription,
  AlertDialogOverlay, AlertDialogPortal, AlertDialogRoot, AlertDialogTitle, AlertDialogTrigger,
} from 'reka-ui'

defineProps<{ title: string; description: string; disabled?: boolean }>()
const emit = defineEmits<{ confirm: [] }>()
</script>

<template>
  <AlertDialogRoot>
    <AlertDialogTrigger as-child><UiButton variant="danger" :disabled="disabled"><slot /></UiButton></AlertDialogTrigger>
    <AlertDialogPortal>
      <AlertDialogOverlay class="dialog-overlay" />
      <AlertDialogContent class="dialog">
        <AlertDialogTitle as="h2">{{ title }}</AlertDialogTitle>
        <AlertDialogDescription>{{ description }}</AlertDialogDescription>
        <div class="dialog-actions form-stack-actions">
          <AlertDialogCancel as-child><UiButton variant="outline">Cancelar</UiButton></AlertDialogCancel>
          <AlertDialogAction as-child><UiButton variant="danger" @click="emit('confirm')">Excluir</UiButton></AlertDialogAction>
        </div>
      </AlertDialogContent>
    </AlertDialogPortal>
  </AlertDialogRoot>
</template>

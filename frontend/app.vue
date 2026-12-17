<script setup lang="ts">
import { AudioLines, FlaskConical } from 'lucide-vue-next'

const { request } = useApi()
const mode = ref<string>()
onMounted(async () => {
  try {
    mode.value = (await request<{ provider_mode: string }>('/api/health')).provider_mode
  } catch {
    mode.value = undefined
  }
})
</script>

<template>
  <a class="skip-link" href="#main">Ir para o conteúdo</a>
  <header class="topbar">
    <div class="shell topbar-inner">
      <NuxtLink to="/" class="brand">
        <span class="brand-icon"><AudioLines :size="21" aria-hidden="true" /></span>
        <span>AudioCena</span>
      </NuxtLink>
      <div class="topbar-right">
        <NuxtLink to="/" class="nav-link">Projetos</NuxtLink>
        <span v-if="mode === 'demo'" class="demo-chip"><FlaskConical :size="14" aria-hidden="true" /> Modo demonstração</span>
      </div>
    </div>
  </header>
  <main id="main" class="shell main"><NuxtPage /></main>
</template>

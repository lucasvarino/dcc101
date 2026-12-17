import type { Description, ProjectStatus, StageStatus } from '~/types/project'

export const projectStatus: Record<ProjectStatus, string> = {
  draft: 'Aguardando vídeo', uploading: 'Enviando', uploaded: 'Pronto para processar',
  queued: 'Na fila', running: 'Processando', failed: 'Falhou', complete: 'Concluído',
}

export const stages: Record<string, string> = {
  validation: 'Validar o vídeo', metadata: 'Ler metadados', audio: 'Extrair o áudio',
  segmentation: 'Identificar cenas', vision: 'Analisar as imagens', speech: 'Detectar fala',
  windows: 'Calcular janelas sem fala', planning: 'Planejar audiodescrições', synthesis: 'Sintetizar narrações',
  duration: 'Validar duração e posição', mixing: 'Mixar as faixas', packaging: 'Empacotar MPEG-DASH',
  events: 'Gerar eventos temporizados', publish: 'Publicar o resultado',
}

export const stageStatus: Record<StageStatus, string> = {
  pending: 'Pendente', running: 'Em andamento', failed: 'Falhou', complete: 'Concluída',
}
export const priorities: Record<Description['priority'], string> = { high: 'Alta', medium: 'Média', low: 'Baixa' }
export const descriptionStatus: Record<Description['status'], string> = {
  candidate: 'Candidata', scheduled: 'Posicionada', rejected: 'Descartada',
}

export function timestamp(ms: number | null | undefined, precise = false) {
  if (ms == null) return '—'
  const seconds = Math.floor(ms / 1000)
  const pad = (value: number) => String(value).padStart(2, '0')
  return `${pad(Math.floor(seconds / 60))}:${pad(seconds % 60)}${precise ? ',' + String(ms % 1000).padStart(3, '0') : ''}`
}

export function dateLabel(date: string) {
  return new Intl.DateTimeFormat('pt-BR', { dateStyle: 'medium', timeZone: 'America/Sao_Paulo' }).format(new Date(date))
}

export function errorMessage(error: unknown) {
  const value = error as { data?: { detail?: unknown }; statusCode?: number } | null
  if (typeof value?.data?.detail === 'string') return value.data.detail
  if (value?.statusCode === 422) return 'Confira os dados informados.'
  return 'A operação falhou. Verifique se a API está disponível e tente novamente.'
}

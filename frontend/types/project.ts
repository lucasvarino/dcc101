export type ProjectStatus = 'draft' | 'uploading' | 'uploaded' | 'queued' | 'running' | 'failed' | 'complete'
export type StageStatus = 'pending' | 'running' | 'failed' | 'complete'

export interface Project {
  id: string
  name: string
  status: ProjectStatus
  current_stage: string | null
  progress: number
  duration_ms: number | null
  video_metadata: Record<string, string | number | null>
  settings_used: Record<string, string | number>
  error_message: string | null
  created_at: string
  updated_at: string
  thumbnail_url: string | null
  has_video: boolean
  has_output: boolean
}

export interface Stage {
  name: string
  status: StageStatus
  started_at: string | null
  finished_at: string | null
  error_message: string | null
}

export interface Interval {
  start_ms: number
  end_ms: number
}
export interface Scene extends Interval {
  id: number
  thumbnail_url: string
  video_url: string
}

export interface Description {
  id: number
  scene_id: number
  description: string
  source_start_ms: number
  source_end_ms: number
  playback_start_ms: number | null
  playback_end_ms: number | null
  audio_duration_ms: number | null
  audio_url: string | null
  priority: 'high' | 'medium' | 'low'
  status: 'candidate' | 'scheduled' | 'rejected'
  rejection_reason: string | null
}
export interface DashEvent {
  id: string
  start_ms: number
  duration_ms: number
  text: string
  audio_url: string
}
export interface DashObservation extends DashEvent {
  observed_ms: number
}
export interface Artifact {
  type: string
  url: string
}
export interface Metrics {
  scenes: number
  generated: number
  used: number
  discarded: number
  narrated_ms: number
  coverage_percent: number
  speech_overlap_percent: number
  total_processing_ms: number
  stage_times_ms: Record<string, number>
  ai_requests: number
  mean_delay_ms: number | null
  delays_ms: number[]
}

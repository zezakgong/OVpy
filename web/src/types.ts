export type ThemeMode = 'light' | 'dark'

export type NavId =
  | 'ov'
  | 'mi'
  | 'packer'
  | 'google'
  | 'honor'
  | 'privacy_update'
  | 'batch_parse'
  | 'game'
  | 'version'
  | 'search'
  | 'env'

export interface BootstrapData {
  theme: ThemeMode
  defaults: {
    game_asset_dir: string
    game_icon_dir: string
    game_output_dir: string
    git_remote_base: string
    git_branch: string
    git_commit_msg: string
    commit_message: string
  }
  samples: Record<string, string>
  placeholders: Record<string, string>
  strategy_template: string
  strategy_template_error: string
  search_paths: string[]
}

export interface PipelinePane {
  label: string
  content: string
}

export interface PipelineResult {
  panes: PipelinePane[]
  warnings: string[]
  package: string
  target_dir: string
  alert: string
  notice: string
  error_popup: string
}

export interface BatchParsedItem {
  game_name: string
  game_package: string
  game_cn_name: string
  topon_app_id: string
  topon_app_key: string
  reward_placement_id: string
  game_icon: string
}

export interface BatchValidationResult {
  index: number
  valid: boolean
  errors: string[]
  warnings: string[]
  project_name: string
  target_path: string
  resolved_icon: string
}

export type BatchItemStatus =
  | 'idle'
  | 'queued'
  | 'running'
  | 'ok'
  | 'warn'
  | 'error'
  | 'skipped'

export interface BatchItemState {
  uid: string
  game_name: string
  game_package: string
  game_cn_name: string
  topon_app_id: string
  topon_app_key: string
  reward_placement_id: string
  game_icon: string
  resolved_icon: string
  icon_data_url: string
  enabled: boolean
  valid: boolean
  errors: string[]
  warnings: string[]
  project_name: string
  target_path: string
  target_path_created: string
  status: BatchItemStatus
  pct: number
  detail: string
  duration: number
  logs: string[]
  gradle_output: string
}

export interface ProjectInfo {
  app_name: string
  folder_name: string
  package_name: string
  class_prefix?: string
  path: string
  mtime_str?: string
}

export interface EnvCheckItem {
  level: 'ok' | 'warn' | 'error' | string
  name: string
  value: string
  detail?: string
}

export interface ToastItem {
  id: string
  kind: 'info' | 'success' | 'warn' | 'error'
  message: string
}

export interface BridgeEvent {
  type:
    | 'pipeline_progress'
    | 'pipeline_done'
    | 'pipeline_error'
    | 'batch_item_event'
    | 'batch_done'
    | 'batch_error'
  payload: Record<string, any>
}

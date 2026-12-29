import React from 'react'
import { Check, Code2, Copy, Image as ImageIcon, Trash2 } from 'lucide-react'
import type { BatchItemState } from '../../types'
import { Badge } from '../../components/ui'

export function isTerminalStatus(status: BatchItemState['status']) {
  return status === 'ok' || status === 'warn' || status === 'error' || status === 'skipped'
}

export interface BatchQueueRowProps {
  item: BatchItemState
  isSelected: boolean
  running: boolean
  onSelect: (uid: string) => void
  onToggle: (uid: string) => void
  onRemove: (uid: string) => void
  onViewLog: (uid: string) => void
  onOpenDir: (path: string) => void
  onOpenStudio: (path: string) => void
  onCopyName: (name: string) => void
  onEditAd: (uid: string) => void
}

export const BatchQueueRow = React.memo(function BatchQueueRow({
  item: it,
  isSelected,
  running,
  onSelect,
  onToggle,
  onRemove,
  onViewLog,
  onOpenDir,
  onOpenStudio,
  onCopyName,
  onEditAd,
}: BatchQueueRowProps) {
  const badgeInfo = (() => {
    if (it.status === 'running') return { t: `执行中 ${it.pct}%`, v: 'info' as const }
    if (it.status === 'ok') return { t: `成功 ${it.duration.toFixed(1)}s`, v: 'ok' as const }
    if (it.status === 'warn') return { t: '完成·警告', v: 'warn' as const }
    if (it.status === 'error') return { t: '失败', v: 'error' as const }
    if (it.status === 'skipped') return { t: '已跳过', v: 'neutral' as const }
    if (it.status === 'queued') return { t: '排队中', v: 'info' as const }
    if (!it.valid) return { t: '校验失败', v: 'error' as const }
    if (!it.enabled) return { t: '已禁用', v: 'neutral' as const }
    return { t: '就绪', v: 'ok' as const }
  })()

  const borderAccent =
    it.status === 'error' || (it.status === 'idle' && !it.valid)
      ? 'border-l-[3px] border-l-red-500'
      : it.status === 'warn'
        ? 'border-l-[3px] border-l-amber-500'
        : it.status === 'ok'
          ? 'border-l-[3px] border-l-emerald-500'
          : it.status === 'running'
            ? 'border-l-[3px] border-l-blue-500'
            : ''

  return (
    <div
      onClick={() => onSelect(it.uid)}
      className={`group flex cursor-pointer items-center gap-3 rounded-xl border px-3 py-2.5 transition-all duration-150 ${borderAccent} ${
        isSelected
          ? 'border-blue-300 bg-blue-50/70 dark:border-blue-500/40 dark:bg-blue-500/10'
          : 'border-slate-200/80 bg-white hover:border-slate-300 hover:bg-slate-50/60 dark:border-white/[0.07] dark:bg-white/[0.02] dark:hover:border-white/[0.14]'
      }`}
    >
      <button
        type="button"
        disabled={running}
        onClick={(e) => {
          e.stopPropagation()
          onToggle(it.uid)
        }}
        className={`flex h-4 w-4 shrink-0 items-center justify-center rounded-[5px] border transition ${
          it.enabled
            ? 'border-blue-600 bg-blue-600 text-white'
            : 'border-slate-300 bg-white dark:border-white/20 dark:bg-transparent'
        } disabled:opacity-50`}
      >
        {it.enabled && <Check className="h-3 w-3 stroke-[3]" />}
      </button>

      <div className="flex h-10 w-10 shrink-0 items-center justify-center overflow-hidden rounded-xl border border-slate-200/80 bg-slate-50 dark:border-white/[0.08] dark:bg-white/[0.04]">
        {it.icon_data_url ? (
          <img src={it.icon_data_url} alt="" loading="lazy" className="h-full w-full object-cover" />
        ) : (
          <ImageIcon className="h-4 w-4 text-slate-400" />
        )}
      </div>

      <div className="min-w-0 flex-1">
        <div className="flex items-center gap-2">
          <button
            type="button"
            disabled={!it.game_name}
            onClick={(e) => {
              e.stopPropagation()
              if (it.game_name) onCopyName(it.game_name)
            }}
            title={it.game_name ? `点击复制项目名称：${it.game_name}` : ''}
            className="group/name inline-flex min-w-0 items-center gap-1 rounded px-0.5 text-left text-[13.5px] font-bold text-slate-900 transition hover:bg-blue-50 hover:text-blue-600 disabled:pointer-events-none dark:text-slate-100 dark:hover:bg-blue-500/15 dark:hover:text-blue-400"
          >
            <span className="break-words">{it.game_name || '（未命名）'}</span>
            {it.game_name && (
              <Copy className="h-3 w-3 shrink-0 opacity-0 transition group-hover/name:opacity-80" />
            )}
          </button>
          <div className="flex-1" />
          <Badge variant={badgeInfo.v} className="shrink-0">{badgeInfo.t}</Badge>
        </div>
        <div className="mt-0.5 flex flex-wrap items-center gap-1.5">
          <span className="truncate font-mono text-[11.5px] text-blue-600 dark:text-blue-400">
            {it.game_package || '（缺少包名）'}
          </span>
          {it.project_name && it.project_name !== it.game_name && (
            <Badge variant="neutral">{it.project_name}</Badge>
          )}
          {it.game_cn_name && <Badge variant="info">{it.game_cn_name}</Badge>}
          <Badge variant={it.topon_app_id && it.topon_app_key && it.reward_placement_id ? 'ok' : 'error'}>
            {it.topon_app_id && it.topon_app_key && it.reward_placement_id ? 'TopOn 已配' : '缺广告参数'}
          </Badge>
          <Badge variant={it.icon_data_url ? 'ok' : 'neutral'}>
            {it.icon_data_url ? '图标已匹配' : '默认图标'}
          </Badge>
        </div>
        {it.status === 'running' && (
          <div className="mt-1.5 h-1.5 w-full overflow-hidden rounded-full bg-slate-200 dark:bg-white/10">
            <div className="h-full rounded-full bg-blue-500 transition-all duration-200" style={{ width: `${it.pct}%` }} />
          </div>
        )}
        {(!it.valid || it.detail) && (
          <div
            className={`mt-0.5 truncate text-[11px] ${
              !it.valid || it.status === 'error'
                ? 'text-red-600 dark:text-red-400'
                : it.status === 'warn'
                  ? 'text-amber-600 dark:text-amber-400'
                  : 'text-slate-500 dark:text-slate-400'
            }`}
          >
            {!it.valid ? it.errors.join('；') : it.detail}
          </div>
        )}
      </div>

      <div className="flex shrink-0 items-center gap-1">
        {!isTerminalStatus(it.status) && (
          <button
            disabled={running}
            onClick={(e) => {
              e.stopPropagation()
              onEditAd(it.uid)
            }}
            className="ui-btn h-7 px-2 text-[11.5px]"
            title="编辑 TopOn AppID / AppKey / 激励广告位"
          >
            广告
          </button>
        )}
        {it.target_path_created && (
          <>
            <button
              onClick={(e) => {
                e.stopPropagation()
                onOpenStudio(it.target_path_created)
              }}
              className="ui-btn h-7 px-2 text-[11.5px]"
              title={`使用 Android Studio 打开：${it.target_path_created}`}
            >
              <Code2 className="h-3 w-3" />
              AS
            </button>
            <button
              onClick={(e) => {
                e.stopPropagation()
                onOpenDir(it.target_path_created)
              }}
              className="ui-btn h-7 px-2.5 text-[11.5px]"
              title={it.target_path_created}
            >
              目录
            </button>
          </>
        )}
        <button
          onClick={(e) => {
            e.stopPropagation()
            onViewLog(it.uid)
          }}
          className="ui-btn h-7 px-2.5 text-[11.5px]"
        >
          日志
        </button>
        <button
          disabled={running}
          onClick={(e) => {
            e.stopPropagation()
            onRemove(it.uid)
          }}
          className="ui-btn-ghost h-7 w-7 p-0 hover:text-red-500"
          title="移除"
        >
          <Trash2 className="h-3.5 w-3.5" />
        </button>
      </div>
    </div>
  )
})

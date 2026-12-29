import React from 'react'
import { AlertTriangle, Play, X } from 'lucide-react'
import type { BatchItemState } from '../../types'

interface PreflightSkipModalProps {
  open: boolean
  runnableCount: number
  invalidItems: BatchItemState[]
  onCancel: () => void
  onConfirm: () => void
}

export function PreflightSkipModal({
  open,
  runnableCount,
  invalidItems,
  onCancel,
  onConfirm,
}: PreflightSkipModalProps) {
  if (!open) return null
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4 backdrop-blur-sm">
      <div className="ui-card animate-fade-in w-full max-w-lg p-5">
        <div className="mb-3 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <AlertTriangle className="h-4 w-4 text-amber-500" />
            <span className="text-[15px] font-bold text-slate-900 dark:text-white">
              跳过异常项确认
            </span>
          </div>
          <button onClick={onCancel} className="ui-btn-ghost p-1">
            <X className="h-4 w-4" />
          </button>
        </div>

        <p className="mb-3 text-[12.5px] leading-relaxed text-slate-600 dark:text-slate-300">
          队列中存在 <span className="font-bold text-red-600 dark:text-red-400">{invalidItems.length}</span> 个校验未通过的工程，
          是否跳过它们并仅执行其余 <span className="font-bold text-blue-600 dark:text-blue-400">{runnableCount}</span> 个有效工程？
        </p>

        <div className="max-h-56 space-y-1.5 overflow-y-auto rounded-xl border border-slate-200/80 bg-slate-50/80 p-2.5 dark:border-white/[0.08] dark:bg-white/[0.03]">
          {invalidItems.map((it) => (
            <div
              key={it.uid}
              className="rounded-lg border border-red-200/70 bg-white px-3 py-2 text-[12px] dark:border-red-500/20 dark:bg-white/[0.03]"
            >
              <div className="flex items-center justify-between gap-2">
                <span className="font-semibold text-slate-800 dark:text-slate-100">
                  {it.game_name || '（未命名）'}
                </span>
                <span className="truncate font-mono text-[11px] text-slate-400">
                  {it.game_package || '无包名'}
                </span>
              </div>
              <div className="mt-0.5 text-[11px] text-red-600 dark:text-red-400">
                {it.errors.join('；') || '校验失败'}
              </div>
            </div>
          ))}
        </div>

        <div className="mt-4 flex justify-end gap-2">
          <button onClick={onCancel} className="ui-btn">
            返回修改
          </button>
          <button onClick={onConfirm} className="ui-btn-primary">
            <Play className="h-3.5 w-3.5 fill-current" />
            跳过异常项并开始 ({runnableCount})
          </button>
        </div>
      </div>
    </div>
  )
}

import React, { useEffect, useState } from 'react'
import { RefreshCw, FileCode2, CheckCircle2, AlertTriangle, XCircle } from 'lucide-react'
import { callApi } from '../bridge'
import type { EnvCheckItem, ToastItem } from '../types'
import { Badge, MetricCard } from '../components/ui'

interface Props {
  notify: (kind: ToastItem['kind'], msg: string) => void
}

export function EnvCheckPage({ notify }: Props) {
  const [items, setItems] = useState<EnvCheckItem[]>([])
  const [loading, setLoading] = useState(false)

  const runCheck = async (checkNetwork: boolean) => {
    setLoading(true)
    try {
      const res = await callApi<{ items: EnvCheckItem[]; summary: string }>('check_env', checkNetwork)
      setItems(res.items || [])
      const hasErr = (res.items || []).some((i) => i.level === 'error')
      notify(hasErr ? 'warn' : 'success', res.summary)
    } catch (e: any) {
      notify('error', e.message || String(e))
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    runCheck(false)
  }, [])

  const okN = items.filter((i) => i.level === 'ok').length
  const warnN = items.filter((i) => i.level === 'warn').length
  const errN = items.filter((i) => i.level === 'error').length

  return (
    <div className="animate-fade-in flex h-full min-h-0 flex-col gap-3.5">
      <div className="grid shrink-0 grid-cols-3 gap-3">
        <MetricCard label="正常就绪" value={okN} tone="green" icon={<CheckCircle2 className="h-[18px] w-[18px]" />} />
        <MetricCard label="警告提示" value={warnN} tone="amber" icon={<AlertTriangle className="h-[18px] w-[18px]" />} />
        <MetricCard label="异常错误" value={errN} tone="red" icon={<XCircle className="h-[18px] w-[18px]" />} />
      </div>

      <div className="ui-card flex shrink-0 items-center justify-between px-4 py-3">
        <div className="flex gap-2">
          <button onClick={() => runCheck(true)} disabled={loading} className="ui-btn-primary">
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
            重新检测（含网络仓库）
          </button>
          <button onClick={() => callApi('open_paths_config')} className="ui-btn">
            <FileCode2 className="h-3.5 w-3.5" />
            打开 paths_config.py
          </button>
        </div>
        <span className="text-[12px] font-medium text-slate-500 dark:text-slate-400">
          共 {items.length} 项体检指标
        </span>
      </div>

      <div className="min-h-0 flex-1 space-y-2 overflow-y-auto pr-1">
        {items.map((it, idx) => {
          const border =
            it.level === 'error'
              ? 'border-l-[3px] border-l-red-500 bg-red-50/40 dark:bg-red-500/5'
              : it.level === 'warn'
                ? 'border-l-[3px] border-l-amber-500 bg-amber-50/40 dark:bg-amber-500/5'
                : ''
          const variant = it.level === 'error' ? 'error' : it.level === 'warn' ? 'warn' : 'ok'
          const label = it.level === 'error' ? '错误' : it.level === 'warn' ? '警告' : '正常'
          return (
            <div key={`${it.name}_${idx}`} className={`ui-card px-4 py-3 ${border}`}>
              <div className="flex items-start gap-3">
                <Badge variant={variant} className="mt-0.5 shrink-0">{label}</Badge>
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-baseline gap-2">
                    <span className="text-[13px] font-bold text-slate-900 dark:text-white">{it.name}</span>
                    <span className="break-all font-mono text-[12px] text-slate-600 dark:text-slate-300">
                      {it.value}
                    </span>
                  </div>
                  {it.detail && (
                    <div className="mt-1 text-[12px] leading-relaxed text-slate-500 dark:text-slate-400">
                      {it.detail}
                    </div>
                  )}
                </div>
              </div>
            </div>
          )
        })}
      </div>
    </div>
  )
}

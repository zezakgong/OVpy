import React from 'react'
import { CheckCircle2, AlertTriangle, XCircle, Info, X } from 'lucide-react'
import type { ToastItem } from '../types'

export type BadgeVariant = 'neutral' | 'info' | 'ok' | 'warn' | 'error' | 'orange'

export function Badge({
  children,
  variant = 'neutral',
  className = '',
}: {
  children: React.ReactNode
  variant?: BadgeVariant
  className?: string
}) {
  const styles: Record<BadgeVariant, string> = {
    neutral:
      'bg-slate-100 text-slate-600 border-slate-200/80 dark:bg-white/[0.06] dark:text-slate-300 dark:border-white/[0.08]',
    info:
      'bg-blue-50 text-blue-700 border-blue-200/80 dark:bg-blue-500/15 dark:text-blue-300 dark:border-blue-400/25',
    ok:
      'bg-emerald-50 text-emerald-700 border-emerald-200/80 dark:bg-emerald-500/15 dark:text-emerald-300 dark:border-emerald-400/25',
    warn:
      'bg-amber-50 text-amber-700 border-amber-200/80 dark:bg-amber-500/15 dark:text-amber-300 dark:border-amber-400/25',
    error:
      'bg-red-50 text-red-700 border-red-200/80 dark:bg-red-500/15 dark:text-red-300 dark:border-red-400/25',
    orange:
      'bg-orange-50 text-orange-700 border-orange-200/80 dark:bg-orange-500/15 dark:text-orange-300 dark:border-orange-400/25',
  }
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-[11px] font-semibold leading-tight whitespace-nowrap ${styles[variant]} ${className}`}
    >
      {children}
    </span>
  )
}

export function MetricCard({
  label,
  value,
  tone = 'default',
  icon,
}: {
  label: string
  value: string | number
  tone?: 'default' | 'blue' | 'green' | 'red' | 'amber'
  icon: React.ReactNode
}) {
  const iconBox: Record<string, string> = {
    default: 'bg-slate-100 text-slate-600 dark:bg-white/[0.06] dark:text-slate-300',
    blue: 'bg-blue-50 text-blue-600 dark:bg-blue-500/15 dark:text-blue-400',
    green: 'bg-emerald-50 text-emerald-600 dark:bg-emerald-500/15 dark:text-emerald-400',
    red: 'bg-red-50 text-red-600 dark:bg-red-500/15 dark:text-red-400',
    amber: 'bg-amber-50 text-amber-600 dark:bg-amber-500/15 dark:text-amber-400',
  }
  const valueTone: Record<string, string> = {
    default: 'text-slate-900 dark:text-white',
    blue: 'text-blue-600 dark:text-blue-400',
    green: 'text-emerald-600 dark:text-emerald-400',
    red: 'text-red-600 dark:text-red-400',
    amber: 'text-amber-600 dark:text-amber-400',
  }
  return (
    <div className="ui-card flex items-center gap-3.5 px-4 py-3 transition-transform duration-150 hover:-translate-y-[1px]">
      <div className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-xl ${iconBox[tone]}`}>
        {icon}
      </div>
      <div className="min-w-0">
        <div className={`text-[22px] font-bold leading-none tracking-tight tabular-nums ${valueTone[tone]}`}>
          {value}
        </div>
        <div className="mt-1 text-[11.5px] font-medium text-slate-500 dark:text-slate-400">
          {label}
        </div>
      </div>
    </div>
  )
}

export function CodeViewer({
  value,
  placeholder = '暂无内容',
  className = '',
}: {
  value: string
  placeholder?: string
  className?: string
}) {
  return (
    <pre
      tabIndex={0}
      role="textbox"
      aria-readonly="true"
      aria-label="输出内容"
      onMouseDown={(event) => event.currentTarget.focus()}
      onKeyDown={(event) => {
        if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'a') {
          event.preventDefault()
          event.stopPropagation()
          if (!value) return
          const selection = window.getSelection()
          if (!selection) return
          const range = document.createRange()
          range.selectNodeContents(event.currentTarget)
          selection.removeAllRanges()
          selection.addRange(range)
        }
      }}
      className={`h-full w-full overflow-auto rounded-xl border border-slate-200/80 bg-slate-50/90 p-3.5 font-mono text-[12px] leading-relaxed text-slate-800 dark:border-white/[0.07] dark:bg-[#090d16] dark:text-slate-200 ${className}`}
    >
      {value || <span className="text-slate-400 dark:text-slate-500">{placeholder}</span>}
    </pre>
  )
}

export function ToastContainer({
  toasts,
  onDismiss,
}: {
  toasts: ToastItem[]
  onDismiss: (id: string) => void
}) {
  if (!toasts.length) return null
  return (
    <div className="pointer-events-none fixed bottom-6 right-6 z-50 flex flex-col gap-2">
      {toasts.map((t) => {
        const iconMap = {
          info: <Info className="h-4 w-4 text-blue-500" />,
          success: <CheckCircle2 className="h-4 w-4 text-emerald-500" />,
          warn: <AlertTriangle className="h-4 w-4 text-amber-500" />,
          error: <XCircle className="h-4 w-4 text-red-500" />,
        }
        return (
          <div
            key={t.id}
            className="animate-fade-in pointer-events-auto flex max-w-sm items-center gap-2.5 rounded-xl border border-slate-200/90 bg-white/95 px-3.5 py-2.5 text-[12.5px] font-medium text-slate-800 shadow-lg backdrop-blur-md dark:border-white/[0.12] dark:bg-[#161d2e]/95 dark:text-slate-100"
          >
            {iconMap[t.kind]}
            <span className="flex-1 leading-snug">{t.message}</span>
            <button
              onClick={() => onDismiss(t.id)}
              className="rounded p-0.5 text-slate-400 hover:bg-slate-100 hover:text-slate-700 dark:hover:bg-white/10"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          </div>
        )
      })}
    </div>
  )
}

export function ClearableInput({
  value,
  onChangeValue,
  className = '',
  containerClassName = '',
  ...props
}: Omit<React.InputHTMLAttributes<HTMLInputElement>, 'value' | 'onChange'> & {
  value: string
  onChangeValue: (val: string) => void
  containerClassName?: string
}) {
  const inputRef = React.useRef<HTMLInputElement>(null)
  return (
    <div className={`relative w-full ${containerClassName}`}>
      <input
        ref={inputRef}
        value={value}
        onChange={(e) => onChangeValue(e.target.value)}
        className={`ui-input ${value ? 'pr-8' : ''} ${className}`}
        {...props}
      />
      {value && !props.disabled && (
        <button
          type="button"
          tabIndex={-1}
          aria-label="清除"
          title="清除"
          onClick={() => {
            onChangeValue('')
            inputRef.current?.focus()
          }}
          className="absolute right-2 top-1/2 flex h-5 w-5 -translate-y-1/2 items-center justify-center rounded-full text-slate-400 transition hover:bg-slate-200/70 hover:text-slate-700 dark:text-slate-500 dark:hover:bg-white/10 dark:hover:text-slate-200"
        >
          <X className="h-3 w-3" />
        </button>
      )}
    </div>
  )
}

export async function copyText(text: string): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(text)
    return true
  } catch {
    try {
      const ta = document.createElement('textarea')
      ta.value = text
      ta.style.position = 'fixed'
      ta.style.opacity = '0'
      document.body.appendChild(ta)
      ta.select()
      const ok = document.execCommand('copy')
      document.body.removeChild(ta)
      return ok
    } catch {
      return false
    }
  }
}

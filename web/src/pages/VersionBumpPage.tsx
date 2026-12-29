import React, { useEffect, useRef, useState } from 'react'
import { GitBranch, Play, Copy, CheckCircle2, AlertTriangle, XCircle } from 'lucide-react'
import { callApi, subscribeBridge } from '../bridge'
import type { PipelineResult, ToastItem } from '../types'
import { ClearableInput, CodeViewer, copyText } from '../components/ui'

interface Props {
  defaultCommitMessage: string
  notify: (kind: ToastItem['kind'], msg: string) => void
}

export function VersionBumpPage({ defaultCommitMessage, notify }: Props) {
  const [projectDir, setProjectDir] = useState('')
  const [commitMsg, setCommitMsg] = useState(defaultCommitMessage || '版本号升级')
  const [pushRemote, setPushRemote] = useState<'是' | '否'>('是')
  const [matchState, setMatchState] = useState<{ level: string; message: string } | null>(null)
  const [running, setRunning] = useState(false)
  const [result, setResult] = useState<PipelineResult | null>(null)
  const jobIdRef = useRef('')

  useEffect(() => {
    if (defaultCommitMessage) setCommitMsg(defaultCommitMessage)
  }, [defaultCommitMessage])

  useEffect(() => {
    if (!projectDir.trim()) {
      setMatchState(null)
      return
    }
    const t = window.setTimeout(async () => {
      try {
        const res = await callApi<{ level: string; message: string }>('check_version_project', projectDir)
        setMatchState(res.message && res.level !== 'idle' ? res : null)
      } catch {
        setMatchState(null)
      }
    }, 220)
    return () => window.clearTimeout(t)
  }, [projectDir])

  useEffect(() => {
    return subscribeBridge((ev) => {
      if (ev.payload?.job_id !== jobIdRef.current) return
      if (ev.type === 'pipeline_done') {
        const res = ev.payload.result as PipelineResult
        setRunning(false)
        setResult(res)
        notify(res.warnings?.length ? 'warn' : 'success', res.warnings?.length ? '完成，有警告' : '版本号升级并提交完成')
      } else if (ev.type === 'pipeline_error') {
        setRunning(false)
        notify('error', `升级失败: ${ev.payload.error}`)
      }
    })
  }, [notify])

  const handleRun = async () => {
    if (!projectDir.trim()) {
      notify('warn', '请输入游戏名称或工程目录')
      return
    }
    const text = [
      `游戏名称 / 工程目录：${projectDir.trim()}`,
      `提交信息：${commitMsg.trim() || defaultCommitMessage}`,
      `推送到远程：${pushRemote}`,
    ].join('\n')
    const id = `version_${Date.now()}`
    jobIdRef.current = id
    setRunning(true)
    try {
      const res = await callApi<{ ok: boolean; error?: string }>('run_pipeline', id, 'version', text, '')
      if (res && res.ok === false) {
        setRunning(false)
        notify('error', res.error || '启动失败')
      }
    } catch (e: any) {
      setRunning(false)
      notify('error', `升级启动失败: ${e.message || String(e)}`)
    }
  }

  const pickDir = async () => {
    const res = await callApi<{ path: string }>('pick_directory', projectDir)
    if (res.path) setProjectDir(res.path)
  }

  const output = result?.panes?.map((p) => `=== ${p.label} ===\n${p.content}`).join('\n\n') || ''

  return (
    <div className="animate-fade-in flex h-full min-h-0 flex-col gap-3.5">
      <div className="ui-card shrink-0 p-5">
        <div className="grid grid-cols-12 gap-4">
          <div className="col-span-6">
            <label className="mb-1.5 block text-[12px] font-semibold text-slate-700 dark:text-slate-300">
              游戏名称 / 工程目录 <span className="text-red-500">*</span>
            </label>
            <div className="flex gap-2">
              <ClearableInput
                value={projectDir}
                onChangeValue={setProjectDir}
                onKeyDown={(e) => e.key === 'Enter' && handleRun()}
                placeholder="例如：Bubble Kingdom 或 H:\HaiWai\BubbleKingdom"
                className="h-[38px]"
                containerClassName="flex-1 min-w-0"
              />
              <button onClick={pickDir} className="ui-btn h-[38px] shrink-0">
                浏览
              </button>
            </div>
            {matchState && (
              <div
                className={`mt-1.5 flex items-center gap-1.5 text-[12px] font-medium ${
                  matchState.level === 'ok'
                    ? 'text-emerald-600 dark:text-emerald-400'
                    : matchState.level === 'warn'
                      ? 'text-amber-600 dark:text-amber-400'
                      : 'text-red-600 dark:text-red-400'
                }`}
              >
                {matchState.level === 'ok' ? (
                  <CheckCircle2 className="h-3.5 w-3.5 shrink-0" />
                ) : matchState.level === 'warn' ? (
                  <AlertTriangle className="h-3.5 w-3.5 shrink-0" />
                ) : (
                  <XCircle className="h-3.5 w-3.5 shrink-0" />
                )}
                <span>{matchState.message}</span>
              </div>
            )}
          </div>
          <div className="col-span-4">
            <label className="mb-1.5 block text-[12px] font-semibold text-slate-700 dark:text-slate-300">
              提交信息
            </label>
            <ClearableInput
              value={commitMsg}
              onChangeValue={setCommitMsg}
              placeholder={defaultCommitMessage}
              className="h-[38px]"
            />
          </div>
          <div className="col-span-2">
            <label className="mb-1.5 block text-[12px] font-semibold text-slate-700 dark:text-slate-300">
              推送到远程
            </label>
            <div className="flex h-[38px] rounded-xl border border-slate-200/80 bg-slate-100/90 p-0.5 dark:border-white/[0.08] dark:bg-white/[0.05]">
              {(['是', '否'] as const).map((v) => (
                <button
                  key={v}
                  onClick={() => setPushRemote(v)}
                  className={`flex-1 rounded-lg text-[12.5px] font-semibold transition ${
                    pushRemote === v
                      ? 'bg-white text-blue-600 shadow-sm dark:bg-[#1a2235] dark:text-blue-400'
                      : 'text-slate-500 dark:text-slate-400'
                  }`}
                >
                  {v}
                </button>
              ))}
            </div>
          </div>
        </div>
        <div className="mt-4 flex items-center gap-2">
          <button onClick={handleRun} disabled={running} className="ui-btn-primary h-[38px] px-5">
            <Play className="h-3.5 w-3.5 fill-current" />
            {running ? '执行中…' : '升级并提交 Git'}
          </button>
          <span className="ml-2 flex items-center gap-1.5 text-[12px] text-slate-500 dark:text-slate-400">
            <GitBranch className="h-3.5 w-3.5" />
            自动将 versionCode 与 versionName 末位 +1，并仅提交 gradle 文件
          </span>
        </div>
      </div>

      <div className="ui-card flex min-h-0 flex-1 flex-col p-4">
        <div className="mb-2.5 flex shrink-0 items-center justify-between">
          <span className="text-[13.5px] font-bold text-slate-900 dark:text-white">执行结果</span>
          <button
            disabled={!output}
            onClick={async () => {
              await copyText(output)
              notify('success', '已复制执行结果')
            }}
            className="ui-btn-ghost text-[12px]"
          >
            <Copy className="h-3.5 w-3.5" />
            复制日志
          </button>
        </div>
        <div className="min-h-0 flex-1">
          <CodeViewer value={output} placeholder="输入项目名称或路径后点击「升级并提交 Git」…" />
        </div>
      </div>
    </div>
  )
}

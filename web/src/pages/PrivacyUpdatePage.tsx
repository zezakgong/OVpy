import React, { useEffect, useRef, useState } from 'react'
import { callApi, subscribeBridge } from '../bridge'
import type { PipelineResult, ToastItem } from '../types'
import { ClearableInput, CodeViewer } from '../components/ui'

export function PrivacyUpdatePage({ notify }: { notify: (kind: ToastItem['kind'], message: string) => void }) {
  const [projectDir, setProjectDir] = useState('')
  const [privacyUrl, setPrivacyUrl] = useState('')
  const [running, setRunning] = useState(false)
  const [output, setOutput] = useState('')
  const [match, setMatch] = useState<{path: string; message: string; candidates: {name: string; path: string; package: string}[]} | null>(null)
  const [searching, setSearching] = useState(false)
  const job = useRef('')

  useEffect(() => {
    let cancelled = false
    setMatch(null)
    if (!projectDir.trim()) {
      setSearching(false)
      return
    }
    setSearching(true)
    const timer = window.setTimeout(async () => {
      try {
        const result = await callApi<{path: string; message: string; candidates: {name: string; path: string; package: string}[]}>('resolve_privacy_project', projectDir)
        if (!cancelled) setMatch(result)
      } catch {
        if (!cancelled) setMatch({path: '', candidates: [], message: '工程匹配失败'})
      } finally {
        if (!cancelled) setSearching(false)
      }
    }, 250)
    return () => { cancelled = true; window.clearTimeout(timer) }
  }, [projectDir])

  useEffect(() => subscribeBridge((event) => {
    if (event.payload?.job_id !== job.current) return
    if (event.type === 'pipeline_done') {
      const result = event.payload.result as PipelineResult
      setOutput(result.panes.map((pane) => pane.content).join('\n\n'))
      setRunning(false)
      notify(result.warnings?.length ? 'error' : 'success', result.warnings?.[0] || '隐私模板更新完成')
    } else if (event.type === 'pipeline_error') {
      setRunning(false)
      setOutput(event.payload.error || '更新失败')
      notify('error', event.payload.error || '更新失败')
    }
  }), [notify])

  const start = async () => {
    if (!match?.path || running || searching) return
    const id = `privacy_update_${Date.now()}`
    job.current = id
    setRunning(true)
    setOutput('正在拉取远程更新并同步模板…')
    try {
      const result = await callApi<{ok: boolean; error?: string}>(
        'run_pipeline', id, 'privacy_update', JSON.stringify({project_dir: match.path, privacy_url: privacyUrl}))
      if (!result.ok) throw new Error(result.error || '启动失败')
    } catch (error) {
      setRunning(false)
      notify('error', String(error))
    }
  }

  return (
    <div className="flex h-full min-h-0 flex-col gap-4">
      <div className="ui-card shrink-0 space-y-4 p-5">
        <div>
          <label className="mb-1 block text-sm font-semibold">应用名称或工程目录</label>
          <div className="flex gap-2">
            <ClearableInput value={projectDir} onChangeValue={setProjectDir} placeholder="输入应用名称或选择 Android 工程目录" />
            <button className="ui-btn" onClick={async () => {
              const result = await callApi<{path: string}>('pick_directory', projectDir)
              if (result.path) setProjectDir(result.path)
            }}>浏览</button>
            <button className="ui-btn whitespace-nowrap" disabled={!match?.path || searching} onClick={async () => {
              const result = await callApi<{ok: boolean}>('open_path', match!.path)
              if (!result.ok) notify('error', '无法打开工程目录')
            }}>打开工程目录</button>
          </div>
          {(searching || match?.message) && <p className="mt-2 break-all text-xs text-slate-500">
            {searching ? '正在匹配工程…' : match?.message}
          </p>}
          {match?.candidates.map((candidate) => (
            <button key={candidate.path} type="button" className="ui-btn mt-2 mr-2 text-left"
              onClick={() => setProjectDir(candidate.path)} title={candidate.path}>
              {candidate.name} · {candidate.package || candidate.path}
            </button>
          ))}
        </div>
        <div>
          <label className="mb-1 block text-sm font-semibold">隐私协议链接（可选）</label>
          <ClearableInput value={privacyUrl} onChangeValue={setPrivacyUrl} placeholder="留空时保留工程中已有的链接" />
        </div>
        <button className="ui-btn-primary" disabled={running || searching || !match?.path} onClick={start}>
          {running ? '正在更新…' : '拉取并更新'}
        </button>
      </div>
      <div className="ui-card flex min-h-0 flex-1 flex-col gap-3 p-5">
        <div className="text-sm font-semibold">执行日志</div>
        <div className="min-h-0 flex-1"><CodeViewer value={output} placeholder="运行后显示拉取和更新结果" /></div>
      </div>
    </div>
  )
}

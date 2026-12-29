import React, { useEffect, useRef, useState } from 'react'
import {
  Play, Copy, Save, Sparkles, AlertTriangle, CheckCircle2,
  XCircle, FolderOpen, Code2, GitCommitHorizontal,
} from 'lucide-react'
import { callApi, subscribeBridge } from '../bridge'
import type { PipelineResult, ToastItem } from '../types'
import { Badge, ClearableInput, CodeViewer, copyText } from '../components/ui'

interface Props {
  placeholder: string
  notify: (kind: ToastItem['kind'], msg: string) => void
}

interface PackerCandidate {
  app_name: string
  folder_name: string
  package_name: string
  path: string
}

interface PackerMatchState {
  level: 'idle' | 'ok' | 'warn' | 'error'
  message: string
  package: string
  exists: boolean
  resolved_path: string
  landscape?: boolean
  candidates: PackerCandidate[]
}

export function PackerPage({ placeholder, notify }: Props) {
  const [projectDir, setProjectDir] = useState('')
  const [matchState, setMatchState] = useState<PackerMatchState | null>(null)
  const [running, setRunning] = useState(false)
  const [progPct, setProgPct] = useState(0)
  const [progMsg, setProgMsg] = useState('')
  const [result, setResult] = useState<PipelineResult | null>(null)
  const [activePane, setActivePane] = useState(0)
  const [committing, setCommitting] = useState(false)
  const [pushRemote, setPushRemote] = useState(true)
  const [landscape, setLandscape] = useState(false)
  const [applyingLandscape, setApplyingLandscape] = useState(false)
  const [gitNotice, setGitNotice] = useState<{ kind: 'ok' | 'info' | 'warn'; text: string; dir: string } | null>(null)
  const jobIdRef = useRef('')
  const lastDetectedDirRef = useRef('')

  // 实时检测游戏名称 / 目录、包名与 Gradle 模板依赖
  useEffect(() => {
    const clean = projectDir.trim()
    if (!clean) {
      lastDetectedDirRef.current = ''
      setLandscape(false)
      setMatchState(null)
      setGitNotice(null)
      return
    }
    let cancelled = false
    const timer = window.setTimeout(async () => {
      try {
        const res = await callApi<PackerMatchState>('check_packer_project', clean)
        if (!cancelled) {
          setMatchState(res.level !== 'idle' && res.message ? res : null)
          const nextDir = (res.resolved_path || clean).toLowerCase()
          setGitNotice((prev) => (prev && prev.dir.toLowerCase() !== nextDir ? null : prev))
          if (res.resolved_path && res.resolved_path.toLowerCase() !== lastDetectedDirRef.current) {
            lastDetectedDirRef.current = res.resolved_path.toLowerCase()
            setLandscape(Boolean(res.landscape))
          } else if (!res.resolved_path) {
            lastDetectedDirRef.current = ''
          }
        }
      } catch {
        if (!cancelled) setMatchState(null)
      }
    }, 220)
    return () => {
      cancelled = true
      window.clearTimeout(timer)
    }
  }, [projectDir])

  useEffect(() => {
    return subscribeBridge((ev) => {
      if (ev.payload?.job_id !== jobIdRef.current) return
      if (ev.type === 'pipeline_progress') {
        const { current, total, message } = ev.payload
        setProgPct(total > 0 ? Math.min(100, Math.round((current / total) * 100)) : 0)
        setProgMsg(message || '')
      } else if (ev.type === 'pipeline_done') {
        const res = ev.payload.result as PipelineResult
        setRunning(false)
        setProgPct(100)
        setResult(res)
        setActivePane(0)
        if (res.error_popup) {
          notify('error', res.error_popup)
        } else if (res.warnings?.length) {
          notify('warn', `执行完成，有 ${res.warnings.length} 条警告`)
        } else {
          notify('success', '执行成功')
        }
      } else if (ev.type === 'pipeline_error') {
        setRunning(false)
        notify('error', `执行出错: ${ev.payload.error}`)
      }
    })
  }, [notify])

  const trimmedDir = projectDir.trim()
  const hasAmbiguousCandidates = Boolean(matchState?.candidates?.length)
  const resolvedDir = matchState?.resolved_path || ''
  const isSameAsResult = Boolean(
    resolvedDir && result?.target_dir && resolvedDir.toLowerCase() === result.target_dir.toLowerCase(),
  )
  const effectiveTarget = hasAmbiguousCandidates ? '' : resolvedDir || (matchState?.exists ? trimmedDir : '')
  const commitTarget = effectiveTarget && (matchState?.exists || isSameAsResult) ? effectiveTarget : ''

  const handleRun = async () => {
    if (running) return
    if (!trimmedDir) {
      notify('warn', '请先输入游戏名称或选择 Android 工程根目录')
      return
    }
    if (hasAmbiguousCandidates) {
      notify('warn', '匹配到多个同分工程，请先点击下方列表选择要使用的工程')
      return
    }
    const target = effectiveTarget || trimmedDir
    const id = `packer_${Date.now()}`
    jobIdRef.current = id
    setRunning(true)
    setGitNotice(null)
    setProgPct(5)
    setProgMsg('正在启动打包模板任务…')
    try {
      const res = await callApi<{ ok: boolean; error?: string }>(
        'run_pipeline',
        id,
        'packer',
        target,
        '',
        { landscape },
      )
      if (res && res.ok === false) {
        setRunning(false)
        notify('error', res.error || '启动失败')
      }
    } catch (e: any) {
      setRunning(false)
      notify('error', e.message || String(e))
    }
  }

  const pickDir = async () => {
    const res = await callApi<{ path: string }>('pick_directory', projectDir)
    if (res.path) setProjectDir(res.path)
  }

  const openInStudio = async (target: string) => {
    const clean = target.trim().replace(/^["']|["']$/g, '')
    if (!clean) {
      notify('warn', '请先输入或选择工程目录')
      return
    }
    try {
      const res = await callApi<{ ok: boolean; message: string }>('open_in_studio', clean)
      notify(res.ok ? 'success' : 'warn', res.message)
    } catch (e: any) {
      notify('error', e.message || String(e))
    }
  }

  const handleApplyLandscape = async () => {
    if (!effectiveTarget || applyingLandscape) return
    setApplyingLandscape(true)
    try {
      const res = await callApi<{ ok: boolean; changed?: boolean; message?: string }>(
        'apply_packer_landscape',
        effectiveTarget,
      )
      if (!res.ok) {
        notify('error', res.message || '写入横屏属性失败')
        return
      }
      setLandscape(true)
      notify(res.changed ? 'success' : 'info', res.message || '已写入横屏属性')
      const refreshed = await callApi<PackerMatchState>('check_packer_project', projectDir.trim())
      if (refreshed.level !== 'idle' && refreshed.message) {
        setMatchState(refreshed)
      }
    } catch (e: any) {
      notify('error', e.message || String(e))
    } finally {
      setApplyingLandscape(false)
    }
  }

  const handleCommitGit = async () => {
    const target = commitTarget
    if (!target || committing) return
    setCommitting(true)
    try {
      const res = await callApi<{
        ok: boolean
        no_changes?: boolean
        pushed?: boolean
        warning?: string
        commit_hash?: string
        message?: string
        error?: string
      }>('commit_packer_git', target, '打包模板', pushRemote)
      if (!res.ok) {
        notify('error', res.error || 'Git 提交失败')
        return
      }
      const msg = res.message || (res.no_changes ? '当前无需要提交的改动' : 'Git 提交成功')
      const kind = res.warning ? 'warn' : res.no_changes && !res.pushed ? 'info' : 'ok'
      setGitNotice({ kind, text: msg, dir: target })
      notify(res.warning ? 'warn' : res.no_changes && !res.pushed ? 'info' : 'success', msg)
    } catch (e: any) {
      notify('error', e.message || String(e))
    } finally {
      setCommitting(false)
    }
  }

  const handleSave = async () => {
    const content = result?.panes?.[0]?.content
    if (!content) {
      notify('warn', '暂无可保存内容')
      return
    }
    const defName = `打包机日志_${result?.package || 'output'}.txt`
    const res = await callApi<{ ok: boolean; path?: string; error?: string; cancelled?: boolean }>(
      'save_text_file',
      defName,
      content,
    )
    if (res.cancelled) return
    if (res.ok) notify('success', `已保存至 ${res.path}`)
    else notify('error', res.error || '保存失败')
  }

  const activeContent = result?.panes?.[activePane]?.content || ''

  return (
    <div className="animate-fade-in flex h-full min-h-0 flex-col gap-3.5">
      {/* 顶部紧凑单行工程路径栏 */}
      <div className="ui-card shrink-0 p-4">
        <label className="mb-1.5 block text-[12px] font-semibold text-slate-700 dark:text-slate-300">
          游戏名称 / 工程目录 <span className="text-red-500">*</span>
        </label>
        <div className="flex flex-wrap items-center gap-2">
          <ClearableInput
            value={projectDir}
            onChangeValue={setProjectDir}
            onKeyDown={(e) => {
              if (e.key === 'Enter') {
                e.preventDefault()
                handleRun()
              }
            }}
            placeholder={placeholder || '例如：Endless Spin 或 H:\\HaiWai\\EndlessSpin'}
            className="h-[38px] font-mono text-[12.5px]"
            containerClassName="min-w-[280px] flex-1"
          />
          <button onClick={pickDir} disabled={running} className="ui-btn h-[38px] shrink-0">
            浏览
          </button>
          <button
            onClick={handleRun}
            disabled={running || hasAmbiguousCandidates}
            className="ui-btn-primary h-[38px] shrink-0 px-4"
          >
            <Play className="h-3.5 w-3.5 fill-current" />
            {running ? '处理中…' : '运行打包模板'}
          </button>
          <button
            onClick={() => openInStudio(effectiveTarget || trimmedDir)}
            disabled={!effectiveTarget}
            className="ui-btn h-[38px] shrink-0"
            title="使用 Android Studio 打开当前匹配的工程"
          >
            <Code2 className="h-3.5 w-3.5" />
            打开 Android Studio
          </button>
        </div>

        <div className="mt-2.5 flex flex-wrap items-center gap-2.5 border-t border-slate-100 pt-2.5 dark:border-white/[0.06]">
          <label
            className="flex cursor-pointer select-none items-center gap-1.5 text-[12px] font-medium text-slate-700 dark:text-slate-200"
            title='勾选后在启动 Activity (MAIN / LAUNCHER) 上添加 android:screenOrientation="landscape"'
          >
            <input
              type="checkbox"
              checked={landscape}
              onChange={(e) => setLandscape(e.target.checked)}
              disabled={running}
              className="h-3.5 w-3.5 rounded accent-blue-600"
            />
            横屏
            <span className="font-mono text-[11px] text-slate-400">
              (android:screenOrientation=&quot;landscape&quot;)
            </span>
          </label>
          <button
            type="button"
            onClick={handleApplyLandscape}
            disabled={!effectiveTarget || running || applyingLandscape}
            className="ui-btn h-7 px-2.5 text-[11.5px]"
            title="不重跑打包模板与 Gradle，直接向当前工程 AndroidManifest.xml 写入横屏属性"
          >
            {applyingLandscape ? '写入中…' : '仅写入横屏'}
          </button>
        </div>

        {matchState && (
          <div className="mt-2 space-y-2">
            <div
              className={`flex items-start gap-1.5 text-[12px] font-medium ${
                matchState.level === 'ok'
                  ? 'text-emerald-600 dark:text-emerald-400'
                  : matchState.level === 'warn'
                    ? 'text-amber-600 dark:text-amber-400'
                    : 'text-red-600 dark:text-red-400'
              }`}
            >
              {matchState.level === 'ok' ? (
                <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0" />
              ) : matchState.level === 'warn' ? (
                <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
              ) : (
                <XCircle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
              )}
              <span className="break-words">{matchState.message}</span>
            </div>

            {matchState.candidates?.length > 0 && (
              <div className="grid max-h-44 gap-1.5 overflow-y-auto rounded-xl border border-amber-200/80 bg-amber-50/50 p-2 dark:border-amber-500/20 dark:bg-amber-500/5">
                {matchState.candidates.map((c) => (
                  <button
                    key={c.path}
                    type="button"
                    onClick={() => setProjectDir(c.path)}
                    className="flex w-full items-center justify-between gap-3 rounded-lg border border-amber-200/70 bg-white px-3 py-2 text-left transition hover:border-blue-400 hover:bg-blue-50/60 dark:border-white/10 dark:bg-[#141c2c] dark:hover:border-blue-400/50 dark:hover:bg-blue-500/10"
                  >
                    <div className="min-w-0">
                      <div className="truncate text-[12.5px] font-bold text-slate-900 dark:text-white">
                        {c.app_name}
                      </div>
                      <div className="truncate font-mono text-[11px] text-slate-500 dark:text-slate-400">
                        {c.path}
                      </div>
                    </div>
                    {c.package_name && (
                      <Badge variant="info" className="shrink-0 font-mono">
                        {c.package_name}
                      </Badge>
                    )}
                  </button>
                ))}
              </div>
            )}
          </div>
        )}

        {running && (
          <div className="ui-subcard mt-3 px-3 py-2">
            <div className="mb-1 flex items-center justify-between text-[11.5px]">
              <span className="font-medium text-blue-600 dark:text-blue-400">{progMsg || '执行中…'}</span>
              <span className="font-mono text-slate-400">{progPct}%</span>
            </div>
            <div className="h-1.5 overflow-hidden rounded-full bg-slate-200 dark:bg-white/10">
              <div className="h-full rounded-full bg-blue-500 transition-all duration-200" style={{ width: `${progPct}%` }} />
            </div>
          </div>
        )}
      </div>

      {/* 下方全宽日志输出区 */}
      <div className="ui-card flex min-h-0 flex-1 flex-col gap-2.5 p-4">
        <div className="flex shrink-0 flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <span className="text-[13.5px] font-bold text-slate-900 dark:text-white">日志输出</span>
            {result && (
              result.warnings?.length ? (
                <Badge variant="warn">
                  <AlertTriangle className="h-3 w-3" />
                  {result.warnings.length} 条警告
                </Badge>
              ) : (
                <Badge variant="ok">
                  <CheckCircle2 className="h-3 w-3" />
                  正常
                </Badge>
              )
            )}
          </div>
          <div className="flex items-center gap-1.5">
            {result?.target_dir && (
              <>
                <button
                  onClick={() => openInStudio(result.target_dir)}
                  className="ui-btn h-8 px-2.5 text-[12px]"
                  title={`使用 Android Studio 打开：${result.target_dir}`}
                >
                  <Code2 className="h-3.5 w-3.5" />
                  AS
                </button>
                <button onClick={() => callApi('open_path', result.target_dir)} className="ui-btn h-8 px-2.5 text-[12px]">
                  <FolderOpen className="h-3.5 w-3.5" />
                  打开目录
                </button>
              </>
            )}
            <label
              className="flex h-8 cursor-pointer select-none items-center gap-1.5 rounded-lg border border-slate-200/80 bg-slate-50/80 px-2.5 text-[12px] font-medium text-slate-700 transition hover:bg-slate-100 dark:border-white/[0.08] dark:bg-white/[0.04] dark:text-slate-200 dark:hover:bg-white/[0.08]"
              title="开启后提交完成自动执行 git push（未设上游自动 push -u origin <当前分支>）"
            >
              <input
                type="checkbox"
                checked={pushRemote}
                onChange={(e) => setPushRemote(e.target.checked)}
                disabled={committing}
                className="h-3.5 w-3.5 rounded accent-blue-600"
              />
              推送远程
            </label>
            <button
              onClick={handleCommitGit}
              disabled={!commitTarget || committing}
              className="ui-btn h-8 px-2.5 text-[12px]"
              title={
                pushRemote
                  ? '执行 git add -A && git commit -m "打包模板" 并推送远程'
                  : '执行 git add -A && git commit -m "打包模板"（仅本地提交）'
              }
            >
              <GitCommitHorizontal className="h-3.5 w-3.5" />
              {committing ? (pushRemote ? '提交推送中…' : '提交中…') : '提交 Git'}
            </button>
            <button
              disabled={!activeContent}
              onClick={async () => {
                await copyText(activeContent)
                notify('success', '已复制当前页内容到剪贴板')
              }}
              className="ui-btn h-8 px-2.5 text-[12px]"
            >
              <Copy className="h-3.5 w-3.5" />
              复制
            </button>
            <button disabled={!result?.panes?.length} onClick={handleSave} className="ui-btn h-8 px-2.5 text-[12px]">
              <Save className="h-3.5 w-3.5" />
              保存
            </button>
          </div>
        </div>

        {gitNotice && (
          <div
            className={`shrink-0 rounded-xl border px-3.5 py-2 text-[12.5px] font-medium ${
              gitNotice.kind === 'ok'
                ? 'border-emerald-200 bg-emerald-50 text-emerald-800 dark:border-emerald-500/25 dark:bg-emerald-500/10 dark:text-emerald-300'
                : gitNotice.kind === 'warn'
                  ? 'border-amber-200 bg-amber-50 text-amber-800 dark:border-amber-500/25 dark:bg-amber-500/10 dark:text-amber-300'
                  : 'border-slate-200 bg-slate-50 text-slate-700 dark:border-white/10 dark:bg-white/[0.04] dark:text-slate-300'
            }`}
          >
            <GitCommitHorizontal className="mr-1.5 inline h-3.5 w-3.5" />
            {gitNotice.text}
          </div>
        )}

        {result?.alert && (
          <div className="shrink-0 rounded-xl border border-amber-200 bg-amber-50 px-3.5 py-2 text-[12.5px] font-medium text-amber-800 dark:border-amber-500/25 dark:bg-amber-500/10 dark:text-amber-300">
            <AlertTriangle className="mr-1.5 inline h-3.5 w-3.5" />
            {result.alert}
          </div>
        )}

        {!result ? (
          <div className="flex min-h-0 flex-1 flex-col items-center justify-center rounded-xl border border-dashed border-slate-200 text-center dark:border-white/[0.08]">
            <div className="mb-3 flex h-12 w-12 items-center justify-center rounded-2xl bg-slate-100 text-blue-500 dark:bg-white/[0.06] dark:text-blue-400">
              <Sparkles className="h-5 w-5" />
            </div>
            <div className="text-[13.5px] font-semibold text-slate-700 dark:text-slate-200">暂无输出结果</div>
            <div className="mt-1 text-[12px] text-slate-400 dark:text-slate-500">
              在上方输入或选择工程目录后点击「运行打包模板」，或按{' '}
              <kbd className="rounded border border-slate-200 px-1 py-0.5 font-mono text-[11px] dark:border-white/15">Enter</kbd>
            </div>
          </div>
        ) : (
          <>
            <div className="flex shrink-0 gap-1 border-b border-slate-100 pb-2 dark:border-white/[0.06]">
              {result.panes.map((pane, idx) => {
                const isWarn = pane.label === '警告' && result.warnings?.length > 0
                return (
                  <button
                    key={pane.label}
                    onClick={() => setActivePane(idx)}
                    className={`rounded-lg px-2.5 py-1 text-[12px] font-semibold transition ${
                      activePane === idx
                        ? isWarn
                          ? 'bg-red-50 text-red-600 dark:bg-red-500/15 dark:text-red-400'
                          : 'bg-blue-50 text-blue-600 dark:bg-blue-500/15 dark:text-blue-400'
                        : 'text-slate-500 hover:bg-slate-100 dark:text-slate-400 dark:hover:bg-white/[0.05]'
                    }`}
                  >
                    {pane.label}
                    {isWarn ? ` (${result.warnings.length})` : ''}
                  </button>
                )
              })}
            </div>
            <div className="min-h-0 flex-1">
              <CodeViewer value={activeContent} />
            </div>
          </>
        )}
      </div>
    </div>
  )
}

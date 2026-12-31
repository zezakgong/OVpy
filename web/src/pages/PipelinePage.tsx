import React, { useEffect, useRef, useState } from 'react'
import {
  Play, Copy, Save, Trash2, Sparkles, AlertTriangle, CheckCircle2,
  FolderOpen, FileCode2, RefreshCw, Wand2,
} from 'lucide-react'
import { callApi, subscribeBridge } from '../bridge'
import type { PipelineResult, ToastItem } from '../types'
import { Badge, CodeViewer, copyText } from '../components/ui'

const SAVE_FILE_NAMES: Record<Props['toolId'], (pkg: string) => string> = {
  packer: (pkg) => `打包机日志_${pkg || 'output'}.txt`,
  google: (pkg) => `谷歌签名日志_${pkg || 'output'}.txt`,
  honor: (pkg) => `荣耀签名指纹_${pkg || 'output'}.txt`,
  ov: (pkg) => `广告配置_${pkg || 'output'}.json`,
  mi: (pkg) => `广告配置_${pkg || 'output'}.json`,
}

interface Props {
  toolId: 'ov' | 'mi' | 'packer' | 'google' | 'honor'
  convertLabel: string
  resultLabel: string
  placeholder: string
  sample: string
  hasTemplateTab?: boolean
  initialTemplate?: string
  notify: (kind: ToastItem['kind'], msg: string) => void
}

export function PipelinePage({
  toolId,
  convertLabel,
  resultLabel,
  placeholder,
  sample,
  hasTemplateTab = false,
  initialTemplate = '',
  notify,
}: Props) {
  const [subTab, setSubTab] = useState<'main' | 'tpl'>('main')
  const [input, setInput] = useState('')
  const [running, setRunning] = useState(false)
  const [progPct, setProgPct] = useState(0)
  const [progMsg, setProgMsg] = useState('')
  const [result, setResult] = useState<PipelineResult | null>(null)
  const [activePane, setActivePane] = useState(0)
  const [templateText, setTemplateText] = useState(initialTemplate)
  const jobIdRef = useRef('')

  useEffect(() => {
    setTemplateText(initialTemplate)
  }, [initialTemplate])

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

  const handleRun = async () => {
    if (running) return
    if (!input.trim()) {
      notify('warn', '输入框为空，请先粘贴参数或点击「载入示例」')
      return
    }
    const id = `${toolId}_${Date.now()}`
    jobIdRef.current = id
    setRunning(true)
    setProgPct(5)
    setProgMsg('正在启动任务…')
    try {
      await callApi('run_pipeline', id, toolId, input, hasTemplateTab ? templateText : '')
    } catch (e: any) {
      setRunning(false)
      notify('error', e.message || String(e))
    }
  }

  const handleSave = async () => {
    const content = result?.panes?.[0]?.content
    if (!content) {
      notify('warn', '暂无可保存内容')
      return
    }
    const defName = SAVE_FILE_NAMES[toolId](result.package)
    const res = await callApi<{ ok: boolean; path?: string; error?: string; cancelled?: boolean }>(
      'save_text_file',
      defName,
      content,
    )
    if (res.cancelled) return
    if (res.ok) notify('success', `已保存至 ${res.path}`)
    else notify('error', res.error || '保存失败')
  }

  const handleSaveTemplate = async () => {
    const res = await callApi<{ ok: boolean; error?: string }>('save_strategy_template', templateText)
    if (res.ok) notify('success', '策略模板已保存')
    else notify('error', res.error || '保存失败')
  }

  const handleReloadTemplate = async () => {
    const res = await callApi<{ text: string; error?: string }>('load_strategy_template')
    if (res.text) setTemplateText(res.text)
    if (res.error) notify('warn', res.error)
    else notify('success', '已重新载入策略模板')
  }

  const handleFormatTemplate = () => {
    try {
      const obj = JSON.parse(templateText)
      setTemplateText(JSON.stringify(obj, null, 4))
      notify('success', '已按 4 空格格式化 JSON')
    } catch (e: any) {
      notify('error', `JSON 格式错误: ${e.message}`)
    }
  }

  // Ctrl+Enter 快捷执行
  const onKeyDown = (e: React.KeyboardEvent) => {
    if ((e.ctrlKey || e.metaKey) && e.key === 'Enter') {
      e.preventDefault()
      handleRun()
    }
  }

  const activeContent = result?.panes?.[activePane]?.content || ''

  return (
    <div className="animate-fade-in flex h-full min-h-0 flex-col gap-3.5">
      {hasTemplateTab && (
        <div className="flex shrink-0">
          <div className="inline-flex rounded-xl border border-slate-200/80 bg-slate-100/90 p-0.5 dark:border-white/[0.08] dark:bg-white/[0.05]">
            <button
              onClick={() => setSubTab('main')}
              className={`rounded-lg px-3.5 py-1.5 text-[12.5px] font-semibold transition ${
                subTab === 'main'
                  ? 'bg-white text-blue-600 shadow-sm dark:bg-[#1a2235] dark:text-blue-400'
                  : 'text-slate-500 hover:text-slate-800 dark:text-slate-400'
              }`}
            >
              参数转换
            </button>
            <button
              onClick={() => setSubTab('tpl')}
              className={`inline-flex items-center gap-1.5 rounded-lg px-3.5 py-1.5 text-[12.5px] font-semibold transition ${
                subTab === 'tpl'
                  ? 'bg-white text-blue-600 shadow-sm dark:bg-[#1a2235] dark:text-blue-400'
                  : 'text-slate-500 hover:text-slate-800 dark:text-slate-400'
              }`}
            >
              <FileCode2 className="h-3.5 w-3.5" />
              策略配置模板
            </button>
          </div>
        </div>
      )}

      {subTab === 'tpl' ? (
        <div className="ui-card flex min-h-0 flex-1 flex-col gap-3 p-4">
          <div className="flex shrink-0 items-center justify-between">
            <div>
              <div className="text-[13.5px] font-bold text-slate-900 dark:text-white">strategy_template.json</div>
              <div className="text-[12px] text-slate-500 dark:text-slate-400">
                转换小米/打包机配置时，自动替换模板中的 <code className="rounded bg-slate-100 px-1 dark:bg-white/10">adIds</code> 与 <code className="rounded bg-slate-100 px-1 dark:bg-white/10">pangleAdIds</code>
              </div>
            </div>
            <div className="flex gap-2">
              <button onClick={handleFormatTemplate} className="ui-btn">
                <Wand2 className="h-3.5 w-3.5" />
                格式化 JSON
              </button>
              <button onClick={handleReloadTemplate} className="ui-btn">
                <RefreshCw className="h-3.5 w-3.5" />
                重新载入
              </button>
              <button onClick={handleSaveTemplate} className="ui-btn-primary">
                <Save className="h-3.5 w-3.5" />
                保存模板
              </button>
            </div>
          </div>
          <textarea
            value={templateText}
            onChange={(e) => setTemplateText(e.target.value)}
            spellCheck={false}
            className="ui-input min-h-0 flex-1 resize-none font-mono text-[12px] leading-relaxed"
          />
        </div>
      ) : (
        <div className="grid min-h-0 flex-1 grid-cols-12 gap-3.5">
          {/* 左：输入卡 */}
          <div className="ui-card col-span-5 flex min-h-0 flex-col gap-2.5 p-4">
            <div className="flex shrink-0 items-center justify-between">
              <span className="text-[13.5px] font-bold text-slate-900 dark:text-white">参数输入</span>
              <span className="font-mono text-[11px] text-slate-400">
                {input ? `${input.split('\n').length} 行 · ${input.length} 字符` : '0 行 · 0 字符'}
              </span>
            </div>
            <textarea
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={onKeyDown}
              placeholder={placeholder}
              spellCheck={false}
              className="ui-input min-h-0 flex-1 resize-none font-mono text-[12px] leading-relaxed"
            />
            {running && (
              <div className="ui-subcard shrink-0 px-3 py-2">
                <div className="mb-1 flex items-center justify-between text-[11.5px]">
                  <span className="font-medium text-blue-600 dark:text-blue-400">{progMsg || '执行中…'}</span>
                  <span className="font-mono text-slate-400">{progPct}%</span>
                </div>
                <div className="h-1.5 overflow-hidden rounded-full bg-slate-200 dark:bg-white/10">
                  <div className="h-full rounded-full bg-blue-500 transition-all duration-200" style={{ width: `${progPct}%` }} />
                </div>
              </div>
            )}
            <div className="flex shrink-0 flex-wrap items-center gap-2">
              <button onClick={handleRun} disabled={running} className="ui-btn-primary">
                <Play className="h-3.5 w-3.5 fill-current" />
                {running ? '处理中…' : convertLabel}
              </button>
              <button onClick={() => setInput(sample)} className="ui-btn">
                载入示例
              </button>
              <div className="flex-1" />
              <button
                onClick={() => {
                  setInput('')
                  setResult(null)
                }}
                disabled={running}
                className="ui-btn-danger"
              >
                <Trash2 className="h-3.5 w-3.5" />
                清空
              </button>
            </div>
          </div>

          {/* 右：结果卡 */}
          <div className="ui-card col-span-7 flex min-h-0 flex-col gap-2.5 p-4">
            <div className="flex shrink-0 items-center justify-between">
              <div className="flex items-center gap-2">
                <span className="text-[13.5px] font-bold text-slate-900 dark:text-white">{resultLabel}</span>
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
                  <button onClick={() => callApi('open_path', result.target_dir)} className="ui-btn h-8 px-2.5 text-[12px]">
                    <FolderOpen className="h-3.5 w-3.5" />
                    打开目录
                  </button>
                )}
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
                  在左侧粘贴参数后点击「{convertLabel}」或按 <kbd className="rounded border border-slate-200 px-1 py-0.5 font-mono text-[11px] dark:border-white/15">Ctrl+Enter</kbd>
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
      )}
    </div>
  )
}

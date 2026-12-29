import React, { useEffect, useRef, useState } from 'react'
import {
  Search, RefreshCw, Settings2, FolderOpen, Copy, Code2, Plus, Trash2, X,
} from 'lucide-react'
import { callApi } from '../bridge'
import type { ProjectInfo, ToastItem } from '../types'
import { Badge, ClearableInput, copyText } from '../components/ui'

interface Props {
  notify: (kind: ToastItem['kind'], msg: string) => void
}

export function ProjectSearchPage({ notify }: Props) {
  const [keyword, setKeyword] = useState('')
  const [projects, setProjects] = useState<ProjectInfo[]>([])
  const [total, setTotal] = useState(0)
  const [loading, setLoading] = useState(false)
  const [paths, setPaths] = useState<string[]>([])
  const [cfgOpen, setCfgOpen] = useState(false)
  const [newPath, setNewPath] = useState('')
  const mountedRef = useRef(false)

  const refresh = async () => {
    setLoading(true)
    try {
      const res = await callApi<{ projects: ProjectInfo[]; search_paths: string[] }>('scan_projects')
      setPaths(res.search_paths || [])
      const s = await callApi<{ projects: ProjectInfo[]; total: number }>('search_projects', keyword)
      setProjects(s.projects || [])
      setTotal(s.total || 0)
      notify('success', `已扫描 ${s.total || 0} 个工程`)
    } catch (e: any) {
      notify('error', e.message || String(e))
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    refresh()
  }, [])

  useEffect(() => {
    if (!mountedRef.current) {
      mountedRef.current = true
      return
    }
    const t = window.setTimeout(async () => {
      try {
        const s = await callApi<{ projects: ProjectInfo[]; total: number }>('search_projects', keyword)
        setProjects(s.projects || [])
        setTotal(s.total || 0)
      } catch {
        // ignore
      }
    }, 120)
    return () => window.clearTimeout(t)
  }, [keyword])

  const savePaths = async (nextPaths: string[]) => {
    const res = await callApi<{ ok: boolean; paths: string[]; projects: ProjectInfo[] }>(
      'set_search_paths',
      nextPaths,
    )
    if (res.ok) {
      setPaths(res.paths || [])
      setTotal((res.projects || []).length)
      const s = await callApi<{ projects: ProjectInfo[]; total: number }>('search_projects', keyword)
      setProjects(s.projects || [])
      notify('success', '已更新搜索目录并重新扫描')
    } else {
      notify('error', '保存搜索目录失败')
    }
  }

  const pickAndAddPath = async () => {
    const res = await callApi<{ path: string }>('pick_directory', newPath)
    if (res.path) setNewPath(res.path)
  }

  return (
    <div className="animate-fade-in flex h-full min-h-0 flex-col gap-3.5">
      <div className="ui-card shrink-0 p-4">
        <div className="flex items-center gap-2.5">
          <div className="relative flex-1">
            <Search className="pointer-events-none absolute left-3.5 top-1/2 z-10 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <ClearableInput
              value={keyword}
              onChangeValue={setKeyword}
              placeholder="输入游戏名称、包名或目录名实时检索（如 Arrow, Sudoku, com.xxx）…"
              className="h-[38px] pl-10"
            />
          </div>
          <button onClick={() => setCfgOpen(true)} className="ui-btn h-[38px] shrink-0">
            <Settings2 className="h-3.5 w-3.5" />
            搜索路径 ({paths.length})
          </button>
          <button onClick={refresh} disabled={loading} className="ui-btn-primary h-[38px] shrink-0">
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
            刷新
          </button>
        </div>
        <div className="mt-2 text-[12px] font-medium text-slate-500 dark:text-slate-400">
          {keyword ? `匹配到 ${projects.length} 个工程（共 ${total} 个）` : `共扫描到 ${total} 个工程`}
        </div>
      </div>

      <div className="min-h-0 flex-1 space-y-2.5 overflow-y-auto pr-1">
        {!projects.length ? (
          <div className="ui-card flex flex-col items-center justify-center py-14 text-center">
            <div className="text-[14px] font-semibold text-slate-700 dark:text-slate-200">未找到匹配工程</div>
            <div className="mt-1 text-[12px] text-slate-400">尝试换个关键字，或检查右上角「搜索路径」配置</div>
          </div>
        ) : (
          projects.map((p) => (
            <div
              key={p.path}
              className="ui-card flex items-center gap-4 px-5 py-3.5 transition-all hover:border-slate-300 dark:hover:border-white/[0.16]"
            >
              <div className="min-w-0 flex-1 space-y-1.5">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-[15px] font-bold text-slate-900 dark:text-white">{p.app_name}</span>
                  <Badge variant="neutral">{p.folder_name}</Badge>
                  {p.class_prefix && <Badge variant="info">前缀: {p.class_prefix}</Badge>}
                  <div className="flex-1" />
                  {p.mtime_str && (
                    <span className="text-[11.5px] text-slate-400 dark:text-slate-500">修改于 {p.mtime_str}</span>
                  )}
                </div>
                <div className="flex items-center gap-2">
                  <span className="font-mono text-[12px] font-medium text-blue-600 dark:text-blue-400">
                    {p.package_name || '(未指定包名)'}
                  </span>
                  {p.package_name && (
                    <button
                      onClick={async () => {
                        await copyText(p.package_name)
                        notify('success', `已复制包名: ${p.package_name}`)
                      }}
                      className="ui-btn-ghost py-0.5 text-[11px]"
                    >
                      <Copy className="h-3 w-3" />
                      复制包名
                    </button>
                  )}
                </div>
                <div className="truncate rounded-lg border border-slate-100 bg-slate-50 px-2.5 py-1 font-mono text-[11.5px] text-slate-500 dark:border-white/[0.05] dark:bg-white/[0.03] dark:text-slate-400">
                  {p.path}
                </div>
              </div>
              <div className="flex shrink-0 flex-col gap-1.5">
                <button
                  onClick={async () => {
                    const res = await callApi<{ ok: boolean; message: string }>('open_in_studio', p.path)
                    notify(res.ok ? 'success' : 'warn', res.message)
                  }}
                  className="ui-btn h-8 w-[112px] text-[12px]"
                >
                  <Code2 className="h-3.5 w-3.5" />
                  AS 打开
                </button>
                <button
                  onClick={() => callApi('open_path', p.path)}
                  className="ui-btn h-8 w-[112px] text-[12px]"
                >
                  <FolderOpen className="h-3.5 w-3.5" />
                  打开目录
                </button>
                <button
                  onClick={async () => {
                    await copyText(p.path)
                    notify('success', '已复制工程路径')
                  }}
                  className="ui-btn h-8 w-[112px] text-[12px]"
                >
                  <Copy className="h-3.5 w-3.5" />
                  复制路径
                </button>
              </div>
            </div>
          ))
        )}
      </div>

      {/* 路径管理 Modal */}
      {cfgOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4 backdrop-blur-sm">
          <div className="ui-card animate-fade-in w-full max-w-xl p-5">
            <div className="mb-4 flex items-center justify-between">
              <div className="text-[15px] font-bold text-slate-900 dark:text-white">管理搜索根目录</div>
              <button onClick={() => setCfgOpen(false)} className="ui-btn-ghost p-1">
                <X className="h-4 w-4" />
              </button>
            </div>
            <div className="mb-3 flex gap-2">
              <ClearableInput
                value={newPath}
                onChangeValue={setNewPath}
                placeholder="输入或浏览添加工程根目录…"
                className="h-[36px]"
                containerClassName="flex-1 min-w-0"
              />
              <button onClick={pickAndAddPath} className="ui-btn h-[36px] shrink-0">浏览</button>
              <button
                onClick={() => {
                  const clean = newPath.trim()
                  if (!clean || paths.includes(clean)) return
                  setNewPath('')
                  savePaths([...paths, clean])
                }}
                className="ui-btn-primary h-[36px] shrink-0"
              >
                <Plus className="h-3.5 w-3.5" />
                添加
              </button>
            </div>
            <div className="max-h-64 space-y-2 overflow-y-auto">
              {paths.map((pth) => (
                <div
                  key={pth}
                  className="flex items-center justify-between gap-2 rounded-xl border border-slate-200/80 bg-slate-50 px-3 py-2 font-mono text-[12px] dark:border-white/[0.08] dark:bg-white/[0.03]"
                >
                  <span className="truncate text-slate-700 dark:text-slate-200">{pth}</span>
                  <button
                    onClick={() => savePaths(paths.filter((x) => x !== pth))}
                    className="ui-btn-ghost p-1 text-red-500 hover:bg-red-50 dark:hover:bg-red-500/15"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  )
}

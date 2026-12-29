import React, { useEffect, useState } from 'react'
import {
  ArrowRight, Check, CheckCircle2, FolderOpen, Image as ImageIcon,
  RefreshCw, Search, Sparkles, Upload,
} from 'lucide-react'
import { callApi } from '../bridge'
import type { ProjectInfo, ToastItem } from '../types'
import { Badge, ClearableInput, CodeViewer } from '../components/ui'

interface Props {
  iconDir: string
  onIconDirChange: (v: string) => void
  notify: (kind: ToastItem['kind'], msg: string) => void
}

interface CandidateRow {
  project_dir: string
  app_name: string
  folder_name: string
  package_name: string
  icon_name: string
  old_icon_path: string
  old_icon_data_url: string
  new_icon_path: string
  new_icon_data_url: string
  checked: boolean
  status: 'idle' | 'ok' | 'error'
  detail: string
  res_dir?: string
}

export function ReplaceIconPanel({ iconDir, onIconDirChange, notify }: Props) {
  const [subMode, setSubMode] = useState<'single' | 'batch'>('single')

  // ---- 单个替换 ----
  const [searchKw, setSearchKw] = useState('')
  const [searchHits, setSearchHits] = useState<ProjectInfo[]>([])
  const [showHits, setShowHits] = useState(false)
  const [projDir, setProjDir] = useState('')
  const [projLabel, setProjLabel] = useState('')
  const [iconName, setIconName] = useState('icon.png')
  const [oldPreview, setOldPreview] = useState('')
  const [oldPath, setOldPath] = useState('')
  const [newIconPath, setNewIconPath] = useState('')
  const [newPreview, setNewPreview] = useState('')
  const [replacingSingle, setReplacingSingle] = useState(false)
  const [singleResult, setSingleResult] = useState<{
    res_dir: string
    project_dir: string
    logs: string[]
  } | null>(null)

  // ---- 批量补图 ----
  const [onlyMatched, setOnlyMatched] = useState(true)
  const [scanning, setScanning] = useState(false)
  const [candidates, setCandidates] = useState<CandidateRow[]>([])
  const [totalScanned, setTotalScanned] = useState(0)
  const [replacingBatch, setReplacingBatch] = useState(false)
  const [batchLog, setBatchLog] = useState('')

  // 实时检索已有工程
  useEffect(() => {
    const kw = searchKw.trim()
    if (!kw) {
      setSearchHits([])
      return
    }
    const timer = window.setTimeout(async () => {
      try {
        const res = await callApi<{ projects: ProjectInfo[] }>('search_projects', kw)
        setSearchHits((res.projects || []).slice(0, 8))
      } catch {
        // ignore
      }
    }, 180)
    return () => window.clearTimeout(timer)
  }, [searchKw])

  const inspectProject = async (dir: string, gameName = '') => {
    if (!dir.trim()) return
    try {
      const res = await callApi<{
        icon_name: string
        old_icon_path: string
        old_icon_data_url: string
        matched_icon_path: string
        matched_icon_data_url: string
      }>('inspect_project_icon', dir, gameName, iconDir)
      setIconName(res.icon_name || 'icon.png')
      setOldPath(res.old_icon_path || '')
      setOldPreview(res.old_icon_data_url || '')
      if (res.matched_icon_path) {
        setNewIconPath(res.matched_icon_path)
        setNewPreview(res.matched_icon_data_url || '')
        notify('info', `已自动匹配美术图标: ${res.matched_icon_path.split(/[\\/]/).pop()}`)
      }
    } catch (e: any) {
      notify('error', e.message || String(e))
    }
  }

  const pickIconDir = async () => {
    const res = await callApi<{ path: string }>('pick_directory', iconDir)
    if (res.path) onIconDirChange(res.path)
  }

  const pickProjectDir = async () => {
    const res = await callApi<{ path: string }>('pick_directory', projDir)
    if (res.path) {
      setProjDir(res.path)
      setProjLabel(res.path.split(/[\\/]/).pop() || '')
      setSingleResult(null)
      await inspectProject(res.path)
    }
  }

  const pickNewIconFile = async () => {
    const res = await callApi<{ path: string; data_url: string }>('pick_file', newIconPath, 'image')
    if (res.path) {
      setNewIconPath(res.path)
      setNewPreview(res.data_url || '')
    }
  }

  const handleSelectProjectHit = async (p: ProjectInfo) => {
    setShowHits(false)
    setSearchKw(p.app_name)
    setProjDir(p.path)
    setProjLabel(`${p.app_name} (${p.package_name || p.folder_name})`)
    setSingleResult(null)
    await inspectProject(p.path, p.app_name)
  }

  // 手动编辑或清空新图标路径时刷新预览
  useEffect(() => {
    const clean = newIconPath.trim()
    if (!clean) {
      setNewPreview('')
      return
    }
    const timer = window.setTimeout(async () => {
      try {
        const res = await callApi<{ ok: boolean; data_url: string }>('load_icon_preview', clean)
        setNewPreview(res.ok ? res.data_url || '' : '')
      } catch {
        setNewPreview('')
      }
    }, 240)
    return () => window.clearTimeout(timer)
  }, [newIconPath])

  const handleReplaceSingle = async () => {
    if (!projDir.trim() || !newIconPath.trim()) {
      notify('warn', '请先选择目标工程和新图标文件')
      return
    }
    setReplacingSingle(true)
    try {
      const res = await callApi<{
        ok: boolean
        error?: string
        project_dir: string
        res_dir: string
        icon_name: string
        logs: string[]
        updated_icon_data_url: string
      }>('replace_project_icon', projDir, newIconPath, iconName)
      if (!res.ok) {
        notify('error', res.error || '替换图标失败')
        return
      }
      setOldPreview(res.updated_icon_data_url || newPreview)
      setSingleResult({
        res_dir: res.res_dir,
        project_dir: res.project_dir,
        logs: res.logs || [],
      })
      notify('success', `图标已替换（${res.icon_name}，6 档 mipmap 已更新）`)
    } catch (e: any) {
      notify('error', e.message || String(e))
    } finally {
      setReplacingSingle(false)
    }
  }

  // ---- 批量操作 ----
  const handleScanBatch = async () => {
    setScanning(true)
    setBatchLog('')
    try {
      const res = await callApi<{ items: Omit<CandidateRow, 'checked' | 'status' | 'detail'>[]; total_projects: number }>(
        'scan_icon_replace_candidates',
        iconDir,
        onlyMatched,
      )
      setTotalScanned(res.total_projects || 0)
      setCandidates(
        (res.items || []).map((it) => ({
          ...it,
          checked: Boolean(it.new_icon_path),
          status: 'idle',
          detail: '',
        })),
      )
      notify('success', `共扫描 ${res.total_projects || 0} 个工程，找到 ${(res.items || []).length} 个待补图项`)
    } catch (e: any) {
      notify('error', e.message || String(e))
    } finally {
      setScanning(false)
    }
  }

  const pickRowIcon = async (projectDir: string) => {
    const res = await callApi<{ path: string; data_url: string }>('pick_file', '', 'image')
    if (!res.path) return
    setCandidates((prev) =>
      prev.map((row) =>
        row.project_dir === projectDir
          ? {
              ...row,
              new_icon_path: res.path,
              new_icon_data_url: res.data_url || '',
              checked: true,
              status: 'idle',
              detail: '',
            }
          : row,
      ),
    )
  }

  const handleReplaceBatch = async () => {
    const selected = candidates.filter((c) => c.checked && c.new_icon_path)
    if (!selected.length) {
      notify('warn', '请先勾选至少一个已指定新图标的工程')
      return
    }
    setReplacingBatch(true)
    try {
      const res = await callApi<{
        ok_count: number
        fail_count: number
        duration: number
        records: {
          project_dir: string
          status: 'ok' | 'error'
          game_name: string
          icon_name: string
          res_dir: string
          error: string
          logs: string[]
        }[]
      }>(
        'replace_project_icons_batch',
        selected.map((c) => ({
          project_dir: c.project_dir,
          icon_path: c.new_icon_path,
          game_name: c.app_name,
          icon_name: c.icon_name,
        })),
      )
      const recMap = new Map(res.records.map((r) => [r.project_dir, r]))
      setCandidates((prev) =>
        prev.map((row) => {
          const rec = recMap.get(row.project_dir)
          if (!rec) return row
          return {
            ...row,
            status: rec.status,
            res_dir: rec.res_dir,
            old_icon_data_url: rec.status === 'ok' ? row.new_icon_data_url : row.old_icon_data_url,
            detail: rec.status === 'ok' ? `已覆盖 6 档 ${rec.icon_name}` : rec.error,
          }
        }),
      )
      const lines = [
        `批量补换图标完成（耗时 ${Number(res.duration || 0).toFixed(2)}s）：成功 ${res.ok_count}，失败 ${res.fail_count}`,
        '----------------------------------------------------------',
        ...res.records.map((r) =>
          r.status === 'ok'
            ? `[√] ${r.game_name} -> ${r.icon_name} (${r.project_dir})`
            : `[×] ${r.game_name} -> ${r.error}`,
        ),
      ]
      setBatchLog(lines.join('\n'))
      notify(res.fail_count > 0 ? 'warn' : 'success', `批量替换完成：成功 ${res.ok_count}，失败 ${res.fail_count}`)
    } catch (e: any) {
      notify('error', e.message || String(e))
    } finally {
      setReplacingBatch(false)
    }
  }

  const selectedCount = candidates.filter((c) => c.checked && c.new_icon_path).length

  return (
    <div className="flex min-h-0 flex-1 flex-col gap-3.5">
      {/* 顶部共用图标目录 + 子模式切换 */}
      <div className="ui-card shrink-0 px-4 py-3">
        <div className="flex flex-wrap items-end gap-3">
          <div className="min-w-[260px] flex-1">
            <label className="mb-1 block text-[11.5px] font-semibold text-slate-600 dark:text-slate-300">
              美术图标素材目录（按 &lt;目录&gt;/&lt;项目名&gt;/ 自动匹配）
            </label>
            <div className="flex gap-1.5">
              <ClearableInput
                value={iconDir}
                onChangeValue={onIconDirChange}
                placeholder="例如：\\192.168.3.104\ydwxgames\4、海外应用业务\#OV海外\上架素材"
                className="h-[34px] py-1"
              />
              <button onClick={pickIconDir} className="ui-btn h-[34px] shrink-0 px-3">
                浏览
              </button>
            </div>
          </div>
          <div className="flex h-[34px] rounded-xl border border-slate-200/80 bg-slate-100/90 p-0.5 dark:border-white/[0.08] dark:bg-white/[0.05]">
            <button
              onClick={() => setSubMode('single')}
              className={`rounded-lg px-3.5 text-[12px] font-semibold transition ${
                subMode === 'single'
                  ? 'bg-white text-blue-600 shadow-sm dark:bg-[#1a2235] dark:text-blue-400'
                  : 'text-slate-500 hover:text-slate-800 dark:text-slate-400'
              }`}
            >
              单个替换
            </button>
            <button
              onClick={() => setSubMode('batch')}
              className={`rounded-lg px-3.5 text-[12px] font-semibold transition ${
                subMode === 'batch'
                  ? 'bg-white text-blue-600 shadow-sm dark:bg-[#1a2235] dark:text-blue-400'
                  : 'text-slate-500 hover:text-slate-800 dark:text-slate-400'
              }`}
            >
              批量补图
            </button>
          </div>
        </div>
      </div>

      {subMode === 'single' ? (
        <div className="grid min-h-0 flex-1 grid-cols-12 gap-3.5">
          {/* 左：选择工程与新图标 */}
          <div className="ui-card col-span-6 flex min-h-0 flex-col gap-3.5 p-5">
            <div className="relative">
              <label className="mb-1 block text-[12px] font-semibold text-slate-700 dark:text-slate-300">
                搜索已有工程（按游戏名 / 包名 / 目录名）
              </label>
              <div className="relative">
                <Search className="pointer-events-none absolute left-3 top-1/2 z-10 h-4 w-4 -translate-y-1/2 text-slate-400" />
                <ClearableInput
                  value={searchKw}
                  onFocus={() => setShowHits(true)}
                  onChangeValue={(val) => {
                    setSearchKw(val)
                    setShowHits(true)
                  }}
                  placeholder="输入关键词快速定位之前做好的白包工程…"
                  className="h-[36px] pl-9"
                />
              </div>
              {showHits && searchHits.length > 0 && (
                <div className="absolute left-0 right-0 top-[64px] z-30 max-h-60 overflow-y-auto rounded-xl border border-slate-200 bg-white p-1.5 shadow-xl dark:border-white/10 dark:bg-[#161d2e]">
                  {searchHits.map((p) => (
                    <button
                      key={p.path}
                      onClick={() => handleSelectProjectHit(p)}
                      className="flex w-full items-center justify-between rounded-lg px-3 py-2 text-left transition hover:bg-blue-50 dark:hover:bg-blue-500/15"
                    >
                      <div className="min-w-0">
                        <div className="truncate text-[13px] font-semibold text-slate-900 dark:text-white">
                          {p.app_name}
                        </div>
                        <div className="truncate font-mono text-[11px] text-blue-600 dark:text-blue-400">
                          {p.package_name || p.folder_name}
                        </div>
                      </div>
                      <Badge variant="neutral">{p.folder_name}</Badge>
                    </button>
                  ))}
                </div>
              )}
            </div>

            <div>
              <label className="mb-1 block text-[12px] font-semibold text-slate-700 dark:text-slate-300">
                目标工程目录 <span className="text-red-500">*</span>
              </label>
              <div className="flex gap-2">
                <ClearableInput
                  value={projDir}
                  onChangeValue={setProjDir}
                  onBlur={() => projDir.trim() && inspectProject(projDir)}
                  placeholder="选择或粘贴 Android 工程根目录路径"
                  className="h-[36px] font-mono text-[12px]"
                  containerClassName="flex-1 min-w-0"
                />
                <button onClick={pickProjectDir} className="ui-btn h-[36px] shrink-0">
                  浏览
                </button>
              </div>
              {projLabel && (
                <div className="mt-1 flex items-center gap-2 text-[11.5px] text-slate-500 dark:text-slate-400">
                  <span>已选：{projLabel}</span>
                  <Badge variant="info">目标文件: {iconName}</Badge>
                </div>
              )}
            </div>

            <div>
              <label className="mb-1 block text-[12px] font-semibold text-slate-700 dark:text-slate-300">
                新美术图标文件 <span className="text-red-500">*</span>
              </label>
              <div className="flex gap-2">
                <ClearableInput
                  value={newIconPath}
                  onChangeValue={setNewIconPath}
                  placeholder="支持 PNG / JPG / WEBP，选工程时会自动尝试匹配"
                  className="h-[36px] font-mono text-[12px]"
                  containerClassName="flex-1 min-w-0"
                />
                <button onClick={pickNewIconFile} className="ui-btn h-[36px] shrink-0">
                  <Upload className="h-3.5 w-3.5" />
                  选择图标
                </button>
              </div>
            </div>

            <div className="flex-1" />

            <div className="flex items-center gap-2">
              <button
                onClick={handleReplaceSingle}
                disabled={replacingSingle || !projDir.trim() || !newIconPath.trim()}
                className="ui-btn-primary h-[38px] flex-1"
              >
                <Sparkles className="h-4 w-4" />
                {replacingSingle ? '正在生成 6 档图标并替换…' : '确认替换图标'}
              </button>
              {singleResult && (
                <>
                  <button
                    onClick={() => callApi('open_path', singleResult.project_dir)}
                    className="ui-btn h-[38px] shrink-0"
                  >
                    <FolderOpen className="h-3.5 w-3.5" />
                    工程目录
                  </button>
                  <button
                    onClick={() => callApi('open_path', singleResult.res_dir)}
                    className="ui-btn h-[38px] shrink-0"
                  >
                    res 目录
                  </button>
                </>
              )}
            </div>
          </div>

          {/* 右：防呆旧/新对比预览 + 日志 */}
          <div className="ui-card col-span-6 flex min-h-0 flex-col gap-3.5 p-5">
            <div className="text-[13.5px] font-bold text-slate-900 dark:text-white">
              替换前对比预览
            </div>
            <div className="grid shrink-0 grid-cols-[1fr_auto_1fr] items-center gap-4">
              <div className="ui-subcard flex flex-col items-center gap-2.5 p-4">
                <div className="flex h-24 w-24 items-center justify-center overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm dark:border-white/10 dark:bg-white/[0.04]">
                  {oldPreview ? (
                    <img src={oldPreview} alt="旧图标" className="h-full w-full object-cover" />
                  ) : (
                    <ImageIcon className="h-7 w-7 text-slate-300" />
                  )}
                </div>
                <div className="text-center">
                  <div className="text-[12.5px] font-semibold text-slate-700 dark:text-slate-200">当前工程图标</div>
                  <div className="mt-0.5 max-w-[180px] truncate text-[11px] text-slate-400">
                    {oldPath ? oldPath.split(/[\\/]/).slice(-2).join('/') : '尚未选择工程'}
                  </div>
                </div>
              </div>

              <div className="flex h-9 w-9 items-center justify-center rounded-full bg-blue-50 text-blue-600 dark:bg-blue-500/15 dark:text-blue-400">
                <ArrowRight className="h-4 w-4" />
              </div>

              <div className="ui-subcard flex flex-col items-center gap-2.5 p-4 ring-1 ring-blue-200/70 dark:ring-blue-500/30">
                <div className="flex h-24 w-24 items-center justify-center overflow-hidden rounded-2xl border border-dashed border-blue-300 bg-white shadow-sm dark:border-blue-400/40 dark:bg-white/[0.04]">
                  {newPreview ? (
                    <img src={newPreview} alt="新图标" className="h-full w-full object-cover" />
                  ) : (
                    <Upload className="h-6 w-6 text-blue-300" />
                  )}
                </div>
                <div className="text-center">
                  <div className="text-[12.5px] font-semibold text-blue-600 dark:text-blue-400">新美术图标</div>
                  <div className="mt-0.5 max-w-[180px] truncate text-[11px] text-slate-400">
                    {newIconPath ? newIconPath.split(/[\\/]/).pop() : '尚未选择图标'}
                  </div>
                </div>
              </div>
            </div>

            <div className="min-h-0 flex-1">
              <CodeViewer
                value={singleResult ? singleResult.logs.join('\n') : ''}
                placeholder="确认对比无误后点击「确认替换图标」，这里将显示 6 档 mipmap 生成日志（不自动提交 Git）…"
              />
            </div>
          </div>
        </div>
      ) : (
        /* ---- 批量补图 ---- */
        <div className="flex min-h-0 flex-1 flex-col gap-3">
          <div className="ui-card flex min-h-0 flex-1 flex-col p-4">
            <div className="mb-3 flex shrink-0 flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-3">
                <button onClick={handleScanBatch} disabled={scanning} className="ui-btn">
                  <RefreshCw className={`h-3.5 w-3.5 ${scanning ? 'animate-spin' : ''}`} />
                  {scanning ? '正在扫描匹配…' : '扫描匹配图标'}
                </button>
                <label className="flex cursor-pointer items-center gap-1.5 text-[12px] text-slate-600 dark:text-slate-300">
                  <input
                    type="checkbox"
                    checked={onlyMatched}
                    onChange={(e) => setOnlyMatched(e.target.checked)}
                    className="h-3.5 w-3.5 rounded accent-blue-600"
                  />
                  仅显示已匹配到美术图标的工程
                </label>
                {totalScanned > 0 && (
                  <Badge variant="neutral">已扫 {totalScanned} 个 · 列表 {candidates.length} 项</Badge>
                )}
              </div>
              <div className="flex items-center gap-2">
                {candidates.length > 0 && (
                  <button
                    onClick={() => {
                      const allChecked = candidates.every((c) => c.checked || !c.new_icon_path)
                      setCandidates((prev) =>
                        prev.map((c) => ({ ...c, checked: c.new_icon_path ? !allChecked : false })),
                      )
                    }}
                    className="ui-btn-ghost text-[12px]"
                  >
                    全选 / 反选
                  </button>
                )}
                <button
                  onClick={handleReplaceBatch}
                  disabled={replacingBatch || selectedCount === 0}
                  className="ui-btn-primary"
                >
                  <CheckCircle2 className="h-3.5 w-3.5" />
                  {replacingBatch ? '正在批量替换…' : `一键批量替换 (${selectedCount})`}
                </button>
              </div>
            </div>

            <div className="min-h-0 flex-1 space-y-2 overflow-y-auto pr-1">
              {!candidates.length ? (
                <div className="flex h-full flex-col items-center justify-center rounded-xl border border-dashed border-slate-200 py-10 text-center dark:border-white/[0.08]">
                  <ImageIcon className="mb-2 h-8 w-8 text-slate-300 dark:text-slate-600" />
                  <div className="text-[13.5px] font-semibold text-slate-700 dark:text-slate-200">
                    点击「扫描匹配图标」自动检索待补图工程
                  </div>
                  <div className="mt-1 text-[12px] text-slate-400">
                    自动按 &lt;图标素材目录&gt;/&lt;项目名&gt;/ 匹配 Icon.png / Icon.jpg，也可每行手动指定
                  </div>
                </div>
              ) : (
                candidates.map((row) => (
                  <div
                    key={row.project_dir}
                    className={`flex items-center gap-3 rounded-xl border px-3 py-2.5 transition ${
                      row.status === 'ok'
                        ? 'border-l-[3px] border-l-emerald-500 border-slate-200/80 bg-white dark:border-white/[0.07] dark:bg-white/[0.02]'
                        : row.status === 'error'
                          ? 'border-l-[3px] border-l-red-500 border-slate-200/80 bg-white dark:border-white/[0.07] dark:bg-white/[0.02]'
                          : 'border-slate-200/80 bg-white hover:border-slate-300 dark:border-white/[0.07] dark:bg-white/[0.02]'
                    }`}
                  >
                    <button
                      type="button"
                      disabled={!row.new_icon_path}
                      onClick={() =>
                        setCandidates((prev) =>
                          prev.map((c) => (c.project_dir === row.project_dir ? { ...c, checked: !c.checked } : c)),
                        )
                      }
                      className={`flex h-4 w-4 shrink-0 items-center justify-center rounded-[5px] border transition ${
                        row.checked
                          ? 'border-blue-600 bg-blue-600 text-white'
                          : 'border-slate-300 bg-white dark:border-white/20 dark:bg-transparent'
                      } disabled:opacity-40`}
                    >
                      {row.checked && <Check className="h-3 w-3 stroke-[3]" />}
                    </button>

                    {/* 旧 → 新对比缩略图 */}
                    <div className="flex shrink-0 items-center gap-1.5">
                      <div className="flex h-9 w-9 items-center justify-center overflow-hidden rounded-lg border border-slate-200 bg-slate-50 dark:border-white/10 dark:bg-white/[0.04]">
                        {row.old_icon_data_url ? (
                          <img src={row.old_icon_data_url} alt="" className="h-full w-full object-cover" />
                        ) : (
                          <ImageIcon className="h-3.5 w-3.5 text-slate-400" />
                        )}
                      </div>
                      <ArrowRight className="h-3 w-3 text-slate-400" />
                      <div className="flex h-9 w-9 items-center justify-center overflow-hidden rounded-lg border border-dashed border-blue-300 bg-blue-50/40 dark:border-blue-400/40 dark:bg-blue-500/10">
                        {row.new_icon_data_url ? (
                          <img src={row.new_icon_data_url} alt="" className="h-full w-full object-cover" />
                        ) : (
                          <Upload className="h-3.5 w-3.5 text-blue-300" />
                        )}
                      </div>
                    </div>

                    <div className="min-w-0 flex-1">
                      <div className="flex items-center gap-1.5">
                        <span className="truncate text-[13px] font-bold text-slate-900 dark:text-white">
                          {row.app_name}
                        </span>
                        <Badge variant="neutral">{row.icon_name}</Badge>
                        {row.status === 'ok' && <Badge variant="ok">已替换</Badge>}
                        {row.status === 'error' && <Badge variant="error">失败</Badge>}
                      </div>
                      <div className="mt-0.5 truncate font-mono text-[11px] text-blue-600 dark:text-blue-400">
                        {row.package_name || row.folder_name}
                      </div>
                      {row.detail && (
                        <div className={`mt-0.5 truncate text-[11px] ${row.status === 'error' ? 'text-red-500' : 'text-emerald-600 dark:text-emerald-400'}`}>
                          {row.detail}
                        </div>
                      )}
                    </div>

                    <div className="flex shrink-0 items-center gap-1.5">
                      <button onClick={() => pickRowIcon(row.project_dir)} className="ui-btn h-7 px-2.5 text-[11.5px]">
                        选图
                      </button>
                      <button onClick={() => callApi('open_path', row.project_dir)} className="ui-btn h-7 px-2.5 text-[11.5px]">
                        目录
                      </button>
                      {row.status === 'ok' && row.res_dir && (
                        <button onClick={() => callApi('open_path', row.res_dir)} className="ui-btn h-7 px-2.5 text-[11.5px]">
                          res 目录
                        </button>
                      )}
                    </div>
                  </div>
                ))
              )}
            </div>
          </div>

          {batchLog && (
            <div className="ui-card h-[140px] shrink-0 p-3">
              <CodeViewer value={batchLog} />
            </div>
          )}
        </div>
      )}
    </div>
  )
}

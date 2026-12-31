import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import {
  Layers, Clock, CheckCircle2, AlertTriangle, FolderOpen, Play, Square,
  Trash2, Plus, Image as ImageIcon, Terminal, FileText, Copy,
  Sparkles, Upload, Megaphone, ClipboardPaste, GitBranch, RotateCcw,
} from 'lucide-react'
import { callApi, subscribeBridge } from '../bridge'
import type {
  BatchItemState, BatchParsedItem, BatchValidationResult, ToastItem,
} from '../types'
import { Badge, ClearableInput, CodeViewer, MetricCard, copyText } from '../components/ui'
import { ReplaceIconPanel } from './ReplaceIconPanel'
import { BatchQueueRow, isTerminalStatus } from './batch/BatchQueueRow'
import { AdParamsModal } from './batch/AdParamsModal'
import { PreflightSkipModal } from './batch/PreflightSkipModal'

const BATCH_SAMPLE = [
  'Sudoku Master | com.example.sudokumaster | 城市特工作战 | h111111111111 | a1111111111111111111111111111111 | n111111111111',
  'Block Puzzle | com.example.blockpuzzle | 动物茶餐厅 | h222222222222 | a2222222222222222222222222222222 | n222222222222',
].join('\n')

function makeUid() {
  return Math.random().toString(36).slice(2, 11)
}

function isRunnableItem(it: BatchItemState) {
  return it.enabled && it.valid && (it.status === 'idle' || it.status === 'queued')
}

interface Props {
  defaultAssetDir: string
  defaultIconDir: string
  defaultGitRemoteBase: string
  outputDir: string
  notify: (kind: ToastItem['kind'], msg: string) => void
}

export function BatchGamePage({
  defaultAssetDir,
  defaultIconDir,
  defaultGitRemoteBase,
  outputDir,
  notify,
}: Props) {
  const [pageMode, setPageMode] = useState<'create' | 'icon'>('create')
  const [assetDir, setAssetDir] = useState(defaultAssetDir)
  const [googleServicesSource, setGoogleServicesSource] = useState('')
  const [googleServicesOutput, setGoogleServicesOutput] = useState('')
  const [googleServicesExtra, setGoogleServicesExtra] = useState('')
  const [iconDir, setIconDir] = useState(defaultIconDir)
  const [initGit, setInitGit] = useState(true)
  const [landscape, setLandscape] = useState(false)
  const [gitRemoteBase, setGitRemoteBase] = useState(defaultGitRemoteBase)
  const [inputMode, setInputMode] = useState<'paste' | 'single'>('paste')
  const [pasteText, setPasteText] = useState('')

  // 单条添加表单
  const [sName, setSName] = useState('')
  const [sPkg, setSPkg] = useState('')
  const [sCn, setSCn] = useState('')
  const [sToponAppId, setSToponAppId] = useState('')
  const [sToponAppKey, setSToponAppKey] = useState('')
  const [sRewardPid, setSRewardPid] = useState('')
  const [sIcon, setSIcon] = useState('')
  const [sIconPreview, setSIconPreview] = useState('')
  const [iconDragOver, setIconDragOver] = useState(false)
  const sIconRef = useRef('')
  sIconRef.current = sIcon
  const sAutoIconRef = useRef('')
  const sLookupSeqRef = useRef(0)

  // 队列行广告参数编辑弹窗与启动前跳过确认弹窗
  const [adModalUid, setAdModalUid] = useState<string | null>(null)
  const [skipModalOpen, setSkipModalOpen] = useState(false)
  const [mPkg, setMPkg] = useState('')
  const [mAppId, setMAppId] = useState('')
  const [mAppKey, setMAppKey] = useState('')
  const [mRewardPid, setMRewardPid] = useState('')
  const [mPasteBox, setMPasteBox] = useState('')

  // 队列与执行状态
  const [items, setItems] = useState<BatchItemState[]>([])
  const itemsRef = useRef<BatchItemState[]>([])
  itemsRef.current = items

  const [selectedUid, setSelectedUid] = useState<string | null>(null)
  const [liveAssetPath, setLiveAssetPath] = useState('')
  const [liveIconPath, setLiveIconPath] = useState('')
  const [liveLookup, setLiveLookup] = useState(false)
  const selectedForPaths = items.find((item) => item.uid === selectedUid)
  const previewName = inputMode === 'single' && sName.trim() ? sName : selectedForPaths?.game_name || ''
  const previewCn = inputMode === 'single' && sName.trim() ? sCn : selectedForPaths?.game_cn_name || ''
  const previewManualIcon = inputMode === 'single' && sName.trim() ? sIcon : selectedForPaths?.game_icon || ''
  useEffect(() => {
    let cancelled = false
    if (!previewName.trim()) {
      setLiveAssetPath('')
      setLiveIconPath('')
      setLiveLookup(false)
      return
    }
    setLiveLookup(true)
    setLiveAssetPath('')
    setLiveIconPath('')
    const timer = window.setTimeout(async () => {
      try {
        const [asset, icon] = await Promise.all([
          callApi<{path: string}>('lookup_game_asset', previewName, previewCn, assetDir),
          previewManualIcon ? Promise.resolve({path: previewManualIcon})
            : callApi<{path: string}>('lookup_game_icon', previewName, iconDir),
        ])
        if (!cancelled) {
          setLiveAssetPath(asset.path || '')
          setLiveIconPath(icon.path || '')
        }
      } catch {
        if (!cancelled) {
          setLiveAssetPath('')
          setLiveIconPath('')
        }
      } finally {
        if (!cancelled) setLiveLookup(false)
      }
    }, 400)
    return () => { cancelled = true; window.clearTimeout(timer) }
  }, [previewName, previewCn, previewManualIcon, assetDir, iconDir])
  const [logTab, setLogTab] = useState<'summary' | 'item' | 'gradle'>('summary')
  const [summaryText, setSummaryText] = useState('')
  const [running, setRunning] = useState(false)
  const [retrying, setRetrying] = useState(false)
  const [stopping, setStopping] = useState(false)
  const [overallPct, setOverallPct] = useState(0)
  const [overallMsg, setOverallMsg] = useState('')

  useEffect(() => {
    setAssetDir(defaultAssetDir)
  }, [defaultAssetDir])
  useEffect(() => {
    setIconDir(defaultIconDir)
  }, [defaultIconDir])
  useEffect(() => {
    if (defaultGitRemoteBase) setGitRemoteBase(defaultGitRemoteBase)
  }, [defaultGitRemoteBase])

  // 订阅后端批处理实时事件
  useEffect(() => {
    return subscribeBridge((ev) => {
      if (ev.type === 'batch_item_event') {
        const { idx, event, payload } = ev.payload
        const curList = itemsRef.current
        const total = Math.max(1, curList.length)
        const targetItem = curList[idx]

        // 副作用放在 setItems updater 之外，保证 React 18 StrictMode 下纯函数行为
        if (event === 'start' && targetItem) {
          setOverallMsg(`[${idx + 1}/${total}] 正在创建：${targetItem.game_name}`)
          setSelectedUid(targetItem.uid)
        } else if (event === 'progress') {
          const pct = Number(payload.pct || 0)
          const overall = Math.round(((idx + pct / 100) / total) * 100)
          setOverallPct(overall)
        }

        setItems((prev) =>
          prev.map((it, i) => {
            if (i !== idx) return it
            if (event === 'start') {
              return { ...it, status: 'running', pct: 2, detail: '正在初始化…' }
            }
            if (event === 'progress') {
              const pct = Number(payload.pct || 0)
              return { ...it, pct, detail: payload.msg || '' }
            }
            if (event === 'done') {
              return {
                ...it,
                status: 'ok',
                pct: 100,
                duration: payload.duration || 0,
                target_path_created: payload.target_path || '',
                detail: `前缀 ${payload.class_prefix || ''} · ${payload.target_path || ''}`,
                logs: payload.logs || [],
                gradle_output: payload.gradle_output || '',
              }
            }
            if (event === 'warn') {
              return {
                ...it,
                status: 'warn',
                pct: 100,
                duration: payload.duration || 0,
                target_path_created: payload.target_path || '',
                detail: (payload.warnings || []).join('；'),
                logs: payload.logs || [],
                gradle_output: payload.gradle_output || '',
              }
            }
            if (event === 'error') {
              return {
                ...it,
                status: 'error',
                detail: payload.error || '未知错误',
                logs: payload.logs || [],
              }
            }
            if (event === 'skip') {
              if (isTerminalStatus(it.status)) return it
              return { ...it, status: 'skipped', detail: payload.reason || '已跳过' }
            }
            return it
          }),
        )
      } else if (ev.type === 'batch_done') {
        const res = ev.payload
        setRunning(false)
        setStopping(false)
        setOverallPct(100)
        setOverallMsg(
          `完成 · 成功 ${res.ok_count} / 警告 ${res.warn_count} / 失败 ${res.fail_count} / 跳过 ${res.skip_count}（${Number(res.duration || 0).toFixed(1)}s）`,
        )
        setSummaryText(
          typeof res.summary_text === 'string' && res.summary_text.trim()
            ? res.summary_text
            : `批量创建完成：成功 ${res.ok_count} / 警告 ${res.warn_count} / 失败 ${res.fail_count} / 跳过 ${res.skip_count}`,
        )
        setLogTab('summary')
        notify(
          res.fail_count > 0 ? 'warn' : 'success',
          `批量完成：成功 ${res.ok_count}，警告 ${res.warn_count}，失败 ${res.fail_count}`,
        )
      } else if (ev.type === 'batch_error') {
        setRunning(false)
        setStopping(false)
        notify('error', `批量执行异常: ${ev.payload.error}`)
      }
    })
  }, [notify])

  // 单条表单自动匹配图标（带 seq 与最新 ref 检查，杜绝陈旧闭包覆盖手动图标）
  useEffect(() => {
    const name = sName.trim()
    const curIcon = sIconRef.current.trim()
    if (!name) {
      if (sAutoIconRef.current && curIcon === sAutoIconRef.current) {
        sAutoIconRef.current = ''
        setSIcon('')
        setSIconPreview('')
      }
      return
    }
    if (curIcon && curIcon !== sAutoIconRef.current) return
    const seq = ++sLookupSeqRef.current
    const timer = window.setTimeout(async () => {
      try {
        const res = await callApi<{ path: string; data_url: string }>('lookup_game_icon', name, iconDir)
        if (seq !== sLookupSeqRef.current) return
        const latestIcon = sIconRef.current.trim()
        if (latestIcon && latestIcon !== sAutoIconRef.current) return
        if (res.path) {
          sAutoIconRef.current = res.path
          setSIcon(res.path)
          setSIconPreview(res.data_url || '')
        } else if (sAutoIconRef.current && latestIcon === sAutoIconRef.current) {
          sAutoIconRef.current = ''
          setSIcon('')
          setSIconPreview('')
        }
      } catch {
        // ignore lookup failure
      }
    }, 350)
    return () => window.clearTimeout(timer)
  }, [sName, iconDir])

  // 手动编辑或清空单条图标路径时同步更新缩略图预览
  useEffect(() => {
    const clean = sIcon.trim()
    if (!clean) {
      setSIconPreview('')
      return
    }
    if (clean === sAutoIconRef.current) return
    const timer = window.setTimeout(async () => {
      try {
        const res = await callApi<{ ok: boolean; data_url: string }>('load_icon_preview', clean)
        if (sIconRef.current.trim() === clean) {
          setSIconPreview(res.ok ? res.data_url || '' : '')
        }
      } catch {
        // ignore
      }
    }, 250)
    return () => window.clearTimeout(timer)
  }, [sIcon])

  // 修改共用图标根目录时，仅对尚未进入终态的未指定手动图标条目重新匹配
  useEffect(() => {
    if (!itemsRef.current.length) return
    const timer = window.setTimeout(() => {
      const pending = itemsRef.current.filter(
        (it) => !it.game_icon && !isTerminalStatus(it.status) && it.status !== 'running',
      )
      if (pending.length) lookupIconForItems(pending, iconDir)
    }, 450)
    return () => window.clearTimeout(timer)
  }, [iconDir])

  const revalidateAndSet = async (nextList: BatchItemState[]) => {
    try {
      const res = await callApi<{ results: BatchValidationResult[] }>(
        'validate_batch_games',
        nextList.map((it) => ({
          game_name: it.game_name,
          game_package: it.game_package,
          game_cn_name: it.game_cn_name,
          topon_app_id: it.topon_app_id,
          topon_app_key: it.topon_app_key,
          reward_placement_id: it.reward_placement_id,
          game_icon: it.game_icon,
          enabled: it.enabled,
        })),
        iconDir,
      )
      const merged = nextList.map((it, idx) => {
        if (isTerminalStatus(it.status) || it.status === 'running' || it.status === 'queued') {
          return it
        }
        const v = res.results[idx]
        if (!v) return it
        return {
          ...it,
          valid: v.valid,
          errors: v.errors,
          warnings: v.warnings,
          project_name: v.project_name,
          target_path: v.target_path,
          enabled: v.valid ? it.enabled : false,
        }
      })
      setItems(merged)
      return merged
    } catch (e: any) {
      setItems(nextList)
      notify('error', e.message || String(e))
      return null
    }
  }

  const lookupIconForItems = (added: BatchItemState[], rootDir: string) => {
    added.forEach(async (it) => {
      try {
        if (it.game_icon) {
          const res = await callApi<{ ok: boolean; path: string; data_url: string }>(
            'load_icon_preview',
            it.game_icon,
          )
          if (res.ok && res.data_url) {
            setItems((prev) =>
              prev.map((row) =>
                row.uid === it.uid
                  ? { ...row, resolved_icon: res.path || row.resolved_icon, icon_data_url: res.data_url }
                  : row,
              ),
            )
          }
          return
        }
        const res = await callApi<{ path: string; data_url: string }>('lookup_game_icon', it.game_name, rootDir)
        setItems((prev) =>
          prev.map((row) =>
            row.uid === it.uid
              ? { ...row, resolved_icon: res.path || '', icon_data_url: res.data_url || '' }
              : row,
          ),
        )
      } catch {
        // ignore
      }
    })
  }

  const handleParse = async (replace: boolean) => {
    if (running) return
    try {
      const res = await callApi<{ items: BatchParsedItem[] }>('parse_batch_games', pasteText)
      if (!res.items.length) {
        notify('warn', '未解析到有效行，请按「项目名称 | 应用包名 | 中文名」格式输入')
        return
      }
      const added: BatchItemState[] = res.items.map((p) => ({
        uid: makeUid(),
        game_name: p.game_name,
        game_package: p.game_package,
        game_cn_name: p.game_cn_name,
        topon_app_id: p.topon_app_id || '',
        topon_app_key: p.topon_app_key || '',
        reward_placement_id: p.reward_placement_id || '',
        game_icon: p.game_icon,
        resolved_icon: p.game_icon,
        icon_data_url: '',
        enabled: true,
        valid: true,
        errors: [],
        warnings: [],
        project_name: '',
        target_path: '',
        target_path_created: '',
        status: 'idle',
        pct: 0,
        detail: '',
        duration: 0,
        logs: [],
        gradle_output: '',
      }))
      const next = replace ? added : [...items, ...added]
      await revalidateAndSet(next)
      if (added.length) setSelectedUid(added[0].uid)
      lookupIconForItems(added, iconDir)
      notify('success', `已${replace ? '替换' : '加入'} ${added.length} 个工程`)
    } catch (e: any) {
      notify('error', e.message || String(e))
    }
  }

  const handlePasteRecognizeTopon = async (
    raw: string | null,
    onFill: (appId: string, appKey: string, pid: string, pkg: string) => void,
    expectPkg = false,
  ) => {
    let text = raw ?? ''
    if (raw === null) {
      try {
        const result = await callApi<{ok: boolean; text?: string; error?: string}>('read_clipboard_text')
        if (!result.ok) throw new Error(result.error || '无法读取剪贴板')
        text = result.text || ''
      } catch {
        notify('warn', '无法直接读取剪贴板，请手动粘贴到输入框')
        return
      }
    }
    if (!text.trim()) {
      notify('warn', '剪贴板内容为空')
      return
    }
    try {
      const parsed = await callApi<{
        game_package: string
        topon_app_id: string
        topon_app_key: string
        reward_placement_id: string
      }>('parse_topon_ad_text', text)
      const fields = expectPkg
        ? [parsed.game_package, parsed.topon_app_id, parsed.topon_app_key, parsed.reward_placement_id]
        : [parsed.topon_app_id, parsed.topon_app_key, parsed.reward_placement_id]
      const count = fields.filter(Boolean).length
      if (!count) {
        notify('warn', expectPkg ? '未识别到包名或 TopOn 参数' : '未识别到 TopOn 应用ID / App Key / 激励广告位')
        return
      }
      onFill(parsed.topon_app_id, parsed.topon_app_key, parsed.reward_placement_id, parsed.game_package || '')
      notify('success', `已自动填入 ${count}/${fields.length} 项参数`)
    } catch (e: any) {
      notify('error', e.message || String(e))
    }
  }

  const handleOpenAdModal = useCallback((uid: string) => {
    const it = itemsRef.current.find((x) => x.uid === uid)
    if (!it) return
    setAdModalUid(uid)
    setMPkg(it.game_package || '')
    setMAppId(it.topon_app_id || '')
    setMAppKey(it.topon_app_key || '')
    setMRewardPid(it.reward_placement_id || '')
    setMPasteBox('')
  }, [])

  const handleSaveAdModal = async () => {
    if (!adModalUid) return
    const nextPkg = mPkg.trim()
    const tId = mAppId.trim()
    const tKey = mAppKey.trim()
    const rPid = mRewardPid.trim()
    if (!tId || !tKey || !rPid) {
      notify('warn', '请完整填写 TopOn AppID、AppKey 与激励视频广告位 ID')
      return
    }
    const next = itemsRef.current.map((it) =>
      it.uid === adModalUid
        ? {
            ...it,
            game_package: nextPkg || it.game_package,
            topon_app_id: tId,
            topon_app_key: tKey,
            reward_placement_id: rPid,
            enabled: true,
          }
        : it,
    )
    setAdModalUid(null)
    await revalidateAndSet(next)
    notify('success', '已更新参数并重新校验')
  }

  const handleAddSingle = async () => {
    if (running) return
    if (!sName.trim() || !sPkg.trim()) {
      notify('warn', '请先填写项目名称与应用包名')
      return
    }
    if (!sToponAppId.trim() || !sToponAppKey.trim() || !sRewardPid.trim()) {
      notify('warn', '请完整填写 TopOn AppID、AppKey 与激励视频广告位 ID')
      return
    }
    const item: BatchItemState = {
      uid: makeUid(),
      game_name: sName.trim(),
      game_package: sPkg.trim(),
      game_cn_name: sCn.trim(),
      topon_app_id: sToponAppId.trim(),
      topon_app_key: sToponAppKey.trim(),
      reward_placement_id: sRewardPid.trim(),
      game_icon: sIcon.trim(),
      resolved_icon: sIcon.trim(),
      icon_data_url: sIconPreview,
      enabled: true,
      valid: true,
      errors: [],
      warnings: [],
      project_name: '',
      target_path: '',
      target_path_created: '',
      status: 'idle',
      pct: 0,
      detail: '',
      duration: 0,
      logs: [],
      gradle_output: '',
    }
    resetSingleForm()
    await revalidateAndSet([...itemsRef.current, item])
    setSelectedUid(item.uid)
    if (!item.icon_data_url) lookupIconForItems([item], iconDir)
    notify('success', `已加入队列: ${item.game_name}`)
  }

  const resetSingleForm = () => {
    sAutoIconRef.current = ''
    setSName('')
    setSPkg('')
    setSCn('')
    setSToponAppId('')
    setSToponAppKey('')
    setSRewardPid('')
    setSIcon('')
    setSIconPreview('')
  }

  const hasSingleInput = Boolean(
    sName || sPkg || sCn || sToponAppId || sToponAppKey || sRewardPid || sIcon,
  )

  const handleToggle = useCallback(async (uid: string) => {
    if (running) return
    const next = itemsRef.current.map((it) => (it.uid === uid ? { ...it, enabled: !it.enabled } : it))
    await revalidateAndSet(next)
  }, [running, iconDir])

  const handleRemove = useCallback(async (uid: string) => {
    if (running) return
    const next = itemsRef.current.filter((it) => it.uid !== uid)
    setSelectedUid((prev) => (prev === uid ? next[0]?.uid ?? null : prev))
    await revalidateAndSet(next)
  }, [running, iconDir])

  const handleSelectRow = useCallback((uid: string) => setSelectedUid(uid), [])
  const handleViewRowLog = useCallback((uid: string) => {
    setSelectedUid(uid)
    setLogTab('item')
  }, [])
  const handleOpenRowDir = useCallback((path: string) => {
    callApi('open_path', path)
  }, [])
  const handleOpenRowStudio = useCallback(async (path: string) => {
    try {
      const res = await callApi<{ ok: boolean; message: string }>('open_in_studio', path)
      notify(res.ok ? 'success' : 'warn', res.message)
    } catch (e: any) {
      notify('error', e.message || String(e))
    }
  }, [notify])
  const handleCopyRowName = useCallback(async (name: string) => {
    const ok = await copyText(name)
    notify(ok ? 'success' : 'error', ok ? `已复制名称: ${name}` : '复制失败')
  }, [notify])

  const handleClearQueue = () => {
    if (running) return
    setItems([])
    setSelectedUid(null)
    setSummaryText('')
    setOverallPct(0)
    setOverallMsg('')
  }

  const executeBatch = async (batchItems = items, onlyIds?: Set<string>) => {
    const canRun = (item: BatchItemState) => isRunnableItem(item) && (!onlyIds || onlyIds.has(item.uid))
    const runnable = batchItems.filter(canRun)
    if (!runnable.length) {
      notify('warn', '没有可执行的有效工程，请检查校验错误或勾选项')
      return
    }
    setSkipModalOpen(false)
    if (Boolean(googleServicesSource.trim()) !== Boolean(googleServicesOutput.trim())) {
      notify('error', '请选择 Google Services 文件并填写同步输出目录')
      return
    }
    if (googleServicesExtra.trim() && !googleServicesSource.trim()) {
      notify('error', '请先选择 Google Services 文件和同步输出目录')
      return
    }
    const prepared = batchItems.map((it) => {
      const shouldRun = canRun(it)
      return {
        ...it,
        status: shouldRun ? ('queued' as const) : it.status,
        pct: shouldRun ? 0 : it.pct,
        detail: shouldRun ? '排队等待执行…' : it.detail,
        logs: shouldRun ? [] : it.logs,
        gradle_output: shouldRun ? '' : it.gradle_output,
      }
    })
    setItems(prepared)
    setRunning(true)
    setStopping(false)
    setOverallPct(0)
    setOverallMsg(`正在串行创建 ${runnable.length} 个工程…`)
    setSummaryText(`正在串行执行 ${runnable.length} 个白包工程，请稍候…`)

    const payload = prepared.map((it) => ({
      game_name: it.game_name,
      game_package: it.game_package,
      game_cn_name: it.game_cn_name,
      topon_app_id: it.topon_app_id,
      topon_app_key: it.topon_app_key,
      reward_placement_id: it.reward_placement_id,
      game_icon: it.resolved_icon || it.game_icon,
      enabled: it.status === 'queued',
    }))
    try {
      const res = await callApi<{ ok: boolean; error?: string }>(
        'start_batch_games',
        payload,
        assetDir,
        iconDir,
        {
          init_git: initGit,
          google_services_source: googleServicesSource,
          google_services_output: googleServicesOutput,
          google_services_extra: googleServicesExtra,
          landscape,
          git_remote_base: gitRemoteBase,
          git_branch: 'master',
          git_commit_msg: '白包工程',
        },
      )
      if (!res.ok) {
        setRunning(false)
        setItems(batchItems)
        notify('error', res.error || '启动失败')
      }
    } catch (e: any) {
      setRunning(false)
      setItems(batchItems)
      notify('error', e.message || String(e))
    }
  }

  const handleStartBatch = async () => {
    if (running || !items.length) return
    const runnable = items.filter(isRunnableItem)
    if (!runnable.length) {
      notify('warn', '没有可执行的有效工程，请检查校验错误或勾选项')
      return
    }
    const invalidPending = items.filter((it) => !isTerminalStatus(it.status) && !it.valid)
    if (invalidPending.length > 0) {
      setSkipModalOpen(true)
      return
    }
    await executeBatch()
  }

  const handleRetryFailures = async () => {
    if (running || retrying) return
    const failures = itemsRef.current.filter((item) => item.status === 'error' && item.enabled)
    if (!failures.length) return
    const ids = new Set(failures.map((item) => item.uid))
    const reset = itemsRef.current.map((item) => ids.has(item.uid)
      ? { ...item, status: 'idle' as const, pct: 0, detail: '', logs: [], gradle_output: '' }
      : item)
    setRetrying(true)
    try {
      const validated = await revalidateAndSet(reset)
      if (!validated) return
      const invalid = validated.filter((item) => ids.has(item.uid) && !item.valid)
      if (invalid.length) {
        notify('warn', `${invalid.length} 个失败工程未通过重新校验，请查看队列中的提示`)
        return
      }
      await executeBatch(validated, ids)
    } finally {
      setRetrying(false)
    }
  }

  const handleStopBatch = async () => {
    setStopping(true)
    setOverallMsg('已请求停止：将在当前工程完成后结束剩余队列…')
    await callApi('stop_batch_games')
  }

  const pickDir = async (current: string, setter: (v: string) => void) => {
    const res = await callApi<{ path: string }>('pick_directory', current)
    if (res.path) setter(res.path)
  }

  const pickIcon = async () => {
    const res = await callApi<{ path: string; data_url: string }>('pick_file', sIcon, 'image')
    if (res.path) {
      sLookupSeqRef.current += 1
      sAutoIconRef.current = ''
      sIconRef.current = res.path
      setSIcon(res.path)
      setSIconPreview(res.data_url || '')
    }
  }

  const handleDropIcon = async (e: React.DragEvent) => {
    e.preventDefault()
    e.stopPropagation()
    setIconDragOver(false)
    if (running) return
    const file = e.dataTransfer.files?.[0]
    if (!file) return
    if (file.type && !file.type.startsWith('image/')) {
      notify('warn', '请拖入 PNG / JPG / WEBP / BMP 图片文件')
      return
    }
    if (file.size > 16 * 1024 * 1024) {
      notify('warn', '图片文件超过 16MB 限制')
      return
    }
    const reader = new FileReader()
    reader.onload = async () => {
      try {
        const dataUrl = typeof reader.result === 'string' ? reader.result : ''
        const res = await callApi<{ ok: boolean; path?: string; data_url?: string; error?: string }>(
          'save_dropped_icon',
          file.name || 'icon.png',
          dataUrl,
        )
        if (!res.ok || !res.path) {
          notify('error', res.error || '图标拖入失败')
          return
        }
        sLookupSeqRef.current += 1
        sAutoIconRef.current = ''
        sIconRef.current = res.path
        setSIcon(res.path)
        setSIconPreview(res.data_url || dataUrl)
        notify('success', `已载入图标: ${file.name}`)
      } catch (err: any) {
        notify('error', err.message || String(err))
      }
    }
    reader.onerror = () => notify('error', '读取拖入图片失败')
    reader.readAsDataURL(file)
  }

  const metrics = useMemo(() => {
    const total = items.length
    const ok = items.filter((it) => it.status === 'ok').length
    const issue = items.filter(
      (it) => it.status === 'warn' || it.status === 'error' || (it.status === 'idle' && !it.valid),
    ).length
    const ready = items.filter(isRunnableItem).length
    return { total, ok, issue, ready }
  }, [items])

  const selectedItem = items.find((it) => it.uid === selectedUid) || null
  const activeLogText =
    logTab === 'summary'
      ? summaryText
      : logTab === 'item'
        ? selectedItem?.logs.join('\n') || ''
        : selectedItem?.gradle_output || ''

  return (
    <div className="animate-fade-in flex h-full min-h-0 flex-col gap-3.5 overflow-y-auto pr-1">
      {/* 顶部模式切换：创建白包 | 替换图标 */}
      <div className="flex shrink-0 items-center justify-between">
        <div className="inline-flex rounded-xl border border-slate-200/80 bg-slate-100/90 p-0.5 dark:border-white/[0.08] dark:bg-white/[0.05]">
          <button
            onClick={() => setPageMode('create')}
            className={`rounded-lg px-4 py-1.5 text-[12.5px] font-semibold transition-all ${
              pageMode === 'create'
                ? 'bg-white text-blue-600 shadow-sm dark:bg-[#1a2235] dark:text-blue-400'
                : 'text-slate-500 hover:text-slate-800 dark:text-slate-400 dark:hover:text-slate-200'
            }`}
          >
            创建白包
          </button>
          <button
            onClick={() => setPageMode('icon')}
            className={`inline-flex items-center gap-1.5 rounded-lg px-4 py-1.5 text-[12.5px] font-semibold transition-all ${
              pageMode === 'icon'
                ? 'bg-white text-blue-600 shadow-sm dark:bg-[#1a2235] dark:text-blue-400'
                : 'text-slate-500 hover:text-slate-800 dark:text-slate-400 dark:hover:text-slate-200'
            }`}
          >
            <ImageIcon className="h-3.5 w-3.5" />
            替换图标
          </button>
        </div>
        <span className="text-[11.5px] text-slate-400 dark:text-slate-500">
          {pageMode === 'create'
            ? '美术未给图可先建工程，后续切到「替换图标」补图'
            : '自动识别 AndroidManifest 图标名，原地覆盖 6 档 mipmap PNG'}
        </span>
      </div>

      {pageMode === 'icon' ? (
        <ReplaceIconPanel iconDir={iconDir} onIconDirChange={setIconDir} notify={notify} />
      ) : (
      <>
      {/* 1. 顶部指标卡片条 */}
      <div className="grid shrink-0 grid-cols-4 gap-3">
        <MetricCard label="队列总计" value={metrics.total} tone="default" icon={<Layers className="h-[18px] w-[18px]" />} />
        <MetricCard label="待执行" value={metrics.ready} tone="blue" icon={<Clock className="h-[18px] w-[18px]" />} />
        <MetricCard label="已成功" value={metrics.ok} tone="green" icon={<CheckCircle2 className="h-[18px] w-[18px]" />} />
        <MetricCard label="警告 / 失败" value={metrics.issue} tone="red" icon={<AlertTriangle className="h-[18px] w-[18px]" />} />
      </div>

      {/* 2. 共用配置卡 */}
      <div className="ui-card shrink-0 px-4 py-3">
        <div className="grid grid-cols-1 items-end gap-3 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)_auto]">
          <div className="min-w-0">
            <label
              className="mb-1 block text-[11.5px] font-semibold text-slate-600 dark:text-slate-300"
              title="主目录未命中时自动回退至 \\192.168.3.104\ydwxapks\H5工程 按项目名匹配 app/src/main/assets/game"
            >
              当前匹配的游戏资源
            </label>
            <div className="flex gap-1.5">
              <input readOnly value={liveAssetPath} title={liveAssetPath}
                placeholder={liveLookup ? '正在查找…' : previewName ? '未找到游戏资源' : '输入或选择项目后自动匹配'}
                className="ui-input h-[34px] min-w-0 flex-1 py-1" />
              <button onClick={() => pickDir(assetDir, setAssetDir)} className="ui-btn h-[34px] shrink-0 px-3">
                浏览
              </button>
            </div>
            <ClearableInput value={assetDir} onChangeValue={setAssetDir}
              placeholder="游戏资源查找根目录（留空使用默认目录）" className="mt-1 h-[30px] py-1 text-[11px]" />
          </div>
          <div className="min-w-0">
            <label className="mb-1 block text-[11.5px] font-semibold text-slate-600 dark:text-slate-300">
              当前匹配的图标
            </label>
            <div className="flex gap-1.5">
              <input readOnly value={liveIconPath} title={liveIconPath}
                placeholder={liveLookup ? '正在查找…' : previewName ? '未找到图标' : '输入或选择项目后自动匹配'}
                className="ui-input h-[34px] min-w-0 flex-1 py-1" />
              <button onClick={() => pickDir(iconDir, setIconDir)} className="ui-btn h-[34px] shrink-0 px-3">
                浏览
              </button>
            </div>
            <ClearableInput value={iconDir} onChangeValue={setIconDir}
              placeholder="图标查找根目录（留空使用默认目录）" className="mt-1 h-[30px] py-1 text-[11px]" />
          </div>
          <button
            onClick={() => callApi('open_path', outputDir)}
            className="ui-btn h-[34px] shrink-0 whitespace-nowrap"
            title={outputDir}
          >
            <FolderOpen className="h-3.5 w-3.5" />
            打开输出目录
          </button>
        </div>
        <div className="mt-2.5 flex flex-wrap items-center gap-3 border-t border-slate-100 pt-2.5 dark:border-white/[0.06]">
          <label
            className="flex cursor-pointer select-none items-center gap-1.5 text-[12px] font-medium text-slate-700 dark:text-slate-200"
            title='勾选后强制写入 android:screenOrientation="landscape"；未勾选时若检测到 index.html 含 rotdevice 竖屏遮罩也会自动写入'
          >
            <input
              type="checkbox"
              checked={landscape}
              onChange={(e) => setLandscape(e.target.checked)}
              className="h-3.5 w-3.5 rounded accent-blue-600"
            />
            横屏
            <span className="text-[11px] text-slate-400">(auto 检测 rotdevice)</span>
          </label>
          <div className="h-4 w-px bg-slate-200 dark:bg-white/10" />
          <label className="flex cursor-pointer items-center gap-1.5 text-[12px] font-medium text-slate-700 dark:text-slate-200">
            <input
              type="checkbox"
              checked={initGit}
              onChange={(e) => setInitGit(e.target.checked)}
              className="h-3.5 w-3.5 rounded accent-blue-600"
            />
            <GitBranch className="h-3.5 w-3.5 text-slate-400" />
            初始化 Git
            <span className="text-[11px] text-slate-400">(master · "白包工程" · 仅本地)</span>
          </label>
          <div className={`flex min-w-[260px] flex-1 items-center gap-2 ${initGit ? '' : 'opacity-45'}`}>
            <span className="shrink-0 text-[11.5px] font-semibold text-slate-500 dark:text-slate-400">
              Git 仓库前缀
            </span>
            <ClearableInput
              disabled={!initGit}
              value={gitRemoteBase}
              onChangeValue={setGitRemoteBase}
              placeholder="留空则仅本地提交，不绑定 origin"
              className="h-[30px] py-0.5 font-mono text-[11.5px]"
              containerClassName="flex-1 min-w-0"
            />
          </div>
        </div>
      </div>

      {/* Google Services 与创建队列共用 */}
      <div className="ui-card shrink-0 px-4 py-3">
        <div className="mb-2 flex items-center justify-between gap-2 text-[12px] font-semibold text-slate-700 dark:text-slate-200">
          <span>Google Services 配置 <span className="font-normal text-slate-400">（可选 · 整批共用）</span></span>
          <button type="button" className="ui-btn h-[28px] px-2.5" disabled={running || retrying}
            onClick={() => { setGoogleServicesSource(''); setGoogleServicesOutput(''); setGoogleServicesExtra('') }}>
            清空配置
          </button>
        </div>
        <div className="grid grid-cols-1 gap-2 lg:grid-cols-2">
          <div className="flex min-w-0 gap-1.5">
            <input className="ui-input h-[34px] min-w-0 flex-1 py-1" placeholder="选择 google-services.json" value={googleServicesSource}
              onChange={(e) => setGoogleServicesSource(e.target.value)} />
            <button className="ui-btn h-[34px] shrink-0 px-3" onClick={async () => {
              const result = await callApi<{path: string}>('pick_file', '', 'json')
              if (result.path) setGoogleServicesSource(result.path)
            }}>选择文件</button>
          </div>
          <div className="flex min-w-0 gap-1.5">
            <input className="ui-input h-[34px] min-w-0 flex-1 py-1" placeholder="同步输出目录" value={googleServicesOutput}
              onChange={(e) => setGoogleServicesOutput(e.target.value)} />
            <button className="ui-btn h-[34px] shrink-0 px-3" onClick={() => pickDir(googleServicesOutput, setGoogleServicesOutput)}>浏览</button>
          </div>
          <div className="flex min-w-0 gap-1.5 lg:col-span-2">
            <input className="ui-input h-[34px] min-w-0 flex-1 py-1" placeholder="选择附加文件（可选，复制到输出目录的工程文件夹）"
              value={googleServicesExtra} onChange={(e) => setGoogleServicesExtra(e.target.value)} />
            <button className="ui-btn h-[34px] shrink-0 px-3" onClick={async () => {
              const result = await callApi<{path: string}>('pick_file', '', 'file')
              if (result.path) setGoogleServicesExtra(result.path)
            }}>选择文件</button>
          </div>
        </div>
      </div>

      {/* 3. 中部双栏：录入 + 队列 */}
      <div className="grid min-h-[360px] flex-1 grid-cols-12 gap-3.5">
        {/* 左栏：录入 */}
        <div className="ui-card col-span-5 flex min-h-0 flex-col p-4">
          <div className="mb-3 flex shrink-0 items-center justify-between">
            <div className="text-[13.5px] font-bold text-slate-900 dark:text-white">添加工程</div>
            <div className="flex items-center gap-2">
              <button
                type="button"
                disabled={running || (inputMode === 'single' ? !hasSingleInput : !pasteText)}
                onClick={() => {
                  if (inputMode === 'single') {
                    resetSingleForm()
                    notify('info', '已清空单条输入表单')
                  } else {
                    setPasteText('')
                    notify('info', '已清空批量粘贴框')
                  }
                }}
                className="ui-btn h-7 px-2.5 text-[11.5px]"
                title="清空当前录入区的所有输入项（保留共用目录与执行队列）"
              >
                <Trash2 className="h-3 w-3" />
                一键清空
              </button>
              <div className="flex rounded-xl border border-slate-200/80 bg-slate-100/90 p-0.5 dark:border-white/[0.08] dark:bg-white/[0.05]">
                {(['paste', 'single'] as const).map((m) => (
                  <button
                    key={m}
                    onClick={() => setInputMode(m)}
                    className={`rounded-lg px-3 py-1 text-[12px] font-semibold transition-all ${
                      inputMode === m
                        ? 'bg-white text-blue-600 shadow-sm dark:bg-[#1a2235] dark:text-blue-400'
                        : 'text-slate-500 hover:text-slate-800 dark:text-slate-400 dark:hover:text-slate-200'
                    }`}
                  >
                    {m === 'paste' ? '批量粘贴' : '单条添加'}
                  </button>
                ))}
              </div>
            </div>
          </div>

          {inputMode === 'paste' ? (
            <div className="flex min-h-0 flex-1 flex-col gap-2.5">
              <p className="shrink-0 text-[11.5px] leading-relaxed text-slate-500 dark:text-slate-400">
                支持从 Excel 直接粘贴（Tab / <code className="rounded bg-slate-100 px-1 dark:bg-white/10">|</code> / 逗号分隔）：
                <span className="ml-1 font-medium text-slate-700 dark:text-slate-300">项目名 | 包名 | 中文名 | TopOn AppID | AppKey | 激励广告位 | 图标(可选)</span>
              </p>
              <textarea
                value={pasteText}
                onChange={(e) => setPasteText(e.target.value)}
                placeholder={BATCH_SAMPLE}
                spellCheck={false}
                className="ui-input min-h-0 flex-1 resize-none font-mono text-[12px] leading-relaxed"
              />
              <div className="flex shrink-0 items-center gap-2">
                <button onClick={() => handleParse(false)} disabled={running} className="ui-btn-primary">
                  <Plus className="h-3.5 w-3.5" />
                  解析并加入队列
                </button>
                <button onClick={() => handleParse(true)} disabled={running} className="ui-btn">
                  替换队列
                </button>
                <div className="flex-1" />
                <button onClick={() => setPasteText(BATCH_SAMPLE)} className="ui-btn-ghost">
                  示例
                </button>
              </div>
            </div>
          ) : (
            <div className="flex min-h-0 flex-1 flex-col gap-2 overflow-y-auto pr-0.5">
              <div className="grid grid-cols-2 gap-2">
                <div>
                  <label className="mb-0.5 block text-[11px] font-semibold text-slate-600 dark:text-slate-300">
                    项目名称 <span className="text-red-500">*</span>
                  </label>
                  <ClearableInput value={sName} onChangeValue={setSName} placeholder="Sudoku Master" className="h-[31px] py-1 text-[12px]" />
                </div>
                <div>
                  <label className="mb-0.5 block text-[11px] font-semibold text-slate-600 dark:text-slate-300">
                    应用包名 <span className="text-red-500">*</span>
                  </label>
                  <ClearableInput value={sPkg} onChangeValue={setSPkg} placeholder="com.example.game" className="h-[31px] py-1 font-mono text-[11.5px]" />
                </div>
              </div>

              <div className="rounded-xl border border-blue-200/70 bg-blue-50/40 p-2.5 dark:border-blue-500/20 dark:bg-blue-500/5">
                <div className="mb-1.5 flex items-center justify-between">
                  <span className="inline-flex items-center gap-1 text-[11px] font-bold text-blue-700 dark:text-blue-300">
                    <Megaphone className="h-3 w-3" />
                    TopOn 广告参数（必填）
                  </span>
                  <button
                    type="button"
                    onClick={() =>
                      handlePasteRecognizeTopon(
                        null,
                        (id, key, pid, pkg) => {
                          if (pkg) setSPkg(pkg)
                          if (id) setSToponAppId(id)
                          if (key) setSToponAppKey(key)
                          if (pid) setSRewardPid(pid)
                        },
                        true,
                      )
                    }
                    className="inline-flex items-center gap-1 rounded-md border border-blue-200 bg-white px-2 py-0.5 text-[10.5px] font-semibold text-blue-600 transition hover:bg-blue-50 dark:border-blue-400/30 dark:bg-white/[0.06] dark:text-blue-300"
                    title="从剪贴板自动提取应用包名、TopOn AppID、AppKey 与激励广告位"
                  >
                    <ClipboardPaste className="h-3 w-3" />
                    粘贴识别
                  </button>
                </div>
                <div className="grid grid-cols-2 gap-1.5">
                  <ClearableInput value={sToponAppId} onChangeValue={setSToponAppId} placeholder="AppID * (h...)" className="h-[29px] py-0.5 font-mono text-[11.5px]" />
                  <ClearableInput value={sRewardPid} onChangeValue={setSRewardPid} placeholder="激励广告位 * (n...)" className="h-[29px] py-0.5 font-mono text-[11.5px]" />
                </div>
                <div className="mt-1.5">
                  <ClearableInput value={sToponAppKey} onChangeValue={setSToponAppKey} placeholder="AppKey * (a...)" className="h-[29px] py-0.5 font-mono text-[11.5px]" />
                </div>
              </div>

              <div className="grid grid-cols-[1fr_auto] items-end gap-2">
                <div>
                  <label className="mb-0.5 block text-[11px] font-semibold text-slate-600 dark:text-slate-300">
                    游戏中文名（可选）
                  </label>
                  <ClearableInput value={sCn} onChangeValue={setSCn} placeholder="例如：城市特工作战" className="h-[31px] py-1 text-[12px]" />
                </div>
                <div
                  className={`flex items-center gap-1.5 rounded-lg p-0.5 transition ${
                    iconDragOver ? 'bg-blue-50 ring-2 ring-blue-400/60 dark:bg-blue-500/10' : ''
                  }`}
                  onDragOver={(e) => {
                    e.preventDefault()
                    e.stopPropagation()
                    if (!running) setIconDragOver(true)
                  }}
                  onDragLeave={(e) => {
                    e.preventDefault()
                    e.stopPropagation()
                    setIconDragOver(false)
                  }}
                  onDrop={handleDropIcon}
                >
                  <button
                    type="button"
                    onClick={pickIcon}
                    className={`flex h-[31px] w-[31px] shrink-0 items-center justify-center overflow-hidden rounded-lg border border-dashed bg-slate-50 transition hover:border-blue-400 dark:bg-white/[0.03] ${
                      iconDragOver ? 'border-blue-500' : 'border-slate-300 dark:border-white/15'
                    }`}
                    title={sIcon || '点击选择或直接拖拽图标文件至此（默认自动匹配）'}
                  >
                    {sIconPreview ? (
                      <img src={sIconPreview} alt="" className="h-full w-full object-cover" />
                    ) : (
                      <Upload className="h-3.5 w-3.5 text-slate-400" />
                    )}
                  </button>
                  <button type="button" onClick={pickIcon} className="ui-btn h-[31px] px-2.5 text-[11.5px]" title="点击选择或拖入图标文件">
                    图标
                  </button>
                </div>
              </div>

              <div className="flex-1" />
              <button onClick={handleAddSingle} disabled={running} className="ui-btn-primary h-[34px] w-full">
                <Plus className="h-4 w-4" />
                加入执行队列
              </button>
            </div>
          )}
        </div>

        {/* 右栏：执行队列 */}
        <div className="ui-card col-span-7 flex min-h-0 flex-col p-4">
          <div className="mb-3 flex shrink-0 items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <span className="text-[13.5px] font-bold text-slate-900 dark:text-white">执行队列</span>
              <Badge variant="neutral">串行排队 · 容错继续</Badge>
            </div>
            <div className="flex items-center gap-2">
              {running ? (
                <button onClick={handleStopBatch} disabled={stopping} className="ui-btn-danger">
                  <Square className="h-3.5 w-3.5 fill-current" />
                  {stopping ? '正在停止…' : '停止剩余'}
                </button>
              ) : (
                <>
                  <button onClick={handleClearQueue} disabled={!items.length} className="ui-btn-danger">
                    <Trash2 className="h-3.5 w-3.5" />
                    清空
                  </button>
                  <button onClick={handleRetryFailures}
                    disabled={retrying || !items.some((item) => item.status === 'error' && item.enabled)}
                    className="ui-btn" title="重新校验并执行已勾选的失败工程">
                    <RotateCcw className="h-3.5 w-3.5" />
                    {retrying ? '正在校验…' : '重试失败项'}
                  </button>
                  <button onClick={handleStartBatch} disabled={!metrics.ready} className="ui-btn-primary">
                    <Play className="h-3.5 w-3.5 fill-current" />
                    开始批量创建 ({metrics.ready})
                  </button>
                </>
              )}
            </div>
          </div>

          {(running || overallMsg) && (
            <div className="ui-subcard mb-2.5 shrink-0 px-3.5 py-2.5">
              <div className="mb-1.5 flex items-center justify-between text-[12px]">
                <span className="font-semibold text-blue-600 dark:text-blue-400">{overallMsg}</span>
                <span className="font-mono font-semibold text-slate-500 tabular-nums dark:text-slate-400">{overallPct}%</span>
              </div>
              <div className="h-1.5 w-full overflow-hidden rounded-full bg-slate-200 dark:bg-white/10">
                <div
                  className="h-full rounded-full bg-gradient-to-r from-blue-500 to-indigo-500 transition-all duration-300"
                  style={{ width: `${overallPct}%` }}
                />
              </div>
            </div>
          )}

          <div className="min-h-0 flex-1 space-y-2 overflow-y-auto pr-1">
            {!items.length ? (
              <div className="flex h-full flex-col items-center justify-center rounded-xl border border-dashed border-slate-200 py-10 text-center dark:border-white/[0.08]">
                <div className="mb-3 flex h-12 w-12 items-center justify-center rounded-2xl bg-blue-50 text-blue-500 dark:bg-blue-500/15 dark:text-blue-400">
                  <Sparkles className="h-5 w-5" />
                </div>
                <div className="text-[13.5px] font-semibold text-slate-700 dark:text-slate-200">队列暂无工程</div>
                <div className="mt-1 text-[12px] text-slate-400 dark:text-slate-500">
                  在左侧粘贴多行工程列表，或切换到「单条添加」逐个加入
                </div>
              </div>
            ) : (
              items.map((it) => (
                <BatchQueueRow
                  key={it.uid}
                  item={it}
                  isSelected={it.uid === selectedUid}
                  running={running}
                  onSelect={handleSelectRow}
                  onToggle={handleToggle}
                  onRemove={handleRemove}
                  onViewLog={handleViewRowLog}
                  onOpenDir={handleOpenRowDir}
                  onOpenStudio={handleOpenRowStudio}
                  onCopyName={handleCopyRowName}
                  onEditAd={handleOpenAdModal}
                />
              ))
            )}
          </div>
        </div>
      </div>

      {/* 4. 底部日志面板 */}
      <div className="ui-card flex h-[205px] shrink-0 flex-col p-3.5">
        <div className="mb-2 flex shrink-0 items-center justify-between border-b border-slate-100 pb-2 dark:border-white/[0.06]">
          <div className="flex items-center gap-1">
            {[
              { id: 'summary' as const, label: '汇总报告', icon: <FileText className="h-3.5 w-3.5" /> },
              { id: 'item' as const, label: '工程执行日志', icon: <Terminal className="h-3.5 w-3.5" /> },
              { id: 'gradle' as const, label: 'Gradle 日志', icon: <Terminal className="h-3.5 w-3.5" /> },
            ].map((t) => (
              <button
                key={t.id}
                onClick={() => setLogTab(t.id)}
                className={`inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1 text-[12px] font-semibold transition ${
                  logTab === t.id
                    ? 'bg-blue-50 text-blue-600 dark:bg-blue-500/15 dark:text-blue-400'
                    : 'text-slate-500 hover:bg-slate-100 dark:text-slate-400 dark:hover:bg-white/[0.05]'
                }`}
              >
                {t.icon}
                {t.label}
              </button>
            ))}
            {selectedItem && logTab !== 'summary' && (
              <span className="ml-2 text-[11.5px] text-slate-400 dark:text-slate-500">
                {selectedItem.game_name} ({selectedItem.game_package})
              </span>
            )}
          </div>
          <button
            onClick={async () => {
              if (!activeLogText) return
              await copyText(activeLogText)
              notify('success', '已复制当前日志到剪贴板')
            }}
            className="ui-btn-ghost py-1 text-[11.5px]"
          >
            <Copy className="h-3.5 w-3.5" />
            复制日志
          </button>
        </div>
        <div className="min-h-0 flex-1">
          <CodeViewer
            value={activeLogText}
            placeholder={logTab === 'summary' ? '执行批量创建后这里将显示汇总报告…' : '点击队列中的任意工程查看对应日志…'}
          />
        </div>
      </div>
      </>
      )}

      <AdParamsModal
        open={Boolean(adModalUid)}
        pkg={mPkg}
        appId={mAppId}
        appKey={mAppKey}
        rewardPid={mRewardPid}
        pasteBox={mPasteBox}
        onPkgChange={setMPkg}
        onAppIdChange={setMAppId}
        onAppKeyChange={setMAppKey}
        onRewardPidChange={setMRewardPid}
        onPasteBoxChange={setMPasteBox}
        onRecognize={() =>
          handlePasteRecognizeTopon(
            mPasteBox.trim() ? mPasteBox : null,
            (id, key, pid, pkg) => {
              if (pkg) setMPkg(pkg)
              if (id) setMAppId(id)
              if (key) setMAppKey(key)
              if (pid) setMRewardPid(pid)
            },
            true,
          )
        }
        onClose={() => setAdModalUid(null)}
        onSave={handleSaveAdModal}
      />

      <PreflightSkipModal
        open={skipModalOpen}
        runnableCount={metrics.ready}
        invalidItems={items.filter((it) => !isTerminalStatus(it.status) && !it.valid)}
        onCancel={() => setSkipModalOpen(false)}
        onConfirm={() => executeBatch()}
      />
    </div>
  )
}

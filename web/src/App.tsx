import React, { useCallback, useEffect, useState } from 'react'
import {
  Sliders, Smartphone, Package, KeyRound, Rocket, GitBranch,
  Search, ShieldCheck, Sun, Moon, Copy, FolderOpen, FileEdit,
  PanelLeftClose, PanelLeftOpen,
} from 'lucide-react'
import { callApi } from './bridge'
import type { BootstrapData, NavId, ThemeMode, ToastItem } from './types'
import { ToastContainer, copyText } from './components/ui'
import { BatchGamePage } from './pages/BatchGamePage'
import { PrivacyUpdatePage } from './pages/PrivacyUpdatePage'
import { BatchParsePage } from './pages/BatchParsePage'
import { PackerPage } from './pages/PackerPage'
import { PipelinePage } from './pages/PipelinePage'
import { VersionBumpPage } from './pages/VersionBumpPage'
import { ProjectSearchPage } from './pages/ProjectSearchPage'
import { EnvCheckPage } from './pages/EnvCheckPage'

interface NavItem {
  id: NavId
  label: string
  title: string
  subtitle: string
  icon: React.ReactNode
}

const NAV_GROUPS: { label: string; items: NavItem[] }[] = [
  {
    label: '广告配置',
    items: [
      {
        id: 'ov',
        label: '海外 OV 广告配置',
        title: '海外 OV 广告配置',
        subtitle: '粘贴广告参数，同步输出广告配置 JSON 与打包机本地 JSON',
        icon: <Sliders className="h-4 w-4" />,
      },
      {
        id: 'mi',
        label: '小米 / 打包机配置',
        title: '小米 / 打包机参数配置',
        subtitle: '输出基础参数 JSON 与策略配置 JSON，支持在线编辑 strategy_template.json',
        icon: <Smartphone className="h-4 w-4" />,
      },
    ],
  },
  {
    label: '工程构建',
    items: [
      {
        id: 'batch_parse',
        label: '批量解析',
        title: '批量解析工程参数',
        subtitle: '逐条解析游戏参数，生成白包工程批量粘贴格式',
        icon: <FileEdit className="h-4 w-4" />,
      },
      {
        id: 'game',
        label: '创建白包工程',
        title: '创建白包工程',
        subtitle: '支持多行粘贴与单条加入队列，串行重构包名、生成签名、替换图标并执行 :app:renameClass',
        icon: <Rocket className="h-4 w-4" />,
      },
      {
        id: 'packer',
        label: '打包机模板',
        title: '打包机工程模板',
        subtitle: '读取 Android 工程包名，套用打包机模板并自动执行 :app:renameClass',
        icon: <Package className="h-4 w-4" />,
      },
      {
        id: 'google',
        label: '谷歌替换签名',
        title: '谷歌替换签名导出',
        subtitle: '静默调用 pepk.jar 导出 Play Encrypt Private Key ZIP 文件',
        icon: <KeyRound className="h-4 w-4" />,
      },
      {
        id: 'honor',
        label: '荣耀签名查询',
        title: '荣耀签名 SHA-256 指纹',
        subtitle: '输入应用包名，查询对应 JKS 文件的签名证书指纹',
        icon: <KeyRound className="h-4 w-4" />,
      },
      {
        id: 'privacy_update',
        label: '荣耀隐私协议更新',
        title: '荣耀隐私模板更新',
        subtitle: '拉取工程远程更新，同步隐私弹窗和协议链接',
        icon: <ShieldCheck className="h-4 w-4" />,
      },
      {
        id: 'version',
        label: '版本号升级',
        title: 'Android 版本号升级并提交 Git',
        subtitle: '自动匹配工程目录，递增 versionCode / versionName 并提交（可选推送远程）',
        icon: <GitBranch className="h-4 w-4" />,
      },
    ],
  },
  {
    label: '效率与自检',
    items: [
      {
        id: 'search',
        label: '项目搜索',
        title: '项目工程搜索',
        subtitle: '跨目录检索游戏名称、包名与目录名，一键 Android Studio 打开或复制路径',
        icon: <Search className="h-4 w-4" />,
      },
      {
        id: 'env',
        label: '环境自检',
        title: '构建环境自检',
        subtitle: '检查 JDK、Android SDK、Gradle、模板工程与资源目录就绪状态',
        icon: <ShieldCheck className="h-4 w-4" />,
      },
    ],
  },
]

const ALL_NAV = NAV_GROUPS.flatMap((g) => g.items)

export function App() {
  const [active, setActive] = useState<NavId>('game')
  // 按需懒挂载：首屏只渲染默认页，避免启动时触发项目扫描与环境自检
  const [visited, setVisited] = useState<Set<NavId>>(() => new Set(['game']))
  const [collapsed, setCollapsed] = useState<boolean>(() => {
    try {
      return window.localStorage.getItem('ovtools.sidebar_collapsed') === '1'
    } catch {
      return false
    }
  })
  const [theme, setTheme] = useState<ThemeMode>('light')
  const [boot, setBoot] = useState<BootstrapData | null>(null)
  const [toasts, setToasts] = useState<ToastItem[]>([])
  const [ctxMenu, setCtxMenu] = useState<{ x: number; y: number; which: 'pro' | 'mi' } | null>(null)

  const navigate = useCallback((id: NavId) => {
    setActive(id)
    setVisited((prev) => {
      if (prev.has(id)) return prev
      const next = new Set(prev)
      next.add(id)
      return next
    })
  }, [])

  const notify = useCallback((kind: ToastItem['kind'], message: string) => {
    const id = `${Date.now()}_${Math.random().toString(36).slice(2, 6)}`
    setToasts((prev) => [...prev.slice(-3), { id, kind, message }])
    window.setTimeout(() => {
      setToasts((prev) => prev.filter((t) => t.id !== id))
    }, 3200)
  }, [])

  useEffect(() => {
    callApi<BootstrapData>('get_bootstrap')
      .then((data) => {
        setBoot(data)
        const mode: ThemeMode = data.theme === 'dark' ? 'dark' : 'light'
        setTheme(mode)
        document.documentElement.classList.toggle('dark', mode === 'dark')
      })
      .catch((e) => {
        notify('error', `初始化失败: ${e.message}`)
      })
  }, [notify])

  useEffect(() => {
    const close = () => setCtxMenu(null)
    window.addEventListener('click', close)
    return () => window.removeEventListener('click', close)
  }, [])

  const toggleSidebar = () => {
    setCollapsed((prev) => {
      const next = !prev
      try {
        window.localStorage.setItem('ovtools.sidebar_collapsed', next ? '1' : '0')
      } catch {
        // ignore
      }
      return next
    })
  }

  const toggleTheme = async () => {
    const next: ThemeMode = theme === 'light' ? 'dark' : 'light'
    setTheme(next)
    document.documentElement.classList.toggle('dark', next === 'dark')
    try {
      await callApi('set_theme', next)
    } catch {
      // ignore
    }
  }

  const handleQuickCopy = async (which: 'pro' | 'mi') => {
    try {
      const res = await callApi<{ ok: boolean; content: string; path: string; error?: string }>(
        'quick_copy_read',
        which,
      )
      if (!res.ok) {
        notify('error', res.error || '读取失败')
        return
      }
      if (!res.content.trim()) {
        notify('warn', `${which.toUpperCase()} 快速拷贝文件为空，右键可打开编辑`)
        return
      }
      await copyText(res.content)
      notify('success', `已复制 ${which === 'mi' ? 'quick_copy_mi.txt' : 'quick_copy.txt'} 内容`)
    } catch (e: any) {
      notify('error', e.message || String(e))
    }
  }

  const currentNav = ALL_NAV.find((n) => n.id === active) || ALL_NAV[0]

  return (
    <div className="flex h-screen w-screen overflow-hidden bg-[#f4f6fa] text-slate-900 dark:bg-[#090d14] dark:text-slate-100">
      {/* 左侧导航栏（支持折叠） */}
      <aside
        className={`flex shrink-0 flex-col border-r border-slate-200/80 bg-white/95 backdrop-blur-md transition-[width] duration-200 ease-out dark:border-white/[0.07] dark:bg-[#0d121d]/95 ${
          collapsed ? 'w-[68px]' : 'w-[238px]'
        }`}
      >
        {/* 品牌 */}
        <div
          className={`flex items-center pb-3 pt-4 ${
            collapsed ? 'justify-center px-2' : 'justify-between px-4'
          }`}
        >
          <div className={`flex min-w-0 items-center ${collapsed ? 'justify-center' : 'gap-2.5'}`}>
            <img
              src="./app_icon.png"
              alt="OV Tools"
              className="h-9 w-9 shrink-0 rounded-xl shadow-md shadow-blue-500/20"
            />
            {!collapsed && (
              <div className="min-w-0">
                <div className="text-[14.5px] font-bold leading-tight tracking-tight text-slate-900 dark:text-white">
                  OV Tools
                </div>
                <div className="text-[10.5px] font-medium text-slate-400 dark:text-slate-500">
                  海外应用配置与构建台
                </div>
              </div>
            )}
          </div>
          {!collapsed && (
            <button
              type="button"
              onClick={toggleSidebar}
              title="折叠侧边栏"
              className="rounded-lg p-1.5 text-slate-400 transition hover:bg-slate-100 hover:text-slate-700 dark:text-slate-500 dark:hover:bg-white/[0.06] dark:hover:text-slate-200"
            >
              <PanelLeftClose className="h-4 w-4" />
            </button>
          )}
        </div>

        {collapsed && (
          <div className="flex justify-center pb-2">
            <button
              type="button"
              onClick={toggleSidebar}
              title="展开侧边栏"
              className="rounded-lg p-1.5 text-slate-400 transition hover:bg-slate-100 hover:text-slate-700 dark:text-slate-500 dark:hover:bg-white/[0.06] dark:hover:text-slate-200"
            >
              <PanelLeftOpen className="h-4 w-4" />
            </button>
          </div>
        )}

        {/* PRO / MI 快捷拷贝 */}
        <div className={collapsed ? 'flex flex-col gap-1.5 px-2.5 pb-3' : 'grid grid-cols-2 gap-1.5 px-3 pb-3'}>
          <button
            onClick={() => handleQuickCopy('pro')}
            onContextMenu={(e) => {
              e.preventDefault()
              setCtxMenu({ x: e.clientX, y: e.clientY, which: 'pro' })
            }}
            title="PRO 拷贝：左键复制 quick_copy.txt，右键编辑"
            className="flex items-center justify-center gap-1 rounded-lg border border-blue-200/80 bg-blue-50/80 py-1.5 text-[11px] font-bold text-blue-700 transition hover:bg-blue-100 dark:border-blue-500/30 dark:bg-blue-500/15 dark:text-blue-300 dark:hover:bg-blue-500/25"
          >
            {collapsed ? 'PRO' : (
              <>
                <Copy className="h-3 w-3" />
                PRO 拷贝
              </>
            )}
          </button>
          <button
            onClick={() => handleQuickCopy('mi')}
            onContextMenu={(e) => {
              e.preventDefault()
              setCtxMenu({ x: e.clientX, y: e.clientY, which: 'mi' })
            }}
            title="MI 拷贝：左键复制 quick_copy_mi.txt，右键编辑"
            className="flex items-center justify-center gap-1 rounded-lg border border-orange-200/80 bg-orange-50/80 py-1.5 text-[11px] font-bold text-orange-700 transition hover:bg-orange-100 dark:border-orange-500/30 dark:bg-orange-500/15 dark:text-orange-300 dark:hover:bg-orange-500/25"
          >
            {collapsed ? 'MI' : (
              <>
                <Copy className="h-3 w-3" />
                MI 拷贝
              </>
            )}
          </button>
        </div>

        <div className="mx-3 h-px bg-slate-100 dark:bg-white/[0.06]" />

        {/* 分组导航 */}
        <nav className={`min-h-0 flex-1 overflow-y-auto py-2 ${collapsed ? 'px-2' : 'px-2.5'}`}>
          {NAV_GROUPS.map((grp, grpIdx) => (
            <div key={grp.label} className={collapsed ? 'mb-2' : 'mb-3'}>
              {!collapsed ? (
                <div className="px-2.5 pb-1.5 pt-1 text-[10.5px] font-bold uppercase tracking-wider text-slate-400 dark:text-slate-500">
                  {grp.label}
                </div>
              ) : (
                grpIdx > 0 && <div className="mx-2 my-1.5 h-px bg-slate-100 dark:bg-white/[0.06]" />
              )}
              <div className="space-y-0.5">
                {grp.items.map((item) => {
                  const isActive = active === item.id
                  return (
                    <button
                      key={item.id}
                      onClick={() => navigate(item.id)}
                      title={collapsed ? item.label : undefined}
                      className={`flex w-full items-center rounded-xl text-[13px] transition-all duration-150 ${
                        collapsed ? 'justify-center px-0 py-2.5' : 'gap-2.5 px-3 py-2 text-left'
                      } ${
                        isActive
                          ? 'bg-blue-50 font-semibold text-blue-700 shadow-sm ring-1 ring-blue-200/70 dark:bg-blue-500/15 dark:text-blue-300 dark:ring-blue-400/25'
                          : 'font-medium text-slate-600 hover:bg-slate-100/80 hover:text-slate-900 dark:text-slate-400 dark:hover:bg-white/[0.05] dark:hover:text-slate-100'
                      }`}
                    >
                      <span className={isActive ? 'text-blue-600 dark:text-blue-400' : 'text-slate-400 dark:text-slate-500'}>
                        {item.icon}
                      </span>
                      {!collapsed && <span className="truncate">{item.label}</span>}
                    </button>
                  )
                })}
              </div>
            </div>
          ))}
        </nav>

        {/* 底部主题切换 */}
        <div className={`border-t border-slate-100 dark:border-white/[0.06] ${collapsed ? 'p-2' : 'p-3'}`}>
          <button
            onClick={toggleTheme}
            title={theme === 'dark' ? '切换浅色模式' : '切换深色模式'}
            className="flex w-full items-center justify-center gap-2 rounded-xl border border-slate-200/80 bg-slate-50 py-2 text-[12.5px] font-semibold text-slate-700 transition hover:bg-slate-100 dark:border-white/[0.08] dark:bg-white/[0.04] dark:text-slate-200 dark:hover:bg-white/[0.08]"
          >
            {theme === 'dark' ? (
              <>
                <Sun className="h-4 w-4 text-amber-400" />
                {!collapsed && '切换浅色模式'}
              </>
            ) : (
              <>
                <Moon className="h-4 w-4 text-slate-600" />
                {!collapsed && '切换深色模式'}
              </>
            )}
          </button>
        </div>
      </aside>

      {/* 右侧主区 */}
      <main className="flex min-w-0 flex-1 flex-col">
        <header className="flex shrink-0 items-center justify-between border-b border-slate-200/80 bg-white/80 px-6 py-3.5 backdrop-blur-md dark:border-white/[0.07] dark:bg-[#0d121d]/80">
          <div className="min-w-0">
            <h1 className="text-[17px] font-bold tracking-tight text-slate-900 dark:text-white">
              {currentNav.title}
            </h1>
            <p className="mt-0.5 truncate text-[12px] text-slate-500 dark:text-slate-400">
              {currentNav.subtitle}
            </p>
          </div>
          <div className="shrink-0 rounded-lg border border-slate-200/80 bg-slate-50 px-2.5 py-1 font-mono text-[11px] font-medium text-slate-500 dark:border-white/[0.08] dark:bg-white/[0.04] dark:text-slate-400">
            WebView2 · React
          </div>
        </header>

        <section className="min-h-0 flex-1 overflow-hidden p-4">
          <div className={active === 'game' ? 'h-full' : 'hidden'}>
            <BatchGamePage
              defaultAssetDir={boot?.defaults.game_asset_dir || ''}
              defaultIconDir={boot?.defaults.game_icon_dir || ''}
              defaultGitRemoteBase={boot?.defaults.git_remote_base || ''}
              outputDir={boot?.defaults.game_output_dir || ''}
              notify={notify}
            />
          </div>
          {visited.has('ov') && (
            <div className={active === 'ov' ? 'h-full' : 'hidden'}>
              <PipelinePage
                toolId="ov"
                convertLabel="转换 → 生成 JSON"
                resultLabel="转换结果"
                placeholder={boot?.placeholders.ov || ''}
                sample={boot?.samples.ov || ''}
                notify={notify}
              />
            </div>
          )}
          {visited.has('mi') && (
            <div className={active === 'mi' ? 'h-full' : 'hidden'}>
              <PipelinePage
                toolId="mi"
                convertLabel="转换 → 生成 JSON"
                resultLabel="转换结果"
                placeholder={boot?.placeholders.mi || ''}
                sample={boot?.samples.mi || ''}
                hasTemplateTab
                initialTemplate={boot?.strategy_template || ''}
                notify={notify}
              />
            </div>
          )}
          {visited.has('packer') && (
            <div className={active === 'packer' ? 'h-full' : 'hidden'}>
              <PackerPage
                placeholder={boot?.placeholders.packer || ''}
                notify={notify}
              />
            </div>
          )}
          {visited.has('google') && (
            <div className={active === 'google' ? 'h-full' : 'hidden'}>
              <PipelinePage
                toolId="google"
                convertLabel="导出签名 ZIP"
                resultLabel="导出日志"
                placeholder={boot?.placeholders.google || ''}
                sample={boot?.samples.google || ''}
                notify={notify}
              />
            </div>
          )}
          {visited.has('honor') && (
            <div className={active === 'honor' ? 'h-full' : 'hidden'}>
              <PipelinePage
                toolId="honor"
                convertLabel="查询 SHA-256 指纹"
                resultLabel="查询结果"
                placeholder="输入应用包名，例如 com.example.game"
                sample="com.example.game"
                notify={notify}
              />
            </div>
          )}
          {visited.has('batch_parse') && (
            <div className={active === 'batch_parse' ? 'h-full' : 'hidden'}>
              <BatchParsePage notify={notify} />
            </div>
          )}
          {visited.has('privacy_update') && (
            <div className={active === 'privacy_update' ? 'h-full' : 'hidden'}>
              <PrivacyUpdatePage notify={notify} />
            </div>
          )}
          {visited.has('version') && (
            <div className={active === 'version' ? 'h-full' : 'hidden'}>
              <VersionBumpPage
                defaultCommitMessage={boot?.defaults.commit_message || '版本号升级'}
                notify={notify}
              />
            </div>
          )}
          {visited.has('search') && (
            <div className={active === 'search' ? 'h-full' : 'hidden'}>
              <ProjectSearchPage notify={notify} />
            </div>
          )}
          {visited.has('env') && (
            <div className={active === 'env' ? 'h-full' : 'hidden'}>
              <EnvCheckPage notify={notify} />
            </div>
          )}
        </section>
      </main>

      {/* PRO / MI 右键菜单 */}
      {ctxMenu && (
        <div
          style={{ left: ctxMenu.x, top: ctxMenu.y }}
          className="fixed z-50 w-44 rounded-xl border border-slate-200 bg-white p-1 shadow-xl dark:border-white/10 dark:bg-[#161e2e]"
        >
          <button
            onClick={() => callApi('quick_copy_open', ctxMenu.which, false)}
            className="flex w-full items-center gap-2 rounded-lg px-2.5 py-1.5 text-[12px] text-slate-700 hover:bg-slate-100 dark:text-slate-200 dark:hover:bg-white/10"
          >
            <FileEdit className="h-3.5 w-3.5" />
            编辑快速拷贝文件
          </button>
          <button
            onClick={() => callApi('quick_copy_open', ctxMenu.which, true)}
            className="flex w-full items-center gap-2 rounded-lg px-2.5 py-1.5 text-[12px] text-slate-700 hover:bg-slate-100 dark:text-slate-200 dark:hover:bg-white/10"
          >
            <FolderOpen className="h-3.5 w-3.5" />
            打开所在目录
          </button>
        </div>
      )}

      <ToastContainer
        toasts={toasts}
        onDismiss={(id) => setToasts((prev) => prev.filter((t) => t.id !== id))}
      />
    </div>
  )
}

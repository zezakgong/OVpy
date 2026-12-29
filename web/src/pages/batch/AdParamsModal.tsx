import React from 'react'
import { ClipboardPaste, Megaphone, X } from 'lucide-react'
import { ClearableInput } from '../../components/ui'

interface AdParamsModalProps {
  open: boolean
  pkg: string
  appId: string
  appKey: string
  rewardPid: string
  pasteBox: string
  onPkgChange: (v: string) => void
  onAppIdChange: (v: string) => void
  onAppKeyChange: (v: string) => void
  onRewardPidChange: (v: string) => void
  onPasteBoxChange: (v: string) => void
  onRecognize: () => void
  onClose: () => void
  onSave: () => void
}

export function AdParamsModal({
  open,
  pkg,
  appId,
  appKey,
  rewardPid,
  pasteBox,
  onPkgChange,
  onAppIdChange,
  onAppKeyChange,
  onRewardPidChange,
  onPasteBoxChange,
  onRecognize,
  onClose,
  onSave,
}: AdParamsModalProps) {
  if (!open) return null
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4 backdrop-blur-sm">
      <div className="ui-card animate-fade-in w-full max-w-lg p-5">
        <div className="mb-3 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Megaphone className="h-4 w-4 text-blue-500" />
            <span className="text-[15px] font-bold text-slate-900 dark:text-white">
              编辑 TopOn 广告参数
            </span>
          </div>
          <button onClick={onClose} className="ui-btn-ghost p-1">
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="mb-3 rounded-xl border border-dashed border-slate-200 bg-slate-50/80 p-2.5 dark:border-white/10 dark:bg-white/[0.03]">
          <div className="mb-1.5 flex items-center justify-between">
            <span className="text-[11.5px] font-medium text-slate-500 dark:text-slate-400">
              可选：粘贴 TopOn 配置文案自动识别填入
            </span>
            <button type="button" onClick={onRecognize} className="ui-btn h-7 px-2.5 text-[11.5px]">
              <ClipboardPaste className="h-3 w-3" />
              {pasteBox.trim() ? '识别上方文本' : '从剪贴板识别'}
            </button>
          </div>
          <textarea
            value={pasteBox}
            onChange={(e) => onPasteBoxChange(e.target.value)}
            rows={3}
            placeholder={'包名：com.example.game\ntopon\n应用ID：hxxxx\nApp Key：axxxx\n外部激励\nID：nxxxx'}
            className="ui-input resize-none py-1.5 font-mono text-[11.5px]"
          />
        </div>

        <div className="space-y-2.5">
          <div>
            <label className="mb-1 block text-[12px] font-semibold text-slate-700 dark:text-slate-300">
              应用包名 <span className="text-red-500">*</span>
            </label>
            <ClearableInput value={pkg} onChangeValue={onPkgChange} placeholder="例如：com.example.game" className="h-[34px] font-mono text-[12.5px]" />
          </div>
          <div>
            <label className="mb-1 block text-[12px] font-semibold text-slate-700 dark:text-slate-300">
              TopOn AppID <span className="text-red-500">*</span> <span className="font-normal text-slate-400">(MyApp.java)</span>
            </label>
            <ClearableInput value={appId} onChangeValue={onAppIdChange} placeholder="例如：h1hoijkmoae676" className="h-[34px] font-mono text-[12.5px]" />
          </div>
          <div>
            <label className="mb-1 block text-[12px] font-semibold text-slate-700 dark:text-slate-300">
              TopOn AppKey <span className="text-red-500">*</span> <span className="font-normal text-slate-400">(MyApp.java)</span>
            </label>
            <ClearableInput value={appKey} onChangeValue={onAppKeyChange} placeholder="例如：ac82ab9e530d..." className="h-[34px] font-mono text-[12.5px]" />
          </div>
          <div>
            <label className="mb-1 block text-[12px] font-semibold text-slate-700 dark:text-slate-300">
              激励视频广告位 ID <span className="text-red-500">*</span> <span className="font-normal text-slate-400">(ReeardAd.java)</span>
            </label>
            <ClearableInput value={rewardPid} onChangeValue={onRewardPidChange} placeholder="例如：n1hrak1trqdq9s" className="h-[34px] font-mono text-[12.5px]" />
          </div>
        </div>

        <div className="mt-4 flex justify-end gap-2">
          <button onClick={onClose} className="ui-btn">取消</button>
          <button onClick={onSave} className="ui-btn-primary">保存并校验</button>
        </div>
      </div>
    </div>
  )
}

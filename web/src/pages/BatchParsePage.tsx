import React, { useState } from 'react'
import { callApi } from '../bridge'
import type { ToastItem } from '../types'
import { copyText } from '../components/ui'

export function BatchParsePage({ notify }: { notify: (kind: ToastItem['kind'], msg: string) => void }) {
  const [input, setInput] = useState('')
  const [output, setOutput] = useState('')
  const [working, setWorking] = useState(false)
  const convert = async () => {
    if (!input.trim() || working) return
    setWorking(true)
    try {
      const result = await callApi<{ok: boolean; line?: string; error?: string}>('parse_game_batch_text', input)
      if (!result.ok || !result.line) {
        notify('error', result.error || '解析失败')
        return
      }
      const line = result.line
      setOutput((previous) => previous ? previous.replace(/\s+$/, '') + '\n' + line : line)
      setInput('')
      notify('success', '已追加到右侧')
    } catch (error) {
      notify('error', String(error))
    } finally {
      setWorking(false)
    }
  }
  return (
    <div className="grid h-full min-h-0 grid-cols-1 gap-4 lg:grid-cols-2">
      <div className="ui-card flex min-h-[260px] flex-col gap-3 p-4">
        <div className="text-sm font-semibold">游戏参数</div>
        <textarea className="ui-input min-h-0 flex-1 resize-none font-mono text-xs leading-relaxed"
          value={input} disabled={working} onChange={(e) => setInput(e.target.value)}
          placeholder="第一行输入项目名称，后面粘贴包名、TopOn 应用 ID、App Key 和外部激励广告位。" />
        <button className="ui-btn-primary self-start" onClick={convert} disabled={working || !input.trim()}>
          {working ? '正在解析…' : '解析并追加'}
        </button>
      </div>
      <div className="ui-card flex min-h-[260px] flex-col gap-3 p-4">
        <div className="flex items-center justify-between gap-2">
          <div className="text-sm font-semibold">批量粘贴内容</div>
          <div className="flex gap-2">
            <button className="ui-btn" disabled={!output} onClick={async () => {
              const ok = await copyText(output)
              notify(ok ? 'success' : 'error', ok ? '已复制' : '复制失败')
            }}>复制</button>
            <button className="ui-btn" disabled={!output} onClick={() => setOutput('')}>清空</button>
          </div>
        </div>
        <textarea className="ui-input min-h-0 flex-1 resize-none font-mono text-xs leading-relaxed"
          value={output} onChange={(e) => setOutput(e.target.value)} placeholder="每次解析成功后，结果会追加到这里。" />
      </div>
    </div>
  )
}

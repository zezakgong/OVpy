import type { BridgeEvent } from './types'

type Listener = (ev: BridgeEvent) => void

const listeners = new Set<Listener>()

declare global {
  interface Window {
    pywebview?: {
      api: Record<string, (...args: any[]) => Promise<any>>
    }
    __ovBridgeEvent?: (ev: BridgeEvent) => void
  }
}

window.__ovBridgeEvent = (ev: BridgeEvent) => {
  listeners.forEach((fn) => {
    try {
      fn(ev)
    } catch {
      // ignore single listener error
    }
  })
}

export function subscribeBridge(listener: Listener): () => void {
  listeners.add(listener)
  return () => {
    listeners.delete(listener)
  }
}

export function waitForPywebview(timeoutMs = 5000): Promise<boolean> {
  if (window.pywebview?.api) return Promise.resolve(true)
  return new Promise((resolve) => {
    const start = Date.now()
    const timer = window.setInterval(() => {
      if (window.pywebview?.api) {
        window.clearInterval(timer)
        resolve(true)
      } else if (Date.now() - start > timeoutMs) {
        window.clearInterval(timer)
        resolve(false)
      }
    }, 30)
  })
}

export async function callApi<T = any>(method: string, ...args: any[]): Promise<T> {
  const ready = await waitForPywebview(4000)
  if (!ready || !window.pywebview?.api?.[method]) {
    throw new Error(`Python Bridge 未就绪或缺少方法: ${method}`)
  }
  return window.pywebview.api[method](...args)
}

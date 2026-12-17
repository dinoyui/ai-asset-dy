/**
 * 注入到业务系统页面的 MAIN world 桥接：前端 JS 通过 window.__AVM_DOUYIN_BRIDGE__
 * 请求扩展导出抖音登录态。扩展的隔离世界脚本负责实际调用 chrome.* API。
 */
(() => {
  const REQUEST = '__AVM_DOUYIN_REQUEST_STATE__'
  const RESULT = '__AVM_DOUYIN_STATE_RESULT__'
  let seq = 0

  window.__AVM_DOUYIN_BRIDGE__ = {
    ready: true,
    version: 1,
    getState(timeoutMs = 30000) {
      return new Promise((resolve, reject) => {
        const id = `avm-${Date.now()}-${++seq}`
        const timer = setTimeout(() => {
          cleanup()
          reject(new Error('扩展响应超时，请确认扩展已启用并刷新页面'))
        }, timeoutMs)

        const handler = (event) => {
          if (event.source !== window) return
          const detail = event.detail
          if (!detail || detail.__avm !== RESULT || detail.id !== id) return
          cleanup()
          if (detail.ok) resolve(detail.state)
          else reject(new Error(detail.error || '扩展导出登录态失败'))
        }

        const cleanup = () => {
          clearTimeout(timer)
          window.removeEventListener('message', handler)
        }

        window.addEventListener('message', handler)
        window.postMessage({ __avm: REQUEST, id }, window.location.origin)
      })
    }
  }

  window.dispatchEvent(new Event('avm-douyin-bridge-ready'))
})()

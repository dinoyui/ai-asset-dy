/**
 * 业务系统页面的隔离世界脚本：接收 MAIN world 桥接请求，调用扩展后台导出
 * 抖音 storageState，再通过 postMessage 回传页面脚本。
 */
window.addEventListener('message', async (event) => {
  if (event.source !== window) return
  const detail = event.detail
  if (!detail || detail.__avm !== '__AVM_DOUYIN_REQUEST_STATE__') return

  const id = detail.id
  try {
    const response = await chrome.runtime.sendMessage({ type: 'EXPORT_DOUYIN_STATE' })
    if (!response || !response.ok) {
      throw new Error((response && response.error) || '扩展未能导出登录态')
    }
    window.postMessage({
      __avm: '__AVM_DOUYIN_STATE_RESULT__',
      id,
      ok: true,
      state: response.state
    }, window.location.origin)
  } catch (error) {
    window.postMessage({
      __avm: '__AVM_DOUYIN_STATE_RESULT__',
      id,
      ok: false,
      error: String((error && error.message) || error || '扩展导出失败')
    }, window.location.origin)
  }
})

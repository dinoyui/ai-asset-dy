/**
 * 抖音页面内容脚本：扩展后台无法直接读取页面 localStorage，
 * 这里按当前抖音标签页的 origin 读取后回传，合并进 Playwright storageState。
 */
chrome.runtime.onMessage.addListener((message, _sender, sendResponse) => {
  if (!message || message.type !== 'READ_DOUYIN_LOCAL_STORAGE') return false
  try {
    const items = []
    for (let i = 0; i < localStorage.length; i += 1) {
      const name = localStorage.key(i)
      if (name) items.push({ name, value: localStorage.getItem(name) || '' })
    }
    sendResponse({ ok: true, origin: window.location.origin, localStorage: items })
  } catch (error) {
    sendResponse({ ok: false, error: String((error && error.message) || error) })
  }
  return false
})

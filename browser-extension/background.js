/** AI Video Assets 抖音登录助手后台：导出 cookies + localStorage 为 storageState。 */

function mapSameSite(value) {
  if (value === 'no_restriction' || value === 'none') return 'None'
  if (value === 'strict') return 'Strict'
  return 'Lax'
}

function cleanDomain(domain) {
  return String(domain || '').replace(/^\./, '').toLowerCase()
}

async function readDouyinCookies() {
  const groups = await Promise.all([
    chrome.cookies.getAll({ url: 'https://www.douyin.com/' }),
    chrome.cookies.getAll({ domain: '.douyin.com' })
  ])
  const seen = new Set()
  const result = []
  for (const cookie of [...(groups[0] || []), ...(groups[1] || [])]) {
    const domain = cleanDomain(cookie.domain)
    if (!/(^|\.)douyin\.com$/.test(domain)) continue
    const key = `${cookie.name}|${domain}|${cookie.path}`
    if (seen.has(key)) continue
    seen.add(key)
    result.push({
      name: cookie.name,
      value: cookie.value,
      domain,
      path: cookie.path || '/',
      expires: typeof cookie.expirationDate === 'number' ? cookie.expirationDate : -1,
      httpOnly: !!cookie.httpOnly,
      secure: cookie.secure !== false,
      sameSite: mapSameSite(cookie.sameSite)
    })
  }
  return result
}

async function readDouyinLocalStorage() {
  const tabs = await chrome.tabs.query({ url: ['*://*.douyin.com/*', '*://douyin.com/*'] })
  const origins = []
  const seen = new Set()
  for (const tab of tabs) {
    try {
      const response = await chrome.tabs.sendMessage(tab.id, { type: 'READ_DOUYIN_LOCAL_STORAGE' })
      if (!response || !response.ok || !response.origin || seen.has(response.origin)) continue
      seen.add(response.origin)
      origins.push({
        origin: response.origin,
        localStorage: Array.isArray(response.localStorage) ? response.localStorage : []
      })
    } catch (_) {
      /* 抖音标签页尚未注入内容脚本时跳过 */
    }
  }
  return origins
}

async function exportState() {
  const cookies = await readDouyinCookies()
  const session = cookies.some(
    (c) => /^(sessionid|sessionid_ss)$/.test(c.name) && c.value
  )
  if (!session) {
    throw new Error('当前浏览器未检测到抖音登录态，请先在新打开的抖音页面完成登录')
  }
  const origins = await readDouyinLocalStorage()
  return { cookies, origins }
}

chrome.runtime.onMessage.addListener((message, _sender, sendResponse) => {
  if (!message || message.type !== 'EXPORT_DOUYIN_STATE') return false
  exportState()
    .then((state) => sendResponse({ ok: true, state }))
    .catch((error) => sendResponse({
      ok: false,
      error: String((error && error.message) || error || '扩展导出失败')
    }))
  return true
})

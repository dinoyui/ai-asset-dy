/**
 * 抖音数据采集（浏览器通道）
 *
 * 复用 frontend/node_modules 里的 playwright，用持久化用户目录保存登录态。
 * 脚本通过 stdin 接收 JSON 参数，结果以最后一行 JSON 输出到 stdout。
 *
 * action:
 * - login    打开有头浏览器窗口供用户扫码 / 过人脸手机号（优先 Edge → Chrome → 内置 Chromium）
 * - detect-browser  仅探测系统可用浏览器，不启动窗口
 * - import-state  从浏览器扩展导出的 storageState 写入专属 profile 并校验登录态
 * - account  按抖音号 / 主页链接取账号资料
 * - videos   按主页链接 / sec_uid 取账号作品列表（播放数据）
 * - video    按作品链接取单条视频数据
 * - creator  从创作者中心取本人作品全集、真实可见性与完播率等创作者指标
 *
 * DOYIN_QR_MODE=1 时，登录流程会先输出一行 `__QR__{...}`（base64 图片），
 * 再输出最终的 JSON 结果；Python 端按行解析即可把二维码推给远程用户。
 */
import fs from 'node:fs'
import path from 'node:path'
import { createRequire } from 'node:module'

const require = createRequire(import.meta.url)
const profileDir = process.env.DOYIN_PROFILE_DIR || path.resolve('data/douyin_profile')
fs.mkdirSync(profileDir, { recursive: true })

const UA =
  'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 ' +
  '(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'

function out(obj) {
  process.stdout.write(JSON.stringify(obj) + '\n')
}

/** 浏览器扩展导出的 Cookie 转 Playwright addCookies 需要的格式，并过滤非抖音域 */
function normalizeImportedCookie(cookie) {
  if (!cookie || !cookie.name || cookie.value === undefined || cookie.value === null) return null
  const domain = String(cookie.domain || '').replace(/^\./, '').toLowerCase()
  if (!/(^|\.)douyin\.com$/.test(domain)) return null
  const rawSame = String(cookie.sameSite || '').toLowerCase()
  const sameMap = {
    no_restriction: 'None', none: 'None',
    lax: 'Lax', strict: 'Strict', unspecified: 'Lax',
  }
  return {
    name: String(cookie.name),
    value: String(cookie.value),
    domain,
    path: String(cookie.path || '/'),
    expires: typeof cookie.expires === 'number' ? cookie.expires : -1,
    httpOnly: !!cookie.httpOnly,
    secure: cookie.secure !== false,
    sameSite: sameMap[rawSame] || 'Lax',
  }
}

/** 远程扫码：把二维码图片作为独立事件行输出，不干扰最终 JSON 结果 */
function qrEvent(obj) {
  process.stdout.write('__QR__' + JSON.stringify(obj) + '\n')
}

/** 浏览器探测结果作为独立事件行输出，供前端展示"检测到 Edge"等提示 */
function browserEvent(obj) {
  process.stdout.write('__BROWSER__' + JSON.stringify(obj) + '\n')
}

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms))

/**
 * 探测系统可用的有头浏览器，优先级：Edge → Chrome → Chromium → Playwright 内置。
 * 按操作系统给出常见安装位置；找不到时回落到内置 Chromium。
 * 可用 AVM_BROWSER_PATH 指定自定义浏览器的可执行文件路径。
 */
function detectSystemBrowser() {
  const home = process.env.HOME || process.env.USERPROFILE || ''
  const candidates = process.platform === 'win32'
    ? {
        edge: [
          'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe',
          'C:\\Program Files\\Microsoft\\Edge\\Application\\msedge.exe',
        ],
        chrome: [
          'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',
          'C:\\Program Files (x86)\\Google\\Chrome\\Application\\chrome.exe',
          path.join(process.env.LOCALAPPDATA || '', 'Google', 'Chrome', 'Application', 'chrome.exe'),
        ],
      }
    : process.platform === 'darwin'
      ? {
          edge: [
            '/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge',
            path.join(home, 'Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge'),
          ],
          chrome: [
            '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
            path.join(home, 'Applications/Google Chrome.app/Contents/MacOS/Google Chrome'),
          ],
          chromium: [
            '/Applications/Chromium.app/Contents/MacOS/Chromium',
            path.join(home, 'Applications/Chromium.app/Contents/MacOS/Chromium'),
          ],
        }
      : {
          edge: ['/usr/bin/microsoft-edge', '/usr/bin/microsoft-edge-stable'],
          chrome: ['/usr/bin/google-chrome', '/usr/bin/google-chrome-stable', '/opt/google/chrome/chrome'],
          chromium: ['/usr/bin/chromium', '/usr/bin/chromium-browser', '/snap/bin/chromium'],
        }
  const names = { edge: 'Microsoft Edge', chrome: 'Google Chrome', chromium: 'Chromium' }

  const custom = (process.env.AVM_BROWSER_PATH || '').trim()
  if (custom && fs.existsSync(custom)) {
    return { id: 'custom', name: '自定义浏览器', executablePath: custom, builtin: false }
  }
  for (const [id, paths] of Object.entries(candidates)) {
    for (const exe of paths) {
      if (exe && fs.existsSync(exe)) {
        return { id, name: names[id] || id, executablePath: exe, builtin: false }
      }
    }
  }
  return { id: 'chromium', name: '内置 Chromium（Playwright）', executablePath: '', builtin: true }
}

/**
 * 抖音登录弹窗二维码的真实结构（线上实测）：
 *   <div id="douyin_login_comp_scan_code_qrcode">
 *     <img src="data:image/png;base64,...">   // 512x512 PNG 原图
 *   </div>
 * 直接读取 img.src 就能拿到高清原图，比整页截图清晰得多，也不需要截图等待。
 */
const QR_SELECTORS = [
  '#douyin_login_comp_scan_code_qrcode img',
  '[id*="qrcode"] img',
  '[class*="qrcode"] img',
  '[data-e2e*="qr"] img',
  'img[src^="data:image"]',
]

/** 登录弹窗容器：抓不到二维码时只截弹窗，不截整页 */
const LOGIN_PANEL_SELECTORS = [
  '#login-panel-new',
  '[id*="login-panel"]',
  '[class*="login-panel"]',
]

function stripDataUrl(src) {
  return String(src || '').replace(/^data:image\/[A-Za-z0-9.+-]+;base64,/, '')
}

/**
 * 一次性 evaluate 扫描所有 frame，直接拿到二维码图片数据。
 * 刻意不使用 locator.waitFor：抖音弹窗渲染慢，串行 waitFor 每个选择器要等满
 * 2.5 秒，10 个选择器就是 25 秒，这是之前「20 秒才出图」的根源。
 */
async function captureQrImage(page) {
  for (const frame of page.frames()) {
    let found = null
    try {
      found = await frame.evaluate((selectors) => {
        const seen = new Set()
        for (const sel of selectors) {
          for (const el of document.querySelectorAll(sel)) {
            if (seen.has(el)) continue
            seen.add(el)
            const r = el.getBoundingClientRect()
            // 过滤小图标和大背景图，只留二维码尺寸范围
            if (r.width < 60 || r.height < 60 || r.width > 600 || r.height > 600) continue
            const src = String(el.src || el.getAttribute('src') || '')
            if (!src) continue
            if (el.tagName === 'IMG' && /^data:image\//i.test(src)) {
              return { data: src, source: 'dataurl' }
            }
            if (el.tagName === 'IMG' && /^https?:\/\//i.test(src)) {
              return { data: src, source: 'url' }
            }
            if (el.tagName === 'CANVAS') {
              try {
                return { data: el.toDataURL('image/png'), source: 'dataurl' }
              } catch (_) { /* 换下一个元素 */ }
            }
          }
        }
        return null
      }, QR_SELECTORS)
    } catch (_) {
      continue
    }
    if (!found) continue

    // 远程图片：在浏览器里转成 data URL，避开 CORS 与后端二次下载
    if (found.source === 'url') {
      const dataUrl = await frame.evaluate(async (url) => {
        try {
          const resp = await fetch(url, { mode: 'cors' })
          const blob = await resp.blob()
          return await new Promise((resolve) => {
            const reader = new FileReader()
            reader.onload = () => resolve(String(reader.result || ''))
            reader.onerror = () => resolve('')
            reader.readAsDataURL(blob)
          })
        } catch (_) {
          return ''
        }
      }, found.data).catch(() => '')
      if (dataUrl) found.data = dataUrl
      else continue
    }
    return { data: stripDataUrl(found.data), kind: 'qr', source: found.source }
  }
  return null
}

/** 回退：只截登录弹窗（约 726x483），比整页截图的二维码占比高很多 */
async function captureLoginPanel(page) {
  for (const frame of page.frames()) {
    try {
      const info = await frame.evaluate((selectors) => {
        for (const sel of selectors) {
          const el = document.querySelector(sel)
          if (!el) continue
          const r = el.getBoundingClientRect()
          if (r.width >= 200 && r.height >= 150) return { selector: sel }
        }
        return null
      }, LOGIN_PANEL_SELECTORS)
      if (!info) continue
      const buffer = await frame.locator(info.selector).first().screenshot({ timeout: 5000 })
      if (buffer && buffer.length > 800) {
        return { data: buffer.toString('base64'), kind: 'page' }
      }
    } catch (_) { /* 换下一个 frame */ }
  }
  return null
}

/** 首页默认不展开登录框，点一下「登录」让二维码出现 */
async function tryOpenLoginModal(page) {
  for (const frame of page.frames()) {
    try {
      const clicked = await frame.evaluate((texts) => {
        const nodes = [...document.querySelectorAll('button,[role="button"],a')]
        for (const text of texts) {
          const el = nodes.find((n) => (n.innerText || '').trim() === text && n.getClientRects().length)
          if (el) {
            el.click()
            return true
          }
        }
        return false
      }, ['登录', '扫码登录', '立即登录', '登录/注册'])
      if (clicked) return true
    } catch (_) {
      /* 换下一个 frame */
    }
  }
  return false
}

function readStdin() {
  return new Promise((resolve) => {
    let buf = ''
    process.stdin.setEncoding('utf8')
    process.stdin.on('data', (d) => (buf += d))
    process.stdin.on('end', () => resolve(buf))
  })
}

function loadChromium() {
  const candidates = [
    'playwright',
    'playwright-core',
    path.join(process.env.NODE_PATH || '', 'playwright'),
  ]
  for (const name of candidates) {
    try {
      return require(name).chromium
    } catch (_) {
      /* 继续尝试下一个 */
    }
  }
  throw new Error('未找到 playwright，请先在 frontend 目录执行 npm install')
}

/** 验证码中间页识别：抖音风控会替换页面为 __vc_is_render__ 中间页 */
async function isCaptcha(page) {
  try {
    const title = await page.title()
    if (/验证码|安全验证|captcha/i.test(title)) return true
    return await page.evaluate(() => {
      if (window.__vc_is_render__) return true
      const body = (document.body && document.body.innerText) || ''
      return /请完成验证|滑动验证|安全验证/.test(body.slice(0, 500))
    })
  } catch (_) {
    return false
  }
}

function captchaResult(hint) {
  return {
    ok: false,
    need_login: true,
    message: '抖音触发了安全验证（验证码中间页），自动采集已暂停',
    manual_hint: hint || '请在「我的账号」页点击「抖音验证」，在弹出的浏览器中完成验证后重试',
  }
}

/** 从页面里捞出内嵌 JSON */
function extractJson(page) {
  return page.evaluate(() => {
    const keys = [
      '__UNIVERSAL_DATA_FOR_REHYDRATION__',
      'RENDER_DATA',
      '_ROUTER_DATA',
      '__INITIAL_STATE__',
    ]
    for (const key of keys) {
      const raw = window[key]
      if (!raw) continue
      try {
        if (typeof raw === 'string') return JSON.parse(decodeURIComponent(raw))
        return raw
      } catch (_) {
        /* 换下一个 key */
      }
    }
    return null
  })
}

/** 递归收集所有用户节点（搜索接口 / 内嵌 JSON 通用） */
function collectUsers(node, outList, depth = 0) {
  if (!node || depth > 8 || outList.length > 40) return
  if (Array.isArray(node)) {
    for (const item of node) collectUsers(item, outList, depth + 1)
    return
  }
  if (typeof node !== 'object') return
  if (node.nickname && (node.unique_id || node.short_id || node.sec_uid)) outList.push(node)
  if (node.user && node.user.nickname) outList.push(node.user)
  for (const key of Object.keys(node)) {
    if (key === 'user') continue
    collectUsers(node[key], outList, depth + 1)
  }
}

function findAweme(node, depth = 0) {
  if (!node || depth > 8) return null
  if (Array.isArray(node)) {
    for (const item of node) {
      const hit = findAweme(item, depth + 1)
      if (hit) return hit
    }
    return null
  }
  if (typeof node !== 'object') return null
  if (node.statistics && (node.desc !== undefined || node.author)) return node
  if (node.aweme_id && node.statistics) return node
  for (const key of Object.keys(node)) {
    const hit = findAweme(node[key], depth + 1)
    if (hit) return hit
  }
  return null
}

function parseCount(v) {
  if (v === null || v === undefined) return 0
  if (typeof v === 'number') return Math.trunc(v)
  const s = String(v).trim()
  if (!s) return 0
  if (/^\d+$/.test(s)) return Number(s)
  const wan = s.match(/([\d.]+)\s*万/)
  if (wan) return Math.round(parseFloat(wan[1]) * 10000)
  const yi = s.match(/([\d.]+)\s*亿/)
  if (yi) return Math.round(parseFloat(yi[1]) * 100000000)
  const n = s.match(/[\d.]+/)
  return n ? Math.round(parseFloat(n[0])) : 0
}

/**
 * 抖音主页滚动容器不是 document.body，单纯 page.mouse.wheel 只能触发第一页。
 * 找到页面上最大可滚动容器并滚到底，同时兼容 wheel，触发后续作品分页请求。
 */
async function scrollVideoFeed(page) {
  await page.evaluate(() => {
    const candidates = []
    for (const el of document.querySelectorAll('*')) {
      const sh = el.scrollHeight || 0
      const ch = el.clientHeight || 0
      if (sh > ch + 50 && ch > 200) candidates.push({ el, size: sh - ch })
    }
    candidates.sort((a, b) => b.size - a.size)
    if (candidates[0]) candidates[0].el.scrollTop = candidates[0].el.scrollHeight
    if (document.scrollingElement) document.scrollingElement.scrollTop = document.scrollingElement.scrollHeight
  }).catch(() => {})
  await page.mouse.wheel(0, 2200).catch(() => {})
}

function normalizeUser(user, homeUrl) {
  const avatar =
    (user.avatar_larger && user.avatar_larger.url_list && user.avatar_larger.url_list[0]) ||
    (user.avatar_thumb && user.avatar_thumb.url_list && user.avatar_thumb.url_list[0]) ||
    ''
  return {
    name: user.nickname || '',
    avatar,
    douyin_uid: user.unique_id || user.short_id || '',
    sec_uid: user.sec_uid || '',
    followers_count: parseCount(user.follower_count ?? user.mplatform_followers_count),
    likes_count: parseCount(user.total_favorited ?? user.mplatform_favoriting),
    video_count: parseCount(user.aweme_count ?? user.mplatform_video_count),
    home_url: user.home_url || homeUrl || '',
  }
}

function normalizeAweme(a) {
  const stat = a.statistics || {}
  const cover =
    (a.video && a.video.cover && a.video.cover.url_list && a.video.cover.url_list[0]) ||
    (a.video && a.video.origin_cover && a.video.origin_cover.url_list && a.video.origin_cover.url_list[0]) ||
    ''
  return {
    video_id: String(a.aweme_id || ''),
    title: String(a.desc || '').replace(/\s*#\S+/g, '').trim(),
    tags: (String(a.desc || '').match(/#([^\s#]+)/g) || []).map((t) => t.slice(1)),
    cover,
    author: (a.author && a.author.nickname) || '',
    author_id: (a.author && (a.author.unique_id || a.author.short_id)) || '',
    plays: parseCount(stat.play_count ?? stat.playCount),
    likes: parseCount(stat.digg_count ?? stat.diggCount),
    comments: parseCount(stat.comment_count ?? stat.commentCount),
    shares: parseCount(stat.share_count ?? stat.shareCount),
    collects: parseCount(stat.collect_count ?? stat.collectCount),
    create_time: a.create_time || 0,
    // 时长：抖音详情以毫秒给出（video.duration / duration），统一换算成秒
    duration: (() => {
      const ms = Number((a.video && a.video.duration) || a.duration || 0) || 0
      return ms > 0 ? Math.round((ms / 1000) * 10) / 10 : 0
    })(),
  }
}

function fail(message, hint, needLogin = false) {
  out({ ok: false, need_login: needLogin, message, manual_hint: hint || '可改用手工录入' })
}

/** 扫码完成后读取当前登录账号资料（尽力而为，取不到不影响登录态保存） */
async function readSelfUser(page) {
  let selfUser = null
  const onResponse = async (resp) => {
    if (!/\/aweme\/v1\/web\/(user\/profile\/self|im\/user\/info)/.test(resp.url())) return
    try {
      const json = await resp.json()
      const user = json && (json.user || (json.data && json.data.user))
      if (user && user.nickname) selfUser = user
    } catch (_) {
      /* 忽略非 JSON 响应 */
    }
  }
  page.on('response', onResponse)
  try {
    await page.goto('https://www.douyin.com/', { waitUntil: 'domcontentloaded', timeout: 30000 })
    for (let i = 0; i < 12 && !selfUser; i++) await page.waitForTimeout(500)
    if (!selfUser) {
      const embedded = await extractJson(page)
      const users = []
      collectUsers(embedded, users)
      selfUser = users.find((u) => u.nickname && (u.sec_uid || u.follower_count !== undefined)) || null
    }
    if (!selfUser) {
      const domName = await page.evaluate(() => {
        const el = document.querySelector('[data-e2e="user-name"], [class*="user-name"]')
        return el ? (el.innerText || el.textContent || '').trim() : ''
      })
      if (domName) selfUser = { nickname: domName.slice(0, 60) }
    }
  } catch (_) {
    /* 读取失败时仍保留已保存的登录态 */
  } finally {
    page.off('response', onResponse)
  }
  return selfUser ? normalizeUser(selfUser, 'https://www.douyin.com/') : null
}

async function main() {
  const action = process.argv[2] || 'video'
  let payload = {}
  try {
    payload = JSON.parse((await readStdin()) || '{}')
  } catch (_) {
    /* 空参数 */
  }

  const chromium = loadChromium()
  const headless = process.env.DOYIN_HEADLESS === '1'

  // 仅探测系统浏览器，不启动任何浏览器进程（前端弹窗初始化时调用，秒回）
  if (action === 'detect-browser') {
    const choice = detectSystemBrowser()
    browserEvent({ ok: true, browser: choice.id, name: choice.name, builtin: choice.builtin })
    out({ ok: true, data: choice })
    return
  }

  // 登录场景（有头）优先探测系统 Edge/Chrome，用户看得见窗口且能过人脸/手机号；
  // 采集/校验等无头场景仍用内置 Chromium，保证稳定。探测结果通过事件回报前端。
  const browserChoice = !headless
    ? detectSystemBrowser()
    : { id: 'chromium', name: '内置 Chromium（Playwright）', executablePath: '', builtin: true }
  const launchOptions = {
    headless,
    viewport: { width: 1440, height: 900 },
    userAgent: UA,
    locale: 'zh-CN',
    args: ['--disable-blink-features=AutomationControlled'],
  }
  if (browserChoice.executablePath) launchOptions.executablePath = browserChoice.executablePath
  browserEvent({ ok: true, browser: browserChoice.id, name: browserChoice.name, builtin: browserChoice.builtin })

  let context
  try {
    context = await chromium.launchPersistentContext(profileDir, launchOptions)
  } catch (e) {
    // 系统 Edge/Chrome 启动失败（版本不兼容/被占用）时自动回退内置 Chromium
    if (!browserChoice.builtin) {
      delete launchOptions.executablePath
      browserEvent({ ok: true, browser: 'chromium', name: '内置 Chromium（回退）', builtin: true, fallback: String(e.message || e).slice(0, 120) })
      context = await chromium.launchPersistentContext(profileDir, launchOptions)
    } else {
      throw e
    }
  }
  const page = context.pages()[0] || (await context.newPage())

  // 监听关键 XHR：详情 / 搜索用户 / 用户主页资料 / 用户作品列表
  const live = { detail: null, users: [], profile: null, posts: [], postHasMore: true, postPages: 0 }
  page.on('response', async (resp) => {
    try {
      const url = resp.url()
      let json = null
      if (/\/aweme\/v1\/web\/aweme\/detail/.test(url)) {
        json = await resp.json()
        if (json && json.aweme_detail) live.detail = json.aweme_detail
      } else if (/\/aweme\/v1\/web\/(general\/search|discover\/search|user\/search)/.test(url)) {
        json = await resp.json()
        const arr = (json && json.data) || []
        collectUsers(arr, live.users)
      } else if (/\/aweme\/v1\/web\/user\/profile\/other/.test(url)) {
        json = await resp.json()
        if (json && json.user) live.profile = json.user
      } else if (/\/aweme\/v1\/web\/aweme\/post/.test(url)) {
        json = await resp.json()
        live.postPages += 1
        // has_more=0 表示抖音已返回全部公开作品，继续滚动没有意义。
        live.postHasMore = json && json.has_more !== undefined ? !!json.has_more : true
        const list = (json && json.aweme_list) || []
        for (const a of list) {
          if (a && a.aweme_id && !live.posts.some((x) => x.aweme_id === a.aweme_id)) live.posts.push(a)
        }
      }
    } catch (_) {
      /* 忽略非 JSON 或已失效响应 */
    }
  })

  try {
    // check：仅用已保存的历史登录态静默校验，不抓二维码、不截图。
    // 用于点击「离线」时先尝试恢复：有 sessionid 即视为在线，并顺带读回账号资料。
    if (action === 'check') {
      await page.goto(payload.url || 'https://www.douyin.com/', { waitUntil: 'domcontentloaded', timeout: 45000 })
      const cookies = await context.cookies()
      const logged = cookies.some((c) => /^(sessionid|sessionid_ss)$/.test(c.name) && c.value)
      if (!logged) {
        out({ ok: false, need_login: true, message: '历史登录态已失效，需要重新扫码' })
        return
      }
      let self = null
      try {
        self = await readSelfUser(page)
      } catch (_) { /* 读不到资料不影响登录态判定 */ }
      out({
        ok: true,
        data: {
          logged_in: true,
          name: (self && self.name) || '',
          douyin_uid: (self && self.douyin_uid) || '',
          sec_uid: (self && self.sec_uid) || '',
          avatar: (self && self.avatar) || '',
          followers_count: (self && self.followers_count) || 0,
          likes_count: (self && self.likes_count) || 0,
          video_count: (self && self.video_count) || 0,
          message: '历史登录态有效',
        },
      })
      return
    }

    // import-state：用户在自己的浏览器完成扫码/人脸/手机号验证后，
    // 由扩展导出 storageState，这里写入同一个持久化 profile 并校验登录态。
    if (action === 'import-state') {
      const state = payload.state || {}
      const cookies = Array.isArray(state.cookies)
        ? state.cookies.map(normalizeImportedCookie).filter(Boolean)
        : []
      const hasSession = cookies.some(
        (c) => /^(sessionid|sessionid_ss)$/.test(c.name) && c.value
      )
      if (!hasSession) {
        out({ ok: false, need_login: true, message: '导出的登录态未包含抖音会话 Cookie，请确认已在抖音页面完成登录' })
        return
      }
      await context.addCookies(cookies)

      const origins = Array.isArray(state.origins) ? state.origins : []
      for (const item of origins) {
        const origin = String((item && item.origin) || '').trim()
        if (!/^https:\/\/([A-Za-z0-9-]+\.)*douyin\.com$/i.test(origin)) continue
        const entries = Array.isArray(item.localStorage) ? item.localStorage : []
        try {
          await page.goto(origin + '/', { waitUntil: 'domcontentloaded', timeout: 45000 })
          await page.evaluate((list) => {
            for (const entry of list) {
              if (entry && entry.name) localStorage.setItem(String(entry.name), String(entry.value || ''))
            }
          }, entries)
        } catch (_) {
          /* 单个子域不可用不影响其余登录态导入 */
        }
      }

      await page.goto('https://www.douyin.com/', { waitUntil: 'domcontentloaded', timeout: 45000 })
      const current = await context.cookies()
      const logged = current.some((c) => /^(sessionid|sessionid_ss)$/.test(c.name) && c.value)
      if (!logged) {
        out({ ok: false, need_login: true, message: '导入后未检测到有效登录态，请重新导出完整的 storageState' })
        return
      }
      let self = null
      try {
        self = await readSelfUser(page)
      } catch (_) { /* 读不到资料不影响登录态判定 */ }
      out({
        ok: true,
        data: {
          logged_in: true,
          name: (self && self.name) || '',
          douyin_uid: (self && self.douyin_uid) || '',
          sec_uid: (self && self.sec_uid) || '',
          avatar: (self && self.avatar) || '',
          followers_count: (self && self.followers_count) || 0,
          likes_count: (self && self.likes_count) || 0,
          video_count: (self && self.video_count) || 0,
          message: '浏览器登录态已导入',
        },
      })
      return
    }

    if (action === 'login') {
      await page.goto(payload.url || 'https://www.douyin.com/', { waitUntil: 'domcontentloaded', timeout: 45000 })

      // 远程扫码模式：直接读取二维码 img 的高清原图（512x512）推给网页端。
      // 抖音登录弹窗通常 10~15 秒才渲染出二维码，每 400ms 扫一次，出现即推送。
      let lastQr = ''
      if (process.env.DOYIN_QR_MODE === '1') {
        let sent = false
        for (let i = 0; i < 75; i++) {
          const qr = await captureQrImage(page)
          if (qr) {
            qrEvent(qr)
            lastQr = qr.data
            sent = true
            break
          }
          if (i % 5 === 0) await tryOpenLoginModal(page)
          await sleep(400)
        }
        if (!sent) {
          // 抓不到二维码时只截登录弹窗，比 1440x900 整页截图清晰得多
          const panel = await captureLoginPanel(page)
          if (panel) qrEvent(panel)
          else {
            try {
              const buffer = await page.screenshot({ timeout: 10000 })
              qrEvent({ data: buffer.toString('base64'), kind: 'page' })
            } catch (_) {
              /* 截图失败不影响后续登录态轮询 */
            }
          }
        }
      }

      // 轮询登录 Cookie：用户扫码成功后自动结束，无需手动关闭窗口。
      // 二维码会过期，等待期间持续检测刷新并推送新图，避免用户扫到失效的码。
      let logged = false
      for (let i = 0; i < 170; i++) {
        try {
          const cookies = await context.cookies()
          logged = cookies.some((c) => /^(sessionid|sessionid_ss)$/.test(c.name) && c.value)
        } catch (_) {
          break
        }
        if (logged || page.isClosed()) break
        if (process.env.DOYIN_QR_MODE === '1' && lastQr && i % 5 === 0) {
          const fresh = await captureQrImage(page)
          if (fresh && fresh.data !== lastQr) {
            qrEvent(fresh)
            lastQr = fresh.data
          }
        }
        await sleep(1000)
      }
      if (!logged) {
        out({
          ok: false,
          need_login: true,
          message: '未检测到登录态，请在页面中完成扫码登录',
          manual_hint: process.env.DOYIN_QR_MODE === '1'
            ? '请用手机抖音扫描页面上的二维码；若超时可重新点击「扫码登录」或改用手动添加'
            : '重新点击「扫码登录」，完成扫码后等待页面自动跳转，窗口会自行关闭',
        })
        return
      }
      let self = null
      try {
        const livePage = page.isClosed() ? await context.newPage() : page
        self = await readSelfUser(livePage)
      } catch (_) {
        /* 读取用户信息失败不影响登录态保存 */
      }
      out({
        ok: true,
        data: {
          logged_in: true,
          name: (self && self.name) || '',
          douyin_uid: (self && self.douyin_uid) || '',
          sec_uid: (self && self.sec_uid) || '',
          avatar: (self && self.avatar) || '',
          followers_count: (self && self.followers_count) || 0,
          likes_count: (self && self.likes_count) || 0,
          video_count: (self && self.video_count) || 0,
          profile_key: payload.profile_key || '',
          message: '登录态已保存到本机，可以开始自动采集',
        },
      })
      return
    }

    const target = payload.url || ''
    if (!target && action !== 'creator') {
      fail(action === 'account' ? '缺少抖音号或主页链接' : '缺少作品链接')
      return
    }

    if (action !== 'creator') {
      await page.goto(target, { waitUntil: 'domcontentloaded', timeout: 45000 })
      await page.waitForTimeout(2500)
      if (await isCaptcha(page)) {
        out(captchaResult())
        return
      }
    }

    if (action === 'account') {
      // 等待搜索 / 主页资料接口返回
      for (let i = 0; i < 14 && !live.users.length && !live.profile; i++) await page.waitForTimeout(500)
      if (await isCaptcha(page)) {
        out(captchaResult())
        return
      }
      const data = await extractJson(page)
      const embedded = []
      collectUsers(data, embedded)
      const users = [...live.users, ...(live.profile ? [live.profile] : []), ...embedded]
      const want = String(payload.douyin_uid || '').toLowerCase()
      const matched = users.find(
        (u) => want && String(u.unique_id || u.short_id || '').toLowerCase() === want
      ) || users.find((u) => u.follower_count !== undefined || u.mplatform_followers_count !== undefined) || users[0]
      if (!matched) {
        fail(
          '页面未返回账号数据，可能未登录或触发了验证',
          '请在「我的账号」页点击「抖音验证」完成验证后重试，或直接填写主页链接',
          true
        )
        return
      }
      out({ ok: true, data: normalizeUser(matched, target) })
      return
    }

    if (action === 'creator') {
      // 创作者中心：登录态下直接读取本人作品全集与创作者指标。
      // work_list 提供 aweme_id 与真实可见性，item/list 提供 metrics，
      // 两者通过 group_id 对齐（item/list 的 id 即 group_id）。
      await page.goto('https://creator.douyin.com/creator-micro/content/manage', {
        waitUntil: 'domcontentloaded', timeout: 45000,
      })
      await page.waitForTimeout(3500)
      if (await isCaptcha(page)) {
        out({ ok: false, need_login: true, message: '创作者中心触发安全验证',
          manual_hint: '请稍后重试，或在「我的账号」重新完成抖音验证' })
        return
      }
      try {
        const gathered = await page.evaluate(async () => {
          const work = []
          let wc = 0
          for (let i = 0; i < 20; i++) {
            const u = '/janus/douyin/creator/pc/work_list?status=0&count=20&scene=star_atlas&device_platform=android&aid=1128'
              + (wc ? '&max_cursor=' + wc : '')
            const resp = await fetch(u, { credentials: 'include' })
            if (!resp.ok) throw new Error('创作者作品列表请求失败：' + resp.status)
            const j = await resp.json()
            work.push(...(j.aweme_list || []))
            if (!j.has_more || !j.max_cursor || j.max_cursor === wc) break
            wc = j.max_cursor
          }
          const items = []
          let ic = 0
          for (let i = 0; i < 20; i++) {
            const u = '/web/api/creator/item/list?count=20&fields=visibility%2Cmetrics%2Creview'
              + '&status_list%5B%5D=102&status_list%5B%5D=143'
              + (ic ? '&max_cursor=' + ic : '')
            const resp = await fetch(u, { credentials: 'include' })
            if (!resp.ok) throw new Error('创作者指标请求失败：' + resp.status)
            const j = await resp.json()
            items.push(...(j.items || []))
            if (!j.has_more || !j.max_cursor || j.max_cursor === ic) break
            ic = j.max_cursor
          }
          return { work, items }
        })
        const byGroup = new Map()
        for (const item of gathered.items) {
          const gid = String(item && item.id || '')
          if (gid) byGroup.set(gid, item)
        }
        const num = (v) => {
          const n = Number(v)
          return Number.isFinite(n) ? n : 0
        }
        const pct = (v) => {
          if (v === undefined || v === null || v === '') return null
          const n = Number(v)
          return Number.isFinite(n) ? Math.round(n * 10000) / 100 : null
        }
        const videos = []
        for (const w of gathered.work) {
          const vid = String(w.aweme_id || '').trim()
          if (!vid) continue
          const m = byGroup.get(String(w.group_id || '')) || {}
          const metrics = m.metrics || {}
          const vis = m.visibility || {}
          const stats = w.statistics || {}
          const isPrivate = !!(w.status && w.status.is_private) || vis.status === 3
          videos.push({
            video_id: vid,
            title: String(w.desc || w.caption || '').replace(/\s*#[^\s#]+/g, '').trim() || '未命名作品',
            cover: String((w.Cover && w.Cover.url_list && w.Cover.url_list[0]) || ''),
            tags: (w.cha_list || []).map((x) => x.cha_name).filter(Boolean),
            plays: num(metrics.view_count !== undefined ? metrics.view_count : stats.play_count),
            likes: num(metrics.like_count !== undefined ? metrics.like_count : stats.like_count),
            comments: num(metrics.comment_count !== undefined ? metrics.comment_count : stats.comment_count),
            collects: num(metrics.favorite_count !== undefined ? metrics.favorite_count : stats.collect_count),
            shares: num(metrics.share_count !== undefined ? metrics.share_count : stats.share_count),
            create_time: w.create_time,
            duration: Number(w.duration) > 0 ? Math.round(Number(w.duration) / 100) / 10 : 0,
            is_private: isPrivate,
            private_status: (w.status && w.status.private_status) || 0,
            completion_rate: pct(metrics.completion_rate),
            completion_rate_5s: pct(metrics.completion_rate_5s),
            bounce_rate_2s: pct(metrics.bounce_rate_2s),
            avg_play_duration: pct(metrics.avg_view_second) === null ? null : num(metrics.avg_view_second),
            like_rate: pct(metrics.like_rate),
            comment_rate: pct(metrics.comment_rate),
            share_rate: pct(metrics.share_rate),
          })
        }
        if (!videos.length) {
          fail('未获取到创作者中心作品', '请确认已完成抖音扫码登录且账号有发布作品', true)
          return
        }
        out({ ok: true, data: {
          videos,
          total: videos.length,
          fetched: videos.length,
          hidden_count: videos.filter((v) => v.is_private).length,
        } })
      } catch (e) {
        fail('创作者数据读取失败：' + String(e.message || e).slice(0, 160),
          '请稍后重试；若持续失败请重新扫码登录')
      }
      return
    }

    if (action === 'videos') {
      const limit = Number(payload.limit || 10)
      // 前 2.5 秒等首屏作品接口；之后滚动加载直到达到目标条数或抖音返回完。
      const deadline = Date.now() + 45000
      let lastCount = live.posts.length
      let idleRounds = 0
      for (let i = 0; i < 90 && live.posts.length < limit && Date.now() < deadline; i++) {
        await page.waitForTimeout(450)
        if (live.posts.length > lastCount) {
          lastCount = live.posts.length
          idleRounds = 0
        } else {
          idleRounds += 1
        }
        if (i % 2 === 0) await scrollVideoFeed(page)
        // has_more=0 时再观察几轮，避免并发请求尚未落地；之后提前结束。
        if (!live.postHasMore && live.postPages > 0 && idleRounds >= 6) break
        if (idleRounds >= 24) break
      }
      if (await isCaptcha(page)) {
        out(captchaResult())
        return
      }
      if (!live.posts.length) {
        fail('未获取到作品列表，可能未登录或主页链接无效', '请填写主页链接（https://www.douyin.com/user/...）或先完成抖音验证', true)
        return
      }
      const collected = live.posts.slice(0, limit)
      // list_complete：本次是否抓到了公开作品列表末尾。
      // 必须同时满足：抖音返回 has_more=0、确实翻过页、且 live.posts 没有被 limit 截断。
      // 只取「最近 N 条」时即使 has_more=0 也可能是抖音只给了首屏（匿名访客常见 15 条），
      // 此时不能据差集把其余作品标成隐藏。
      const listComplete = !live.postHasMore && live.postPages > 0 && live.posts.length <= limit
      out({
        ok: true,
        data: {
          sec_uid: (live.profile && live.profile.sec_uid) || payload.sec_uid || '',
          name: (live.profile && live.profile.nickname) || '',
          videos: collected.map(normalizeAweme),
          list_complete: listComplete,
        },
      })
      return
    }

    // video：单条作品（创意库解析沿用）
    for (let i = 0; i < 16 && !live.detail; i++) await page.waitForTimeout(500)
    if (await isCaptcha(page)) {
      out(captchaResult('请在「创意灵感」页重新解析，或先在「我的账号」页完成抖音验证'))
      return
    }
    const data = await extractJson(page)
    const aweme = live.detail || (data ? findAweme(data) : null)
    if (!aweme) {
      fail('页面未返回作品数据，可能未登录或触发了验证', '请完成抖音验证后重试，或手工录入', true)
      return
    }
    out({ ok: true, data: normalizeAweme(aweme) })
  } catch (err) {
    fail(String((err && err.message) || err))
  } finally {
    await context.close().catch(() => {})
  }
}

main().catch((err) => {
  out({ ok: false, message: String((err && err.message) || err), manual_hint: '可改用手工录入' })
  process.exit(0)
})

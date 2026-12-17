import axios from 'axios'
import { clearSession, readToken } from '../utils/session'

export const api = axios.create({ baseURL: '/api', timeout: 60000 })

api.interceptors.request.use((config) => {
  const token = readToken()
  if (token) config.headers.Authorization = `Bearer ${token}`
  return config
})

api.interceptors.response.use(
  (res) => res,
  (error) => {
    if (error.response && error.response.status === 401) {
      clearSession()
      if (!location.pathname.startsWith('/login')) {
        location.href = '/login'
      }
    }
    return Promise.reject(error)
  }
)

/* ================= 创意库 ================= */
// 全流程 6 态：权威状态放制作记录，创意状态是它的投影；「备选库」为独立标记
export const IDEA_STATUS_OPTIONS = [
  { value: '未使用', type: 'info', label: '未使用' },
  { value: '已排期', type: 'warning', label: '已排期' },
  { value: '制作中', type: 'primary', label: '制作中' },
  { value: '待发布', type: 'warning', label: '待发布' },
  { value: '废弃', type: 'info', label: '已废弃' },
  { value: '已完成', type: 'success', label: '已发布' }
]
// 创意灵感页状态标签可直接切换的两态
export const IDEA_STATUS_DIRECT = ['未使用', '已排期']

export function ideaStatusType(status) {
  const found = IDEA_STATUS_OPTIONS.find((s) => s.value === status)
  return found ? found.type : 'info'
}

// 展示文案：内部状态值「已完成」对外显示为「已发布」，与其他模块（视频创作 / 发布数据）一致
export function ideaStatusLabel(status) {
  const found = IDEA_STATUS_OPTIONS.find((s) => s.value === status)
  return found ? found.label : (status || '')
}

/* ================= 创作排期优先级 ================= */
export const PLAN_PRIORITY_OPTIONS = [
  { value: 1, label: '高', type: 'danger' },
  { value: 2, label: '中', type: 'warning' },
  { value: 3, label: '低', type: 'info' }
]

export function planPriorityType(priority) {
  const found = PLAN_PRIORITY_OPTIONS.find((s) => s.value === priority)
  return found ? found.type : 'info'
}

export function planPriorityLabel(priority) {
  const found = PLAN_PRIORITY_OPTIONS.find((s) => s.value === priority)
  return found ? found.label : '中'
}

/* ================= 视频制作 ================= */
// 制作四态与创意全流程后四态一致：制作中 → 待发布 → 废弃 / 已完成
// 颜色与 IDEA_STATUS_OPTIONS 保持统一：制作中=primary(蓝)、待发布=warning(橙)、废弃=info、已完成=success
export const PRODUCTION_STATUS_OPTIONS = [
  { value: '制作中', type: 'primary', label: '制作中' },
  { value: '待发布', type: 'warning', label: '待发布' },
  { value: '废弃', type: 'info', label: '已废弃' },
  { value: '已完成', type: 'success', label: '已发布' }
]

// 创作平台
export const PLATFORM_OPTIONS = [
  { value: '硬核', label: '硬核', color: '#4a7cc4' },
  { value: '小云雀', label: '小云雀', color: '#7b62c9' },
  { value: '三方平台', label: '三方平台', color: '#3da377' }
]

export function productionStatusType(status) {
  const found = PRODUCTION_STATUS_OPTIONS.find((s) => s.value === status)
  return found ? found.type : 'info'
}

// 展示文案：内部状态值「已完成」对外显示为「已发布」，「废弃」显示为「已废弃」
export function productionStatusLabel(status) {
  if (status === '已完成') return '已发布'
  if (status === '废弃') return '已废弃'
  return status || ''
}

/* ================= 数据中心记录状态 ================= */
export const DATA_STATUS_OPTIONS = [
  { value: '正常', type: 'success', label: '正常' },
  { value: '隐藏', type: 'warning', label: '隐藏' }
]

export function dataStatusType(status) {
  const found = DATA_STATUS_OPTIONS.find((s) => s.value === status)
  return found ? found.type : 'info'
}

/* ================= 我的账号 ================= */
export const ACCOUNT_STATUS_OPTIONS = [
  { value: '正常', type: 'success', label: '正常' },
  { value: '搁置', type: 'warning', label: '搁置' },
  { value: '废弃', type: 'info', label: '废弃' }
]

export const UPDATE_RHYTHM_OPTIONS = ['日更', '隔日更', '周更']

export function accountStatusType(status) {
  const found = ACCOUNT_STATUS_OPTIONS.find((s) => s.value === status)
  return found ? found.type : 'info'
}

export function platformLabel(platform) {
  return platform || '未标注'
}

/* ================= 人物资产 ================= */
export const CHARACTER_ROLES = ['主角', '配角', '替身', '出镜']

/* ================= 提示词 ================= */
// 提示词默认分段（对标 Excel 中的【人物背景】【场景背景】【人物着装】等）
export const DEFAULT_PROMPT_SEGS = ['人物背景', '场景背景', '人物着装', '镜头背景']

/* ================= 附件类型 ================= */
export const ASSET_TYPES = [
  { value: 'cover', label: '封面截图', accept: 'image/*', listType: 'picture-card' },
  { value: 'reference_shot', label: '参考视频截图', accept: 'image/*', listType: 'picture-card' },
  { value: 'output', label: '生成视频', accept: 'video/mp4,video/*', listType: 'text' }
]

/* ================= 通用 ================= */
export function formatDateTime(value, fallback = '—') {
  if (!value) return fallback
  const d = new Date(value)
  if (Number.isNaN(d.getTime())) return fallback
  const p = (n) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`
}

export function formatDate(value, fallback = '—') {
  if (!value) return fallback
  const d = new Date(value)
  if (Number.isNaN(d.getTime())) return fallback
  const p = (n) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`
}

/* 个人资料里的人物标签色：预置色取自现有配色，颜色选择器仍允许自定义 */
export const DEFAULT_PERSON_TAG_COLOR = '#4a7cc4'
export const PERSON_TAG_COLORS = [
  '#7b62c9',
  '#e05c4b',
  '#4a7cc4',
  '#3da377',
  '#d08a3e',
  '#909399'
]

function hexToRgb(color) {
  if (typeof color !== 'string') return null
  const normalized = color.trim()
  const full = /^#([0-9a-f]{6})$/i.exec(normalized)
  const short = /^#([0-9a-f]{3})$/i.exec(normalized)
  if (!full && !short) return null
  const hex = full
    ? full[1]
    : short[1].split('').map((c) => c + c).join('')
  return {
    r: parseInt(hex.slice(0, 2), 16),
    g: parseInt(hex.slice(2, 4), 16),
    b: parseInt(hex.slice(4, 6), 16)
  }
}

function clampValue(value, min, max) {
  return Math.min(max, Math.max(min, value))
}

/** 把用户自定义色转成 HSL，便于保留色相、重映射饱和度和亮度 */
function hexToHsl(color) {
  const rgb = hexToRgb(color)
  if (!rgb) return null
  const r = rgb.r / 255
  const g = rgb.g / 255
  const b = rgb.b / 255
  const max = Math.max(r, g, b)
  const min = Math.min(r, g, b)
  const l = (max + min) / 2
  let h = 0
  let s = 0
  if (max !== min) {
    const d = max - min
    s = l > 0.5 ? d / (2 - max - min) : d / (max + min)
    if (max === r) h = ((g - b) / d + (g < b ? 6 : 0)) / 6
    else if (max === g) h = ((b - r) / d + 2) / 6
    else h = ((r - g) / d + 4) / 6
  }
  return { h: Math.round(h * 360), s: Math.round(s * 100), l: Math.round(l * 100) }
}

const hslColor = (h, s, l) => `hsl(${h}, ${s}%, ${l}%)`

/** 人物纯文本色：只保留个人信息里定义的颜色，不加底色与边框 */
export function personColorStyle(color) {
  const parsed = hexToHsl(color)
  if (!parsed) return {}
  const neutral = parsed.s < 12
  const hue = neutral ? 220 : parsed.h
  const sat = neutral ? 8 : parsed.s
  return { color: hslColor(hue, clampValue(sat, 30, 55), 38) }
}

/**
 * 人物标签内联样式：保留用户自定义色的色相，把饱和度/亮度重映射到舒适区间。
 * 这样再亮的自定义色也不会变成刺眼的大色块，同时不同用户的颜色依然可辨。
 * - solid：同色系柔和浅底 + 加深同色文字 + 淡边框 + 左侧色条（创意提供）
 * - outline：白底 + 同色描边/文字（创作计划、视频创作）
 * - soft：兼容旧调用，等同 solid
 * 颜色为空时返回空对象，保留各页面原有默认样式。
 */
export function personTagStyle(color, mode = 'soft') {
  const parsed = hexToHsl(color)
  if (!parsed) return {}
  // 近灰色保持中性灰阶，不强行染色相
  const neutral = parsed.s < 12
  const hue = neutral ? 220 : parsed.h
  const sat = neutral ? 8 : parsed.s

  let bg
  let textColor
  let border
  let accent
  if (mode === 'outline') {
    bg = '#ffffff'
    textColor = hslColor(hue, clampValue(sat, 30, 55), 38)
    border = hslColor(hue, clampValue(sat, 28, 52), 76)
    accent = border
  } else {
    const tint = clampValue(sat, 16, 42)
    bg = hslColor(hue, tint, 93)
    textColor = hslColor(hue, clampValue(sat, 34, 60), 34)
    border = hslColor(hue, clampValue(sat, 20, 45), 87)
    accent = hslColor(hue, clampValue(sat, 45, 72), 55)
  }
  return {
    color: textColor,
    backgroundColor: bg,
    border: `1px solid ${border}`,
    borderColor: border,
    boxShadow: mode === 'outline' ? 'none' : `inset 3px 0 0 ${accent}`,
    '--el-tag-text-color': textColor,
    '--el-tag-bg-color': bg,
    '--el-tag-border-color': border
  }
}

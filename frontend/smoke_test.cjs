/* AI 视频资产管理系统 - 前端真实浏览器冒烟测试（三菜单 · 5 态流程版）
 * 运行：node frontend/smoke_test.cjs
 * 依赖：npm install --no-save playwright && npx playwright install chromium
 *
 * 覆盖：登录、三菜单、创意灵感 5 态与创作计划/取消排期交互、
 *       视频创作状态确认弹窗、发布数据页、控制台异常。
 */
const { chromium } = require('playwright')

const BASE = 'http://localhost:5173'
let PASS = 0
let FAIL = 0
const FAILED = []

function ok(label, cond, extra = '') {
  if (cond) {
    PASS++
    console.log('  [PASS] ' + label + (extra ? ' | ' + extra : ''))
  } else {
    FAIL++
    FAILED.push(label + (extra ? ' | ' + extra : ''))
    console.log('  [FAIL] ' + label + (extra ? ' | ' + extra : ''))
  }
}

function section(t) { console.log('\n=== ' + t + ' ===') }
async function text(locator) { return (await locator.innerText()).replace(/\s+/g, ' ').trim() }

async function main() {
  const browser = await chromium.launch({ headless: true })
  const context = await browser.newContext({ viewport: { width: 1600, height: 950 } })
  const page = await context.newPage()
  const errors = []
  page.on('pageerror', (e) => errors.push(String(e.message || e)))
  page.on('console', (m) => { if (m.type() === 'error') errors.push('console: ' + m.text()) })

  try {
    /* ---------- 1. 登录 ---------- */
    section('1. 登录与会话')
    let resp = await page.goto(BASE + '/login', { waitUntil: 'domcontentloaded' })
    ok('登录页可访问', resp.status() === 200)
    await page.locator('.login-card input').nth(0).fill('admin')
    await page.locator('.login-card input').nth(1).fill('admin123456')
    await page.locator('.login-card button').filter({ hasText: '登录' }).first().click()
    await page.waitForURL('**/dashboard', { timeout: 20000 })
    ok('登录跳转首页', page.url().includes('/dashboard'))
    ok('登录态写入会话', await page.evaluate(() => !!sessionStorage.getItem('avm_token')))
    // 刷新一次，确保权限 store 在 token 就位后完成加载（首挂载存在时序竞争）
    await page.reload({ waitUntil: 'domcontentloaded' })
    await page.waitForTimeout(1000)

    /* ---------- 1b. 首页两大主线 ---------- */
    section('1b. 首页：制作排期 / 发布数据 + 趋势图')
    ok('首页两块主线面板', await page.locator('.panel--schedule').count() === 1
       && await page.locator('.panel--publish').count() === 1)
    ok('首页两张趋势图渲染', await page.locator('.trend-svg').count() === 2
       && await page.locator('.trend-line').count() >= 2,
       'svg=' + await page.locator('.trend-svg').count())
    ok('首页无零散人物排行/我的进度卡',
       !(await text(page.locator('body'))).includes('人物使用排行')
       && !(await text(page.locator('body'))).includes('我的进度'))
    // 统计与更新任务统一四列栅格（窄屏下也不折行）
    const gridCols = await page.evaluate(() => {
      const read = (sel) => {
        const el = document.querySelector(sel)
        if (!el) return 0
        return getComputedStyle(el).gridTemplateColumns.trim().split(/\s+/).filter(Boolean).length
      }
      return { kpi: read('.panel--schedule .kpi-grid--4'), reminder: read('.reminder-track') }
    })
    ok('统计卡片一行四列', gridCols.kpi === 4, 'cols=' + gridCols.kpi)
    ok('更新任务卡片一行四列', gridCols.reminder === 4, 'cols=' + gridCols.reminder)
    // 窄屏（面板单列）下仍保持四列，避免再次出现 2×2 与大留白
    await page.setViewportSize({ width: 1100, height: 800 })
    await page.waitForTimeout(250)
    const narrowCols = await page.evaluate(() => {
      const read = (sel) => {
        const el = document.querySelector(sel)
        if (!el) return 0
        return getComputedStyle(el).gridTemplateColumns.trim().split(/\s+/).filter(Boolean).length
      }
      return { kpi: read('.panel--schedule .kpi-grid--4'), reminder: read('.reminder-track') }
    })
    ok('窄屏统计仍一行四列', narrowCols.kpi === 4, 'cols=' + narrowCols.kpi)
    ok('窄屏更新任务仍一行四列', narrowCols.reminder === 4, 'cols=' + narrowCols.reminder)
    await page.setViewportSize({ width: 1600, height: 950 })
    await page.waitForTimeout(200)
    // 本周创作计划：按钮 + 弹窗矩阵（无账号时也应显示空态）
    const weeklyBtn = page.getByRole('button', { name: /本周创作计划/ })
    ok('首页有本周创作计划按钮', await weeklyBtn.count() === 1)
    if (await weeklyBtn.count()) {
      await weeklyBtn.first().click()
      await page.waitForTimeout(700)
      const weeklyDlg = page.locator('.weekly-plan-dialog')
      ok('本周创作计划弹窗打开', await weeklyDlg.count() === 1)
      if (await weeklyDlg.count()) {
        const weekHeads = await weeklyDlg.locator('.weekly-grid thead th').count()
        ok('本周计划表头为账号+周一至周日', weekHeads === 8 || weekHeads === 0, 'cols=' + weekHeads)
        ok('本周计划无账号时显示空态或账号矩阵',
           await weeklyDlg.locator('.weekly-plan-empty').count() === 1
           || await weeklyDlg.locator('.weekly-grid tbody tr').count() >= 1)
        const weeklyRows = await weeklyDlg.locator('.weekly-grid tbody tr').count()
        ok('本周计划图例统一状态标签',
           weeklyRows ? await weeklyDlg.locator('.weekly-legend .weekly-chip').count() === 6 : true,
           'rows=' + weeklyRows + ' chips=' + await weeklyDlg.locator('.weekly-legend .weekly-chip').count())
        const emptySlots = await weeklyDlg.locator('.weekly-empty-slot').count()
        if (emptySlots) {
          ok('空位补位并区分待排期/无需更新',
             await weeklyDlg.locator('.weekly-empty-slot .weekly-chip').count() === emptySlots
             && await weeklyDlg.locator('.weekly-empty-slot.is-expected, .weekly-empty-slot.is-idle').count() === emptySlots)
        }
        const closeBtn = weeklyDlg.getByRole('button', { name: '关闭' })
        if (await closeBtn.count()) await closeBtn.first().click()
        else await page.keyboard.press('Escape')
        await page.waitForTimeout(300)
      }
    }

    // 更新提醒卡片：只展示状态，不再提供一键生成创意的入口
    ok('首页不再提供去排期按钮', await page.getByRole('button', { name: '去排期' }).count() === 0)
    const reminderCards = page.locator('.reminder-card')
    const reminderCardCount = await reminderCards.count()
    if (reminderCardCount) {
      const card = reminderCards.first()
      ok('提醒卡片上方只显示账号名称', await card.locator('.reminder-line--name b').count() === 1
         && await card.locator('.reminder-line--name .reminder-rhythm').count() === 0)
      ok('提醒卡片下方显示责任人与更新频率标签', await card.locator('.reminder-line--meta .reminder-owner').count() === 1
         && await card.locator('.reminder-line--meta .reminder-rhythm').count() === 1)
      const dueText = await card.locator('.reminder-due').innerText()
      ok('提醒卡片右侧显示状态徽标', /\d{2}-\d{2}/.test(dueText), dueText.trim())
    }

    /* ---------- 2. 三菜单 ---------- */
    section('2. 三菜单流程（创意灵感 / 视频创作 / 发布数据）')
    const menuTexts = (await page.locator('.adm-menu-item .adm-menu-text').allInnerTexts()).map((t) => t.trim())
    ok('菜单含创意灵感', menuTexts.includes('创意灵感'), menuTexts.join('/'))
    ok('菜单含视频创作', menuTexts.includes('视频创作'), menuTexts.join('/'))
    ok('菜单含发布数据', menuTexts.includes('发布数据'), menuTexts.join('/'))
    ok('流程菜单恰好三项', ['创意灵感', '视频创作', '发布数据'].every((k) => menuTexts.includes(k)))

    /* ---------- 2b. 用户管理：角色权限统一入口 ---------- */
    section('2b. 用户管理：角色权限统一入口')
    await page.goto(BASE + '/users', { waitUntil: 'domcontentloaded' })
    await page.waitForTimeout(600)
    await page.getByRole('button', { name: '新建用户' }).first().click()
    await page.waitForTimeout(300)
    const userDlg = page.locator('.el-dialog:visible').filter({ hasText: '新建用户' })
    const userLabels = (await userDlg.locator('.el-form-item__label').allInnerTexts()).map((t) => t.trim())
    ok('用户弹窗只有一个角色权限下拉', userLabels.filter((l) => l === '角色权限').length === 1,
       userLabels.join('|'))
    ok('用户弹窗不再单独设置创建权限/数据范围',
       !userLabels.includes('创建权限') && !userLabels.includes('数据范围') && !userLabels.includes('模块角色'),
       userLabels.join('|'))
    ok('角色权限说明可见', await userDlg.locator('.role-perm-summary').count() === 1)
    const userClose = userDlg.locator('.el-dialog__headerbtn').first()
    if (await userClose.count()) await userClose.click()
    else await page.keyboard.press('Escape')
    await page.waitForTimeout(250)

    /* ---------- 3. 创意灵感：5 态与创作计划列 ---------- */
    section('3. 创意灵感：四项统计 / 标签筛选 / 列结构')
    resp = await page.goto(BASE + '/ideas', { waitUntil: 'domcontentloaded' })
    await page.waitForTimeout(900)
    let body = await text(page.locator('body'))
    ok('创意灵感页打开', resp.status() === 200 && body.includes('创意灵感'))
    const arrangedIdeas = await page.evaluate(async () => {
      const t = sessionStorage.getItem('avm_token')
      const r = await fetch('/api/ideas', { headers: { Authorization: 'Bearer ' + t } })
      const rows = r.ok ? await r.json() : []
      return rows.filter((x) => x.status === '已排期').length
    })
    ok('已排期状态可正常展示', body.includes('已排期') || arrangedIdeas === 0,
       body.includes('已排期') ? 'yes' : `arranged=${arrangedIdeas}`)
    const ideaStatLabels = (await page.locator('.stat-row .adm-stat .adm-stat-label').allInnerTexts()).map((t) => t.trim())
    ok('创意统计标签改为四项', ideaStatLabels.length === 4
       && ['创意总量', '已使用', '未使用', '今日新增'].every((s) => ideaStatLabels.includes(s)),
       ideaStatLabels.join('|'))
    ok('备选库不是状态列标签', await page.locator('.el-table__body td .el-tag').filter({ hasText: '备选库' }).count() === 0)
    // 最终态展示统一：内部「已完成」在状态列显示为「已发布」，页面不出现「已完成」文案
    ok('创意状态列不出现「已完成」文案', await page.locator('.el-table__body td .el-tag').filter({ hasText: '已完成' }).count() === 0)
    ok('页头提供使用状态筛选', await page.locator('.el-select__placeholder, .filter-select-trigger').filter({ hasText: '使用状态' }).count() >= 1)
    const usageSelect = page.locator('.el-select').filter({ hasText: '全部' }).first()
    if (await usageSelect.count()) {
      await usageSelect.click()
      await page.waitForTimeout(250)
      const usageOptions = (await page.locator('.el-select-dropdown:visible .el-select-dropdown__item').allInnerTexts()).map((t) => t.trim())
      ok('创意标签筛选齐全', ['全部', '已使用', '未使用', '备选库'].every((x) => usageOptions.includes(x)),
         usageOptions.join('|'))
      await page.keyboard.press('Escape')
      await page.waitForTimeout(150)
    }
    const headers = (await page.locator('.el-table__header th .cell').allInnerTexts()).map((t) => t.trim())
    ok('含状态列', headers.includes('状态'), headers.join('|'))
    ok('含创作计划列', headers.includes('创作计划'), headers.join('|'))
    ok('含创意提供列', headers.includes('创意提供'), headers.join('|'))
    // 初始态行显示创作计划默认图标；已排期/制作中行显示优先级/创作人/时间
    const ideaRows = await page.locator('.el-table__body tr.el-table__row').count()
    const iconCount = await page.locator('.plan-icon-btn').count()
    const arrangeCount = await page.locator('.arrange-cell--btn').count()
    // 复用测试库时可能全是「制作中」行，按当前未使用行数断言，避免因历史数据误报
    const ideaStatuses = await page.evaluate(async () => {
      const t = sessionStorage.getItem('avm_token')
      const r = await fetch('/api/ideas', { headers: { Authorization: 'Bearer ' + t } })
      const rows = r.ok ? await r.json() : []
      return rows.map((x) => x.status)
    })
    const unusedCount = ideaStatuses.filter((s) => s === '未使用').length
    ok('未使用行显示创作计划默认图标', unusedCount === 0 || iconCount >= unusedCount,
       'icons=' + iconCount + ' unused=' + unusedCount + ' rows=' + ideaRows)
    const arrangedTotal = await page.evaluate(async () => {
      const t = sessionStorage.getItem('avm_token')
      const r = await fetch('/api/ideas', { headers: { Authorization: 'Bearer ' + t } })
      const rows = r.ok ? await r.json() : []
      return rows.filter((x) => ['已排期', '制作中'].includes(x.status)).length
    })
    ok('已排期/制作中显示排期信息单元格', arrangeCount >= 1 || arrangedTotal === 0,
       'arrange=' + arrangeCount + ' arranged=' + arrangedTotal)
    // 状态标签：默认不显示星标，点击状态切换备选标记；所有状态均可点
    const statusBtnCount = await page.locator('.status-tag-btn').count()
    ok('状态标签可点击', statusBtnCount >= 1 || ideaRows === 0, 'buttons=' + statusBtnCount + ' rows=' + ideaRows)
    // 星标数量必须等于后端已标记备选的数量：未标记行不显示星标
    const starAudit = await page.evaluate(async () => {
      const t = sessionStorage.getItem('avm_token')
      const r = await fetch('/api/ideas', { headers: { Authorization: 'Bearer ' + t } })
      const rows = r.ok ? await r.json() : []
      return { marked: rows.filter((x) => x.is_backup).length, total: rows.length }
    })
    const shownStars = await page.locator('.status-tag-btn .status-star-on').count()
    ok('仅已标记行显示五角星（默认不显示）', shownStars === starAudit.marked,
       `shown=${shownStars} marked=${starAudit.marked} total=${starAudit.total}`)
    ok('所有状态标签均可用（不限制未使用）', await page.locator('.status-tag-btn:disabled').count() === 0,
       'disabled=' + await page.locator('.status-tag-btn:disabled').count())
    // 待发布 / 已完成：创作信息列显示制作人 + 完成时间
    const doneCells = await page.locator('.arrange-cell--done').count()
    ok('待发布/已完成显示制作人+完成时间单元格', doneCells >= 1, 'done=' + doneCells)
    if (doneCells) {
      const doneCell = page.locator('.arrange-cell--done').first()
      ok('done 单元格含创作人标签', await doneCell.locator('.arrange-creator-tag').count() === 1)
    }

    /* ---------- 3b. 收集创意弹窗：打开即无必填告警 ---------- */
    section('3b. 收集创意弹窗：打开不触发必填校验')
    await page.locator('button').filter({ hasText: '收集创意' }).first().click()
    await page.waitForTimeout(400)
    const createDlg = page.locator('.el-dialog:visible').filter({ hasText: '收集创意' })
    ok('收集创意弹窗可打开', await createDlg.count() === 1)
    const overlayAnim = await page.evaluate(() => {
      const ov = document.querySelector('.el-overlay')
      return ov ? getComputedStyle(ov).animationName : 'none'
    })
    ok('弹窗遮罩无入场动画（不闪现）', overlayAnim === 'none', 'animation=' + overlayAnim)
    ok('打开弹窗无必填红字告警', await createDlg.locator('.el-form-item__error').count() === 0,
       'errors=' + await createDlg.locator('.el-form-item__error').count())
    const requiredLabels = await createDlg.locator('.el-form-item.is-required .el-form-item__label').allInnerTexts()
    ok('视频名称/话题标签非必填', !requiredLabels.some((s) => /视频名称|话题标签/.test(s)),
       requiredLabels.map((s) => s.trim()).join('|'))
    ok('必填仅保留抖音链接与类别', ['抖音链接', '类别'].every((s) => requiredLabels.some((l) => l.includes(s))),
       requiredLabels.map((s) => s.trim()).join('|'))
    const createClose = createDlg.locator('.el-dialog__headerbtn').first()
    if (await createClose.count()) await createClose.click()
    else await page.keyboard.press('Escape')
    await page.waitForTimeout(300)

    /* ---------- 4. 创作计划弹窗 → 已排期 ---------- */
    section('4. 创作计划弹窗：设置后进入已排期')
    // 通过 API 造一条带封面的创意，再验证前端交互，避免文件上传复杂度
    const token = await page.evaluate(() => sessionStorage.getItem('avm_token'))
    const created = await page.evaluate(async (t) => {
      const headers = { 'Content-Type': 'application/json', Authorization: 'Bearer ' + t }
      // 先清掉历史失败运行留下的同名创意，避免页面按标题定位到旧行
      const lr = await fetch('/api/ideas', { headers })
      const stale = lr.ok ? await lr.json() : []
      for (const old of stale) {
        if (old.title === '__SMOKE_FRONT__排期测试') {
          await fetch('/api/ideas/' + old.id, { method: 'DELETE', headers })
        }
      }
      const r = await fetch('/api/ideas', {
        method: 'POST',
        headers,
        body: JSON.stringify({
          title: '__SMOKE_FRONT__排期测试', cover: '/uploads/test.png',
          category_id: 1, douyin_url: 'https://v.douyin.com/smoke_front/', author: '测试',
          tags: ['__SMOKE_FRONT__冒烟标签一', '__SMOKE_FRONT__冒烟标签二', '__SMOKE_FRONT__冒烟标签三',
                 '__SMOKE_FRONT__冒烟标签四', '__SMOKE_FRONT__冒烟标签五', '__SMOKE_FRONT__冒烟标签六'],
          like_count: 1, comment_count: 1, collect_count: 1, share_count: 1
        })
      })
      return r.ok ? await r.json() : null
    }, token)
    ok('API 造测试创意成功', !!created && !!created.id, created && created.id ? 'id=' + created.id : String(created))
    let testIdeaId = created && created.id
    await page.reload({ waitUntil: 'domcontentloaded' })
    await page.waitForTimeout(900)

    if (testIdeaId) {
      // 找到该行的创作计划图标（未使用态）
      const row = page.locator('.el-table__body tr').filter({ hasText: '__SMOKE_FRONT__排期测试' }).first()
      ok('测试创意行渲染', await row.count() === 1)

      // 话题标签：最多三行 + 溢出 +N + 悬浮显示剩余
      const tagCell = row.locator('.tag-cell').first()
      ok('话题标签使用折叠单元格', await tagCell.count() === 1)
      const tagCellHeight = await tagCell.evaluate((e) => e.getBoundingClientRect().height)
      ok('话题标签最多三行', tagCellHeight <= 75, 'height=' + tagCellHeight)
      const moreChip = tagCell.locator('.adm-tag-chip.is-more')
      ok('溢出标签显示 +N', await moreChip.count() === 1 && /^\+\d+$/.test((await moreChip.innerText()).trim()),
         await moreChip.count() ? await moreChip.innerText() : 'none')
      await tagCell.hover()
      await page.waitForTimeout(600)
      const tagTip = page.locator('.tag-cell-tooltip:visible')
      ok('悬浮显示剩余标签', await tagTip.count() === 1
         && (await tagTip.innerText()).includes('__SMOKE_FRONT__冒烟标签六'),
         (await tagTip.count()) ? (await tagTip.innerText()).slice(0, 120) : 'none')

      /* ---------- 4a. 点击状态标签切换备选标记（纯标记不改状态） ---------- */
      section('4a. 状态标签切换备选标记：点亮/熄灭不改状态')
      const statusBtn = row.locator('.status-tag-btn')
      ok('状态标签可点', await statusBtn.count() === 1 && !(await statusBtn.isDisabled()))
      ok('初始未标记不显示星标', await statusBtn.locator('.status-star-on').count() === 0)
      await statusBtn.click()
      await page.waitForTimeout(500)
      let stStar = await page.evaluate(async ({ t, id }) => {
        const r = await fetch('/api/ideas/' + id, { headers: { Authorization: 'Bearer ' + t } })
        return r.ok ? await r.json() : null
      }, { t: token, id: testIdeaId })
      ok('点击状态=备选标记true且状态仍为未使用', stStar && stStar.is_backup === true && stStar.status === '未使用',
         stStar ? `backup=${stStar.is_backup} status=${stStar.status}` : 'none')
      // 点亮后星标出现
      let rowS = page.locator('.el-table__body tr').filter({ hasText: '__SMOKE_FRONT__排期测试' }).first()
      ok('点亮后状态前显示五角星', await rowS.locator('.status-tag-btn .status-star-on').count() === 1)
      // 再点熄灭
      await rowS.locator('.status-tag-btn').click()
      await page.waitForTimeout(500)
      stStar = await page.evaluate(async ({ t, id }) => {
        const r = await fetch('/api/ideas/' + id, { headers: { Authorization: 'Bearer ' + t } })
        return r.ok ? await r.json() : null
      }, { t: token, id: testIdeaId })
      ok('再次点击熄灭备选标记', stStar && stStar.is_backup === false, stStar && stStar.is_backup)
      rowS = page.locator('.el-table__body tr').filter({ hasText: '__SMOKE_FRONT__排期测试' }).first()
      ok('熄灭后星标消失', await rowS.locator('.status-tag-btn .status-star-on').count() === 0)

      /* ---------- 4b. 创作计划弹窗 → 已排期 ---------- */
      section('4b. 创作计划弹窗：设置后进入已排期')
      // 当前表单要求发布账号 / 制作人 / 发布日期必填，先准备一个测试发布账号
      await page.evaluate(async () => {
        const t = sessionStorage.getItem('avm_token')
        const headers = { 'Content-Type': 'application/json', Authorization: 'Bearer ' + t }
        const r = await fetch('/api/publish-accounts', { headers })
        const list = r.ok ? await r.json() : []
        if (!list.some((a) => a.name === '__SMOKE_FRONT__账号')) {
          await fetch('/api/publish-accounts', {
            method: 'POST', headers,
            body: JSON.stringify({ name: '__SMOKE_FRONT__账号', update_rhythm: '日更', status: '正常' }),
          })
        }
      })
      // 新建账号后刷新页面，确保创作计划弹窗的发布账号下拉拿到最新选项
      await page.reload({ waitUntil: 'domcontentloaded' })
      await page.waitForTimeout(900)
      const rowP = page.locator('.el-table__body tr').filter({ hasText: '__SMOKE_FRONT__排期测试' }).first()
      const planIcon = rowP.locator('.plan-icon-btn')
      ok('该行创作计划默认图标存在', await planIcon.count() === 1)
      await planIcon.click()
      await page.waitForTimeout(400)
      const planDlg = page.locator('.el-dialog:visible').filter({ hasText: '创作计划' })
      ok('点击图标弹出创作计划弹窗', await planDlg.count() === 1)
      const labels = (await planDlg.locator('.el-form-item__label').allInnerTexts()).map((t) => t.trim())
      ok('弹窗含发布账号', labels.includes('发布账号'), labels.join('|'))
      ok('弹窗含制作人', labels.includes('制作人'), labels.join('|'))
      ok('创作计划弹窗默认加入创作库', labels.includes('创作库'), labels.join('|'))
      // 创作库模式下不显示发布日期，先关掉开关再走原先的排期断言
      const librarySwitch = planDlg.locator('.el-form-item').filter({ hasText: '创作库' }).locator('.el-switch').first()
      if (await librarySwitch.count()) await librarySwitch.click()
      await page.waitForTimeout(250)
      const scheduleLabels = (await planDlg.locator('.el-form-item__label').allInnerTexts()).map((s) => s.trim())
      ok('关闭加入创作库后显示发布日期', scheduleLabels.includes('发布日期'), scheduleLabels.join('|'))
      const creatorOpts = await page.evaluate(async ({ t }) => {
        const r = await fetch('/api/ideas/creator-options', { headers: { Authorization: 'Bearer ' + t } })
        return r.ok ? await r.json() : null
      }, { t: token })
      ok('制作人候选接口可用', Array.isArray(creatorOpts)
         && creatorOpts.every((o) => o.id && o.display_name),
         Array.isArray(creatorOpts) ? creatorOpts.map((o) => `${o.display_name}:${o.role}`).join('|') : 'null')
      // 当前表单要求发布账号 / 制作人 / 发布日期必填，逐项选择后再保存
      const planSelects = planDlg.locator('.el-select')
      for (let i = 0; i < 2; i++) {
        if (await planSelects.nth(i).count()) {
          await planSelects.nth(i).click()
          await page.waitForTimeout(400)
          await page.keyboard.press('ArrowDown')
          await page.keyboard.press('Enter')
          await page.waitForTimeout(250)
        }
      }
      const planDate = planDlg.locator('.el-date-editor input').first()
      if (await planDate.count()) {
        await planDate.fill('2026-12-07')
        await planDate.press('Enter')
        await page.waitForTimeout(200)
      }
      await planDlg.getByRole('button', { name: '保存并开始制作' }).click()
      await page.waitForTimeout(900)
      // 校验后端状态
      const st = await page.evaluate(async ({ t, id }) => {
        const r = await fetch('/api/ideas/' + id, { headers: { Authorization: 'Bearer ' + t } })
        return r.ok ? await r.json() : null
      }, { t: token, id: testIdeaId })
      const saveMsgs = await page.locator('.el-message').allInnerTexts().catch(() => [])
      ok('保存创作计划后状态=制作中', st && st.status === '制作中',
         'status=' + (st && st.status) + ' msgs=' + saveMsgs.join('|'))
      // 有绑定计划的创意：删除按钮禁用，禁止点击
      const plannedRow = page.locator('.el-table__body tr').filter({ hasText: '__SMOKE_FRONT__排期测试' }).first()
      const plannedDel = plannedRow.locator('.adm-cell-actions button').filter({ hasText: '删除' }).first()
      ok('有绑定计划的创意删除按钮禁用', await plannedDel.count() === 1 && await plannedDel.isDisabled(),
         'disabled=' + (await plannedDel.count() ? await plannedDel.isDisabled() : 'none'))

      /* ---------- 5. 取消排期弹窗 → 未使用 ---------- */
      section('5. 取消排期弹窗：制作中 → 未使用')
      await page.reload({ waitUntil: 'domcontentloaded' })
      await page.waitForTimeout(900)
      const row2 = page.locator('.el-table__body tr').filter({ hasText: '__SMOKE_FRONT__排期测试' }).first()
      const arrangeBtn = row2.locator('.arrange-cell--btn.is-cancellable')
      ok('制作中行创作计划可点取消', await arrangeBtn.count() === 1)
      await arrangeBtn.click()
      await page.waitForTimeout(500)
      // 当前流程：点创作计划先打开计划弹窗，再由弹窗内「取消计划」发起取消
      const planDlg2 = page.locator('.el-dialog:visible').filter({ hasText: '创作计划' })
      ok('点创作计划弹出计划弹窗', await planDlg2.count() === 1)
      if (await planDlg2.count()) {
        const cancelPlanBtn = planDlg2.getByRole('button', { name: '取消计划' })
        if (await cancelPlanBtn.count()) {
          await cancelPlanBtn.click()
          await page.waitForTimeout(800)
          const cancelDlg = page.locator('.adm-confirm-card').filter({ hasText: '取消计划' })
          if (await cancelDlg.count()) {
            ok('取消计划弹出二次确认', true)
            await cancelDlg.getByRole('button', { name: '确认取消计划' }).click()
          } else {
            ok('无制作数据时直接取消计划', true)
          }
        } else {
          ok('计划弹窗含取消计划按钮', false)
        }
      }
      await page.waitForTimeout(900)
      const st2 = await page.evaluate(async ({ t, id }) => {
        const r = await fetch('/api/ideas/' + id, { headers: { Authorization: 'Bearer ' + t } })
        return r.ok ? await r.json() : null
      }, { t: token, id: testIdeaId })
      ok('后端状态回退未使用', st2 && st2.status === '未使用', st2 && st2.status)
      ok('取消后排期字段清空', st2 && st2.creator_id === null && !st2.planned_at,
         st2 ? `creator=${st2.creator_id} planned=${st2.planned_at}` : 'none')

      /* ---------- 5a. 编辑创意弹窗：必填项与保存流程 ---------- */
      section('5a. 编辑创意弹窗：仅抖音链接/类别必填')
      await row2.locator('.adm-cell-actions button').filter({ hasText: '编辑' }).click()
      await page.waitForTimeout(400)
      const editDlg = page.locator('.el-dialog:visible').filter({ hasText: '编辑创意' })
      ok('编辑弹窗打开', await editDlg.count() === 1)
      const editLabels = (await editDlg.locator('.el-form-item__label').allInnerTexts()).map((t) => t.trim())
      ok('编辑弹窗保留抖音链接与类别', editLabels.includes('抖音链接') && editLabels.includes('类别'),
         editLabels.join('|'))
      const douyinItem = editDlg.locator('.el-form-item').filter({ hasText: '抖音链接' }).first()
      ok('编辑态抖音链接为禁用文本框',
         await douyinItem.locator('input').count() === 1
         && await douyinItem.locator('input').getAttribute('readonly') !== null
         && await douyinItem.locator('.idea-douyin-readonly-input').count() === 1
         && await douyinItem.locator('.form-tip').count() === 0)
      ok('无绑定计划的创意删除按钮可点',
         !(await row2.locator('.adm-cell-actions button').filter({ hasText: '删除' }).first().isDisabled()))
      await editDlg.getByRole('button', { name: '保存', exact: true }).click()
      await page.waitForTimeout(900)
      const saved = await page.evaluate(async ({ t, id }) => {
        const r = await fetch('/api/ideas/' + id, { headers: { Authorization: 'Bearer ' + t } })
        return r.ok ? await r.json() : null
      }, { t: token, id: testIdeaId })
      ok('编辑保存后创意仍存在', saved && saved.id === testIdeaId, saved && saved.id)
    }

    /* ---------- 5.5 配置中心：即时生效 / 无保存按钮 / 删除确认 ---------- */
    section('5.5 配置中心：即时生效与删除确认')
    resp = await page.goto(BASE + '/settings', { waitUntil: 'domcontentloaded' })
    await page.waitForTimeout(800)
    body = await text(page.locator('body'))
    ok('配置中心无保存配置按钮', !body.includes('保存配置'), body.slice(0, 100))
    ok('配置中心无恢复默认按钮', !body.includes('恢复默认'), body.slice(0, 100))
    const siteBefore = await page.evaluate(async (t) => {
      const h = { Authorization: 'Bearer ' + t }
      return (await (await fetch('/api/settings/site', { headers: h })).json()).site.name
    }, token)
    const siteInput = page.locator('.settings-card--fixed').first().locator('input').first()
    await siteInput.fill('__SMOKE_FRONT__即时保存')
    await siteInput.blur()
    await page.waitForTimeout(400)
    const siteAfter = await page.evaluate(async (t) => {
      const h = { Authorization: 'Bearer ' + t }
      return (await (await fetch('/api/settings/site', { headers: h })).json()).site.name
    }, token)
    ok('失焦后配置即时保存', siteAfter === '__SMOKE_FRONT__即时保存', siteAfter)
    await page.evaluate(async (a) => {
      const h = { 'Content-Type': 'application/json', Authorization: 'Bearer ' + a.t }
      await fetch('/api/settings', { method: 'PUT', headers: h, body: JSON.stringify({ key: 'site', value: { name: a.name } }) })
    }, { t: token, name: siteBefore })
    // 自动更新机制：配置面板与时间控件
    await page.locator('.settings-tabs .el-tabs__item').filter({ hasText: '自动更新' }).click()
    await page.waitForTimeout(300)
    const autoTabBody = await text(page.locator('.settings-card--fixed').first())
    ok('配置中心含自动更新机制', autoTabBody.includes('启用每日自动更新')
       && autoTabBody.includes('每天执行时间') && !autoTabBody.includes('降级采集作品数'),
       autoTabBody.slice(0, 160))
    ok('自动更新规则说明完整', autoTabBody.includes('离线账号不执行自动更新任务')
       && autoTabBody.includes('更新范围：账号数据') && autoTabBody.includes('历史快照'),
       autoTabBody.slice(0, 260))
    const ruleItems = await page.locator('.auto-update-rules li').count()
    ok('自动更新规则为三条列表', ruleItems === 3, 'ruleItems=' + ruleItems)
    await page.locator('.settings-tabs .el-tabs__item').filter({ hasText: '站点信息' }).click()
    await page.waitForTimeout(200)

    const origPlatforms = await page.evaluate(async (t) => {
      const h = { Authorization: 'Bearer ' + t }
      return (await (await fetch('/api/settings/platforms', { headers: h })).json()).platforms || []
    }, token)
    await page.evaluate(async (a) => {
      const h = { 'Content-Type': 'application/json', Authorization: 'Bearer ' + a.t }
      await fetch('/api/settings', { method: 'PUT', headers: h, body: JSON.stringify({
        key: 'platforms', value: a.list.concat([{ name: '__SMOKE_FRONT__临时平台', color: '#123456', image: '', display: 'full' }])
      }) })
    }, { t: token, list: origPlatforms })
    await page.reload({ waitUntil: 'domcontentloaded' })
    await page.waitForTimeout(700)
    await page.locator('.settings-tabs .el-tabs__item').filter({ hasText: '创作平台' }).click()
    await page.waitForTimeout(300)
    const visibleRows = page.locator('.option-row.is-option:visible')
    const platformIconRadius = await visibleRows.first().locator('.adm-uploader-box').first()
      .evaluate((e) => getComputedStyle(e).borderRadius)
    ok('平台图标为正圆', platformIconRadius.includes('999px'), platformIconRadius)
    const rowBefore = await visibleRows.count()
    const lastRow = visibleRows.last()
    await lastRow.locator('button').click()
    await page.waitForTimeout(200)
    ok('删除确认弹窗出现', await page.locator('.adm-confirm-overlay').count() === 1)
    await page.locator('.adm-confirm-btn.is-primary').click()
    await page.waitForTimeout(900)
    ok('确认后弹窗立即关闭', await page.locator('.adm-confirm-overlay').count() === 0)
    ok('平台删除后即时生效', await visibleRows.count() === rowBefore - 1,
       'before=' + rowBefore + ' after=' + await visibleRows.count())
    await page.evaluate(async (a) => {
      const h = { 'Content-Type': 'application/json', Authorization: 'Bearer ' + a.t }
      await fetch('/api/settings', { method: 'PUT', headers: h, body: JSON.stringify({ key: 'platforms', value: a.list }) })
    }, { t: token, list: origPlatforms })

    /* ---------- 5.6 我的账号：历史快照入口 ---------- */
    section('5.6 我的账号：历史快照入口')
    resp = await page.goto(BASE + '/publish-accounts', { waitUntil: 'domcontentloaded' })
    await page.waitForTimeout(900)
    body = await text(page.locator('body'))
    ok('我的账号页打开', resp.status() === 200 && body.includes('我的账号'))
    const accRows = await page.locator('.el-table__body tr.el-table__row').count()
    const snapBtns = page.locator('.adm-cell-actions button').filter({ hasText: '快照' })
    ok('账号行含历史快照入口', accRows === 0 ? await snapBtns.count() === 0 : await snapBtns.count() >= 1,
       'rows=' + accRows + ' buttons=' + await snapBtns.count())
    // 增量角标：三列常驻，有快照渲染 ± 值；无变化 / 无快照显示 0 占位
    const apiAccounts = await page.evaluate(async (t) =>
      (await (await fetch('/api/publish-accounts', { headers: { Authorization: 'Bearer ' + t } })).json()), token)
    const badgeCount = await page.locator('.delta-badge').count()
    const flatTexts = await page.locator('.delta-badge.is-flat').allInnerTexts()
    ok('三列增量角标常驻渲染', accRows === 0 ? badgeCount === 0 : badgeCount >= accRows * 3,
       'rows=' + accRows + ' badges=' + badgeCount)
    ok('无变化指标显示 0 占位', flatTexts.every((t) => t.trim() === '0'),
       'flat=' + flatTexts.length + ' texts=' + flatTexts.join(','))
    if (badgeCount > 0) {
      // 红涨绿跌用彩色底色 + 高亮文字；无变化的 0 占位保持透明底，不参与此项断言
      const coloredBadge = page.locator('.delta-badge.is-up, .delta-badge.is-down').first()
      if (await coloredBadge.count()) {
        const badgeStyle = await coloredBadge.evaluate((el) => {
          const s = getComputedStyle(el)
          return { bg: s.backgroundColor, color: s.color, radius: s.borderRadius }
        })
        ok('增减气泡为彩色底色高亮数字', badgeStyle.bg !== 'rgba(0, 0, 0, 0)'
           && badgeStyle.color !== 'rgb(192, 198, 207)', JSON.stringify(badgeStyle))
      } else {
        ok('无变化时气泡保持透明占位', true, '本轮无增减数据')
      }
      const badgeScale = await page.locator('.delta-badge').first().evaluate((el) => {
        const num = el.parentElement.querySelector('.adm-cell-num')
        const ns = getComputedStyle(num)
        return {
          badgeFont: parseFloat(getComputedStyle(el).fontSize),
          badgeHeight: Math.round(el.getBoundingClientRect().height),
          numFont: parseFloat(ns.fontSize),
          numWeight: ns.fontWeight
        }
      })
      ok('气泡字号小于数字且尺寸紧凑', badgeScale.badgeFont < badgeScale.numFont
         && badgeScale.badgeHeight <= 16 && badgeScale.numWeight === '600', JSON.stringify(badgeScale))
    }
    if (await snapBtns.count() > 0) {
      await snapBtns.first().click()
      await page.waitForTimeout(500)
      const snapDlg = page.locator('.el-dialog:visible').filter({ hasText: '历史快照' })
      ok('历史快照弹窗可打开', await snapDlg.count() === 1)
      const snapHeaders = (await snapDlg.locator('th .cell').allInnerTexts()).map((t) => t.trim())
      ok('快照含作品数量与账号指标', ['作品数量', '获赞', '粉丝', '采集作品'].every((s) => snapHeaders.includes(s)),
         snapHeaders.join('|'))
      const snapClose = snapDlg.locator('.el-dialog__headerbtn').first()
      if (await snapClose.count()) await snapClose.click()
      else await page.keyboard.press('Escape')
      await page.waitForTimeout(200)
    }

    /* ---------- 6. 视频创作：列表列 / 状态校验 / 编辑弹窗 ---------- */
    section('6. 视频创作：列结构 / 状态完整性校验 / 编辑弹窗')
    resp = await page.goto(BASE + '/productions', { waitUntil: 'domcontentloaded' })
    await page.waitForTimeout(900)
    body = await text(page.locator('body'))
    ok('视频创作页打开', resp.status() === 200 && body.includes('视频创作'))
    const prodStatLabels = (await page.locator('.stat-row .adm-stat .adm-stat-label').allInnerTexts()).map((t) => t.trim())
    ok('创作统计标签扩展为五项', prodStatLabels.length === 5
       && ['创作总量', '制作中', '待发布', '已废弃', '已发布'].every((s) => prodStatLabels.includes(s)),
       prodStatLabels.join('|'))
    const prodHeaders = (await page.locator('.el-table__header th .cell').allInnerTexts()).map((t) => t.trim())
    ok('含创作时间列', prodHeaders.includes('创作时间'), prodHeaders.join('|'))
    ok('话题标签列已取消', !prodHeaders.includes('话题标签'), prodHeaders.join('|'))
    ok('视频名称列改名参考视频', prodHeaders.includes('参考视频') && !prodHeaders.includes('视频名称'), prodHeaders.join('|'))
    ok('使用资产列改名人物模型', prodHeaders.includes('人物模型') && !prodHeaders.includes('使用资产'), prodHeaders.join('|'))
    ok('状态列去掉下拉箭头', await page.locator('.status-edit-caret').count() === 0,
       'carets=' + await page.locator('.status-edit-caret').count())
    // 状态标签只做展示：不再有点击按钮，状态操作全部合并进「发布」弹窗
    ok('状态列不再提供点击按钮', await page.locator('.prod-status-btn').count() === 0,
       'statusBtns=' + await page.locator('.prod-status-btn').count())
    const prodRows = await page.locator('.el-table__body tr.el-table__row').count()

    // 造一条制作中记录，并准备一个发布账号用于「确认完成」时的绑定验证
    const testProd = await page.evaluate(async (t) => {
      const headers = { 'Content-Type': 'application/json', Authorization: 'Bearer ' + t }
      const cats = await (await fetch('/api/categories', { headers })).json()
      let chars = await (await fetch('/api/characters?scope=all', { headers })).json()
      // 空库无资产时自建一条，避免依赖预置数据（手动新建制作要求至少一项人物模型）
      if (!Array.isArray(chars) || chars.length === 0) {
        const cr = await fetch('/api/characters', {
          method: 'POST', headers,
          body: JSON.stringify({ name: '__SMOKE_FRONT__资产', description: '冒烟临时资产' })
        })
        if (cr.ok) chars = [await cr.json()]
      }
      const catId = Array.isArray(cats) && cats.length ? cats[0].id : null
      const chId = Array.isArray(chars) && chars.length ? chars[0].id : null
      const body = {
        title: '__SMOKE_FRONT__制作校验', status: '制作中',
        platform: '硬核', category_id: catId,
        douyin_url: 'https://www.douyin.com/video/__SMOKE__123',
        prompt: [{ seg: '', text: '临时提示词' }],
        characters: chId ? [{ character_id: chId, role: '主角', sort: 0 }] : []
      }
      const r = await fetch('/api/productions', {
        method: 'POST', headers, body: JSON.stringify(body)
      })
      if (!r.ok) return null
      const prod = await r.json()
      let account = null
      const ar = await fetch('/api/publish-accounts?scope=all', { headers })
      if (ar.ok) {
        const list = await ar.json()
        account = (Array.isArray(list) ? list : []).find((a) => a.name === '__SMOKE_FRONT__账号') || null
      }
      if (!account) {
        const cr = await fetch('/api/publish-accounts', {
          method: 'POST', headers,
          body: JSON.stringify({ name: '__SMOKE_FRONT__账号', update_rhythm: '日更', status: '正常' })
        })
        if (cr.ok) account = await cr.json()
      }
      return { id: prod.id, accountId: account && account.id }
    }, token)
    const testProdId = testProd && testProd.id
    ok('API 造制作中测试记录成功', !!testProdId, testProdId ? 'id=' + testProdId : String(testProd))
    let createdProdId = null
    let editingProdId = null
    if (testProdId) {
      await page.reload({ waitUntil: 'domcontentloaded' })
      await page.waitForTimeout(900)
      const prow = page.locator('.el-table__body tr').filter({ hasText: '__SMOKE_FRONT__制作校验' }).first()
      ok('测试制作记录行渲染', await prow.count() === 1)
      const actionTexts = (await prow.locator('.adm-cell-actions button').allInnerTexts()).map((s) => s.trim())
      ok('操作栏只保留发布（无编辑/删除）',
         actionTexts.includes('发布') && !actionTexts.includes('编辑') && !actionTexts.includes('删除'),
         actionTexts.join('|'))

      // 点「发布」打开合并弹窗：原编辑功能 + 原状态点击弹窗
      await prow.getByRole('button', { name: '发布' }).click()
      await page.waitForTimeout(700)
      const dlg = page.locator('.edit-dialog:visible')
      ok('发布按钮打开合并弹窗', await dlg.count() === 1)
      const openBtns = (await dlg.locator('.edit-dialog-footer button').allInnerTexts()).map((s) => s.trim())
      ok('制作中底部为创作完成/创作删除', openBtns.includes('创作完成') && openBtns.includes('创作删除'), openBtns.join(','))
      const reqLabels = (await dlg.locator('.el-form-item.is-required .el-form-item__label').allInnerTexts()).map((s) => s.trim())
      ok('除备注外制作字段均必填', ['人物模型', '创作平台', '提示词'].every((s) => reqLabels.includes(s))
         && !reqLabels.includes('备注'), reqLabels.join('|'))
      ok('确认弹窗无横向滚动条', await dlg.locator('.el-dialog__body').evaluate(el => el.scrollWidth <= el.clientWidth + 1))
      ok('参考视频只读展示（无输入框）', await dlg.locator('.ref-video-view input, .ref-video-view textarea').count() === 0)
      ok('参考视频封面展示', await dlg.locator('.ref-video-view .ref-cover').count() === 1)
      ok('编辑弹窗隐藏抖音链接', await dlg.locator('.ref-url').count() === 0)
      ok('参考视频标题可点击跳转', await dlg.locator('.ref-title-link').count() === 1,
         await dlg.locator('.ref-title-link').getAttribute('href').catch(() => ''))
      ok('只读项位于参考视频卡片内', await dlg.locator('.ref-video-view .readonly-row').count() === 1)
      ok('只读项无小标题文字', await dlg.locator('.readonly-row .readonly-label').count() === 0)
      const readonlyTexts = (await dlg.locator('.readonly-row .readonly-item').allInnerTexts()).map((x) => x.trim())
      ok('只读项顺序为类型/制作人/状态', readonlyTexts.length === 3, readonlyTexts.join('|'))
      ok('编辑弹窗人物模型为图片卡片（无下拉）',
         await dlg.locator('.model-selected-item .model-selected-cover').count() >= 1
         && await dlg.locator('.el-form-item').filter({ hasText: '人物模型' }).locator('.el-select').count() === 0)
      // 创作平台选中后文本框内前缀显示平台图标（OptionBadge）
      const platItem = dlg.locator('.el-form-item').filter({ hasText: '创作平台' })
      ok('创作平台选中值前缀显示图标',
         await platItem.locator('.el-select__prefix .option-badge').count() === 1,
         'prefix badge=' + await platItem.locator('.el-select__prefix .option-badge').count())
      const addBox = await dlg.locator('.model-add').boundingBox()
      const cardBox = await dlg.locator('.model-selected-item').first().boundingBox()
      ok('人物模型选择占位仅图标且与图片卡片同尺寸',
         (await dlg.locator('.model-add').innerText()).trim() === ''
         && addBox && cardBox && Math.abs(addBox.width - cardBox.width) <= 2
         && Math.abs(addBox.height - cardBox.height) <= 2,
         'add=' + (addBox && addBox.width + 'x' + addBox.height)
         + ' card=' + (cardBox && cardBox.width + 'x' + cardBox.height))
      await dlg.locator('.model-add').click()
      await page.waitForTimeout(350)
      const picker = page.locator('.model-picker-dialog:visible')
      ok('人物模型选择弹窗展示全部资产', await picker.count() === 1
         && await picker.locator('.model-picker-item .model-picker-cover').count() >= 1)
      const beforePick = await dlg.locator('.model-selected-item').count()
      const unselected = picker.locator('.model-picker-item:not(.is-selected)').first()
      let expectedPick = beforePick
      if (await unselected.count()) {
        await unselected.click()
        expectedPick += 1
      }
      await picker.getByRole('button', { name: /确定/ }).click()
      await page.waitForTimeout(400)
      ok('确定后人物模型写回编辑弹窗', await dlg.locator('.model-selected-item').count() === expectedPick,
         'expected=' + expectedPick)
      const beforeRemove = await dlg.locator('.model-selected-item').count()
      await dlg.locator('.model-remove').first().click()
      await page.waitForTimeout(200)
      ok('已选人物模型可删除重新选择', await dlg.locator('.model-selected-item').count() === beforeRemove - 1)
      // 人物模型为必填，删除后重新选回，后续确认完成才能通过校验
      if (!(await dlg.locator('.model-selected-item').count())) {
        await dlg.locator('.model-add').click()
        await page.waitForTimeout(300)
        const againPicker = page.locator('.model-picker-dialog:visible')
        await againPicker.locator('.model-picker-item').first().click()
        await againPicker.getByRole('button', { name: /确定/ }).click()
        await page.waitForTimeout(300)
      }
      const promptTa = dlg.locator('.prompt-textarea textarea')
      ok('提示词为单段 textarea', await promptTa.count() === 1)
      ok('提示词上限 2500 字', await promptTa.getAttribute('maxlength') === '2500',
         await promptTa.getAttribute('maxlength'))
      ok('制作人只读（无下拉）', await dlg.locator('.el-form-item').filter({ hasText: '制作人' }).locator('.el-select').count() === 0)
      ok('状态只读（无下拉）', await dlg.locator('.el-form-item').filter({ hasText: '状态' }).locator('.el-select').count() === 0)
      editingProdId = testProdId
      ok('发布弹窗不提供独立取消发布按钮',
         await dlg.getByRole('button', { name: '取消发布', exact: true }).count() === 0)
      // 发布账号：当前版本在表单项中选择，确认弹含发布账号字段与账号名称即可
      if (testProd.accountId) {
        const dlgText = (await dlg.innerText()).replace(/\s+/g, ' ')
        ok('发布弹窗展示发布账号字段', /发布账号/.test(dlgText), dlgText.slice(0, 160))
      }
      await dlg.getByRole('button', { name: '创作完成' }).click()
      await page.waitForTimeout(800)
      const completed = await page.evaluate(async ({ t, id }) => {
        const r = await fetch('/api/productions/' + id, { headers: { Authorization: 'Bearer ' + t } })
        return r.ok ? await r.json() : null
      }, { t: token, id: testProdId })
      ok('确认完成后状态为待发布', completed && completed.status === '待发布', completed && completed.status)

      // 待发布：同一发布弹窗提供返工 / 废弃
      await page.reload({ waitUntil: 'domcontentloaded' })
      await page.waitForTimeout(900)
      await page.locator('.el-table__body tr').filter({ hasText: '__SMOKE_FRONT__制作校验' }).first()
        .getByRole('button', { name: '发布' }).click()
      await page.waitForTimeout(600)
      const dlg2 = page.locator('.edit-dialog:visible')
      await dlg2.locator('.edit-dialog-footer button').first().waitFor({ state: 'visible', timeout: 5000 }).catch(() => {})
      const dlg2Btns = (await dlg2.locator('.edit-dialog-footer button').allInnerTexts()).map((x) => x.trim())
      ok('待发布弹窗已打开', await dlg2.count() === 1, 'dlg=' + await dlg2.count())
      ok('待发布底部含废弃/创作更新/创作删除',
         ['废弃', '创作更新', '创作删除'].every((x) => dlg2Btns.includes(x)), dlg2Btns.join(','))
      await page.keyboard.press('Escape')
      await page.waitForTimeout(300)
    }

    // 待发布→废弃→还原待发布，全部在「发布」弹窗内完成
    if (testProdId) {
      await page.reload({ waitUntil: 'domcontentloaded' })
      await page.waitForTimeout(900)
      await page.locator('.el-table__body tr').filter({ hasText: '__SMOKE_FRONT__制作校验' }).first()
        .getByRole('button', { name: '发布' }).click()
      await page.waitForTimeout(600)
      const sd = page.locator('.edit-dialog:visible')
      ok('待发布打开发布弹窗', await sd.count() === 1)
      const dlgBody = await text(sd.locator('.ref-video-view'))
      ok('弹窗按编辑弹窗样式展示创意视频卡片',
         await sd.locator('.ref-video-view .ref-cover').count() === 1
         && dlgBody.includes('__SMOKE_FRONT__制作校验'), dlgBody.slice(0, 120))
      ok('弹窗提示创作更新与废弃语义',
         /创作更新/.test(await text(sd)) && /废弃/.test(await text(sd)))

      // 注入大量标签，验证标题不被挤压、标签单行折叠为 +N
      await page.evaluate(() => {
        const vueApp = document.querySelector('#app')?.__vue_app__
        if (!vueApp) return
        const seen = new Set()
        function visit(inst, d) {
          if (!inst || d > 20 || (inst.uid != null && seen.has(inst.uid))) return false
          if (inst.uid != null) seen.add(inst.uid)
          const st = inst.setupState
          if (st?.edit && st.edit.visible) {
            st.edit.form.tags = Array.from({ length: 12 }, (_, i) => '话题' + i)
            return true
          }
          const ch = inst.children
          if (Array.isArray(ch)) { for (const c of ch) { if (c.component && visit(c.component, d + 1)) return true; if (c.__vnode && visit(c.__vnode.component, d + 1)) return true } }
          if (inst.subTree && visitVNode(inst.subTree, d + 1)) return true
          return false
        }
        function visitVNode(vn, d) {
          if (!vn || d > 20) return false
          if (vn.component && visit(vn.component, d)) return true
          const ch = vn.children
          if (Array.isArray(ch)) { for (const c of ch) { if (c && typeof c === 'object' && visitVNode(c, d + 1)) return true } }
          return false
        }
        visit(vueApp._instance, 0)
      })
      await page.waitForTimeout(300)
      const cardLayout = await sd.locator('.ref-video-view').evaluate((el) => {
        const title = el.querySelector('.ref-title')
        const cell = el.querySelector('.tag-cell:not(.tag-cell--measure)')
        const chips = Array.from(cell.querySelectorAll('.adm-tag-chip'))
        const tops = chips.map((c) => Math.round(c.getBoundingClientRect().top))
        return {
          titleVisible: title.getBoundingClientRect().height > 0 && title.textContent.includes('__SMOKE_FRONT__制作校验'),
          chipCount: chips.length,
          rows: new Set(tops).size,
          hasMore: chips.some((c) => c.classList.contains('is-more')),
          cellHeight: Math.round(cell.getBoundingClientRect().height)
        }
      })
      ok('参考视频标题不被标签挤压且可见', cardLayout.titleVisible, JSON.stringify(cardLayout))
      ok('标签最多一行且溢出显示 +N',
         cardLayout.rows === 1 && cardLayout.hasMore && cardLayout.cellHeight <= 24, JSON.stringify(cardLayout))
      const abandonCls = await sd.locator('.edit-dialog-footer button').filter({ hasText: /^废弃$/ }).first().getAttribute('class')
      ok('废弃按钮使用红色样式', abandonCls.includes('el-button--danger') && abandonCls.includes('is-plain'), abandonCls)
      await sd.getByRole('button', { name: '废弃', exact: true }).click()
      await page.waitForTimeout(700)
      const shelved = await page.evaluate(async ({ t, id }) => {
        const r = await fetch('/api/productions/' + id, { headers: { Authorization: 'Bearer ' + t } })
        return r.ok ? await r.json() : null
      }, { t: token, id: testProdId })
      ok('弹窗内选择废弃后状态写入废弃', shelved && shelved.status === '废弃', shelved && shelved.status)
      await page.reload({ waitUntil: 'domcontentloaded' })
      await page.waitForTimeout(900)
      const shelvedRow = page.locator('.el-table__body tr').filter({ hasText: '__SMOKE_FRONT__制作校验' }).first()
      ok('视频创作列表显示已废弃', (await shelvedRow.innerText()).includes('已废弃'))
      await shelvedRow.getByRole('button', { name: '发布' }).click()
      await page.waitForTimeout(600)
      const restoreDlg = page.locator('.edit-dialog:visible')
      ok('已废弃打开发布弹窗显示还原', await restoreDlg.getByRole('button', { name: '还原' }).count() === 1)
      await restoreDlg.getByRole('button', { name: '还原' }).click()
      await page.waitForTimeout(700)
      const restored = await page.evaluate(async ({ t, id }) => {
        const r = await fetch('/api/productions/' + id, { headers: { Authorization: 'Bearer ' + t } })
        return r.ok ? await r.json() : null
      }, { t: token, id: testProdId })
      ok('还原后状态为待发布', restored && restored.status === '待发布', restored && restored.status)
    }

    /* ---------- 6b. 页头新增创作：不依赖参考视频 ---------- */
    section('6b. 页头新增创作：必填校验 / 默认值')
    await page.reload({ waitUntil: 'domcontentloaded' })
    await page.waitForTimeout(900)
    const createBtn = page.getByRole('button', { name: '新增创作' })
    ok('页头存在新增创作按钮', await createBtn.count() === 1)
    const btnPos = await page.evaluate(() => {
      const btn = Array.from(document.querySelectorAll('button')).find((b) => (b.textContent || '').includes('新增创作'))
      if (!btn) return null
      const kids = Array.from(btn.parentElement.children)
      return { isLast: kids[kids.length - 1] === btn || kids[kids.length - 1].contains(btn), count: kids.length }
    })
    ok('新增创作按钮位于页头最右侧', btnPos && btnPos.isLast, JSON.stringify(btnPos))
    if (await createBtn.count() === 1) {
      await createBtn.click()
      await page.waitForTimeout(600)
      const cdlg = page.locator('.edit-dialog:visible')
      ok('新建弹窗打开', await cdlg.count() === 1)
      // 矮屏兼容：底部操作区 sticky 吸附，长表单滚动时按钮常驻可见
      ok('编辑弹窗底部按钮区 sticky 吸附（矮屏可见）',
         await cdlg.locator('.edit-dialog-footer').evaluate((el) => getComputedStyle(el).position) === 'sticky')
      const cLabels = await cdlg.locator('.el-form-item__label').allTextContents()
      ok('新建弹窗不显示封面/作者/创作人', !cLabels.some((l) => /封面|作者|创作人/.test(l)), cLabels.join(','))
      // 必填校验：直接提交应被拦截
      await cdlg.locator('.edit-dialog-footer button').filter({ hasText: /^创建$/ }).click()
      await page.waitForTimeout(400)
      ok('缺字段时创建被拦截', await cdlg.count() === 1)
      // 填完整
      const cform = cdlg.locator('.el-form')
      const inputs = cform.locator('input[type="text"]')
      await cform.locator('.el-form-item').filter({ hasText: '视频名称' }).locator('input').first().fill('__SMOKE_FRONT__新建制作')
      // 下拉统一用键盘导航：点开 -> 选第一项 -> 关闭，避免浮层拦截
      async function pickFirstOption(label) {
        const sel = cform.locator('.el-form-item').filter({ hasText: label }).locator('.el-select').first()
        await sel.click()
        await page.waitForTimeout(250)
        await page.keyboard.press('ArrowDown')
        await page.keyboard.press('Enter')
        await page.waitForTimeout(200)
      }
      await pickFirstOption('类型')
      // 人物模型为图片选择器：点「选择人物模型」→ 选中首项 → 确定（无下拉）
      await cdlg.locator('.model-add').first().click()
      await page.waitForTimeout(350)
      const createPicker = page.locator('.model-picker-dialog:visible')
      ok('新建弹窗人物模型为图片选择器', await createPicker.count() === 1)
      if (await createPicker.count()) {
        const firstModel = createPicker.locator('.model-picker-item').first()
        if (await firstModel.count()) await firstModel.click()
        await createPicker.getByRole('button', { name: /确定/ }).click()
        await page.waitForTimeout(300)
      }
      ok('新建弹窗已选人物模型写回', await cdlg.locator('.model-selected-item').count() >= 1)
      await pickFirstOption('创作平台')
      // 新增创作弹窗现要求发布账号必填（远端新功能），用键盘选择第一项
      await pickFirstOption('发布账号')
      await cform.locator('.prompt-textarea textarea').fill('新建制作提示词')
      await cdlg.locator('.edit-dialog-footer button').filter({ hasText: /^创建$/ }).click()
      await page.waitForTimeout(900)
      const created = await page.evaluate(async ({ t }) => {
        const r = await fetch('/api/productions?keyword=' + encodeURIComponent('__SMOKE_FRONT__新建制作'), {
          headers: { Authorization: 'Bearer ' + t }
        })
        const d = r.ok ? await r.json() : null
        return d && d.items && d.items[0] ? d.items[0] : null
      }, { t: token })
      createdProdId = created && created.id
      ok('新建制作成功写入后端', !!createdProdId, createdProdId ? 'id=' + createdProdId : 'none')
      ok('新建封面为默认图', created && created.cover === '/placeholder.svg', created && created.cover)
      ok('新建状态为制作中', created && created.status === '制作中', created && created.status)
      ok('新建有开始时间', !!(created && created.produced_at), created && created.produced_at)
      ok('新建作者为当前登录者', !!(created && created.author), created && created.author)
      ok('新建创作人存在', !!(created && created.owner_id), created && created.owner_id)
      ok('新建创作无参考视频标识', !!created && !created.idea_id && !created.douyin_url)
      await page.reload({ waitUntil: 'domcontentloaded' })
      await page.waitForTimeout(800)
      const newRow = page.locator('.el-table__body tr').filter({ hasText: '__SMOKE_FRONT__新建制作' }).first()
      ok('无参考视频创作第二行显示@无参考视频创作',
         await newRow.locator('.idea-author').innerText() === '@无参考视频创作',
         await newRow.locator('.idea-author').innerText().catch(() => 'none'))
    }

    /* ---------- 7. 发布数据页 ---------- */
    section('7. 发布数据页')
    // 造一条采集作品，保证详情弹窗相关断言在空库上也能执行
    const detailVideoId = '__SMOKE_FRONT__detail_video'
    const detailAccountKey = await page.evaluate(async ({ t, vid }) => {
      const headers = { 'Content-Type': 'application/json', Authorization: 'Bearer ' + t }
      const ar = await fetch('/api/publish-accounts', { headers })
      const accs = ar.ok ? await ar.json() : []
      const acc = accs.find((a) => a.name === '__SMOKE_FRONT__账号') || accs[0]
      await fetch('/api/publish-stats/import-douyin', {
        method: 'POST', headers,
        body: JSON.stringify({ videos: [{
          video_id: vid, title: '__SMOKE_FRONT__详情测试', plays: 581, likes: 54,
          comments: 3, collects: 5, shares: 2, duration: 11.3,
          account_id: acc && acc.id, account_name: acc && acc.name, data_status: '正常'
        }] })
      })
      return acc ? 'id:' + acc.id : ''
    }, { t: token, vid: detailVideoId })
    if (detailAccountKey) {
      await page.evaluate((key) => {
        localStorage.setItem('publish-stats:list-state', JSON.stringify({
          dataStatus: '', selectedAccount: key, page: 1, pageSize: 12
        }))
      }, detailAccountKey)
    }
    resp = await page.goto(BASE + '/publish-stats', { waitUntil: 'domcontentloaded' })
    await page.waitForTimeout(900)
    body = await text(page.locator('body'))
    ok('发布数据页打开', resp.status() === 200 && body.includes('发布数据'))
    ok('展示数据指标', body.includes('播放') && body.includes('点赞'))
    // 加载骨架与真实表格互斥：is-loading 时表格必须隐藏，避免出现空白表格
    const loadingWrapDisplay = await page.evaluate(() => {
      const card = document.querySelector('.adm-card--table')
      if (!card) return 'no-card'
      card.classList.add('is-loading')
      const wrap = card.querySelector('.adm-table-wrap')
      const display = wrap ? getComputedStyle(wrap).display : 'no-wrap'
      card.classList.remove('is-loading')
      return display
    })
    ok('加载时骨架替代表格（无空白表格）', loadingWrapDisplay === 'none', 'display=' + loadingWrapDisplay)

    const tableHeaders = await page.locator('.adm-card--table .el-table__header th .cell').allTextContents()
    const pubHeaders = tableHeaders.map((h) => h.trim())
    ok('分类列已去掉、状态列改为发布状态', pubHeaders.includes('发布状态')
       && !pubHeaders.includes('分类') && !pubHeaders.includes('创作发布'), pubHeaders.join('/'))
    ok('发布数据表含视频数据列', pubHeaders.includes('视频数据'), pubHeaders.join('/'))
    ok('发布数据操作栏仅保留详情（取消删除）',
       await page.locator('.adm-card--table .el-table__body .adm-cell-actions button')
         .filter({ hasText: '删除' }).count() === 0
       && await page.locator('.adm-card--table .el-table__body .adm-cell-actions button')
         .filter({ hasText: '详情' }).count() >= 0)
    const recDetailBtn = page.locator('.adm-card--table .el-table__body .adm-cell-actions button')
      .filter({ hasText: '详情' }).first()
    if (await recDetailBtn.count()) {
      await recDetailBtn.click()
      await page.waitForTimeout(500)
      const recDlg = page.locator('.record-dialog:visible')
      ok('作品数据详情标题渲染', await recDlg.locator('.rec-head-title').count() === 1)
      const titleLink = recDlg.locator('a.rec-head-title')
      if (await titleLink.count()) {
        const href = (await titleLink.getAttribute('href')) || ''
        ok('作品详情标题跳转抖音作品', /^https:\/\/www\.douyin\.com\/video\//.test(href), href)
      }
      // 编辑按钮收进「补充指标」标题行右侧，采用紧凑链接样式
      ok('补充指标标题行含紧凑操作区', await recDlg.locator('.rec-section-actions').count() === 1)
      const recActions = recDlg.locator('.rec-section-actions').first()
      const recEditBtn = recActions.getByRole('button', { name: '编辑' })
      ok('详情编辑按钮为链接小按钮且不在底部',
         await recEditBtn.count() === 1
         && /is-link/.test((await recEditBtn.getAttribute('class')) || '')
         && await recDlg.locator('.el-dialog__footer').count() === 0,
         (await recEditBtn.getAttribute('class')) || 'no-class')
      const recSyncBtn = recActions.getByRole('button', { name: '同步' })
      if (await recSyncBtn.count()) {
        ok('详情同步按钮为链接小按钮', /is-link/.test((await recSyncBtn.getAttribute('class')) || ''))
      }
      await recEditBtn.click()
      await page.waitForTimeout(250)
      ok('编辑态操作区提供取消与保存',
         await recActions.getByRole('button', { name: '取消' }).count() === 1
         && await recActions.getByRole('button', { name: '保存' }).count() === 1)
      await recActions.getByRole('button', { name: '取消' }).click()
      await page.waitForTimeout(200)
      await page.keyboard.press('Escape')
      await page.waitForTimeout(250)
    }
    // 创作者中心同步入口已按第 71 章迁到「我的账号」页；发布数据页只保留自定义采集
    const creatorBtn = page.getByRole('button', { name: '同步创作者数据' })
    ok('发布数据页不再显示全量同步入口', await creatorBtn.count() === 0)
    ok('发布数据页保留自定义获取抖音数据', await page.getByRole('button', { name: '获取抖音数据' }).count() === 1)
    // 采集弹窗明确提示：部分列表不参与隐藏对账，避免用户误以为勾选多少就隐藏其余
    const fetchBtn = page.getByRole('button', { name: '获取抖音数据' })
    if (await fetchBtn.count()) {
      await fetchBtn.click()
      await page.waitForTimeout(400)
      const fetchDlg = page.locator('.el-dialog:visible').filter({ hasText: '采集条数' })
      ok('采集弹窗提示部分列表不参与隐藏对账',
         await fetchDlg.locator('.auto-limit-tip').count() === 1
         && /部分列表/.test(await fetchDlg.locator('.auto-limit-tip').innerText()))
      await page.keyboard.press('Escape')
      await page.waitForTimeout(250)
    }
    const statusTags = page.locator('.adm-card--table .pub-status-tag')
    if (await statusTags.count()) {
      const tagTexts = await statusTags.allInnerTexts()
      ok('发布状态显示正常/隐藏文字', tagTexts.every((t) => ['正常', '隐藏'].includes(t.trim())), tagTexts.join(','))
      const dotColors = await page.locator('.adm-card--table .pub-status-dot').evaluateAll((els) => els.map((e) => getComputedStyle(e).backgroundColor))
      ok('状态色点使用柔和绿/红', dotColors.every((c) => ['rgb(108, 196, 154)', 'rgb(226, 138, 138)'].includes(c)),
         dotColors.join(','))
    }
    const kpiBefore = await page.locator('.stat-row .adm-stat').first().innerText()
    await page.locator('.adm-status-bar .adm-tab-chip').filter({ hasText: '隐藏' }).click()
    await page.waitForTimeout(500)
    const kpiHidden = await page.locator('.stat-row .adm-stat').first().innerText()
    ok('切换隐藏筛选时KPI与条数保持不变', kpiBefore === kpiHidden, kpiBefore + ' || ' + kpiHidden)
    await page.locator('.adm-status-bar .adm-tab-chip').first().click()
    await page.waitForTimeout(400)

    // 匹配创作记录弹窗：列表都是待发布，不显示"待发布"状态，作者/创作者用标签，仅列表区滚动
    await page.evaluate(() => {
      const vueApp = document.querySelector('#app')?.__vue_app__
      const seen = new Set()
      function visit(inst, d) {
        if (!inst || d > 20 || (inst.uid != null && seen.has(inst.uid))) return
        if (inst.uid != null) seen.add(inst.uid)
        const st = inst.setupState
        if (st?.matchDialog && typeof st.matchDialog === 'object' && 'options' in st.matchDialog) {
          st.matchDialog.visible = true
          st.matchDialog.loading = false
          st.matchDialog.keyword = ''
          st.matchDialog.currentId = null
          st.matchDialog.options = [
            { id: 9001, title: '__SMOKE__匹配项1', author: 'Lu小器', status: '待发布', owner_name: '创作者甲', category_name: '舞蹈' },
            { id: 9002, title: '__SMOKE__匹配项2', author: '小寒', status: '待发布', owner_name: '创作者乙', category_name: '音乐' }
          ]
          return true
        }
        const ch = inst.children
        if (Array.isArray(ch)) { for (const c of ch) { if (c.component && visit(c.component, d + 1)) return true; if (c.__vnode && visit(c.__vnode.component, d + 1)) return true } }
        if (inst.subTree && visitVNode(inst.subTree, d + 1)) return true
        return false
      }
      function visitVNode(vn, d) {
        if (!vn || d > 20) return false
        if (vn.component && visit(vn.component, d)) return true
        const ch = vn.children
        if (Array.isArray(ch)) { for (const c of ch) { if (c && typeof c === 'object' && visitVNode(c, d + 1)) return true } }
        return false
      }
      visit(vueApp._instance, 0)
    })
    await page.waitForTimeout(500)
    const mdlg = page.locator('.match-dialog:visible')
    ok('匹配弹窗可打开', await mdlg.count() === 1)
    if (await mdlg.count()) {
      const nums = await mdlg.locator('.match-option:not(.is-current) .auto-nums').allInnerTexts()
      ok('匹配列表不显示待发布状态', nums.every(t => !t.includes('待发布')), nums.join(' | '))
      const authorTexts = await mdlg.locator('.match-option-author').allInnerTexts()
      ok('匹配列表作者用@纯文本展示', authorTexts.length >= 2 && authorTexts.every((t) => t.trim().startsWith('@')),
         authorTexts.join(' | '))
      ok('匹配列表仅创作者用标签', await mdlg.locator('.match-owner-tag').count() >= 2
         && await mdlg.locator('.match-option-author.el-tag').count() === 0,
         'ownerTags=' + await mdlg.locator('.match-owner-tag').count())
      ok('作者后显示配置中心格式视频类型', await mdlg.locator('.match-category-badge').count() >= 2,
         'badges=' + await mdlg.locator('.match-category-badge').count())
      const mLayout = await mdlg.evaluate(el => {
        const r = el.getBoundingClientRect()
        const foot = el.querySelector('.el-dialog__footer')
        return { overflow: r.bottom > innerHeight + 1, footVisible: foot ? foot.getBoundingClientRect().bottom <= innerHeight + 1 : null }
      })
      ok('匹配弹窗高度不溢出且按钮可见', !mLayout.overflow && mLayout.footVisible === true, JSON.stringify(mLayout))
      const scrollInfo = await mdlg.evaluate(el => {
        const body = el.querySelector('.el-dialog__body')
        const list = el.querySelector('.match-options')
        return {
          bodyOverflow: body ? getComputedStyle(body).overflowY : 'missing',
          listOverflow: list ? getComputedStyle(list).overflowY : 'missing',
          bodyScrollable: body ? body.scrollHeight > body.clientHeight + 1 : null
        }
      })
      ok('匹配弹窗仅候选列表滚动（无双滚动条）',
         scrollInfo.bodyOverflow === 'hidden' && scrollInfo.listOverflow === 'auto' && !scrollInfo.bodyScrollable,
         JSON.stringify(scrollInfo))
      ok('未关联时不显示取消关联按钮', await mdlg.getByRole('button', { name: '取消关联' }).count() === 0)
      await page.evaluate(() => {
        const vueApp = document.querySelector('#app')?.__vue_app__
        const seen = new Set()
        function visit(inst, d) {
          if (!inst || d > 20 || (inst.uid != null && seen.has(inst.uid))) return
          if (inst.uid != null) seen.add(inst.uid)
          const st = inst.setupState
          if (st?.matchDialog && 'options' in st.matchDialog) { st.matchDialog.currentId = 9001; return true }
          const ch = inst.children
          if (Array.isArray(ch)) { for (const c of ch) { if (c.component && visit(c.component, d + 1)) return true; if (c.__vnode && visit(c.__vnode.component, d + 1)) return true } }
          if (inst.subTree && visitVNode(inst.subTree, d + 1)) return true
          return false
        }
        function visitVNode(vn, d) {
          if (!vn || d > 20) return false
          if (vn.component && visit(vn.component, d)) return true
          const ch = vn.children
          if (Array.isArray(ch)) { for (const c of ch) { if (c && typeof c === 'object' && visitVNode(c, d + 1)) return true } }
          return false
        }
        visit(vueApp._instance, 0)
      })
      await page.waitForTimeout(200)
      ok('已关联时显示取消关联按钮', await mdlg.getByRole('button', { name: '取消关联' }).count() === 1)
      await page.keyboard.press('Escape')
      await page.waitForTimeout(300)
    }

    /* ---------- 7b. 资产库网格：大屏 / 小屏响应式 ---------- */
    section('7b. 资产库网格响应式（人物资产 / 素材共享）')
    for (const route of ['/characters', '/materials']) {
      const gridSel = route === '/characters' ? '.char-grid' : '.mat-grid'
      const coverSel = route === '/characters' ? '.upload-cover' : '.upload-cover'
      const label = route === '/characters' ? '人物资产' : '素材共享'
      // 大屏：保持原尺寸
      await page.setViewportSize({ width: 1600, height: 950 })
      await page.goto(BASE + route, { waitUntil: 'domcontentloaded' })
      await page.waitForTimeout(500)
      const big = await page.evaluate(({ g, c }) => {
        const grid = document.querySelector(g)
        const cover = document.querySelector(c)
        const cs = grid ? getComputedStyle(grid) : null
        return {
          min: cs ? parseFloat(cs.gridTemplateColumns.split(' ')[0]) : 0,
          cols: cs ? cs.gridTemplateColumns.split(' ').length : 0,
          coverH: cover ? Math.round(cover.getBoundingClientRect().height) : 0,
          scrollW: document.documentElement.scrollWidth,
          clientW: document.documentElement.clientWidth
        }
      }, { g: gridSel, c: coverSel })
      ok(label + '大屏封面保持 200px', big.coverH === 200, 'coverH=' + big.coverH)
      ok(label + '大屏无横向溢出', big.scrollW <= big.clientW + 1, `${big.scrollW}/${big.clientW}`)

      // 小屏：列宽下限与封面高度同步收窄
      await page.setViewportSize({ width: 1280, height: 720 })
      await page.waitForTimeout(400)
      const small = await page.evaluate(({ g, c }) => {
        const grid = document.querySelector(g)
        const cover = document.querySelector(c)
        const cs = grid ? getComputedStyle(grid) : null
        return {
          min: cs ? parseFloat(cs.gridTemplateColumns.split(' ')[0]) : 0,
          cols: cs ? cs.gridTemplateColumns.split(' ').length : 0,
          coverH: cover ? Math.round(cover.getBoundingClientRect().height) : 0,
          scrollW: document.documentElement.scrollWidth,
          clientW: document.documentElement.clientWidth
        }
      }, { g: gridSel, c: coverSel })
      ok(label + '小屏封面收窄至 152px', small.coverH === 152, 'coverH=' + small.coverH)
      ok(label + '小屏列宽小于大屏', small.min < big.min, `big=${big.min} small=${small.min}`)
      ok(label + '小屏列数不少于大屏', small.cols >= big.cols, `big=${big.cols} small=${small.cols}`)
      ok(label + '小屏无横向溢出', small.scrollW <= small.clientW + 1, `${small.scrollW}/${small.clientW}`)
    }
    await page.setViewportSize({ width: 1600, height: 950 })

    /* ---------- 8. 清理测试数据 ---------- */
    await page.evaluate(async ({ t, vid }) => {
      const headers = { Authorization: 'Bearer ' + t }
      const r = await fetch('/api/publish-stats/imports', { headers })
      const list = r.ok ? await r.json() : []
      for (const row of list) {
        if (row.video_id === vid) {
          await fetch('/api/publish-stats/imports/' + row.id, { method: 'DELETE', headers })
        }
      }
    }, { t: token, vid: detailVideoId })
    if (testIdeaId) {
      await page.evaluate(async ({ t, id }) => {
        await fetch('/api/ideas/' + id, { method: 'DELETE', headers: { Authorization: 'Bearer ' + t } })
      }, { t: token, id: testIdeaId })
    }
    if (testProdId) {
      await page.evaluate(async ({ t, id }) => {
        await fetch('/api/productions/' + id, { method: 'DELETE', headers: { Authorization: 'Bearer ' + t } })
      }, { t: token, id: testProdId })
    }
    if (createdProdId) {
      await page.evaluate(async ({ t, id }) => {
        await fetch('/api/productions/' + id, { method: 'DELETE', headers: { Authorization: 'Bearer ' + t } })
      }, { t: token, id: createdProdId })
    }
    await page.evaluate(async (t) => {
      const list = await (await fetch('/api/tags', { headers: { Authorization: 'Bearer ' + t } })).json()
      const ids = (Array.isArray(list) ? list : [])
        .filter((x) => String(x.name || '').startsWith('__SMOKE_FRONT__'))
        .map((x) => x.id)
      // 串行删除，避免并发触发标签引用的竞态
      for (const id of ids) {
        await fetch('/api/tags/' + id, { method: 'DELETE', headers: { Authorization: 'Bearer ' + t } })
      }
      const list2 = await (await fetch('/api/characters?scope=all', { headers: { Authorization: 'Bearer ' + t } })).json()
      const charIds = (Array.isArray(list2) ? list2 : [])
        .filter((x) => String(x.name || '').startsWith('__SMOKE_FRONT__'))
        .map((x) => x.id)
      for (const id of charIds) {
        await fetch('/api/characters/' + id, { method: 'DELETE', headers: { Authorization: 'Bearer ' + t } })
      }
    }, token)

    /* ---------- 9. 控制台 ---------- */
    section('8. 控制台错误检查')
    const realErrors = errors.filter((e) => !/favicon|weather|met\.no|geocoding|net::ERR|Failed to load resource|404/i.test(e))
    ok('无前端运行时异常', realErrors.length === 0, realErrors.slice(0, 5).join(' || ') || 'none')

    await page.screenshot({ path: 'E:/本地项目/AssetsConsole/ai-video-assets/frontend/smoke-publish.png', fullPage: false })
  } finally {
    await browser.close()
  }

  console.log('\n=== 汇总 ===')
  console.log(`PASS=${PASS} FAIL=${FAIL} TOTAL=${PASS + FAIL}`)
  if (FAILED.length) {
    console.log('失败项：')
    FAILED.forEach((f) => console.log('  - ' + f))
  }
  process.exit(FAIL ? 1 : 0)
}

main().catch((e) => { console.error(e); process.exit(2) })

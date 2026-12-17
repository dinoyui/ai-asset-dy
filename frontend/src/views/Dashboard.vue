<template>
  <div class="stack dash" v-loading="loading">
    <PageHeader :icon="DataLine" title="首页" desc="一屏掌握视频制作排期与账号发布表现" />

    <!-- 欢迎条：只保留氛围与今日重点，不抢占数据视线 -->
    <section class="hero">
      <span class="hero-orb hero-orb--one"></span>
      <span class="hero-orb hero-orb--two"></span>
      <div class="hero-inner">
        <div class="hero-copy">
          <div class="hero-eyebrow"><span class="live-dot"></span> 工作台 · {{ weekdayFull }}</div>
          <h2>{{ greeting }}，{{ auth.displayName || '管理员' }}</h2>
          <p>
            {{ creation.is_all ? '今日重点' : `${creatorFilterLabel} 重点` }}：{{ heroStats.idea_unused }} 条创意待排期 ·
            {{ heroStats.schedule_pending }} 条创意已定发布日期 ·
            {{ heroStats.production_making }} 条视频制作中
          </p>
        </div>

        <div class="hero-side">
          <div class="hero-ring" :style="{ '--pct': flowRate }">
            <div class="hero-ring-inner">
              <b>{{ flowRate }}%</b>
              <small>发布完成率</small>
            </div>
          </div>
          <div class="hero-meta">
            <div class="hero-meta-line"><el-icon :size="13"><Calendar /></el-icon>{{ fullDate }} {{ dayPeriod }}</div>
            <div class="hero-meta-line">
              <el-icon :size="13"><component :is="weather.icon" /></el-icon>
              <b>{{ weather.temp }}° {{ weather.text }}</b>
            </div>
            <el-select
              v-model="selectedCity"
              class="city-select"
              value-key="id"
              filterable
              remote
              size="small"
              placeholder="搜索城市"
              :remote-method="searchCities"
              :loading="cityLoading"
              @change="onCityChange"
            >
              <el-option :value="CURRENT_LOCATION" label="使用当前位置" />
              <el-option v-for="city in cityOptions" :key="city.id" :value="city" :label="city.full" />
            </el-select>
          </div>
        </div>
      </div>
    </section>

    <!-- 两条主线：制作排期 / 账号发布数据 -->
    <div class="dash-grid">
        <section class="panel panel--schedule">
          <header class="panel-head">
            <div class="panel-title-wrap">
              <span class="panel-icon panel-icon--blue"><el-icon :size="18"><Calendar /></el-icon></span>
              <div>
                <h3>视频制作排期</h3>
                <p>从创意到发布的产能节奏</p>
              </div>
            </div>
            <div class="panel-head-actions">
              <button class="weekly-plan-btn" @click="openWeeklyPlan">
                <el-icon><Calendar /></el-icon><span>本周创作计划</span>
              </button>
              <FilterSelect
                v-model="selectedCreator"
                class="filter-select filter-select--creator"
                variant="ghost"
                size="small"
                placeholder="创作成员"
                all-value="__all__"
                :options="creatorOptions.map((c) => ({ value: c.key, label: c.name, raw: c }))"
                @change="onCreatorChange"
              >
                <template #prefix>
                  <img v-if="currentCreator?.avatar" class="filter-avatar" :src="currentCreator.avatar" :alt="currentCreator.name" />
                  <span
                    v-else-if="currentCreator"
                    class="filter-avatar"
                    :style="{ background: currentCreator.color || '#4a7cc4' }"
                  >{{ (currentCreator.name || '?').slice(0, 1) }}</span>
                  <span v-else class="filter-avatar filter-avatar--all"><el-icon><User /></el-icon></span>
                </template>
                <template #option="{ option }">
                  <div class="filter-option">
                    <img v-if="option.raw.avatar" class="filter-avatar" :src="option.raw.avatar" :alt="option.raw.name" />
                    <span v-else class="filter-avatar" :style="{ background: option.raw.color || '#e8edf7' }">{{ (option.raw.name || '?').slice(0, 1) }}</span>
                    <span class="filter-option-name">{{ option.raw.name }}</span>
                  </div>
                </template>
              </FilterSelect>
              <button class="panel-link" @click="router.push('/ideas')">
                创意排期 <el-icon><ArrowRight /></el-icon>
              </button>
            </div>
          </header>

          <div class="kpi-grid kpi-grid--4">
            <div v-for="k in scheduleKpis" :key="k.label" class="kpi" :class="`kpi--${k.tone}`">
              <span class="kpi-icon"><el-icon :size="20"><component :is="k.icon" /></el-icon></span>
              <span class="kpi-text">
                <span class="kpi-label">{{ k.label }}</span>
                <b class="kpi-value">{{ k.value }}</b>
              </span>
            </div>
          </div>

          <div class="section-caption">
            <span>近 14 天 · 排期与发布趋势</span>
            <small>按发布日期 / 发布时间统计</small>
          </div>
          <TrendChart :labels="chartLabels" :series="scheduleSeries" />

          <!-- 账号更新提醒：今明两天全部任务 + 漏更，标题行直接展示统计与周计划入口 -->
          <section class="reminder-strip" v-loading="reminderLoading">
            <div class="reminder-head">
              <span class="reminder-title" title="今明两天所有账号的更新任务">
                <el-icon :size="14"><Lightning /></el-icon> {{ dueReminders.length }} 个更新任务
              </span>
              <span class="reminder-summary">今明两天 · 漏更 {{ reminderCounts.overdue }} · 今天 {{ reminderCounts.today }} · 明天 {{ reminderCounts.tomorrow }}</span>
            </div>
            <div class="reminder-track">
              <div
                v-for="item in dueReminders"
                :key="`${item.account_id}-${item.due_date}-${item.task_label}`"
                class="reminder-card"
                :class="[
                  `is-${item.kind || 'today'}`,
                  { 'is-offline': item.is_offline, 'is-overdue': item.kind === 'overdue', 'is-clickable': isOfflineReminder(item) }
                ]"
                :title="item.reason"
                @click="isOfflineReminder(item) && openLogin(item)"
              >
                <img v-if="item.avatar" :src="item.avatar" :alt="item.account_name" />
                <span v-else class="reminder-avatar-empty"><el-icon><User /></el-icon></span>
                <div class="reminder-copy">
                  <div class="reminder-line reminder-line--name">
                    <b :title="item.account_name">{{ item.account_name }}</b>
                  </div>
                  <div class="reminder-line reminder-line--meta">
                    <span class="reminder-owner">@{{ item.responsible_name || '未指定' }}</span>
                    <span class="reminder-rhythm" :style="rhythmTagStyle(item.update_rhythm)">{{ item.update_rhythm || '日更' }}</span>
                  </div>
                </div>
                <span class="reminder-due" :style="reminderTaskStyle(item)">
                  {{ item.task_label || (item.is_due ? '今天' : '明天') }} · {{ shortDueDate(item.due_date) }}
                </span>
              </div>
            </div>
            <div v-if="!dueReminders.length && !reminderLoading" class="reminder-empty">近两天暂无更新任务，可在「我的账号」调整更新频率</div>
          </section>
        </section>

        <section class="panel panel--publish">
          <header class="panel-head">
            <div class="panel-title-wrap">
              <span class="panel-icon panel-icon--mint"><el-icon :size="18"><TrendCharts /></el-icon></span>
              <div>
                <h3>账号发布数据</h3>
                <p>发布表现与账号贡献一目了然</p>
              </div>
            </div>
            <div class="panel-head-actions">
              <FilterSelect
                v-model="selectedAccount"
                class="filter-select filter-select--account"
                variant="ghost"
                size="small"
                placeholder="发布账号"
                all-value="__all__"
                :options="accountOptions.map((a) => ({ value: a.key, label: a.name, raw: a }))"
                @change="onAccountChange"
              >
                <template #prefix>
                  <img v-if="currentAccountAvatar" class="filter-avatar" :src="currentAccountAvatar" :alt="card.name" />
                  <span v-else class="filter-avatar filter-avatar--all"><el-icon><DataLine /></el-icon></span>
                </template>
                <template #option="{ option }">
                  <div class="filter-option">
                    <img v-if="option.raw.avatar" class="filter-avatar" :src="option.raw.avatar" :alt="option.raw.name" />
                    <span v-else class="filter-avatar filter-avatar--all"><el-icon><User /></el-icon></span>
                    <span class="filter-option-name">{{ option.raw.name }}</span>
                  </div>
                </template>
              </FilterSelect>
              <button class="panel-link" @click="router.push('/publish-stats')">
                数据中心 <el-icon><ArrowRight /></el-icon>
              </button>
            </div>
          </header>

          <div class="kpi-grid kpi-grid--6">
            <div v-for="k in publishKpis" :key="k.label" class="kpi" :class="`kpi--${k.tone}`">
              <span class="kpi-icon"><el-icon :size="20"><component :is="k.icon" /></el-icon></span>
              <span class="kpi-text">
                <span class="kpi-label">{{ k.label }}</span>
                <b class="kpi-value">{{ k.value }}</b>
              </span>
            </div>
          </div>

          <div class="section-caption">
            <span>近 14 天 · 播放趋势</span>
            <small>{{ card.name || '账号' }} · 按作品发布时间统计</small>
          </div>
          <TrendChart :labels="chartLabels" :series="publishSeries" />

          <div class="section-caption section-caption--tight">
            <span>账号表现 TOP</span>
            <div class="caption-actions">
              <small>{{ rankTotal }} 个账号 · 按累计播放排序</small>
              <button v-if="rankTotal > rankLimit" class="panel-link" @click="rankDialogVisible = true">查看全部</button>
            </div>
          </div>
          <div class="rank-list">
            <div
              v-for="(row, i) in visibleRanking"
              :key="row.key || row.name"
              class="rank-row"
              :class="{ 'is-active': row.key === selectedAccount }"
              :title="`点击筛选 ${row.name} 的数据`"
              @click="selectAccount(row.key)"
            >
              <span class="rank-no" :class="{ 'is-top': i === 0 }">{{ i + 1 }}</span>
              <span class="rank-avatar">
                <img v-if="row.avatar" :src="row.avatar" :alt="row.name" />
                <el-icon v-else><User /></el-icon>
              </span>
              <div class="rank-main">
                <div class="rank-line">
                  <b :title="row.name">{{ row.name }}</b>
                  <span class="rank-plays">{{ formatNumber(row.plays) }}</span>
                </div>
                <div class="rank-meta">{{ row.count || 0 }} 条作品 · {{ formatNumber(row.followers || 0) }} 粉丝</div>
                <div class="rank-bar"><i :style="{ width: `${rankWidth(row.plays)}%` }"></i></div>
              </div>
            </div>
            <div v-if="!rankTotal" class="list-empty">暂无已添加账号，去「我的账号」添加</div>
            <div v-if="rankTotal > rankLimit" class="rank-more" @click="rankDialogVisible = true">
              还有 {{ rankTotal - rankLimit }} 个账号，查看全部 <el-icon><ArrowRight /></el-icon>
            </div>
          </div>
        </section>
    </div>

    <!-- 全部账号排行：卡片内固定展示前 N 条，更多账号在此查看并可直接切换筛选 -->
    <el-dialog v-model="rankDialogVisible" width="min(680px, 92vw)" class="adm-dialog-detail" append-to-body>
      <template #header>
        <DialogHeader
          :icon="DataLine"
          title="全部账号表现"
          sub="点击任意账号可将统计卡切换为该账号数据"
          tone="blue"
        />
      </template>
      <div class="rank-dialog-list">
        <div
          v-for="(row, i) in card.account_ranking || []"
          :key="row.key || row.name"
          class="rank-dialog-row"
          :class="{ 'is-active': row.key === selectedAccount }"
          @click="selectAccount(row.key)"
        >
          <span class="rank-no" :class="{ 'is-top': i === 0 }">{{ i + 1 }}</span>
          <span class="rank-avatar">
            <img v-if="row.avatar" :src="row.avatar" :alt="row.name" />
            <el-icon v-else><User /></el-icon>
          </span>
          <div class="rank-dialog-main">
            <b :title="row.name">{{ row.name }}</b>
            <small>{{ row.count || 0 }} 条作品 · {{ formatNumber(row.followers || 0) }} 粉丝</small>
          </div>
          <div class="rank-dialog-metrics">
            <span>{{ formatNumber(row.plays) }} 播放</span>
            <span>{{ formatNumber(row.likes) }} 点赞</span>
          </div>
        </div>
        <div v-if="!rankTotal" class="list-empty">暂无已添加账号</div>
      </div>
    </el-dialog>

    <!-- 本周创作计划：账号 × 周一~周日 计划矩阵 -->
    <el-dialog
      v-model="weeklyPlan.visible"
      width="min(1180px, 94vw)"
      class="adm-dialog-detail weekly-plan-dialog"
      append-to-body
    >
      <template #header>
        <div class="weekly-plan-head">
          <div class="weekly-plan-title">
            <el-icon :size="18"><Calendar /></el-icon>
            <span>本周创作计划</span>
            <span class="weekly-plan-range">{{ weeklyPlan.data?.week_label }}</span>
          </div>
          <button
            type="button"
            class="weekly-lock-btn"
            :class="{ 'is-editing': weeklyPlan.unlocked }"
            :title="weeklyPlan.unlocked ? '保存并返回查看模式' : '进入修改排期模式'"
            @click="toggleWeeklyLock"
          >
            <el-icon><component :is="weeklyPlan.unlocked ? Select : EditPen" /></el-icon>
            {{ weeklyPlan.unlocked ? '保存排期' : '修改排期' }}
          </button>
          <div class="weekly-plan-nav">
            <el-button
              size="small" class="weekly-nav-btn" :class="{ 'is-active': weeklyPlan.weekOffset < 0 }"
              :disabled="weeklyPlan.loading" @click="shiftWeeklyPlan(weeklyPlan.weekOffset - 1)"
            ><el-icon><ArrowLeft /></el-icon>上一周</el-button>
            <el-button
              size="small" class="weekly-nav-btn" :class="{ 'is-active': weeklyPlan.weekOffset === 0 }"
              :disabled="weeklyPlan.loading" @click="shiftWeeklyPlan(0)"
            >本周</el-button>
            <el-button
              size="small" class="weekly-nav-btn" :class="{ 'is-active': weeklyPlan.weekOffset > 0 }"
              :disabled="weeklyPlan.loading" @click="shiftWeeklyPlan(weeklyPlan.weekOffset + 1)"
            >下一周<el-icon><ArrowRight /></el-icon></el-button>
          </div>
        </div>
      </template>
      <div class="weekly-plan-body" v-loading="weeklyPlan.loading">
        <div v-if="!weeklyPlan.data?.accounts?.length" class="weekly-plan-empty">暂无发布账号，请先在「我的账号」添加</div>
        <div v-else>
          <div
            v-if="weeklyPlan.data.editable"
            class="weekly-mode-tip"
            :class="{ 'is-editing': weeklyPlan.unlocked }"
          >
            <el-icon><component :is="weeklyPlan.unlocked ? EditPen : View" /></el-icon>
            <span v-if="weeklyPlan.unlocked">
              修改排期中：点击日期格子切换「更新 / 无需更新」；已有计划的日期改为无需更新时，视频将回到创作库。完成后点右上角「保存排期」。
            </span>
            <span v-else>
              查看模式：点击视频查看详情，点击「待排期」格子调整当天视频；点右上角「修改排期」可调整哪天更新。
            </span>
          </div>
          <div class="weekly-legend">
            <span class="weekly-legend-label">图例</span>
            <span class="weekly-chip is-已完成">已发布</span>
            <span class="weekly-chip is-制作中">制作中</span>
            <span class="weekly-chip is-待发布">待发布</span>
            <span class="weekly-chip is-废弃">已废弃</span>
            <span class="weekly-chip is-expected">待排期</span>
            <span class="weekly-chip is-idle">无需更新</span>
          </div>
          <div class="weekly-grid-wrap" :class="{ 'is-editing': weeklyPlan.unlocked }">
          <table class="weekly-grid">
            <thead>
              <tr>
                <th class="weekly-account-col">发布账号</th>
                <th
                  v-for="day in weeklyPlan.data.days"
                  :key="day.date"
                  :class="{ 'is-today': day.is_today }"
                >
                  <div class="weekly-day-name">{{ day.weekday }}</div>
                  <div class="weekly-day-date">{{ day.date.slice(5) }}</div>
                </th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="acc in weeklyPlan.data.accounts" :key="acc.id">
                <td class="weekly-account-col">
                  <div class="weekly-account">
                    <img v-if="acc.avatar" :src="acc.avatar" class="weekly-avatar" alt="" />
                    <span v-else class="weekly-avatar is-empty"><el-icon><User /></el-icon></span>
                    <div class="weekly-account-info">
                      <div class="weekly-account-name" :title="acc.name">{{ acc.name }}</div>
                      <div class="weekly-account-rhythm">{{ acc.update_rhythm }}</div>
                    </div>
                  </div>
                </td>
                <td
                  v-for="(cell, idx) in acc.cells"
                  :key="idx"
                  :class="['weekly-cell', `is-${cell.raw_status || 'none'}`, { 'is-today': weeklyPlan.data.days[idx]?.is_today, 'is-readonly': !weeklyPlan.data.editable }]"
                >
                  <div
                    v-if="cell.production_id"
                    class="weekly-plan-card"
                    :class="{ 'is-editing': weeklyPlan.unlocked, 'is-marked-no': weeklyPlan.unlocked && !cell.is_expected }"
                    @click="clickWeeklyCard(cell, acc, idx)"
                  >
                    <img v-if="cellDisplay(acc, idx, cell).cover" :src="cellDisplay(acc, idx, cell).cover" class="weekly-cover" alt="" />
                    <span v-else class="weekly-cover is-empty"><el-icon><VideoCamera /></el-icon></span>
                    <span class="weekly-chip" :class="`is-${cellDisplay(acc, idx, cell).raw_status || 'none'}`">{{ cellDisplay(acc, idx, cell).status }}</span>
                    <div class="weekly-cell-title" :title="cellDisplay(acc, idx, cell).title">{{ cellDisplay(acc, idx, cell).title }}</div>
                    <button
                      v-if="(cell.items || []).length > 1"
                      type="button"
                      class="weekly-more-badge"
                      title="点击切换该日计划"
                      @click.stop="cycleWeeklyCard(acc, idx, cell)"
                    >+{{ cell.items.length - 1 }}</button>
                  </div>
                  <div
                    v-else
                    class="weekly-empty-slot"
                    :class="{
                      'is-expected': cell.is_expected,
                      'is-idle': !cell.is_expected,
                      'is-marked-yes': weeklyPlan.unlocked && cell.is_expected,
                      'is-disabled': !cell.is_expected && !weeklyPlan.unlocked && !weeklyPlan.data.editable
                    }"
                    @click="clickWeeklySlot(cell, acc, idx)"
                  >
                    <el-icon class="weekly-slot-icon"><component :is="cell.is_expected ? (weeklyPlan.unlocked ? CircleCheck : Plus) : (weeklyPlan.unlocked ? CirclePlus : Minus)" /></el-icon>
                    <span class="weekly-chip" :class="cell.is_expected ? 'is-expected' : 'is-idle'">
                      {{ weeklyPlan.unlocked ? (cell.is_expected ? '点击设为无需更新' : '点击设为更新日') : cell.status }}
                    </span>
                  </div>
                </td>
              </tr>
            </tbody>
          </table>
          </div>
        </div>
      </div>
    </el-dialog>

    <!-- 排期详情：只读查看，同日多条可切换；仅「修改排期」可写 -->
    <el-dialog
      v-model="weeklyDetailDialog.visible"
      width="min(680px, 94vw)"
      class="adm-dialog-detail weekly-detail-dialog"
      append-to-body
      destroy-on-close
    >
      <template #header>
        <div class="weekly-detail-head">
          <div class="weekly-detail-head-main">
            <DialogHeader
              :icon="VideoCamera"
              title="排期详情"
              sub="查看该排期的参考视频、制作信息、发布信息与创作周期"
            />
            <span v-if="weeklyDetailDialog.items.length > 1" class="weekly-detail-count">
              {{ weeklyDetailDialog.index + 1 }} / {{ weeklyDetailDialog.items.length }}
            </span>
          </div>
          <div v-if="weeklyDetailDialog.items.length > 1" class="weekly-detail-switch">
            <button type="button" :disabled="weeklyDetailDialog.index === 0" @click="switchWeeklyDetail(-1)">
              <el-icon><ArrowLeft /></el-icon>
            </button>
            <button type="button" :disabled="weeklyDetailDialog.index >= weeklyDetailDialog.items.length - 1" @click="switchWeeklyDetail(1)">
              <el-icon><ArrowRight /></el-icon>
            </button>
          </div>
        </div>
      </template>
      <div class="weekly-detail-body" v-loading="weeklyDetailDialog.loading">
        <template v-if="weeklyDetailDialog.data">
          <!-- 参考视频：三行（标题 / 标签 / 作者·发布日期·时长），统一标签与图标样式 -->
          <section class="wd-section">
            <h4><el-icon><VideoCamera /></el-icon>参考视频</h4>
            <div class="wd-card wd-ref-card">
              <img v-if="wdd.reference?.cover" :src="wdd.reference.cover" class="wd-ref-cover" alt="" />
              <span v-else class="wd-ref-cover is-empty"><el-icon><VideoCamera /></el-icon></span>
              <div class="wd-ref-info">
                <b class="wd-ref-title" :title="wdd.reference?.title">{{ wdd.reference?.title || '未命名创意' }}</b>
                <TagCell :tags="wdd.reference?.tags || []" :max-lines="1" />
                <div class="wd-ref-meta">
                  <span class="wd-ref-author">@{{ wdd.reference?.author || '未填写' }}</span>
                  <span><el-icon><Calendar /></el-icon>{{ formatWeeklyDate(wdd.reference?.published_at) }}</span>
                  <span>
                    <SocialIcon name="duration" :size="12" />
                    {{ wdd.reference?.duration != null ? Number(wdd.reference.duration).toFixed(1) + ' 秒' : '未填写' }}
                  </span>
                </div>
              </div>
            </div>
          </section>

          <!-- 制作信息：标签在前、内容同行在后，类型/平台复用全局 OptionBadge -->
          <section class="wd-section">
            <h4><el-icon><Document /></el-icon>制作信息</h4>
            <div class="wd-card wd-info-grid">
              <div class="wd-info-item">
                <span class="wd-info-label"><el-icon><UserFilled /></el-icon>创作者</span>
                <b class="wd-person">
                  <img v-if="wdd.production?.creator_avatar" :src="wdd.production.creator_avatar" alt="" />
                  <span v-else class="wd-person-dot"> {{ (wdd.production?.creator_name || '?').slice(0, 1) }} </span>
                  {{ wdd.production?.creator_name || '未指定' }}
                </b>
              </div>
              <div class="wd-info-item">
                <span class="wd-info-label"><el-icon><Collection /></el-icon>类型</span>
                <OptionBadge
                  v-if="wdd.production?.category_name"
                  :name="wdd.production.category_name"
                  :color="settings.option('category', wdd.production.category_name).color"
                  :image="settings.option('category', wdd.production.category_name).image"
                  :display="settings.option('category', wdd.production.category_name).display"
                />
                <b v-else>未分类</b>
              </div>
              <div class="wd-info-item">
                <span class="wd-info-label"><el-icon><VideoPlay /></el-icon>创作平台</span>
                <OptionBadge
                  v-if="wdd.production?.platform"
                  :name="wdd.production.platform"
                  :color="settings.option('platform', wdd.production.platform).color"
                  :image="settings.option('platform', wdd.production.platform).image"
                  :display="settings.option('platform', wdd.production.platform).display"
                />
                <b v-else>未填写</b>
              </div>
              <div class="wd-info-item">
                <span class="wd-info-label"><el-icon><CircleCheck /></el-icon>状态</span>
                <b><span class="weekly-chip" :class="`is-${wdd.production?.status || 'none'}`">{{ wdd.production?.status || '未开始' }}</span></b>
              </div>
            </div>
          </section>

          <!-- 发布信息：账号 + 更新频率标签 + 发布时间 -->
          <section class="wd-section">
            <h4><el-icon><Location /></el-icon>发布信息</h4>
            <div class="wd-card wd-publish-row">
              <img v-if="wdd.publish?.account_avatar" :src="wdd.publish.account_avatar" class="wd-account-avatar" alt="" />
              <span v-else class="wd-account-avatar is-empty"><el-icon><User /></el-icon></span>
              <b class="wd-account-name">{{ wdd.publish?.account_name || '未指定账号' }}</b>
              <span class="reminder-rhythm" :style="rhythmTagStyle(wdd.publish?.update_rhythm)">{{ wdd.publish?.update_rhythm || '日更' }}</span>
              <span class="wd-plan-date"><el-icon><Clock /></el-icon>原计划发布时间 {{ formatWeeklyDate(wdd.publish?.published_at || wdd.publish?.planned_at) }}</span>
            </div>
          </section>

          <!-- 创作周期：已发生节点变绿，仅显示日期 -->
          <section class="wd-section">
            <h4><el-icon><Clock /></el-icon>创作周期</h4>
            <div class="wd-card wd-cycle">
              <div v-for="node in weeklyCycleNodes" :key="node.label" class="wd-cycle-node" :class="{ 'is-done': node.done }">
                <span class="wd-cycle-dot"></span>
                <span class="wd-cycle-label">{{ node.label }}</span>
                <b>{{ node.value }}</b>
              </div>
            </div>
          </section>
        </template>
        <div v-else-if="!weeklyDetailDialog.loading" class="weekly-detail-empty">暂无详情数据</div>
      </div>
    </el-dialog>

    <!-- 待排期选择窗口：该账号本周已排期 + 创作库视频，单日可多选 -->
    <el-dialog
      v-model="weeklyPickDialog.visible"
      width="min(680px, 94vw)"
      class="adm-dialog-detail weekly-pick-dialog"
      append-to-body
      destroy-on-close
      align-center
    >
      <template #header>
        <DialogHeader
          :icon="Collection"
          title="选择排期视频"
          :sub="`${weeklyPickDialog.account?.name || '未指定账号'} · ${weeklyPickDialog.date} · 可多选`"
          tone="blue"
        />
      </template>
      <div class="weekly-pick-body" v-loading="weeklyPickDialog.loading">
        <el-input
          v-model="weeklyPickDialog.keyword"
          placeholder="搜索视频名称"
          clearable
          class="weekly-pick-search"
        />
        <div class="weekly-pick-options">
          <div v-if="!filteredWeeklyPickItems.length && !weeklyPickDialog.loading" class="weekly-detail-empty">
            该账号暂无可排期视频（创作库为空、本周也没有已排期视频）
          </div>
          <label
            v-for="item in filteredWeeklyPickItems"
            :key="item.id"
            class="weekly-pick-row"
            :class="{ 'is-checked': weeklyPickDialog.selected.includes(item.id) }"
            @click.prevent="toggleWeeklyPickItem(item.id)"
          >
            <img v-if="item.cover" :src="item.cover" class="weekly-pick-cover" alt="" />
            <span v-else class="weekly-pick-cover is-empty"><el-icon><VideoCamera /></el-icon></span>
            <span class="weekly-pick-info">
              <b :title="item.title">{{ item.title }}</b>
              <span class="weekly-pick-tags">
                <span class="weekly-pick-creator">@{{ item.creator_name || '未指定创作人' }}</span>
                <em class="weekly-chip" :class="item.is_library ? 'is-expected' : `is-${item.status}`">
                  {{ item.is_library ? '创作库' : (item.planned_at || item.status) }}
                </em>
              </span>
            </span>
            <el-icon v-if="weeklyPickDialog.selected.includes(item.id)" class="weekly-pick-check-icon"><CircleCheck /></el-icon>
          </label>
        </div>
      </div>
      <template #footer>
        <div class="weekly-pick-footer">
          <span class="weekly-pick-tip">已选 {{ weeklyPickDialog.selected.length }} 条</span>
          <button type="button" class="wd-save-btn" :disabled="!weeklyPickDialog.selected.length || weeklyPickDialog.saving" @click="saveWeeklyPick"><el-icon><CircleCheck /></el-icon>确认排期</button>
        </div>
      </template>
    </el-dialog>

  </div>
</template>

<script setup>
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import {
  ArrowLeft,
  ArrowRight,
  Calendar,
  ChatDotRound,
  CircleCheck,
  CirclePlus,
  Clock,
  Cloudy,
  Collection,
  DataLine,
  Document,
  EditPen,
  Lightning,
  List,
  Location,
  Minus,
  MoonNight,
  PartlyCloudy,
  MostlyCloudy,
  Plus,
  Select,
  Share,
  Star,
  Sunrise,
  Sunset,
  Sunny,
  Timer,
  TrendCharts,
  User,
  UserFilled,
  View,
  VideoCamera,
  VideoPlay
} from '@element-plus/icons-vue'
import PageHeader from '../components/PageHeader.vue'
import DialogHeader from '../components/ui/DialogHeader.vue'
import FilterSelect from '../components/ui/FilterSelect.vue'
import TrendChart from '../components/ui/TrendChart.vue'
import TagCell from '../components/ui/TagCell.vue'
import OptionBadge from '../components/ui/OptionBadge.vue'
import SocialIcon from '../components/ui/SocialIcon.vue'
import { api } from '../api'
import { useAuthStore } from '../stores/auth'
import { usePermissionStore } from '../stores/permission'
import { useSettingsStore } from '../stores/settings'

const auth = useAuthStore()
const perm = usePermissionStore()
const settings = useSettingsStore()
const router = useRouter()

const loading = ref(false)
const scope = ref('all')
const ALL_OPTION = '__all__'
// 两套互不干扰的筛选：创作任务按创作者、账号视频数据按账号
const creation = ref({})
const card = ref({})
const selectedCreator = ref(ALL_OPTION)
const selectedAccount = ref(ALL_OPTION)
const rankLimit = 5
const rankDialogVisible = ref(false)
const now = ref(new Date())
let clockTimer = null

const reminderLoading = ref(false)
const dueReminders = ref([])
// 本周创作计划：账号 × 周一~周日 矩阵；unlocked 控制是否允许改排期
const weeklyPlan = ref({ visible: false, loading: false, weekOffset: 0, data: null, unlocked: false })
// 排期详情：四模块只读，同日多条轮询切换
const weeklyDetailDialog = ref({
  visible: false, loading: false, account: null, cell: null,
  current: null, items: [], index: 0, data: null
})
// 待排期选择窗口：该账号本周已排期 + 创作库视频，单日多选
const weeklyPickDialog = ref({
  visible: false, loading: false, saving: false, account: null,
  date: '', items: [], selected: [], keyword: ''
})
// 选择排期视频：按标题过滤，点整行切换多选
const filteredWeeklyPickItems = computed(() => {
  const kw = String(weeklyPickDialog.value.keyword || '').trim().toLowerCase()
  const items = weeklyPickDialog.value.items || []
  return kw ? items.filter((i) => String(i.title || '').toLowerCase().includes(kw)) : items
})
function toggleWeeklyPickItem(id) {
  const selected = weeklyPickDialog.value.selected
  const idx = selected.indexOf(id)
  if (idx >= 0) selected.splice(idx, 1)
  else selected.push(id)
}
// 格子内多条计划的轮询位置：key = `${accountId}-${dayIndex}`
const weeklyCardCursor = ref({})
const wdd = computed(() => weeklyDetailDialog.value.data || {})
const weeklyCycleNodes = computed(() => {
  const c = wdd.value.cycle || {}
  const node = (label, value) => ({ label, value: value ? formatWeeklyDate(value) : '—', done: !!value })
  return [
    node('创意提供', c.idea_at),
    node('创作开始', c.start_at),
    node('创作完成', c.complete_at),
    node('视频发布', c.publish_at)
  ]
})
const reminderCounts = computed(() => ({
  overdue: dueReminders.value.filter((r) => r.kind === 'overdue').length,
  today: dueReminders.value.filter((r) => r.kind === 'today' || r.is_offline).length,
  tomorrow: dueReminders.value.filter((r) => r.kind === 'tomorrow').length
}))

// 更新频率标签：与「我的账号」同款配色，引用全局主题变量
const RHYTHM_TONE = { '日更': 'blue', '隔日更': 'amber', '周更': 'mint' }
function rhythmTagStyle(rhythm) {
  const tone = RHYTHM_TONE[rhythm || '日更'] || 'blue'
  return {
    color: `var(--adm-${tone})`,
    backgroundColor: `var(--adm-${tone}-bg)`,
    borderColor: `var(--adm-${tone}-bg)`
  }
}

// 提醒标签颜色统一引用全局主题变量
function reminderTaskStyle(item) {
  const tone = item.kind === 'overdue' || item.is_offline
    ? 'coral'
    : item.kind === 'today'
      ? 'amber'
      : 'blue'
  return {
    color: `var(--adm-${tone})`,
    backgroundColor: `var(--adm-${tone}-bg)`
  }
}
function shortDueDate(value) {
  return value ? String(value).slice(5) : '—'
}

const WEEK_FULL = ['星期日', '星期一', '星期二', '星期三', '星期四', '星期五', '星期六']
const CURRENT_LOCATION = { id: '__current__', name: '当前位置', full: '使用当前位置', current: true }

const WEATHER_SYMBOLS = {
  clearsky: ['晴', Sunny],
  fair: ['晴间多云', PartlyCloudy],
  partlycloudy: ['多云', PartlyCloudy],
  cloudy: ['阴', Cloudy],
  fog: ['雾', Cloudy],
  rain: ['小雨', Cloudy],
  lightrain: ['小雨', Cloudy],
  heavyrain: ['大雨', Cloudy],
  sleet: ['雨夹雪', MostlyCloudy],
  snow: ['雪', MostlyCloudy],
  thunderstorm: ['雷阵雨', Lightning]
}

const weather = ref({ temp: '--', text: '天气获取中', icon: Cloudy })
const cityOptions = ref([])
const cityLoading = ref(false)
const selectedCity = ref({ id: 'default', name: '深圳', full: '深圳', lat: null, lon: null })

const greeting = computed(() => {
  const h = now.value.getHours()
  if (h < 6 || h >= 22) return '夜深了'
  if (h < 11) return '早上好'
  if (h < 14) return '中午好'
  if (h < 18) return '下午好'
  return '晚上好'
})
const dayPeriod = computed(() => {
  const h = now.value.getHours()
  if (h < 6) return '凌晨'
  if (h < 11) return '上午'
  if (h < 14) return '中午'
  if (h < 18) return '下午'
  return '晚上'
})
const fullDate = computed(() => {
  const d = now.value
  return `${d.getFullYear()}年${d.getMonth() + 1}月${d.getDate()}日`
})
const weekdayFull = computed(() => WEEK_FULL[now.value.getDay()])

// 创作任务口径：欢迎条 + 视频制作排期，只随创作者筛选变化
const heroStats = computed(() => creation.value.hero || { idea_unused: 0, schedule_pending: 0, production_making: 0 })
// 发布完成率由账号筛选控制，与创作者筛选无关
const flowRate = computed(() => Number(card.value.flow_rate || 0))
const scheduleKpis = computed(() => [
  { label: '已计划', value: creation.value.schedule_pending || 0, tone: 'blue', icon: List },
  { label: '制作中', value: creation.value.production_making || 0, tone: 'violet', icon: VideoCamera },
  { label: '待发布', value: creation.value.production_pending_release || 0, tone: 'amber', icon: Collection },
  { label: '已发布', value: creation.value.production_published || 0, tone: 'green', icon: VideoPlay }
])
const creatorOptions = computed(() => creation.value.creators || [])
const creatorFilterLabel = computed(
  () => creatorOptions.value.find((c) => c.key === selectedCreator.value)?.name || '全部成员'
)
const currentCreator = computed(() => creatorOptions.value.find((c) => c.key === selectedCreator.value))

// 账号视频发布数据口径：只随账号筛选变化
const publishKpis = computed(() => [
  { label: '累计播放', value: card.value.plays_total || 0, tone: 'blue', icon: VideoPlay },
  { label: '累计点赞', value: card.value.likes_total || 0, tone: 'amber', icon: Star },
  { label: '累计评论', value: card.value.comments_total || 0, tone: 'violet', icon: ChatDotRound },
  { label: '累计收藏', value: card.value.collects_total || 0, tone: 'cyan', icon: Collection },
  { label: '累计转发', value: card.value.shares_total || 0, tone: 'green', icon: Share },
  { label: '本月发布', value: card.value.published_this_month || 0, tone: 'amber', icon: Calendar }
])
const accountOptions = computed(() => card.value.accounts || [])
const currentAccountAvatar = computed(() => {
  if (selectedAccount.value === ALL_OPTION) return ''
  return accountOptions.value.find((a) => a.key === selectedAccount.value)?.avatar || card.value.avatar || ''
})

const chartLabels = computed(() => (creation.value.schedule_trend || []).map((x) => x.date))
const scheduleSeries = computed(() => [
  { name: '排期', color: '#5b8ff9', values: (creation.value.schedule_trend || []).map((x) => x.planned) },
  { name: '发布', color: '#37b98a', values: (creation.value.schedule_trend || []).map((x) => x.published) }
])
const publishSeries = computed(() => [
  { name: '播放量', color: '#5b8ff9', values: (card.value.publish_trend || []).map((x) => x.plays) },
  { name: '点赞', color: '#f5a65b', values: (card.value.publish_trend || []).map((x) => x.likes) }
])
const maxRankPlays = computed(() => Math.max(1, ...(card.value.account_ranking || []).map((x) => x.plays || 0)))
const rankTotal = computed(() => (card.value.account_ranking || []).length)
const visibleRanking = computed(() => (card.value.account_ranking || []).slice(0, rankLimit))

// 切换创作者只刷新欢迎条 + 排期卡；账号数据卡完全不受影响
async function loadCreationCard() {
  try {
    const { data: d } = await api.get('/dashboard/creation-card', {
      params: { creator_key: selectedCreator.value }
    })
    creation.value = d
    if (
      selectedCreator.value !== ALL_OPTION &&
      d.creators?.length &&
      !d.creators.some((c) => c.key === selectedCreator.value)
    ) {
      selectedCreator.value = ALL_OPTION
      await loadCreationCard()
    }
  } catch (e) {
    ElMessage.error(e.response?.data?.detail || '创作统计加载失败')
  }
}
async function onCreatorChange() {
  await loadCreationCard()
}

// 切换账号只刷新账号发布数据卡；欢迎条与排期卡完全不受影响
async function loadPublishCard() {
  try {
    const { data: d } = await api.get('/dashboard/publish-card', {
      params: { account_key: selectedAccount.value }
    })
    card.value = d
    if (
      selectedAccount.value !== ALL_OPTION &&
      d.accounts?.length &&
      !d.accounts.some((a) => a.key === selectedAccount.value)
    ) {
      selectedAccount.value = ALL_OPTION
      await loadPublishCard()
    }
  } catch (e) {
    ElMessage.error(e.response?.data?.detail || '统计卡加载失败')
  }
}
async function onAccountChange() {
  rankDialogVisible.value = false
  await loadPublishCard()
}
function selectAccount(key) {
  selectedAccount.value = key || ALL_OPTION
  rankDialogVisible.value = false
  loadPublishCard()
}
function rankWidth(v) {
  return Math.max(4, Math.round(((Number(v) || 0) / maxRankPlays.value) * 100))
}

function formatNumber(v) {
  const n = Number(v) || 0
  if (n >= 10000) return `${(n / 10000).toFixed(1)}万`
  if (n >= 1000) return `${(n / 1000).toFixed(1)}k`
  return String(n)
}
function toNum(value) {
  const n = Number(value)
  return Number.isFinite(n) ? Math.round(n) : '--'
}
function makeCityOption(item) {
  const lat = Number(item.latitude)
  const lon = Number(item.longitude)
  return {
    id: String(item.id ?? `${lat},${lon}`),
    name: item.name,
    full: [item.country, item.admin1, item.name].filter(Boolean).join(' · '),
    lat,
    lon
  }
}
function hasCoords(place) {
  if (!place) return false
  const lat = Number(place.lat)
  const lon = Number(place.lon)
  return Number.isFinite(lat) && Number.isFinite(lon) && !(lat === 0 && lon === 0)
}

async function searchCities(query) {
  const kw = String(query || '').trim()
  if (!kw) {
    cityOptions.value = selectedCity.value ? [selectedCity.value] : []
    return
  }
  cityLoading.value = true
  try {
    const params = new URLSearchParams({ name: kw, count: '8', language: 'zh', format: 'json' })
    const res = await fetch(`https://geocoding-api.open-meteo.com/v1/search?${params}`)
    if (!res.ok) throw new Error('geocoding failed')
    const geo = await res.json()
    const options = (geo.results || []).map(makeCityOption)
    if (selectedCity.value && !options.some((c) => c.id === selectedCity.value.id)) options.unshift(selectedCity.value)
    cityOptions.value = options
  } catch {
    cityOptions.value = selectedCity.value ? [selectedCity.value] : []
  } finally {
    cityLoading.value = false
  }
}

async function persistCity(place) {
  if (!perm.can('settings.manage')) {
    ElMessage.info('已切换当前天气城市；无「修改配置」权限，仅当前会话生效')
    return
  }
  try {
    await settings.save('welcome', {
      city: place.name,
      latitude: hasCoords(place) ? Number(place.lat) : null,
      longitude: hasCoords(place) ? Number(place.lon) : null
    })
  } catch {
    ElMessage.warning('已切换当前天气城市，但默认位置保存失败')
  }
}

function useCurrentLocation() {
  if (!navigator.geolocation) {
    ElMessage.warning('当前浏览器不支持定位')
    return
  }
  cityLoading.value = true
  navigator.geolocation.getCurrentPosition(
    async ({ coords }) => {
      const place = { id: CURRENT_LOCATION.id, name: CURRENT_LOCATION.name, full: CURRENT_LOCATION.full, current: true, lat: coords.latitude, lon: coords.longitude }
      selectedCity.value = place
      cityOptions.value = [place, ...cityOptions.value.filter((c) => c.id !== place.id)]
      cityLoading.value = false
      await persistCity(place)
      loadWeather(place)
    },
    () => {
      cityLoading.value = false
      ElMessage.warning('定位失败，请检查浏览器定位权限')
    },
    { enableHighAccuracy: false, timeout: 10000, maximumAge: 60000 }
  )
}

async function onCityChange(place) {
  if (!place) return
  if (place.current) return useCurrentLocation()
  await persistCity(place)
  loadWeather(place)
}

async function loadWeather(placeRef = null) {
  const configured = settings.welcome || {}
  const city = String(placeRef?.name || configured.city || '').trim() || '深圳'
  weather.value = { ...weather.value, text: '天气获取中' }
  try {
    let place = placeRef
    if (!hasCoords(place) && !placeRef && hasCoords(configured)) {
      place = { name: city, full: city, lat: configured.latitude, lon: configured.longitude }
    }
    if (!hasCoords(place)) {
      const params = new URLSearchParams({ name: city, count: '1', language: 'zh', format: 'json' })
      const geoRes = await fetch(`https://geocoding-api.open-meteo.com/v1/search?${params}`)
      if (!geoRes.ok) throw new Error('geocoding failed')
      const found = (await geoRes.json()).results?.[0]
      if (!found) throw new Error('city not found')
      place = makeCityOption(found)
    }
    const query = new URLSearchParams({ lat: place.lat, lon: place.lon })
    const res = await fetch(`https://api.met.no/weatherapi/locationforecast/2.0/compact?${query}`)
    if (!res.ok) throw new Error('weather failed')
    const w = await res.json()
    const current = w.properties?.timeseries?.[0]?.data || {}
    const details = current.instant?.details || {}
    const symbol = String(current.next_1_hours?.summary?.symbol_code || '').replace(/_(day|night)$/, '')
    const [text, icon] = WEATHER_SYMBOLS[symbol] || ['天气多变', Cloudy]
    weather.value = { temp: toNum(details.air_temperature), text, icon }
  } catch {
    weather.value = { temp: '--', text: '天气暂不可用', icon: Cloudy }
  }
}

// 首屏并行加载两张统计卡；之后两个筛选各自只刷新对应模块
async function load() {
  loading.value = true
  try {
    await Promise.all([loadCreationCard(), loadPublishCard()])
  } finally {
    loading.value = false
  }
}

async function loadReminders() {
  reminderLoading.value = true
  try {
    // two_day=1：首页展示今明两天全部账号更新任务（消息面板仍只显示每个账号最近一条）
    const { data } = await api.get('/publish-accounts/reminders', { params: { scope: scope.value, two_day: 1 } })
    dueReminders.value = Array.isArray(data) ? data : []
  } catch {
    dueReminders.value = []
  } finally {
    reminderLoading.value = false
  }
}

// 本周创作计划：按账号 × 周一~周日展示发布计划
async function loadWeeklyPlan(silent = false) {
  // 静默刷新：改期后只换数据，不升起遮罩，避免矩阵整块闪烁
  if (!silent) weeklyPlan.value.loading = true
  try {
    const { data } = await api.get('/dashboard/weekly-plan', {
      params: { week_offset: weeklyPlan.value.weekOffset, scope: scope.value }
    })
    weeklyPlan.value.data = data || null
  } catch {
    weeklyPlan.value.data = null
    ElMessage.error('加载本周创作计划失败')
  } finally {
    if (!silent) weeklyPlan.value.loading = false
  }
}

function openWeeklyPlan() {
  weeklyPlan.value.visible = true
  weeklyPlan.value.weekOffset = 0
  loadWeeklyPlan()
}

function shiftWeeklyPlan(offset) {
  weeklyPlan.value.weekOffset = offset
  loadWeeklyPlan()
}

// 格子内多条计划轮询：点 +N 角标切换到下一条卡片
function cellDisplay(acc, idx, cell) {
  const items = cell.items || []
  const cursor = weeklyCardCursor.value[`${acc.id}-${idx}`] || 0
  return items[cursor] || cell
}

function cycleWeeklyCard(acc, idx, cell) {
  const items = cell.items || []
  if (items.length < 2) return
  const key = `${acc.id}-${idx}`
  weeklyCardCursor.value[key] = ((weeklyCardCursor.value[key] || 0) + 1) % items.length
}

function toggleWeeklyLock() {
  weeklyPlan.value.unlocked = !weeklyPlan.value.unlocked
  if (!weeklyPlan.value.unlocked) weeklyCardCursor.value = {}
}

// 切换某账号某天的「更新 / 无需更新」；设为无需更新时该天视频回创作库
async function toggleWeeklyDay(acc, cell) {
  if (!weeklyPlan.value.data?.editable) return
  const want = !cell.is_expected
  try {
    const { data } = await api.post('/dashboard/weekly-plan/set-day', {
      account_id: acc.id, date: cell.date, want_update: want
    })
    const tip = want
      ? '已设为更新日'
      : (data?.reverted ? `已设为无需更新，${data.reverted} 条视频回到创作库` : '已设为无需更新')
    ElMessage.success(tip)
    weeklyCardCursor.value = {}
    await loadWeeklyPlan(true)
  } catch (e) {
    ElMessage.error(e.response?.data?.detail || '修改排期失败')
  }
}

// 点已有计划卡片：锁定态看详情；修改排期态把当天设为无需更新（视频回创作库）
function clickWeeklyCard(cell, acc, idx) {
  if (!weeklyPlan.value.data?.editable) return
  if (weeklyPlan.value.unlocked) {
    toggleWeeklyDay(acc, cell)
    return
  }
  const item = cellDisplay(acc, idx, cell)
  if (!item?.production_id) return
  const items = cell.items || []
  const found = items.findIndex((x) => x.production_id === item.production_id)
  weeklyDetailDialog.value = {
    visible: true, loading: false, account: acc, cell,
    current: item, items, index: found < 0 ? 0 : found, data: null
  }
  loadWeeklyDetail(item)
}

// 点空槽：修改排期态切换日期状态；锁定态仅「待排期」可打开选视频窗口
function clickWeeklySlot(cell, acc) {
  if (!weeklyPlan.value.data?.editable) return
  if (weeklyPlan.value.unlocked) {
    toggleWeeklyDay(acc, cell)
    return
  }
  if (!cell.is_expected) return
  openWeeklyPick(acc, cell.date)
}

async function loadWeeklyDetail(item) {
  if (!item?.production_id) {
    weeklyDetailDialog.value.data = null
    return
  }
  weeklyDetailDialog.value.loading = true
  try {
    const { data } = await api.get('/dashboard/weekly-plan/detail', {
      params: { production_id: item.production_id }
    })
    weeklyDetailDialog.value.data = data || null
  } catch {
    weeklyDetailDialog.value.data = null
    ElMessage.error('加载排期详情失败')
  } finally {
    weeklyDetailDialog.value.loading = false
  }
}

function switchWeeklyDetail(step) {
  const d = weeklyDetailDialog.value
  const next = d.index + step
  if (next < 0 || next >= d.items.length) return
  d.index = next
  d.current = d.items[next]
  loadWeeklyDetail(d.current)
}

function formatWeeklyDate(date) {
  if (!date) return '未指定'
  const [y, m, d] = String(date).slice(0, 10).split('-')
  return y && m && d ? `${y}/${m}/${d}` : String(date)
}

async function openWeeklyPick(acc, date) {
  weeklyPickDialog.value = {
    visible: true, loading: true, saving: false, account: acc, date, items: [], selected: [], keyword: ''
  }
  try {
    const { data } = await api.get('/dashboard/weekly-plan/candidates', {
      params: { account_id: acc.id, week_offset: weeklyPlan.value.weekOffset, scope: scope.value }
    })
    weeklyPickDialog.value.items = Array.isArray(data) ? data : []
  } catch {
    weeklyPickDialog.value.items = []
    ElMessage.error('加载候选视频失败')
  } finally {
    weeklyPickDialog.value.loading = false
  }
}

async function saveWeeklyPick() {
  const d = weeklyPickDialog.value
  if (!d.selected.length) return
  d.saving = true
  try {
    const { data } = await api.post('/dashboard/weekly-plan/batch-arrange', {
      account_id: d.account.id,
      planned_at: d.date,
      idea_ids: d.selected
    })
    ElMessage.success(`已将 ${data.updated || d.selected.length} 条视频排到 ${d.date}`)
    d.visible = false
    weeklyCardCursor.value = {}
    await loadWeeklyPlan(true)
  } catch (e) {
    ElMessage.error(e.response?.data?.detail || '排期失败')
  } finally {
    d.saving = false
  }
}

// 更新提醒只展示状态，不再一键生成创意；离线账号保留跳转登录入口。
function isOfflineReminder(item) {
  return !!(item && (item.is_offline || item.kind === 'offline'))
}

function openLogin(item) {
  router.push({ path: '/publish-accounts', query: { login: item.account_id } })
}

onMounted(async () => {
  await settings.load()
  const configured = settings.welcome || {}
  const cityName = String(configured.city || '').trim() || '深圳'
  const savedCoord = hasCoords(configured)
  selectedCity.value = savedCoord
    ? { id: 'saved', name: cityName, full: cityName, lat: Number(configured.latitude), lon: Number(configured.longitude) }
    : { id: 'default', name: cityName, full: cityName, lat: null, lon: null }
  cityOptions.value = [selectedCity.value]
  loadWeather()
  await load()
  loadReminders()
  clockTimer = setInterval(() => { now.value = new Date() }, 60 * 1000)
})

onUnmounted(() => {
  if (clockTimer) clearInterval(clockTimer)
})
</script>

<style scoped>
.dash {
  gap: 16px;
}

/* ---------- 欢迎条 ---------- */
.hero {
  position: relative;
  overflow: hidden;
  border-radius: 20px;
  padding: 24px 28px;
  color: #fff;
  background: linear-gradient(115deg, #4358b6 0%, #5a6fd8 48%, #6d8ae4 100%);
  box-shadow: 0 14px 34px rgba(67, 88, 182, 0.18);
}
.hero-orb {
  position: absolute;
  border-radius: 50%;
  background: rgba(255, 255, 255, 0.14);
  filter: blur(2px);
  pointer-events: none;
  animation: orb-float 9s ease-in-out infinite alternate;
}
.hero-orb--one { width: 220px; height: 220px; right: 18%; top: -120px; }
.hero-orb--two { width: 160px; height: 160px; right: -40px; bottom: -90px; animation-delay: -4s; }
@keyframes orb-float {
  from { transform: translate3d(0, 0, 0) scale(1); }
  to { transform: translate3d(-24px, 18px, 0) scale(1.12); }
}
.hero-inner {
  position: relative;
  z-index: 1;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 24px;
}
.hero-eyebrow {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  font-size: clamp(10px, 0.75vw, 12px);
  letter-spacing: 0.4px;
  opacity: 0.82;
}
.live-dot {
  width: 7px; height: 7px; border-radius: 50%;
  background: #9df5c4;
  box-shadow: 0 0 0 4px rgba(157, 245, 196, 0.18);
  animation: dot-pulse 2.4s ease-in-out infinite;
}
@keyframes dot-pulse {
  50% { box-shadow: 0 0 0 8px rgba(157, 245, 196, 0); }
}
.hero-copy h2 {
  margin: 10px 0 6px;
  font-size: clamp(22px, 1.5625vw, 25px);
  line-height: 1.2;
  font-weight: 700;
}
.hero-copy p {
  margin: 0;
  font-size: clamp(10.5px, 0.7812vw, 12.5px);
  opacity: 0.86;
}
.hero-side { display: flex; align-items: center; gap: 22px; }
.hero-ring {
  width: 92px; height: 92px; flex-shrink: 0;
  border-radius: 50%;
  background: conic-gradient(#a7f3d0 calc(var(--pct) * 1%), rgba(255, 255, 255, 0.2) 0);
  display: grid; place-items: center;
  animation: ring-in 1.1s cubic-bezier(0.2, 0.8, 0.3, 1) both;
}
@keyframes ring-in { from { transform: scale(0.7); opacity: 0; } }
.hero-ring-inner {
  width: 74px; height: 74px; border-radius: 50%;
  background: #5569cf;
  display: flex; flex-direction: column; align-items: center; justify-content: center;
}
.hero-ring-inner b { font-size: clamp(18px, 1.3125vw, 21px); line-height: 1.1; }
.hero-ring-inner small { font-size: clamp(8px, 0.625vw, 10px); opacity: 0.78; margin-top: 2px; }
.hero-meta { display: flex; flex-direction: column; gap: 7px; min-width: 132px; }
.hero-meta-line { display: flex; align-items: center; gap: 7px; font-size: clamp(10px, 0.75vw, 12px); opacity: 0.9; }
.city-select { width: 132px; }
.city-select :deep(.el-select__wrapper) {
  min-height: 24px; padding: 0 8px; border-radius: 8px;
  background: rgba(255, 255, 255, 0.14); box-shadow: none !important;
}
.city-select :deep(.el-select__selected-item) { color: #fff; font-size: clamp(9.5px, 0.7188vw, 11.5px); }
.city-select :deep(.el-select__placeholder) { color: rgba(255, 255, 255, 0.7); font-size: clamp(9.5px, 0.7188vw, 11.5px); }
.city-select :deep(.el-select__caret) { color: #fff; }

/* ---------- 两块主面板 ---------- */
.dash-grid {
  display: grid;
  grid-template-columns: minmax(0, 14fr) minmax(0, 10fr);
  gap: 16px;
  align-items: stretch;
}
.panel {
  min-width: 0;
  min-width: 0;
  padding: 20px;
  border-radius: 18px;
  border: 1px solid var(--adm-border);
  background: var(--adm-card-bg, #fff);
  box-shadow: 0 4px 18px rgba(31, 45, 80, 0.04);
  animation: panel-in 0.55s ease both;
}
.panel--schedule { animation-delay: 0.05s; }
.panel--publish { animation-delay: 0.15s; }
@keyframes panel-in { from { transform: translateY(12px); opacity: 0; } }
.panel-head {
  display: flex; align-items: center; justify-content: space-between; gap: 12px;
  padding-bottom: 16px; border-bottom: 1px solid var(--adm-border);
}
.panel-title-wrap { display: flex; align-items: center; gap: 12px; min-width: 0; }
.panel-title-wrap h3 { margin: 0; font-size: clamp(13px, 1vw, 16px); color: var(--adm-text-primary); font-weight: 700; }
.panel-title-wrap p { margin: 3px 0 0; font-size: clamp(9.5px, 0.7188vw, 11.5px); color: var(--adm-text-secondary); }
.panel-icon {
  width: 38px; height: 38px; flex-shrink: 0;
  border-radius: 12px; display: grid; place-items: center;
}
.panel-icon--blue { color: #4d7fe6; background: rgba(77, 127, 230, 0.12); }
.panel-icon--mint { color: #23a679; background: rgba(35, 166, 121, 0.12); }
.panel-link {
  display: inline-flex; align-items: center; gap: 4px;
  border: 0; background: transparent; color: var(--el-color-primary);
  font-size: clamp(10px, 0.75vw, 12px); cursor: pointer; white-space: nowrap;
}
.panel-link:hover { text-decoration: underline; }
/* 卡片内独立筛选：左侧按创作者，右侧按账号，互不混用 */
.panel-head-actions { display: flex; align-items: center; gap: 10px; flex-shrink: 0; }
.filter-select { width: 150px; }
.filter-select--creator { width: 150px; }
/* ghost 外观由 FilterSelect 的 --ghost 变体统一处理，这里只保留头像与选项布局 */
.filter-avatar {
  flex-shrink: 0; width: 18px; height: 18px; border-radius: 6px; object-fit: cover;
  display: inline-grid; place-items: center; margin-right: 4px;
  font-size: 10px; font-weight: 700; color: #fff; background: var(--adm-panel);
}
.filter-avatar :deep(svg) { width: 12px; height: 12px; color: var(--adm-text-secondary); }
.filter-avatar--all { color: #5b8ff9; background: rgba(91, 143, 249, 0.14); }
.filter-option { display: flex; align-items: center; gap: 8px; min-width: 0; }
.filter-option .filter-avatar { width: 22px; height: 22px; border-radius: 7px; margin-right: 0; }
.filter-option .filter-avatar :deep(svg) { width: 13px; height: 13px; }
.filter-option-name { font-size: 12px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }

.kpi-grid { display: grid; gap: 10px; margin: 16px 0 18px; }
.kpi-grid--4 { grid-template-columns: repeat(4, minmax(0, 1fr)); }
.kpi-grid--6 { grid-template-columns: repeat(3, minmax(0, 1fr)); }
/* 统计卡片：左侧大圆形图标 + 右侧上标签下数值（参考目标样式） */
.kpi {
  position: relative; overflow: hidden;
  min-width: 0; padding: 11px 14px;
  border-radius: 13px;
  border: 1px solid var(--adm-border);
  background: var(--adm-panel);
  display: flex; flex-direction: row; align-items: center; gap: 12px;
  transition: transform 0.2s ease, box-shadow 0.2s ease;
  animation: kpi-in 0.5s ease both;
}
.kpi:hover { transform: translateY(-3px); box-shadow: 0 8px 18px rgba(31, 45, 80, 0.08); }
.kpi:nth-child(2) { animation-delay: 0.06s; }
.kpi:nth-child(3) { animation-delay: 0.12s; }
.kpi:nth-child(4) { animation-delay: 0.18s; }
@keyframes kpi-in { from { transform: translateY(8px); opacity: 0; } }
.kpi-icon {
  flex: 0 0 auto;
  width: 46px; height: 46px; border-radius: 50%;
  display: grid; place-items: center;
}
.kpi-text { display: flex; flex-direction: column; gap: 2px; min-width: 0; }
.kpi-label { order: 1; font-size: clamp(9.5px, 0.7188vw, 11.5px); color: var(--adm-text-secondary); white-space: nowrap; }
.kpi-value { order: 2; font-size: clamp(19px, 1.375vw, 22px); line-height: 1.15; font-weight: 750; color: var(--adm-text-primary); }
.kpi--amber .kpi-icon { color: #d98a28; background: rgba(230, 162, 60, 0.14); }
.kpi--amber .kpi-value { color: #c77b1d; }
.kpi--blue .kpi-icon { color: #4d7fe6; background: rgba(77, 127, 230, 0.13); }
.kpi--blue .kpi-value { color: #3f70dc; }
.kpi--violet .kpi-icon { color: #8065d9; background: rgba(128, 101, 217, 0.13); }
.kpi--violet .kpi-value { color: #7357cf; }
.kpi--green .kpi-icon { color: #23a679; background: rgba(35, 166, 121, 0.13); }
.kpi--green .kpi-value { color: #19976c; }
.kpi--cyan .kpi-icon { color: #2b93a8; background: rgba(43, 147, 168, 0.13); }
.kpi--cyan .kpi-value { color: #2b93a8; }

.section-caption {
  display: flex; align-items: baseline; justify-content: space-between; gap: 10px;
  margin: 4px 0 10px;
}
.section-caption--tight { margin-top: 20px; padding-top: 16px; border-top: 1px dashed var(--adm-border); }
.section-caption span { font-size: clamp(11px, 0.8125vw, 13px); font-weight: 650; color: var(--adm-text-primary); }
.section-caption small { font-size: clamp(9px, 0.6875vw, 11px); color: var(--adm-text-placeholder); }

.caption-actions { display: inline-flex; align-items: baseline; gap: 10px; }

.rank-list { display: flex; flex-direction: column; gap: 7px; max-height: 330px; overflow-y: auto; padding-right: 2px; }
.rank-row { display: flex; align-items: center; gap: 10px; padding: 7px 9px; border-radius: 11px; transition: background 0.18s ease; cursor: pointer; }
.rank-row:hover { background: var(--adm-panel); }
.rank-row.is-active { background: var(--adm-panel-hover); box-shadow: inset 2px 0 0 var(--el-color-primary); }
.rank-row.is-active .rank-line b { color: var(--el-color-primary); }
.rank-no {
  flex-shrink: 0; width: 20px; height: 20px; border-radius: 7px;
  display: grid; place-items: center; font-size: clamp(9px, 0.6875vw, 11px); font-weight: 700;
  color: var(--adm-text-secondary); background: var(--adm-panel);
}
.rank-no.is-top { color: #fff; background: linear-gradient(135deg, #f6b34b, #ef8f3a); }
.rank-avatar {
  flex-shrink: 0; width: 30px; height: 30px; border-radius: 9px; overflow: hidden;
  display: grid; place-items: center; color: var(--adm-text-placeholder); background: var(--adm-panel);
}
.rank-avatar img { width: 100%; height: 100%; object-fit: cover; }
.rank-main { flex: 1; min-width: 0; }
.rank-line { display: flex; align-items: baseline; justify-content: space-between; gap: 8px; }
.rank-line b { font-size: clamp(10.5px, 0.7812vw, 12.5px); color: var(--adm-text-primary); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.rank-plays { font-size: clamp(9.5px, 0.7188vw, 11.5px); font-weight: 700; color: var(--el-color-primary); flex-shrink: 0; }
.rank-meta { margin-top: 3px; font-size: clamp(8.5px, 0.6562vw, 10.5px); color: var(--adm-text-placeholder); }
.rank-bar { height: 5px; margin-top: 6px; border-radius: 999px; background: var(--adm-panel); overflow: hidden; }
.rank-bar i {
  display: block; height: 100%; border-radius: 999px;
  background: linear-gradient(90deg, #6fa4f5, #4d7fe6);
  animation: bar-grow 0.9s cubic-bezier(0.22, 0.75, 0.3, 1) both;
  transform-origin: left;
}
@keyframes bar-grow { from { transform: scaleX(0); } }
.rank-more {
  display: flex; align-items: center; justify-content: center; gap: 4px;
  padding: 6px 0 2px; font-size: clamp(9.5px, 0.7188vw, 11.5px);
  color: var(--el-color-primary); cursor: pointer;
}
.rank-more:hover { text-decoration: underline; }
.list-empty { padding: 18px 0; text-align: center; font-size: clamp(10px, 0.75vw, 12px); color: var(--adm-text-placeholder); }

/* ---------- 全部账号弹窗 ---------- */
.rank-dialog-hint { margin: 0 0 12px; font-size: 12px; color: var(--adm-text-secondary); }
.rank-dialog-list { max-height: min(52vh, 460px); overflow-y: auto; display: flex; flex-direction: column; gap: 6px; }
.rank-dialog-row {
  display: flex; align-items: center; gap: 10px;
  padding: 8px 10px; border-radius: 10px; cursor: pointer;
  border: 1px solid transparent; background: var(--adm-panel);
}
.rank-dialog-row:hover { background: var(--adm-panel-hover); }
.rank-dialog-row.is-active { border-color: var(--el-color-primary); }
.rank-dialog-main { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 2px; }
.rank-dialog-main b { font-size: 12px; color: var(--adm-text-primary); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.rank-dialog-main small { font-size: 10px; color: var(--adm-text-placeholder); }
.rank-dialog-metrics { display: flex; flex-direction: column; align-items: flex-end; gap: 2px; flex-shrink: 0; }
.rank-dialog-metrics span { font-size: 10.5px; color: var(--adm-text-secondary); }
.rank-dialog-row.is-active .rank-dialog-metrics span:first-child { color: var(--el-color-primary); font-weight: 700; }

/* ---------- 更新提醒：嵌入制作排期面板，标题行左对齐 ---------- */
.reminder-strip {
  display: flex;
  flex-direction: column;
  margin-top: 16px;
  padding: 12px 0 0;
  border-radius: 0;
  border: none;
  border-top: 1px dashed var(--adm-border);
  background: transparent;
}
.reminder-head { display: flex; align-items: center; flex-wrap: wrap; gap: 8px 12px; margin-bottom: 10px; }
.reminder-title {
  display: inline-flex; align-items: center; gap: 6px; flex-wrap: wrap;
  font-size: clamp(10.5px, 0.7812vw, 12.5px); font-weight: 650; color: var(--adm-text-primary);
}
.reminder-summary { font-weight: 400; font-size: clamp(9px, 0.6875vw, 11px); color: var(--adm-text-secondary); }
/* 与统计卡片同一套四列栅格，避免单张卡片过宽、中间大片留白 */
.reminder-track { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 10px; padding-bottom: 4px; }
.reminder-card {
  min-width: 0; display: flex; align-items: center; gap: 7px;
  padding: 9px 10px; border-radius: 12px;
  background: var(--adm-card-bg, #fff); border: 1px solid var(--adm-border);
}
.reminder-card.is-overdue, .reminder-card.is-offline { border-color: var(--adm-coral-bg); }
.reminder-card.is-today { border-color: var(--adm-amber-bg); }
.reminder-card.is-tomorrow { border-color: var(--adm-blue-bg); }
.reminder-card.is-clickable { cursor: pointer; }
.reminder-card.is-clickable:hover { box-shadow: 0 2px 10px rgba(0, 0, 0, 0.06); }
.reminder-card img, .reminder-avatar-empty {
  flex-shrink: 0; width: 28px; height: 28px; border-radius: 8px; object-fit: cover;
  display: grid; place-items: center; color: var(--adm-text-placeholder); background: var(--adm-panel);
}
.reminder-copy { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 4px; }
.reminder-line { display: flex; align-items: center; gap: 6px; min-width: 0; }
.reminder-line--name b { max-width: 100%; }
.reminder-line--meta { gap: 5px; }
.reminder-line b { font-size: clamp(10px, 0.75vw, 12px); color: var(--adm-text-primary); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.reminder-rhythm {
  flex-shrink: 0; font-size: clamp(8.5px, 0.6562vw, 10.5px); font-weight: 600;
  padding: 1px 7px; border-radius: 6px; border: 1px solid transparent; line-height: 16px;
}
.reminder-due {
  flex-shrink: 0; display: inline-flex; align-items: center; justify-content: center; max-width: 92px;
  height: 20px; padding: 0 7px; border-radius: 999px;
  font-size: clamp(8.5px, 0.6562vw, 10.5px); font-weight: 600;
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.reminder-owner {
  flex-shrink: 1; min-width: 0; max-width: 110px; overflow: hidden;
  text-overflow: ellipsis; white-space: nowrap;
  font-size: clamp(8.5px, 0.6562vw, 10.5px); font-weight: 600;
  color: var(--adm-text-secondary);
}
/* 周计划入口：轻量胶囊，与卡片内 ghost 下拉同一视觉层级 */
.weekly-plan-btn {
  display: inline-flex; align-items: center; gap: 5px; flex-shrink: 0;
  height: 28px; padding: 0 9px;
  border: 0; border-radius: 8px;
  background: rgba(77, 127, 230, 0.10); color: #4d7fe6;
  font-size: clamp(9.5px, 0.7188vw, 11.5px); font-weight: 600;
  cursor: pointer; white-space: nowrap;
  transition: background 0.18s ease;
}
.weekly-plan-btn:hover { background: rgba(77, 127, 230, 0.18); }
.weekly-plan-btn .el-icon { font-size: 13px; }
.reminder-empty { padding: 8px 2px 2px; font-size: clamp(10px, 0.75vw, 12px); color: var(--adm-text-secondary); }

/* 本周创作计划：账号 × 周一~周日 矩阵（白色圆角卡片风，与其他弹窗一致） */
.weekly-plan-dialog.el-dialog { background: #fff; }
.weekly-plan-dialog.el-dialog .el-dialog__header { padding: 16px 20px 13px; }
.weekly-plan-dialog.el-dialog .el-dialog__body { padding: 4px 20px 12px; }
.weekly-plan-dialog.el-dialog .el-dialog__footer { padding: 10px 20px 16px; }
.weekly-plan-head { display: flex; align-items: center; justify-content: space-between; gap: 12px; width: 100%; padding-right: 32px; }
.weekly-plan-title { display: inline-flex; align-items: center; gap: 8px; font-size: clamp(13px, 1vw, 16px); font-weight: 700; color: var(--adm-text-primary); }
.weekly-plan-title .el-icon { color: var(--el-color-primary); }
.weekly-plan-range {
  padding: 2px 8px; border-radius: 999px;
  background: var(--adm-blue-bg, #e8f0f8); color: var(--adm-text-secondary);
  font-size: clamp(10px, 0.75vw, 12px); font-weight: 600;
}
/* 排期锁定：默认只读，解锁后才可点击卡片改排期 */
.weekly-lock-btn {
  display: inline-flex; align-items: center; gap: 5px;
  height: 30px; padding: 0 11px; border: 1px solid var(--adm-border);
  border-radius: 999px; background: var(--adm-panel-soft, #f1f5f9);
  color: var(--adm-text-secondary); font-size: clamp(10px, 0.75vw, 12px);
  font-weight: 600; cursor: pointer; white-space: nowrap;
}
.weekly-lock-btn:hover { color: var(--el-color-primary); border-color: var(--el-color-primary-light-5, #b3d1ee); }
.weekly-lock-btn.is-editing {
  color: #fff; border-color: var(--el-color-primary); background: var(--el-color-primary);
  box-shadow: 0 2px 8px rgba(77, 127, 230, 0.28);
}
/* 周切换：分段胶囊按钮组，当前周高亮 */
.weekly-plan-nav {
  display: inline-flex; align-items: center; gap: 2px;
  padding: 3px; border-radius: 999px;
  background: var(--adm-panel-soft, #f1f5f9);
}
.weekly-nav-btn.el-button {
  height: 26px; padding: 0 11px; margin: 0; border: none; border-radius: 999px;
  background: transparent; color: var(--adm-text-secondary);
  font-size: clamp(10px, 0.75vw, 12px); font-weight: 600;
  display: inline-flex; align-items: center; gap: 4px;
}
.weekly-nav-btn.el-button:hover { background: rgba(255, 255, 255, 0.7); color: var(--el-color-primary); }
.weekly-nav-btn.el-button.is-active {
  background: #fff; color: var(--el-color-primary);
  box-shadow: 0 1px 5px rgba(123, 163, 209, 0.22);
}
.weekly-nav-btn.el-button.is-disabled { opacity: 0.5; }
.weekly-plan-body { min-height: 180px; }
.weekly-plan-empty { padding: 48px 0; text-align: center; color: var(--adm-text-placeholder); font-size: clamp(11px, 0.8125vw, 13px); }
/* 模式提示条：查看 / 修改排期两态明显区分 */
.weekly-mode-tip {
  display: flex; align-items: flex-start; gap: 7px; margin-bottom: 10px;
  padding: 8px 12px; border-radius: 8px;
  border: 1px solid var(--adm-border);
  background: var(--adm-panel-soft, #f8fafc);
  color: var(--adm-text-secondary); font-size: clamp(10px, 0.75vw, 12px); line-height: 1.5;
}
.weekly-mode-tip .el-icon { flex-shrink: 0; margin-top: 1px; color: var(--adm-text-secondary); }
.weekly-mode-tip.is-editing {
  border-color: rgba(77, 127, 230, 0.35); background: rgba(77, 127, 230, 0.08); color: #4d7fe6; font-weight: 600;
}
.weekly-mode-tip.is-editing .el-icon { color: #4d7fe6; }
.weekly-grid-wrap {
  overflow-x: auto;
  border: 1px solid var(--adm-border-dark, rgba(123, 163, 209, 0.18));
  border-radius: 12px; background: #fff;
  transition: border-color var(--adm-dur-xs, 0.16s) var(--adm-ease-out, ease), box-shadow var(--adm-dur-xs, 0.16s) var(--adm-ease-out, ease);
}
.weekly-grid-wrap.is-editing {
  border-color: rgba(245, 158, 11, 0.35);
}
.weekly-grid { width: 100%; border-collapse: separate; border-spacing: 0; table-layout: fixed; min-width: 920px; }
.weekly-grid th, .weekly-grid td {
  border-bottom: 1px solid var(--adm-border-dark, rgba(123, 163, 209, 0.18));
  border-right: 1px solid var(--adm-border-dark, rgba(123, 163, 209, 0.18));
  padding: 8px; text-align: center; vertical-align: middle;
}
.weekly-grid th:last-child, .weekly-grid td:last-child { border-right: none; }
.weekly-grid tbody tr:last-child th, .weekly-grid tbody tr:last-child td { border-bottom: none; }
.weekly-grid thead th {
  position: sticky; top: 0; z-index: 2;
  background: var(--adm-panel-soft, #f8fafc);
  font-size: clamp(10px, 0.75vw, 12px); font-weight: 600; color: var(--adm-text-regular);
}
.weekly-grid th.is-today { background: var(--adm-blue-bg, #eef4ff); color: var(--adm-blue, #2563eb); }
.weekly-day-name { line-height: 1.3; }
.weekly-day-date { font-size: clamp(9px, 0.68vw, 11px); font-weight: 400; color: var(--adm-text-placeholder); }
.weekly-account-col { width: 132px; text-align: left !important; }
.weekly-account { display: flex; align-items: center; gap: 8px; min-width: 0; }
.weekly-avatar { flex-shrink: 0; width: 30px; height: 30px; border-radius: 8px; object-fit: cover; display: grid; place-items: center; background: var(--adm-panel); color: var(--adm-text-placeholder); }
.weekly-avatar.is-empty { background: var(--adm-panel); }
.weekly-account-info { min-width: 0; }
.weekly-account-name { font-size: clamp(10px, 0.75vw, 12px); font-weight: 600; color: var(--adm-text-primary); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.weekly-account-rhythm { margin-top: 2px; font-size: clamp(9px, 0.68vw, 11px); color: var(--adm-text-secondary); }
.weekly-grid td.weekly-cell { height: 78px; padding: 5px; }
.weekly-grid td.weekly-cell.is-today { background: color-mix(in srgb, var(--adm-blue-bg, #eef4ff) 45%, transparent); }
.weekly-plan-card {
  position: relative; width: 100%; height: 100%; min-height: 78px;
  border-radius: 10px; overflow: hidden; cursor: pointer;
  border: 1px solid var(--adm-border-dark, rgba(123, 163, 209, 0.18));
  background: #fff;
  transition: border-color var(--adm-dur-xs, 0.16s) var(--adm-ease-out, ease), box-shadow var(--adm-dur-xs, 0.16s) var(--adm-ease-out, ease);
}
.weekly-plan-card:hover {
  border-color: rgba(245, 158, 11, 0.45);
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.06);
}
.weekly-cover { width: 100%; height: 100%; object-fit: cover; display: grid; place-items: center; color: var(--adm-text-placeholder); }
.weekly-cover.is-empty { background: var(--adm-panel-soft, #f1f5f9); }
/* 状态标签统一形状/字号，仅语义色区分；图例与单元格复用同一套样式 */
.weekly-chip {
  display: inline-flex; align-items: center; justify-content: center;
  padding: 0 7px; border-radius: 999px; border: 1px solid transparent;
  background: var(--adm-panel-soft, #f1f5f9); color: var(--adm-text-secondary);
  font-size: clamp(9px, 0.68vw, 11px); font-weight: 600; line-height: 18px;
  white-space: nowrap;
}
.weekly-plan-card .weekly-chip { position: absolute; top: 4px; left: 4px; background: var(--adm-panel); }
.weekly-chip.is-已完成 { background: var(--adm-mint-bg, #ecfdf5); color: var(--adm-mint, #059669); border-color: var(--adm-mint-bg, #d1fae5); }
.weekly-chip.is-待发布 { background: var(--adm-amber-bg, #fffbeb); color: var(--adm-amber, #d97706); border-color: var(--adm-amber-bg, #fde68a); }
.weekly-chip.is-制作中 { background: var(--adm-blue-bg, #eef4ff); color: var(--adm-blue, #2563eb); border-color: var(--adm-blue-bg, #dbeafe); }
.weekly-chip.is-废弃 { background: var(--adm-coral-bg, #fef2f2); color: var(--adm-coral, #dc2626); border-color: var(--adm-coral-bg, #fecaca); }
.weekly-chip.is-expected {
  background: var(--adm-amber-bg, #fffbeb); color: var(--adm-amber, #b45309);
  border: 1px dashed var(--adm-amber, #f59e0b);
}
.weekly-chip.is-idle { background: transparent; color: var(--adm-text-placeholder, #a8abb2); border-color: var(--adm-border); }
.weekly-legend {
  display: flex; align-items: center; justify-content: flex-start; flex-wrap: wrap;
  gap: 6px; padding: 2px 2px 10px;
}
.weekly-legend-label { font-size: clamp(9px, 0.68vw, 11px); color: var(--adm-text-secondary); font-weight: 600; margin-right: 4px; }
.weekly-cell-title {
  position: absolute; bottom: 0; left: 0; right: 0;
  padding: 10px 5px 4px; font-size: clamp(9px, 0.68vw, 11px); color: #fff;
  background: linear-gradient(transparent, rgba(0, 0, 0, 0.65));
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
/* 空位补位：应更新日与无需更新日共用同一高度，靠标签语义和虚线框区分 */
.weekly-empty-slot {
  display: flex; flex-direction: column; align-items: center; justify-content: center;
  gap: 4px; height: 100%; min-height: 60px; border-radius: 10px; cursor: pointer;
  border: 1px solid var(--adm-border-dark, rgba(123, 163, 209, 0.18));
  background: var(--adm-panel-soft, #f8fafc);
}
.weekly-empty-slot:hover { border-color: rgba(245, 158, 11, 0.45); }
/* 待排期：醒目橙色虚线；无需更新：灰底实线且更淡，两态一眼可辨 */
.weekly-empty-slot.is-expected {
  border: 1.5px dashed var(--adm-amber, #f59e0b);
  background: color-mix(in srgb, var(--adm-amber-bg, #fffbeb) 55%, transparent);
}
.weekly-empty-slot.is-idle {
  border: 1px solid var(--adm-border);
  background: repeating-linear-gradient(135deg, var(--adm-panel-soft, #f6f8fb), var(--adm-panel-soft, #f6f8fb) 6px, #fff 6px, #fff 12px);
  opacity: 0.85;
}
.weekly-empty-slot.is-idle .weekly-chip { opacity: 0.75; }
.weekly-slot-icon { font-size: clamp(13px, 1vw, 16px); color: var(--adm-amber, #f59e0b); }
.weekly-empty-slot.is-idle .weekly-slot-icon { color: var(--adm-text-placeholder); }
/* 修改排期态：格子加可点提示光标与 hover 反馈 */
.weekly-grid-wrap.is-editing .weekly-empty-slot { cursor: pointer; }
/* 编辑态仅用底色反馈，不换边框、不位移，避免格子反复闪烁 */
.weekly-grid-wrap.is-editing .weekly-empty-slot:hover {
  background: color-mix(in srgb, var(--adm-amber-bg, #fffbeb) 75%, transparent);
}
.weekly-empty-slot.is-marked-yes {
  border-color: var(--adm-amber, #f59e0b);
  background: color-mix(in srgb, var(--adm-amber-bg, #fffbeb) 65%, transparent);
}
/* 动态排期：同账号同日多条时的堆叠角标 */
.weekly-more-badge {
  position: absolute; top: 4px; right: 4px; z-index: 1;
  min-width: 20px; height: 18px; padding: 0 5px;
  display: inline-flex; align-items: center; justify-content: center;
  border: 0; border-radius: 999px; background: var(--el-color-primary); color: #fff;
  font-size: clamp(9px, 0.68vw, 11px); font-weight: 700; cursor: pointer;
}
.weekly-more-badge:hover { filter: brightness(1.08); }
.weekly-empty-slot.is-disabled { cursor: default; }
.weekly-empty-slot.is-disabled:hover { border-color: var(--adm-border-dark, rgba(123, 163, 209, 0.18)); }
/* 修改排期态：有计划的卡片也进入可点切换态 */
.weekly-plan-card.is-editing { border: 1px solid var(--adm-border-dark, rgba(123, 163, 209, 0.18)); }
.weekly-plan-card.is-marked-no { opacity: 0.62; }
/* 上周只读：去掉可点击态 */
.weekly-cell.is-readonly .weekly-plan-card,
.weekly-cell.is-readonly .weekly-empty-slot { cursor: default; }
.weekly-cell.is-readonly .weekly-plan-card:hover {
  border-color: var(--adm-border-dark, rgba(123, 163, 209, 0.18));
  box-shadow: none;
}
/* 排期详情弹窗：只读信息 + 底部改期入口 */
.weekly-detail-dialog.el-dialog { background: #fff; }
.weekly-detail-dialog.el-dialog .el-dialog__header { padding: 16px 20px 12px; border-bottom: 1px solid var(--adm-border); }
.weekly-detail-dialog.el-dialog .el-dialog__body { padding: 16px 20px 4px; }
.weekly-detail-dialog.el-dialog .el-dialog__footer { padding: 12px 20px 18px; border-top: 1px solid var(--adm-border); }
.weekly-detail-head { display: flex; align-items: center; justify-content: space-between; gap: 12px; width: 100%; padding-right: 32px; }
.weekly-detail-head-main { display: flex; align-items: center; gap: 10px; min-width: 0; }
.weekly-detail-head-main .adm-dialog-head { padding: 0; }
.weekly-detail-count {
  padding: 2px 8px; border-radius: 999px; background: rgba(77, 127, 230, 0.1);
  color: #4d7fe6; font-size: clamp(9.5px, 0.7vw, 11.5px); font-weight: 600;
}
.weekly-detail-switch { display: inline-flex; gap: 6px; }
.weekly-detail-switch button {
  width: 26px; height: 26px; display: grid; place-items: center;
  border: 1px solid var(--adm-border); border-radius: 8px;
  background: var(--adm-panel, #fff); color: var(--adm-text-secondary); cursor: pointer;
}
.weekly-detail-switch button:hover:not(:disabled) { background: var(--adm-active-bg); color: var(--el-color-primary); }
.weekly-detail-switch button:disabled { opacity: 0.4; cursor: not-allowed; }
.weekly-detail-body { max-height: 58vh; overflow-y: auto; padding: 2px; }
.wd-section + .wd-section { margin-top: 16px; }
/* 模块标题：图标 + 文字，与其他弹窗分区一致 */
.wd-section h4 {
  display: flex; align-items: center; gap: 6px;
  margin: 0 0 9px 2px; font-size: clamp(11px, 0.8125vw, 13px);
  font-weight: 700; color: var(--adm-text-primary);
}
.wd-section h4 .el-icon { color: var(--el-color-primary); }
/* 统一白色卡片容器 */
.wd-card {
  padding: 12px 14px; border: 1px solid var(--adm-border);
  border-radius: 10px; background: #fff;
}
/* 参考视频：三行结构 + 标签 */
.wd-ref-card { display: flex; gap: 12px; align-items: center; }
.wd-ref-cover {
  flex-shrink: 0; width: 84px; height: 84px; border-radius: 9px; object-fit: cover;
  display: grid; place-items: center; background: var(--adm-panel-soft, #f1f5f9); color: var(--adm-text-placeholder);
}
.wd-ref-info { min-width: 0; flex: 1; display: flex; flex-direction: column; gap: 6px; }
.wd-ref-title { font-size: clamp(12px, 0.875vw, 14px); font-weight: 700; color: var(--adm-text-primary); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
/* 第三行：@作者 + 图标发布日期 + 图标时长，与创意自动获取数据同款 */
.wd-ref-meta { display: flex; align-items: center; flex-wrap: wrap; gap: 10px; font-size: var(--fs-xs, 11px); color: var(--el-text-color-secondary); }
.wd-ref-meta span { display: inline-flex; align-items: center; gap: 4px; white-space: nowrap; }
.wd-ref-meta .el-icon { color: var(--adm-text-placeholder); }
.wd-ref-author { max-width: 150px; font-weight: 600; color: var(--adm-text-secondary); overflow: hidden; text-overflow: ellipsis; }
/* 发布信息 */
.wd-publish-row { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.wd-account-avatar {
  width: 28px; height: 28px; border-radius: 8px; object-fit: cover;
  display: grid; place-items: center; background: var(--adm-panel-soft, #f1f5f9); color: var(--adm-text-placeholder);
}
.wd-account-name { font-size: clamp(11px, 0.8125vw, 13px); font-weight: 700; color: var(--adm-text-primary); }
.wd-plan-date { margin-left: auto; display: inline-flex; align-items: center; gap: 4px; font-size: clamp(10px, 0.75vw, 12px); font-weight: 600; color: var(--el-color-primary); }
/* 制作信息：两行两列，标签在前、内容同行在后 */
.wd-info-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 14px 18px; }
.wd-info-item { display: flex; flex-direction: row; align-items: center; gap: 8px; min-width: 0; }
.wd-info-label { flex: 0 0 auto; display: inline-flex; align-items: center; gap: 4px; font-size: clamp(9.5px, 0.7vw, 11.5px); color: var(--adm-text-secondary); }
.wd-info-label .el-icon { color: var(--adm-text-placeholder); }
.wd-info-item > b { font-size: clamp(11px, 0.8125vw, 13px); font-weight: 600; color: var(--adm-text-primary); line-height: 1.5; word-break: break-word; }
.wd-person { display: inline-flex; align-items: center; gap: 6px; }
.wd-person img, .wd-person-dot { width: 20px; height: 20px; border-radius: 6px; object-fit: cover; display: grid; place-items: center; color: #fff; font-size: 10px; }
.weekly-detail-empty { padding: 36px 0; text-align: center; color: var(--adm-text-placeholder); font-size: 12px; }
/* 创作周期时间轴：已发生节点变绿 */
.wd-cycle { display: flex; align-items: flex-start; justify-content: space-between; gap: 8px; padding: 16px 8px 8px; }
.wd-cycle-node { position: relative; flex: 1; min-width: 0; display: flex; flex-direction: column; align-items: center; gap: 6px; text-align: center; }
.wd-cycle-node:not(:last-child)::after { content: ''; position: absolute; top: 5px; left: 50%; width: 100%; height: 2px; background: var(--adm-border); }
.wd-cycle-node.is-done:not(:last-child)::after { background: var(--adm-mint, #7bc8a0); }
.wd-cycle-dot { position: relative; z-index: 1; width: 11px; height: 11px; border-radius: 50%; background: var(--adm-panel, #fff); border: 2px solid var(--adm-border-dark, #c8d3e0); }
.wd-cycle-node.is-done .wd-cycle-dot { background: var(--adm-mint, #7bc8a0); border-color: var(--adm-mint, #7bc8a0); box-shadow: 0 0 0 3px var(--adm-mint-bg, #e4f6ee); }
.wd-cycle-label { font-size: clamp(9.5px, 0.7vw, 11.5px); color: var(--adm-text-secondary); }
.wd-cycle-node.is-done .wd-cycle-label { color: var(--adm-mint, #7bc8a0); font-weight: 600; }
.wd-cycle-node b { font-size: clamp(10px, 0.75vw, 12px); color: var(--adm-text-placeholder); font-weight: 600; }
.wd-cycle-node.is-done b { color: var(--adm-text-primary); }
/* 待排期选择窗口：与「匹配参考视频创作记录」同款搜索 + 卡片列表 */
/* 选择排期视频：高度随候选条数自适应，只有超过可用高度时才滚动，不预留大块空白 */
.weekly-pick-dialog.el-dialog { align-self: center; top: auto !important; margin: 0 auto !important; transform: none; height: auto; max-height: min(560px, calc(100vh - 48px)); }
.weekly-pick-dialog.el-dialog .el-dialog__body { padding: 12px 20px 8px; }
.weekly-pick-body { display: flex; flex-direction: column; gap: 12px; flex: 0 0 auto; min-height: 0; box-sizing: border-box; }
.weekly-pick-search { width: 100%; }
.weekly-pick-options {
  display: flex; flex-direction: column; gap: 8px; flex: 0 1 auto; min-height: 0;
  max-height: min(380px, calc(100vh - 220px));
  overflow-y: auto; overscroll-behavior: contain; padding-right: 4px;
}
.weekly-pick-row {
  display: flex; align-items: center; gap: 10px; padding: 8px 10px; cursor: pointer;
  border: 1px solid var(--adm-border); border-radius: 10px; background: var(--adm-panel-soft);
}
.weekly-pick-row:hover { border-color: var(--el-color-primary-light-5, #b3d1ee); }
.weekly-pick-row.is-checked { border-color: var(--el-color-primary); background: var(--el-color-primary-light-9); }
.weekly-pick-cover {
  flex-shrink: 0; width: 48px; height: 48px; border-radius: 8px; object-fit: cover;
  display: grid; place-items: center; background: var(--adm-panel-soft, #f1f5f9); color: var(--adm-text-placeholder);
  border: 1px solid var(--adm-border);
}
.weekly-pick-info { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 5px; }
.weekly-pick-info b { font-size: clamp(11px, 0.8125vw, 13px); color: var(--adm-text-primary); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.weekly-pick-tags { display: flex; align-items: center; gap: 6px; }
.weekly-pick-info .weekly-chip { font-style: normal; }
.weekly-pick-creator { font-size: clamp(9.5px, 0.7vw, 11.5px); color: var(--adm-text-secondary); }
.weekly-pick-check-icon { flex-shrink: 0; font-size: 16px; color: var(--el-color-primary); }
.weekly-pick-footer { display: flex; align-items: center; justify-content: space-between; gap: 12px; }
.weekly-pick-tip { font-size: clamp(10px, 0.75vw, 12px); color: var(--adm-text-secondary); }
.wd-save-btn {
  min-width: 76px; height: 30px; padding: 0 14px; border: 0; border-radius: 999px;
  display: inline-flex; align-items: center; justify-content: center; gap: 5px;
  background: var(--el-color-primary); color: #fff;
  font-size: clamp(10px, 0.75vw, 12px); font-weight: 600; line-height: 1; cursor: pointer;
}
.wd-save-btn :deep(.el-icon) { font-size: 13px; margin-right: 0; }
.wd-save-btn:disabled { opacity: 0.55; cursor: not-allowed; }

@media (max-width: 1200px) {
  .dash-grid { grid-template-columns: minmax(0, 1fr); }
  /* 统计与更新任务统一保持一行四列，不再随面板折行 */
  .kpi-grid--4 { grid-template-columns: repeat(4, minmax(0, 1fr)); }
  .reminder-track { grid-template-columns: repeat(4, minmax(0, 1fr)); }
  .hero-side { gap: 14px; }
  .kpi-grid--6 { grid-template-columns: repeat(3, minmax(0, 1fr)); }
}
@media (max-width: 768px) {
  .hero { padding: 20px; }
  .hero-inner { flex-direction: column; align-items: flex-start; }
  .hero-copy h2 { font-size: clamp(18px, 1.3125vw, 21px); }
  .hero-side { width: 100%; justify-content: space-between; }
  .kpi-grid--6 { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .panel-head { flex-wrap: wrap; }
  .panel-head-actions { width: 100%; justify-content: flex-end; }
  .caption-actions { flex-wrap: wrap; justify-content: flex-end; }
}
</style>

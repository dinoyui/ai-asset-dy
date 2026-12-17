<template>
  <div class="stack">
    <PageHeader :icon="Connection" title="我的账号" tone="coral" desc="第五步 · 视频实际发布的平台账号，维护账号资料、标签与数据指标">
      <template #extra>
        <el-button :icon="Refresh" :loading="creatorSyncing" @click="syncAllCreators">同步创作者数据</el-button>
        <el-input
          v-model="keyword"
          placeholder="搜索账号名称 / ID / 备注"
          clearable
          style="width: 190px"
          @keyup.enter="load"
        >
          <template #prefix><el-icon><Search /></el-icon></template>
        </el-input>
        <FilterSelect
          v-model="platform"
          placeholder="发布平台"
          all-value=""
          :options="publishPlatformOptions.map((p) => ({ value: p.name, label: p.name, raw: p }))"
          :icon="Connection"
          style="width: 150px"
          @change="load"
        >
          <template #option="{ option }">
            <OptionBadge :name="option.raw.name" :color="option.raw.color" :image="option.raw.image" :display="option.raw.display" />
          </template>
        </FilterSelect>
        <el-dropdown trigger="click" @command="onAddCommand">
          <el-button type="primary" :icon="Plus" :loading="loggingId !== null || scanning">
            添加账号<el-icon class="el-icon--right"><ArrowDown /></el-icon>
          </el-button>
          <template #dropdown>
            <el-dropdown-menu>
              <el-dropdown-item command="manual">手动添加</el-dropdown-item>
              <el-dropdown-item command="browser-douyin" divided>抖音扫码登录（推荐）</el-dropdown-item>
              <el-dropdown-item command="video">视频扫码添加</el-dropdown-item>
            </el-dropdown-menu>
          </template>
        </el-dropdown>
      </template>
    </PageHeader>

    <!-- 统计 -->
    <div class="stat-row">
      <StatCard tone="coral" :icon="Connection" label="账号总数" :value="total" sub-label="独立管理的发布账号" />
      <StatCard tone="blue" :icon="VideoCamera" label="视频数量" :value="sumVideoCount" sub-label="各账号作品数合计" />
      <StatCard tone="amber" :icon="Star" label="累计获赞" :value="sumLikesCount" sub-label="各账号获赞合计" />
      <StatCard tone="mint" :icon="UserFilled" label="粉丝总数" :value="sumFollowersCount" sub-label="各账号粉丝合计" />
    </div>

    <!-- 账号列表 -->
    <el-card shadow="never" class="adm-card adm-card--table" :class="{ 'is-loading': loading }">
      <GridSkeleton v-if="loading" :rows="8" :cols="6" />
      <div class="adm-table-wrap">
        <el-table :data="pagedList" stripe style="width: 100%">
          <el-table-column label="头像" min-width="72" align="center">
            <template #default="{ row }">
              <div class="adm-cell-cover">
                <el-image
                  v-if="row.avatar"
                  :src="row.avatar"
                  :preview-src-list="[row.avatar]"
                  preview-teleported
                  fit="cover"
                  class="account-avatar-img"
                  :alt="row.name"
                />
                <div v-else class="account-avatar-img is-empty"><el-icon :size="16"><UserFilled /></el-icon></div>
              </div>
            </template>
          </el-table-column>

          <!-- 账号数据：名称在上，账号 ID + 复制图标在下 -->
          <el-table-column label="账号名称" min-width="158" align="left">
            <template #default="{ row }">
              <div class="account-name-cell">
                <span class="adm-cell-text adm-cell-text--clamp2" :title="row.name">{{ row.name }}</span>
                <div class="account-id-line">
                  <span class="account-id-text" :title="row.account_id || row.douyin_uid">{{ row.account_id || row.douyin_uid || '—' }}</span>
                  <el-button
                    v-if="row.account_id || row.douyin_uid"
                    link
                    class="copy-id-btn"
                    :icon="CopyDocument"
                    title="复制账号 ID"
                    @click="copyAccountId(row)"
                  />
                </div>
              </div>
            </template>
          </el-table-column>

          <!-- 状态：只区分在线 / 离线，点击可重新扫码 -->
          <el-table-column label="状态" min-width="90" align="center">
            <template #default="{ row }">
              <el-tooltip
                :content="`点击扫码登录${row.douyin_login_at ? `｜登录于 ${formatDateTime(row.douyin_login_at)}` : ''}`"
                placement="top"
              >
                <el-tag
                  :type="onlineStatusType(row)"
                  size="small"
                  effect="light"
                  class="login-status-tag"
                  @click="loginAccount(row)"
                >{{ onlineLabel(row) }}</el-tag>
              </el-tooltip>
            </template>
          </el-table-column>

          <el-table-column label="平台" min-width="96" align="center">
            <template #default="{ row }">
              <OptionBadge
                v-if="row.platform"
                :name="row.platform"
                :color="settings.option('publish', row.platform).color"
                :image="settings.option('publish', row.platform).image"
                :display="settings.option('publish', row.platform).display"
              />
              <span v-else class="adm-cell-empty">未标注</span>
            </template>
          </el-table-column>

          <el-table-column label="作品数量" min-width="104" align="right">
            <template #default="{ row }">
              <span v-if="isSyncing(row)" class="adm-cell-num is-syncing">同步中…</span>
              <span v-else class="delta-value">
                <span class="adm-cell-num">{{ row.video_count || 0 }}</span>
                <span class="delta-badge" :class="deltaClass(deltaOf(row, 'video_count'))">
                  {{ deltaText(deltaOf(row, 'video_count')) }}
                </span>
              </span>
            </template>
          </el-table-column>

          <el-table-column label="获赞" min-width="108" align="right">
            <template #default="{ row }">
              <span v-if="isSyncing(row)" class="adm-cell-num is-syncing">同步中…</span>
              <span v-else class="delta-value">
                <span class="adm-cell-num">{{ formatCount(row.likes_count) }}</span>
                <span class="delta-badge" :class="deltaClass(deltaOf(row, 'likes_count'))">
                  {{ deltaText(deltaOf(row, 'likes_count')) }}
                </span>
              </span>
            </template>
          </el-table-column>

          <el-table-column label="粉丝" min-width="108" align="right">
            <template #default="{ row }">
              <span v-if="isSyncing(row)" class="adm-cell-num is-syncing">同步中…</span>
              <span v-else class="delta-value">
                <span class="adm-cell-num">{{ formatCount(row.followers_count) }}</span>
                <span class="delta-badge" :class="deltaClass(deltaOf(row, 'followers_count'))">
                  {{ deltaText(deltaOf(row, 'followers_count')) }}
                </span>
              </span>
            </template>
          </el-table-column>

          <!-- 运营管理：更新节奏 / 责任人，上下两行标签，点击即可选择 -->
          <el-table-column label="运营管理" min-width="132" align="left">
            <template #default="{ row }">
              <div class="rhythm-owner-cell">
                <el-dropdown trigger="click" @command="(v) => patchAccount(row, { update_rhythm: v })">
                  <span class="management-tag-wrap">
                    <el-tag
                      size="small"
                      effect="light"
                      class="management-tag rhythm-tag"
                      :style="rhythmTagStyle(row.update_rhythm)"
                    >{{ row.update_rhythm || '日更' }}</el-tag>
                  </span>
                  <template #dropdown>
                    <el-dropdown-menu>
                      <el-dropdown-item
                        v-for="r in UPDATE_RHYTHM_OPTIONS"
                        :key="r"
                        :command="r"
                        :disabled="r === (row.update_rhythm || '日更')"
                      >{{ r }}</el-dropdown-item>
                    </el-dropdown-menu>
                  </template>
                </el-dropdown>
                <el-dropdown trigger="click" @command="(v) => patchAccount(row, { responsible_id: v || null })">
                  <span class="management-tag-wrap">
                    <el-tag
                      size="small"
                      effect="plain"
                      class="management-tag"
                      :style="personTagStyle(row.responsible_color, 'outline')"
                    >
                      {{ row.responsible_name || '未指定' }}
                    </el-tag>
                  </span>
                  <template #dropdown>
                    <el-dropdown-menu>
                      <el-dropdown-item
                        v-for="c in creatorOptions"
                        :key="c.id"
                        :command="c.id"
                        :disabled="c.id === row.responsible_id"
                      >{{ c.display_name }}</el-dropdown-item>
                    </el-dropdown-menu>
                  </template>
                </el-dropdown>
              </div>
            </template>
          </el-table-column>

          <el-table-column label="备注" min-width="132" align="left">
            <template #default="{ row }">
              <div class="note-cell" :class="{ 'is-editing': editingNoteId === row.id }">
                <el-input
                  v-if="editingNoteId === row.id"
                  v-model="editingNote"
                  type="textarea"
                  :rows="2"
                  resize="none"
                  maxlength="200"
                  class="note-input"
                  placeholder="填写备注"
                  @click.stop
                />
                <el-tooltip
                  v-else
                  :content="row.note || '点击填写备注'"
                  popper-class="note-tooltip"
                  placement="top"
                  :disabled="!row.note"
                >
                  <div class="note-text" @click.stop="startNoteEdit(row)">{{ row.note || '点击填写备注' }}</div>
                </el-tooltip>
              </div>
            </template>
          </el-table-column>

          <el-table-column label="操作" min-width="158" align="center" fixed="right">
            <template #default="{ row }">
              <div class="adm-cell-actions">
                <el-button
                  type="text"
                  size="small"
                  :icon="Clock"
                  @click="openSnapshots(row)"
                >快照</el-button>
                <el-button
                  type="text"
                  size="small"
                  :loading="updatingId === row.id"
                  @click="updateAccount(row)"
                >更新</el-button>
                <el-button
                  v-if="perm.can('publish-accounts.delete')"
                  type="text"
                  size="small"
                  class="danger-text"
                  @click="askRemove(row)"
                >删除</el-button>
              </div>
            </template>
          </el-table-column>
          <template #empty>
            <el-empty :image-size="100" description="还没有发布账号，点右上角「添加账号」" />
          </template>
        </el-table>
      </div>

      <AppPagination
        v-model:page="page"
        v-model:page-size="pageSize"
        :total="filteredList.length"
      />
    </el-card>

    <!-- 手动添加账号 -->
    <el-dialog v-model="manualVisible" width="min(480px, 52vw)" class="adm-dialog-detail edit-dialog" destroy-on-close>
      <template #header>
        <DialogHeader
          :icon="Plus"
          title="手动添加账号"
          sub="填写账号资料并关联平台，添加后即可纳入更新计划"
          tone="blue"
        />
      </template>
      <div class="manual-form">
        <el-form label-width="92px">
          <el-form-item label="账号名称" required>
            <el-input v-model="manualForm.name" placeholder="请输入账号名称" maxlength="100" />
          </el-form-item>
          <el-form-item label="发布平台">
            <el-select v-model="manualForm.platform" style="width: 100%">
              <el-option v-for="p in publishPlatformOptions" :key="p.name" :label="p.name" :value="p.name" />
            </el-select>
          </el-form-item>
          <el-form-item label="平台账号 ID">
            <el-input v-model="manualForm.account_id" placeholder="选填，如抖音号 / 平台账号" />
          </el-form-item>
          <el-form-item label="更新节奏">
            <el-select v-model="manualForm.update_rhythm" style="width: 100%">
              <el-option v-for="r in UPDATE_RHYTHM_OPTIONS" :key="r" :value="r" :label="r" />
            </el-select>
          </el-form-item>
          <el-form-item label="备注">
            <el-input v-model="manualForm.note" type="textarea" :rows="2" placeholder="选填" />
          </el-form-item>
        </el-form>
      </div>
      <div class="edit-dialog-footer">
        <el-button type="primary" :icon="Plus" :loading="manualSaving" @click="doManualCreate">添加</el-button>
      </div>
    </el-dialog>

    <!-- 历史快照：每次更新后的作品数 / 获赞 / 粉丝等指标 -->
    <el-dialog v-model="snapshotVisible" width="min(760px, 52vw)" class="adm-dialog-detail edit-dialog snapshot-dialog" destroy-on-close>
      <template #header>
        <DialogHeader
          :icon="Clock"
          title="历史快照"
          sub="每次更新后的账号资料数据，播放数据不写入这里"
          tone="lilac"
        />
      </template>
      <div class="snapshot-sub">账号「{{ snapshotAccount?.name || '' }}」每次更新后的资料数据；发布数据作品的播放数据不写入这里</div>
      <el-table
        :data="snapshots"
        stripe
        size="small"
        v-loading="snapshotLoading"
        empty-text="暂无历史快照，执行自动更新或点击「更新」后生成"
        max-height="420"
      >
        <el-table-column label="快照时间" min-width="150" align="right">
          <template #default="{ row }">
            <span class="adm-cell-time">{{ formatDateTime(row.snapshot_at) }}</span>
          </template>
        </el-table-column>
        <el-table-column label="作品数量" min-width="96" align="right">
          <template #default="{ row }"><span class="adm-cell-num">{{ row.video_count || 0 }}</span></template>
        </el-table-column>
        <el-table-column label="获赞" min-width="96" align="right">
          <template #default="{ row }"><span class="adm-cell-num">{{ formatCount(row.likes_count) }}</span></template>
        </el-table-column>
        <el-table-column label="粉丝" min-width="96" align="right">
          <template #default="{ row }"><span class="adm-cell-num">{{ formatCount(row.followers_count) }}</span></template>
        </el-table-column>
        <el-table-column label="采集作品" min-width="100" align="right">
          <template #default="{ row }"><span class="adm-cell-num">{{ row.fetched_video_count || 0 }}</span></template>
        </el-table-column>
        <el-table-column label="来源" min-width="90" align="center">
          <template #default="{ row }">
            <el-tag size="small" effect="plain">{{ row.source === 'auto' ? '自动' : '手动' }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="备注" min-width="150" align="left">
          <template #default="{ row }">
            <span class="adm-cell-sub">{{ row.note || '—' }}</span>
          </template>
        </el-table-column>
      </el-table>
    </el-dialog>

    <!-- 视频扫码添加：摄像头识别二维码 → 解析视频作者建号 -->
    <el-dialog v-model="scanVisible" width="min(560px, 52vw)" class="adm-dialog-detail edit-dialog" destroy-on-close @closed="stopScan">
      <template #header>
        <DialogHeader
          :icon="Camera"
          title="视频扫码添加"
          sub="扫描视频二维码或粘贴链接，自动解析作者并建号"
          tone="amber"
        />
      </template>
      <div class="scan-body">
        <div class="scan-tip">用摄像头对准抖音视频二维码，或手动粘贴视频链接；识别后自动解析作者并建号。</div>
        <div class="scan-video-wrap">
          <video ref="scanVideoRef" class="scan-video" playsinline muted></video>
          <canvas ref="scanCanvasRef" class="scan-canvas"></canvas>
          <div v-if="!scanStream" class="scan-placeholder">
            <el-icon :size="34"><Camera /></el-icon>
            <span>点击下方按钮打开摄像头</span>
          </div>
          <div v-if="scanFound" class="scan-corner">已识别二维码</div>
        </div>
        <div class="scan-actions">
          <el-button v-if="!scanStream" :icon="Camera" @click="startScan">打开摄像头</el-button>
          <el-button v-else @click="stopScan">关闭摄像头</el-button>
          <span class="scan-or">或粘贴链接</span>
        </div>
        <el-input v-model="scanUrl" placeholder="https://v.douyin.com/... 或抖音视频链接" clearable />
        <div v-if="scanResult" class="scan-result">
          <el-icon><CircleCheckFilled /></el-icon>
          {{ scanResult }}
        </div>
      </div>
      <div class="edit-dialog-footer">
        <el-button type="primary" :icon="Search" :loading="scanning" :disabled="!scanUrl" @click="doVideoCreate">解析并添加</el-button>
      </div>
    </el-dialog>

    <!-- 二维码兜底：当桌面登录窗口不可见时，直接扫服务端回传的二维码 -->
    <el-dialog
      v-model="qrVisible"
      width="min(430px, 52vw)"
      class="adm-dialog-detail edit-dialog"
      destroy-on-close
      @closed="cancelQrLogin"
    >
      <template #header>
        <DialogHeader
          :icon="Connection"
          title="抖音扫码登录"
          sub="用手机抖音扫码登录，登录态保存在服务器"
          tone="coral"
        />
      </template>
      <div class="remote-qr-body">
        <div v-if="qrImage" class="remote-qr-image-wrap">
          <el-image
            v-if="qrKind === 'page'"
            :src="qrImage"
            :preview-src-list="[qrImage]"
            preview-teleported
            fit="contain"
            class="remote-qr-image is-page"
            alt="抖音登录弹窗截图（点击可放大）"
          />
          <img v-else :src="qrImage" class="remote-qr-image" alt="抖音登录二维码" />
          <div v-if="qrKind === 'page'" class="remote-qr-warning">
            未能直接提取二维码，当前显示登录弹窗截图。请点击图片放大后按页面提示扫码，或改用手动添加。
          </div>
          <div v-else class="remote-qr-ready">
            高清二维码已就绪<span v-if="qrSeq > 1"> · 已自动刷新 {{ qrSeq - 1 }} 次</span>
          </div>
        </div>
        <div v-else class="remote-qr-loading">
          <el-icon class="is-loading"><Connection /></el-icon>
          <span>{{ qrMessage || '正在打开抖音登录页…' }}</span>
          <span class="remote-qr-loading-sub">已等待 {{ qrElapsed }} 秒，二维码生成后会自动显示</span>
        </div>
        <div class="remote-qr-status">{{ qrMessage }}</div>
        <div class="remote-qr-hint">
          请用手机抖音 App 扫描上方二维码。登录态保存在服务器上，扫码成功后本窗口会自动关闭。
        </div>
      </div>
    </el-dialog>

    <!-- 傻瓜式登录引导：打开即检测环境 → 一键打开服务端 Edge 窗口 → 轮询登录结果 -->
    <el-dialog
      v-model="browserLoginVisible"
      width="min(560px, 56vw)"
      class="adm-dialog-detail edit-dialog"
      destroy-on-close
      @closed="cancelQrLogin"
    >
      <template #header>
        <DialogHeader
          :icon="Connection"
          title="抖音扫码登录"
          sub="用手机抖音扫描弹窗中的二维码，登录态自动保存"
          tone="coral"
        />
      </template>
      <div class="browser-login-body">
        <!-- 阶段进度条：点击后立刻可见，明确告知当前处于哪一步 -->
        <div class="login-phase-track">
          <span class="login-phase-pill" :class="phasePillClass('resume')">检查登录态</span>
          <span class="login-phase-arrow">›</span>
          <span class="login-phase-pill" :class="phasePillClass('detect')">检测环境</span>
          <span class="login-phase-arrow">›</span>
          <span class="login-phase-pill" :class="phasePillClass('waiting')">扫码登录</span>
        </div>

        <!-- 阶段一：检查历史登录态（点击后第一时间展示，替代静默后台检测） -->
        <div v-if="loginPhase === 'resume'" class="env-check">
          <el-icon class="is-loading"><Connection /></el-icon>
          <div>
            <div class="env-check-title">正在检查该账号的历史登录态…</div>
            <div class="env-check-desc">若已登录无需扫码，将自动恢复在线，请稍候。</div>
          </div>
        </div>
        <!-- 阶段二：检测浏览器环境 -->
        <div v-else-if="loginPhase === 'detect'" class="env-check">
          <el-icon class="is-loading"><Connection /></el-icon>
          <div>
            <div class="env-check-title">正在检测登录环境…</div>
            <div class="env-check-desc">确认服务端将用哪个浏览器打开登录窗口。</div>
          </div>
        </div>
        <!-- 阶段三：依赖未就绪——傻瓜式引导，不向普通用户暴露任何命令 -->
        <div v-else-if="loginPhase === 'deps-missing'" class="env-deps-missing">
          <div class="env-deps-icon">⚠</div>
          <div class="env-deps-body">
            <div class="env-deps-title">登录环境还需准备一下</div>
            <div class="env-deps-desc">
              检测到缺少「{{ envDeps.missing.join('、') || '登录组件' }}」，首次使用需要自动安装一次。
              点下方按钮即可完成，全程无需你操作命令；安装需要几分钟，请保持网络畅通。
            </div>
            <div v-if="browserMessage" class="env-deps-error">{{ browserMessage }}</div>
            <div class="env-deps-tip">若自动修复失败，请把本弹窗截图发给管理员处理。</div>
          </div>
        </div>
        <!-- 阶段四：正在自动修复环境 -->
        <div v-else-if="loginPhase === 'repairing'" class="env-repairing">
          <el-icon class="is-loading"><Connection /></el-icon>
          <div>
            <div class="env-check-title">正在自动准备登录环境…</div>
            <div class="env-check-desc">可能需要几分钟，请勿关闭窗口。完成后会自动进入登录。</div>
            <div v-for="(line, i) in repairLogs" :key="i" class="env-repair-log">{{ line }}</div>
          </div>
        </div>
        <!-- 阶段五：环境就绪 -->
        <div v-else-if="loginPhase === 'ready' || loginPhase === 'waiting'" class="env-result" :class="envBrowser.builtin ? 'is-builtin' : 'is-native'">
          <div class="env-result-icon">{{ envBrowser.builtin ? '⚙' : '✓' }}</div>
          <div class="env-result-main">
            <div class="env-result-title">
              已检测到 {{ envBrowser.name }}
              <span class="env-result-tag">{{ envBrowser.builtin ? '内置浏览器' : '系统浏览器' }}</span>
            </div>
            <div class="env-result-desc">登录窗口将由服务端新开，不影响你当前正在使用的浏览器。</div>
          </div>
          <el-button link type="primary" @click="detectLoginEnv">重新检测</el-button>
        </div>
        <div v-if="(loginPhase === 'ready' || loginPhase === 'waiting') && envBrowser.builtin" class="env-install-hint">
          <span>未找到系统 Edge / Chrome，将使用内置浏览器（也能完成登录）。想要更流畅的体验可</span>
          <a :href="edgeDownloadUrl" target="_blank" rel="noopener">一键下载 Edge</a>
        </div>

        <!-- 傻瓜式步骤：仅在环境就绪后显示，远程访问也能看懂 -->
        <div v-if="loginPhase === 'ready' || loginPhase === 'waiting'" class="browser-login-steps">
          <div class="browser-step">
            <span class="browser-step-no">1</span>
            <span>点击下方「打开登录窗口」开始登录。</span>
          </div>
          <div class="browser-step">
            <span class="browser-step-no">2</span>
            <span>稍候片刻，本弹窗中会出现二维码，用手机抖音 App 扫码即可（远程访问也是扫这里）。</span>
          </div>
          <div class="browser-step">
            <span class="browser-step-no">3</span>
            <span>扫码成功后自动关闭并同步账号资料；如遇人脸 / 滑块验证，需在服务器桌面窗口中完成。</span>
          </div>
        </div>

        <!-- 打开后的实时状态：二维码出现前展示 -->
        <div v-if="browserMessage && !qrImage" class="browser-message">{{ browserMessage }}</div>

        <!-- 二维码：网页端即主扫码入口，远程访问直接扫这里 -->
        <div v-if="qrImage && !browserLoginDone" class="browser-qr-main">
          <img v-if="qrKind !== 'page'" :src="qrImage" class="remote-qr-image" alt="抖音登录二维码" />
          <el-image
            v-else
            :src="qrImage"
            :preview-src-list="[qrImage]"
            preview-teleported
            fit="contain"
            class="remote-qr-image is-page"
            alt="登录弹窗截图（点击可放大）"
          />
          <div v-if="qrKind !== 'page'" class="browser-qr-main-hint">
            请用手机抖音 App 扫描上方二维码<span v-if="qrSeq > 1">（已自动刷新 {{ qrSeq - 1 }} 次）</span>，扫码成功后本窗口自动关闭
          </div>
          <div v-else class="browser-qr-main-hint">
            未能直接提取二维码，显示的是登录页截图，点击放大后扫码即可
          </div>
        </div>
      </div>
      <template #footer>
        <el-button v-if="loginPhase === 'resume' || loginPhase === 'detect'" type="primary" :loading="true" disabled>正在检测…</el-button>
        <el-button v-else-if="loginPhase === 'repairing'" type="primary" :loading="true" disabled>正在自动修复…</el-button>
        <el-button v-else-if="loginPhase === 'deps-missing'" type="primary" :icon="Connection" @click="repairEnv">一键修复环境</el-button>
        <el-button v-else-if="loginPhase === 'waiting'" type="primary" :loading="true" disabled>等待登录完成…</el-button>
        <el-button v-else-if="browserLoginDone" type="primary" :icon="CircleCheck" @click="browserLoginVisible = false">完成</el-button>
        <el-button v-else type="primary" :icon="Connection" @click="startBrowserLoginFlow">打开登录窗口</el-button>
      </template>
    </el-dialog>

    <!-- 删除确认 -->
    <ConfirmDialog
      v-model="confirmVisible"
      title="删除发布账号"
      :message="`确定删除账号「${removing?.name || ''}」吗？删除后不可恢复。`"
      confirm-text="确认删除"
      @confirm="doRemove"
    />
  </div>
</template>

<script setup>
import { computed, nextTick, onMounted, onUnmounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import {
  ArrowDown, Camera, CircleCheck, CircleCheckFilled, Clock, Connection, CopyDocument,
  Plus, Refresh, Search, Star, User, UserFilled, VideoCamera
} from '@element-plus/icons-vue'
import jsQR from 'jsqr'
import PageHeader from '../components/PageHeader.vue'
import AppPagination from '../components/ui/AppPagination.vue'
import ConfirmDialog from '../components/ui/ConfirmDialog.vue'
import DialogHeader from '../components/ui/DialogHeader.vue'
import FilterSelect from '../components/ui/FilterSelect.vue'
import OptionBadge from '../components/ui/OptionBadge.vue'
import StatCard from '../components/ui/StatCard.vue'
import { usePermissionStore } from '../stores/permission'
import { useSettingsStore } from '../stores/settings'
import {
  api, UPDATE_RHYTHM_OPTIONS, formatDateTime, personTagStyle
} from '../api'

const perm = usePermissionStore()
const settings = useSettingsStore()
const route = useRoute()
const router = useRouter()
const loading = ref(false)
const list = ref([])
const keyword = ref('')
const platform = ref('')
const page = ref(1)
const pageSize = ref(10)

const confirmVisible = ref(false)
const removing = ref(null)
const creatorOptions = ref([])
const loggingId = ref(null)       // 扫码登录中（null 表示空闲）
const qrVisible = ref(false)
const qrSession = ref('')
const qrImage = ref('')
const qrSeq = ref(0)
const qrKind = ref('qr')
const qrMessage = ref('')
const qrTimer = ref(null)
const qrElapsed = ref(0)
let qrElapsedTimer = null
// 登录已确认、弹窗已关闭，但后台仍在补抓资料：此时轮询继续，且不触发 cancel
const qrSyncing = ref(false)

// 傻瓜式登录引导：检测环境 → 打开服务端浏览器窗口 → 轮询登录结果
const browserLoginVisible = ref(false)
const browserLoginAccountId = ref(null)
const envChecking = ref(false)
const envBrowser = ref({ browser: 'chromium', name: '内置 Chromium', builtin: true, ok: true })
const envDeps = ref({ ready: true, missing: [] }) // 登录环境依赖自检结果
const edgeDownloadUrl = 'https://www.microsoft.com/edge/download'
const browserLoginStarted = ref(false)
const browserLoginDone = ref(false)
const browserMessage = ref('')
// 登录弹窗分阶段：resume=检查历史会话 / detect=检测浏览器环境 / deps-missing=环境待修复
// / ready=可打开窗口 / waiting=等待扫码 / repairing=正在自动修复环境
const loginPhase = ref('ready')
const resumeChecking = ref(false)
const repairSession = ref('')
const repairLogs = ref([])
let repairTimer = null

const creatorSyncing = ref(false) // 创作者中心全量同步中
const updatingId = ref(null)      // 行内更新中
const snapshotVisible = ref(false)
const snapshotLoading = ref(false)
const snapshotAccount = ref(null)
const snapshots = ref([])
const editingNoteId = ref(null)   // 备注行内编辑中的账号
const editingNote = ref('')

// 手动添加
const manualVisible = ref(false)
const manualSaving = ref(false)
const manualForm = ref({ name: '', platform: '抖音', account_id: '', update_rhythm: '日更', note: '' })

// 视频扫码添加
const scanVisible = ref(false)
const scanning = ref(false)
const scanUrl = ref('')
const scanFound = ref(false)
const scanResult = ref('')
const scanStream = ref(null)
const scanVideoRef = ref(null)
const scanCanvasRef = ref(null)
let scanRaf = null

function isDouyinAccount(row) {
  const pf = String(row.platform || '')
  return pf.includes('抖音') || !!(row.douyin_uid || row.home_url)
}

// 扫码后资料异步补齐期间：登录态已生效，但数据尚未同步
function isSyncing(row) {
  return row.douyin_login_status === '资料同步中'
}

// 状态只看在线 / 离线：抖音账号看登录态，其他账号看业务状态
function isOnline(row) {
  if (isDouyinAccount(row)) return row.douyin_login_status === '已登录' || isSyncing(row)
  return (row.status || '正常') === '正常'
}

function onlineStatusType(row) {
  if (isSyncing(row)) return 'warning'
  return isOnline(row) ? 'success' : 'danger'
}

function onlineLabel(row) {
  if (isSyncing(row)) return '同步中'
  return isOnline(row) ? '在线' : '离线'
}

// 更新节奏标签引用全局主题色，不写死颜色
const RHYTHM_TONE = { '日更': 'blue', '隔日更': 'amber', '周更': 'mint' }
function rhythmTagStyle(rhythm) {
  const tone = RHYTHM_TONE[rhythm || '日更'] || 'blue'
  return {
    color: `var(--adm-${tone})`,
    backgroundColor: `var(--adm-${tone}-bg)`,
    borderColor: `var(--adm-${tone}-bg)`
  }
}

const total = computed(() => filteredList.value.length)
const sumVideoCount = computed(() => filteredList.value.reduce((s, a) => s + (a.video_count || 0), 0))
const sumLikesCount = computed(() => filteredList.value.reduce((s, a) => s + (a.likes_count || 0), 0))
const sumFollowersCount = computed(() => filteredList.value.reduce((s, a) => s + (a.followers_count || 0), 0))

// 发布平台选项优先取配置中心（含颜色 / 图片 / 展示方式），并保留账号里已有的自定义平台
const publishPlatformOptions = computed(() => {
  const configured = settings.publishPlatformOptions.map((p) => ({ ...p }))
  const known = new Set(configured.map((p) => p.name))
  list.value.forEach((a) => {
    if (a.platform && !known.has(a.platform)) {
      known.add(a.platform)
      configured.push(settings.option('publish', a.platform))
    }
  })
  return configured
})

const filteredList = computed(() => {
  const kw = keyword.value.trim().toLowerCase()
  return list.value.filter((a) => {
    if (platform.value && a.platform !== platform.value) return false
    if (!kw) return true
    return [a.name, a.account_id, a.douyin_uid, a.note].some((v) => String(v || '').toLowerCase().includes(kw))
  })
})

const pagedList = computed(() => {
  const start = (page.value - 1) * pageSize.value
  return filteredList.value.slice(start, start + pageSize.value)
})

function formatCount(n) {
  const v = Number(n || 0)
  if (v >= 100000000) return (v / 100000000).toFixed(1).replace(/\.0$/, '') + ' 亿'
  if (v >= 10000) return (v / 10000).toFixed(1).replace(/\.0$/, '') + ' 万'
  return String(v)
}

// 相对上一次采集的增量；无历史快照或增量为 0 时返回 0，气泡常驻用于占位
function deltaOf(row, key) {
  const d = row?.deltas
  if (!d || d[key] === undefined || d[key] === null) return 0
  const v = Number(d[key])
  return Number.isFinite(v) ? v : 0
}

function deltaText(v) {
  const sign = v > 0 ? '+' : v < 0 ? '-' : ''
  return sign + formatCount(Math.abs(v || 0))
}

function deltaClass(v) {
  if (v === 0) return 'is-flat'
  return v > 0 ? 'is-up' : 'is-down'
}

async function load() {
  loading.value = true
  try {
    const { data } = await api.get('/publish-accounts', { params: { scope: 'all' } })
    list.value = Array.isArray(data) ? data : []
  } catch (e) {
    list.value = []
    ElMessage.error(e.response?.data?.detail || '加载失败')
  } finally {
    loading.value = false
  }
}

// 添加账号入口：三种方式
function onAddCommand(cmd) {
  if (cmd === 'manual') {
    manualForm.value = { name: '', platform: '抖音', account_id: '', update_rhythm: '日更', note: '' }
    manualVisible.value = true
  } else if (cmd === 'browser-douyin') {
    openBrowserLogin()
  } else if (cmd === 'douyin') {
    loginNewAccount()
  } else if (cmd === 'video') {
    scanUrl.value = ''
    scanFound.value = false
    scanResult.value = ''
    scanVisible.value = true
    nextTick(() => startScan())
  }
}

// 手动添加：直接建号
async function doManualCreate() {
  if (!manualForm.value.name.trim()) {
    ElMessage.warning('请输入账号名称')
    return
  }
  manualSaving.value = true
  try {
    await api.post('/publish-accounts', {
      name: manualForm.value.name.trim(),
      platform: manualForm.value.platform,
      account_id: manualForm.value.account_id.trim(),
      update_rhythm: manualForm.value.update_rhythm,
      note: manualForm.value.note.trim(),
    })
    ElMessage.success('账号已添加')
    manualVisible.value = false
    await load()
  } catch (e) {
    ElMessage.error(e.response?.data?.detail || '添加失败')
  } finally {
    manualSaving.value = false
  }
}

// 摄像头扫码：逐帧用 jsQR 识别二维码
async function startScan() {
  if (scanStream.value) return
  try {
    const stream = await navigator.mediaDevices.getUserMedia({
      video: { facingMode: { ideal: 'environment' } }, audio: false,
    })
    scanStream.value = stream
    await nextTick()
    const video = scanVideoRef.value
    if (!video) return
    video.srcObject = stream
    await video.play()
    scanLoop()
  } catch (e) {
    ElMessage.warning('无法打开摄像头，请检查浏览器摄像头权限，或手动粘贴视频链接')
  }
}

function scanLoop() {
  const video = scanVideoRef.value
  const canvas = scanCanvasRef.value
  if (!video || !canvas || !scanStream.value) return
  if (video.readyState >= 2) {
    const w = video.videoWidth
    const h = video.videoHeight
    if (w && h) {
      canvas.width = w
      canvas.height = h
      const ctx = canvas.getContext('2d', { willReadFrequently: true })
      ctx.drawImage(video, 0, 0, w, h)
      const image = ctx.getImageData(0, 0, w, h)
      const code = jsQR(image.data, w, h, { inversionAttempts: 'attemptBoth' })
      if (code && code.data) {
        scanUrl.value = code.data.trim()
        scanFound.value = true
        stopScan()
        ElMessage.success('已识别二维码链接，点「解析并添加」继续')
        return
      }
    }
  }
  scanRaf = requestAnimationFrame(scanLoop)
}

function stopScan() {
  if (scanRaf) {
    cancelAnimationFrame(scanRaf)
    scanRaf = null
  }
  if (scanStream.value) {
    scanStream.value.getTracks().forEach((t) => t.stop())
    scanStream.value = null
  }
}

// 视频链接 → 解析作者建号
async function doVideoCreate() {
  if (!scanUrl.value.trim()) {
    ElMessage.warning('请扫码或粘贴视频链接')
    return
  }
  scanning.value = true
  scanResult.value = ''
  try {
    const { data } = await api.post('/douyin/account/from-video', { url: scanUrl.value.trim() }, { timeout: 180000 })
    if (!data.ok) {
      if (data.need_login) {
        ElMessage.warning(`${data.message || '需要抖音验证'}｜请先用「抖音扫码登录」完成验证，或改用手动添加。`)
      } else {
        ElMessage.warning(data.message || '解析失败，请改用手动添加')
      }
      return
    }
    scanResult.value = `${data.created ? '已新建' : '已回填'}账号「${data.account_name}」`
    ElMessage.success(data.created ? '已从视频作者新建账号' : '该作者账号已存在，已回填')
    await load()
  } catch (e) {
    ElMessage.error(e.response?.data?.detail || '解析失败')
  } finally {
    scanning.value = false
  }
}

// 远程扫码：后端无头浏览器抓二维码，前端弹窗展示并轮询结果
function clearQrTimer() {
  if (qrTimer.value) {
    clearInterval(qrTimer.value)
    qrTimer.value = null
  }
  if (qrElapsedTimer) {
    clearInterval(qrElapsedTimer)
    qrElapsedTimer = null
  }
}

async function cancelQrLogin() {
  // 登录已成功、仅因联机补抓数据而关窗：会话在后台继续，不能取消
  if (qrSyncing.value) return
  clearQrTimer()
  const session = qrSession.value
  qrSession.value = ''
  qrImage.value = ''
  if (session) {
    try { await api.post('/douyin/login/cancel', { session }) } catch (_) { /* 忽略 */ }
  }
}

async function startRemoteLogin(accountId, options = {}) {
  const browserFlow = !!options.browserFlow
  clearQrTimer()
  qrSyncing.value = false
  qrImage.value = ''
  qrSeq.value = 0
  qrKind.value = 'qr'
  qrMessage.value = browserFlow
    ? '正在打开桌面登录窗口（首次约需 10~20 秒），请稍候…'
    : '正在连接抖音登录页（首次约需 10~20 秒），请稍候…'
  qrElapsed.value = 0
  if (browserFlow) {
    browserMessage.value = qrMessage.value
  } else {
    qrVisible.value = true
    if (qrElapsedTimer) clearInterval(qrElapsedTimer)
    qrElapsedTimer = setInterval(() => { qrElapsed.value += 1 }, 1000)
  }
  try {
    const { data } = await api.post('/douyin/login/start', accountId ? { account_id: accountId } : {})
    if (!data.ok) throw new Error(data.message || '启动扫码失败')
    qrSession.value = data.session
  } catch (e) {
    if (browserFlow) browserLoginVisible.value = false
    else qrVisible.value = false
    ElMessage.error(e.response?.data?.detail || e.message || '启动扫码失败')
    return
  }
  qrTimer.value = setInterval(pollRemoteLogin, 800)
  pollRemoteLogin()
}

function closeActiveLoginDialog() {
  if (browserLoginStarted.value) browserLoginVisible.value = false
  else qrVisible.value = false
}

// 兜底：面向普通用户的提示绝不出现命令行/环境变量，避免让不懂技术的用户自行敲命令
function safeUserHint(text) {
  const value = String(text || '')
  if (/\b(cd\s|npm\s|npx\s|AVM_[A-Z_]+|node_modules|playwright install)/i.test(value)) {
    return '登录环境暂时不可用，请点「一键修复」自动完成；若仍失败，请把提示截图发给管理员。'
  }
  return value
}

async function pollRemoteLogin() {
  const session = qrSession.value
  // 任一登录弹窗开着（或后台补抓中）才继续轮询
  if (!session || (!qrVisible.value && !browserLoginVisible.value && !qrSyncing.value)) {
    clearQrTimer()
    return
  }
  try {
    const { data } = await api.get('/douyin/login/status', { params: { session, qr_seq: qrSeq.value } })
    if (data.qr) {
      qrImage.value = data.qr
      qrSeq.value = Number(data.qr_seq || 0)
      if (qrElapsedTimer) { clearInterval(qrElapsedTimer); qrElapsedTimer = null }
    }
    qrKind.value = data.kind || 'qr'
    qrMessage.value = data.message || ''
    if (browserLoginStarted.value && data.message) browserMessage.value = data.message
    if (data.browser_name && envBrowser.value.name !== data.browser_name) {
      envBrowser.value = { browser: data.browser || 'chromium', name: data.browser_name, builtin: data.browser === 'chromium', ok: true }
    }

    // 阶段一：登录态已确认，立即关窗；账号行先显示「同步中」，轮询继续等补抓结果
    if (data.status === 'logged_in') {
      qrSyncing.value = true
      browserLoginDone.value = true
      closeActiveLoginDialog()
      const result = data.result || {}
      ElMessage.success(result.created ? '登录成功，正在同步账号资料…' : `登录成功，正在更新「${result.account_name || ''}」的资料…`)
      if (qrElapsedTimer) { clearInterval(qrElapsedTimer); qrElapsedTimer = null }
      await load()
      return
    }

    if (data.status === 'success') {
      clearQrTimer()
      qrSyncing.value = false
      browserLoginDone.value = true
      closeActiveLoginDialog()
      const result = data.result || {}
      await load()
      if (data.stats_enrich_failed) {
        ElMessage.warning({
          message: '登录成功，但账号资料同步失败，可点击该账号的「更新」按钮重试',
          duration: 8000,
        })
      } else {
        // 后端 success 消息已包含发布数据同步与快照结果，优先展示
        ElMessage.success(data.message || (result.created ? '扫码成功，已新建账号' : `扫码成功，已更新账号「${result.account_name || ''}」`))
      }
      qrSession.value = ''
      setTimeout(() => load(), 5000)
      return
    }
    if (data.status === 'failed') {
      clearQrTimer()
      qrSyncing.value = false
      browserLoginDone.value = false
      const hintText = safeUserHint([data.message || '扫码失败', data.manual_hint].filter(Boolean).join('｜'))
      if (browserLoginStarted.value) {
        // 傻瓜弹窗保留，展示失败原因让用户重试；阶段退回 ready 恢复「打开登录窗口」按钮
        browserMessage.value = hintText
        browserLoginStarted.value = false
        loginPhase.value = 'ready'
      } else {
        closeActiveLoginDialog()
      }
      ElMessage.warning({
        message: hintText,
        duration: 8000,
      })
      qrSession.value = ''
    }
  } catch (e) {
    clearQrTimer()
    qrSyncing.value = false
    closeActiveLoginDialog()
    ElMessage.error(e.response?.data?.detail || '扫码状态查询失败')
  }
}

// 阶段进度条的样式：当前阶段高亮，之前阶段标完成
function phasePillClass(phase) {
  // ready 表示环境已就绪、尚未打开窗口，等价于 detect 完成、waiting 待开始
  const currentPhase = loginPhase.value === 'ready' ? 'detect' : loginPhase.value
  const order = ['resume', 'detect', 'waiting']
  const current = order.indexOf(currentPhase)
  const index = order.indexOf(phase)
  // 新建账号（无 accountId）不检查历史会话，resume 阶段标为跳过
  if (phase === 'resume' && !browserLoginAccountId.value) return 'is-skip'
  if (index < current) return 'is-done'
  if (index === current) return loginPhase.value === 'ready' ? 'is-done' : 'is-active'
  return ''
}

// 傻瓜式登录引导：检测服务端将使用哪个浏览器，完成后进入 ready 阶段
async function detectLoginEnv() {
  envChecking.value = true
  loginPhase.value = 'detect'
  try {
    const { data } = await api.post('/douyin/browser/detect')
    if (data.browser) {
      envBrowser.value = {
        browser: data.browser,
        name: data.name || (data.builtin ? '内置 Chromium' : '浏览器'),
        builtin: !!data.builtin,
        ok: data.ok !== false,
      }
    }
    if (data.deps) {
      envDeps.value = data.deps
    }
  } catch (e) {
    envBrowser.value = { browser: 'chromium', name: '内置 Chromium', builtin: true, ok: false }
  } finally {
    envChecking.value = false
    // 依赖不齐时先进入引导修复阶段，不让普通用户面对命令行报错
    loginPhase.value = envDeps.value && envDeps.value.ready === false ? 'deps-missing' : 'ready'
  }
}

// 一键修复登录环境：后端后台自动安装，前端轮询进度，全程无需用户敲命令
async function repairEnv() {
  if (loginPhase.value === 'repairing') return
  loginPhase.value = 'repairing'
  repairLogs.value = ['正在准备登录环境，请稍候…']
  try {
    const { data } = await api.post('/douyin/browser/repair')
    if (!data.ok || !data.session) throw new Error(data.message || '修复未能启动')
    repairSession.value = data.session
    clearRepairTimer()
    repairTimer = setInterval(() => pollRepairStatus(), 2000)
  } catch (e) {
    browserMessage.value = e.response?.data?.detail || e.message || '修复未能启动'
    loginPhase.value = 'deps-missing'
  }
}

function clearRepairTimer() {
  if (repairTimer) { clearInterval(repairTimer); repairTimer = null }
}

async function pollRepairStatus() {
  if (!repairSession.value) return
  try {
    const { data } = await api.get('/douyin/browser/repair/status', { params: { session: repairSession.value } })
    if (Array.isArray(data.logs) && data.logs.length) repairLogs.value = data.logs
    if (data.status === 'done') {
      clearRepairTimer()
      repairSession.value = ''
      if (data.ok) {
        ElMessage.success(data.message || '登录环境已修复')
        await detectLoginEnv()
      } else {
        browserMessage.value = data.message || '自动修复未成功'
        loginPhase.value = 'deps-missing'
      }
    }
  } catch (_) { /* 网络抖动时继续轮询 */ }
}

onUnmounted(() => clearRepairTimer())

function openBrowserLogin(accountId = null) {
  browserLoginAccountId.value = accountId
  browserLoginStarted.value = false
  browserLoginDone.value = false
  browserMessage.value = ''
  qrImage.value = ''
  resumeChecking.value = false
  // 点击后立刻弹窗并展示检测阶段，不让用户面对无反馈的等待
  browserLoginVisible.value = true
  detectLoginEnv()
}

// 一键启动扫码会话：服务端新开 Edge/Chrome 窗口，同时把二维码回传本弹窗兜底。
// 复用 qrSession 会话机制，轮询由 pollRemoteLogin 统一处理（browserFlowPolling 标识）。
async function startBrowserLoginFlow() {
  const accountId = browserLoginAccountId.value
  browserLoginStarted.value = true
  browserLoginDone.value = false
  browserMessage.value = '正在打开登录窗口，请稍候…'
  loginPhase.value = 'waiting'
  await startRemoteLogin(accountId, { browserFlow: true })
}

// 抖音扫码登录：后端按登录用户自动建号或回填已有账号
async function loginNewAccount() {
  if (loggingId.value !== null) return
  loggingId.value = -1
  try {
    await startRemoteLogin()
  } finally {
    loggingId.value = null
  }
}

// 表格内点击登录状态：立即弹窗展示「检查历史登录态」阶段，让用户看得见进度。
// 历史会话有效则自动恢复在线并关窗；失效则在同一弹窗内继续检测环境，再引导扫码。
async function loginAccount(row) {
  if (loggingId.value !== null) return
  loggingId.value = row.id
  // 第一时间弹窗 + 进入 resume 阶段，替代原先的后台静默检测
  browserLoginAccountId.value = row.id
  browserLoginStarted.value = false
  browserLoginDone.value = false
  browserMessage.value = ''
  qrImage.value = ''
  resumeChecking.value = true
  loginPhase.value = 'resume'
  browserLoginVisible.value = true
  try {
    const { data } = await api.post('/douyin/login/resume', { account_id: row.id })
    resumeChecking.value = false
    if (data.ok && data.resumed) {
      ElMessage.success(data.message || '已用历史登录态恢复在线')
      browserLoginVisible.value = false
      await load()
      return
    }
    // 历史会话失效 → 同一弹窗继续检测环境，用户全程可见每个阶段
    await detectLoginEnv()
  } catch (e) {
    resumeChecking.value = false
    // 恢复接口异常时也继续走浏览器登录
    await detectLoginEnv()
  } finally {
    loggingId.value = null
  }
}

async function copyAccountId(row) {
  const text = String(row.account_id || row.douyin_uid || '')
  if (!text) return
  try {
    await navigator.clipboard.writeText(text)
    ElMessage.success('账号 ID 已复制')
  } catch (_) {
    ElMessage.info(`账号 ID：${text}`)
  }
}

// 备注：点击单元格出现两行文本域，点击空白处保存
function startNoteEdit(row) {
  if (editingNoteId.value === row.id) return
  if (editingNoteId.value) saveNoteEdit()
  editingNoteId.value = row.id
  editingNote.value = row.note || ''
  nextTick(() => {
    document.querySelector('.note-cell.is-editing textarea')?.focus()
  })
}

function saveNoteEdit() {
  const id = editingNoteId.value
  if (!id) return
  const row = list.value.find((x) => x.id === id)
  editingNoteId.value = null
  if (!row) return
  const note = editingNote.value || ''
  if ((row.note || '') === note) return
  patchAccount(row, { note })
}

function onDocClick(event) {
  if (!editingNoteId.value) return
  const editingCell = document.querySelector('.note-cell.is-editing')
  if (editingCell && editingCell.contains(event.target)) return
  saveNoteEdit()
}

// 表格内行编辑：更新节奏 / 责任人，改后即保存
async function patchAccount(row, patch) {
  try {
    await api.put(`/publish-accounts/${row.id}`, patch)
    ElMessage.success('已保存')
  } catch (e) {
    ElMessage.error(e.response?.data?.detail || '保存失败')
  } finally {
    // 直接切换后静态刷新，保证标签色与责任人名称来自最新数据
    await load()
  }
}

// 历史快照：查看每次更新后的作品数量 / 获赞 / 粉丝
async function openSnapshots(row) {
  snapshotAccount.value = row
  snapshotVisible.value = true
  snapshotLoading.value = true
  snapshots.value = []
  try {
    const { data } = await api.get('/auto-update/snapshots', {
      params: { account_id: row.id, limit: 100 }
    })
    snapshots.value = Array.isArray(data) ? data : []
  } catch (e) {
    ElMessage.error(e.response?.data?.detail || '快照加载失败')
  } finally {
    snapshotLoading.value = false
  }
}

// 全量更新：从抖音创作者中心同步所有已登录账号的作品全集（含隐藏作品与创作者指标）
// 与行内「更新」（仅账号资料 + 历史快照）不同，这里走真实状态通道、一步到位。
async function syncAllCreators() {
  if (creatorSyncing.value) return
  const logged = list.value.filter((a) => a.douyin_login_status === '已登录')
  if (!logged.length) {
    return ElMessage.warning('没有已登录的抖音账号，请先扫码登录后再同步')
  }
  creatorSyncing.value = true
  try {
    const { data } = await api.post(
      '/douyin/creator/sync',
      { account_ids: logged.map((a) => a.id) },
      { timeout: 300000 }
    )
    if (data.ok) {
      const parts = (data.accounts || []).filter((a) => a.ok)
        .map((a) => `${a.name}：共 ${a.total ?? 0} 条`)
      ElMessage.success(data.message || '创作者数据同步完成' + (parts.length ? `（${parts.join('；')}）` : ''))
    } else {
      ElMessage.warning(data.message || '创作者数据同步失败')
    }
    await load()
  } catch (e) {
    ElMessage.error(e.response?.data?.detail || '创作者数据同步失败')
  } finally {
    creatorSyncing.value = false
  }
}

// 单账号更新：只更新账号资料（作品数 / 获赞 / 粉丝 / 头像等）并生成一条历史快照。
// 不拉取作品列表、不写发布数据；作品请用页头「同步创作者数据」或发布数据页「获取抖音数据」。
async function updateAccount(row) {
  updatingId.value = row.id
  try {
    const { data } = await api.post('/douyin/account/sync-one', { account_id: row.id }, { timeout: 180000 })
    if (!data.ok) {
      if (data.need_login) {
        ElMessage.warning(`${data.message || '登录态已失效'}｜请点击该账号状态的离线标签重新扫码，再点更新。`)
      } else {
        ElMessage.warning(data.message || '更新失败')
      }
    } else {
      ElMessage.success(data.message || '账号资料已更新并生成历史快照')
    }
    await load()
  } catch (e) {
    ElMessage.error(e.response?.data?.detail || '更新失败')
  } finally {
    updatingId.value = null
  }
}

function askRemove(row) {
  removing.value = row
  confirmVisible.value = true
}

async function doRemove() {
  if (!removing.value) return
  try {
    await api.delete(`/publish-accounts/${removing.value.id}`)
    ElMessage.success('账号已删除')
    confirmVisible.value = false
    removing.value = null
    await load()
  } catch (e) {
    ElMessage.error(e.response?.data?.detail || '删除失败')
  }
}

async function loadCreators() {
  try {
    const { data } = await api.get('/publish-accounts/creators')
    creatorOptions.value = Array.isArray(data) ? data : []
  } catch (e) {
    creatorOptions.value = []
  }
}

onMounted(async () => {
  await settings.load()
  await loadCreators()
  await load()
  document.addEventListener('click', onDocClick)
  // 首页「账号待更新 → 去登录」跳转过来时，自动打开该账号的登录弹窗
  const loginId = Number(route.query.login || 0)
  if (loginId) {
    const target = list.value.find((row) => row.id === loginId)
    if (target) {
      loginAccount(target)
      router.replace({ path: route.path, query: {} })
    } else {
      ElMessage.warning('未找到该账号，请手动点击状态标签登录')
    }
  }
})
onUnmounted(() => {
  document.removeEventListener('click', onDocClick)
  clearQrTimer()
})
</script>

<style scoped>
.account-name-cell { display: flex; flex-direction: column; gap: 2px; min-width: 0; }
.account-id-line { display: flex; align-items: center; gap: 2px; min-width: 0; }
.account-id-text {
  font-size: clamp(9px, 0.6875vw, 11px);
  color: var(--adm-text-placeholder);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.copy-id-btn { padding: 2px; height: auto; font-size: clamp(10px, 0.75vw, 12px); color: var(--adm-text-secondary); }
.copy-id-btn:hover { color: var(--el-color-primary); }
.login-status-tag { cursor: pointer; min-width: 44px; }
/* 账号数据：数值后跟轻量增减标签（红涨绿跌），与数字基线对齐，避免悬浮角标的杂乱感 */
.delta-value { display: inline-flex; align-items: baseline; gap: 5px; white-space: nowrap; }
.delta-value .adm-cell-num { font-weight: 600; }
.delta-badge {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 18px;
  height: 16px;
  padding: 0 5px;
  border-radius: 4px;
  font-size: clamp(8px, 0.625vw, 10px);
  line-height: 1;
  font-weight: 600;
  white-space: nowrap;
  letter-spacing: .2px;
}
/* 上涨：淡红底 + 红字，醒目但不刺眼 */
.delta-badge.is-up { background: #fdeaea; color: #d64545; }
/* 下跌：淡绿底 + 绿字 */
.delta-badge.is-down { background: #e7f7ee; color: #129462; }
/* 无变化：仅保留极淡占位，不再用深灰实心圆抢视觉 */
.delta-badge.is-flat { background: transparent; color: #c0c6cf; font-weight: 400; }
/* 运营管理：更新节奏 / 责任人上下两行标签 */
.rhythm-owner-cell { display: flex; flex-direction: column; align-items: flex-start; gap: 5px; }
.management-tag-wrap { display: inline-flex; cursor: pointer; width: 84px; }
.management-tag { width: 100%; justify-content: center; }
.management-tag :deep(.el-tag__content) {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
/* 头像：表格内放大显示，点击可预览大图 */
.account-avatar-img {
  width: 36px;
  height: 36px;
  border-radius: 50%;
  overflow: hidden;
  cursor: zoom-in;
  background: var(--adm-surface-sunken);
  border: 1px solid var(--adm-border);
  transition: transform 0.18s ease, box-shadow 0.18s ease;
}
.account-avatar-img:hover {
  transform: scale(1.12);
  box-shadow: 0 3px 10px rgba(15, 23, 42, 0.16);
}
.account-avatar-img :deep(img) { width: 100%; height: 100%; object-fit: cover; display: block; }
.account-avatar-img.is-empty {
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--adm-text-placeholder);
  cursor: default;
}
/* 备注：两行截断，点击编辑，空白处保存 */
.note-cell { min-width: 0; }
.note-text {
  display: -webkit-box;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
  overflow: hidden;
  word-break: break-word;
  line-height: 1.45;
  min-height: 20px;
  font-size: clamp(10.5px, 0.7812vw, 12.5px);
  color: var(--adm-text-primary);
  cursor: text;
  transition: color 0.15s ease;
}
.note-text:hover { color: var(--el-color-primary); }
.note-input { width: 100%; }
.note-input :deep(.el-textarea__inner) {
  padding: 5px 7px;
  line-height: 1.45;
  font-size: clamp(10.5px, 0.7812vw, 12.5px);
  min-height: 44px !important;
  box-shadow: 0 0 0 1px var(--el-color-primary) inset;
}
.remote-qr-body {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 12px;
  padding: 4px 0 8px;
}
.remote-qr-image-wrap {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
}
.remote-qr-image {
  width: 260px;
  height: 260px;
  object-fit: contain;
  padding: 6px;
  border: 1px solid var(--el-border-color-lighter);
  border-radius: 8px;
  background: #fff;
}
.remote-qr-image.is-page {
  width: 100%;
  height: 210px;
  cursor: zoom-in;
}
.remote-qr-ready {
  font-size: clamp(10px, 0.75vw, 12px);
  color: var(--el-color-success);
  text-align: center;
}
.remote-qr-loading-sub {
  font-size: clamp(10px, 0.75vw, 12px);
  color: var(--adm-text-secondary, #94a3b8);
}
.remote-qr-warning {
  max-width: 320px;
  font-size: clamp(10px, 0.75vw, 12px);
  line-height: 1.6;
  color: var(--el-color-warning);
  text-align: center;
}
.remote-qr-loading {
  min-height: 240px;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 10px;
  color: var(--adm-text-secondary);
  font-size: clamp(11px, 0.8125vw, 13px);
}
.remote-qr-status { font-size: clamp(11px, 0.8125vw, 13px); color: var(--adm-text-main, #334155); }
.adm-cell-num.is-syncing {
  color: #b8860b;
  font-size: clamp(10px, 0.75vw, 12px);
  font-weight: 400;
  animation: sync-pulse 1.4s ease-in-out infinite;
}
@keyframes sync-pulse {
  0%, 100% { opacity: 1; }
  50% { opacity: 0.45; }
}
.remote-qr-hint {
  max-width: 340px;
  font-size: clamp(10.5px, 0.7812vw, 12.5px);
  line-height: 1.6;
  color: var(--adm-text-secondary);
  text-align: center;
}

/* 浏览器登录指引 */
.browser-login-body {
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.browser-login-steps {
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.browser-step {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  font-size: clamp(11px, 0.8125vw, 13px);
  line-height: 1.6;
  color: var(--adm-text-main, #334155);
}
.browser-step-no {
  flex: 0 0 22px;
  width: 22px;
  height: 22px;
  display: grid;
  place-items: center;
  border-radius: 50%;
  background: var(--adm-blue-bg, #eef4ff);
  color: var(--el-color-primary);
  font-size: 12px;
  font-weight: 600;
}
/* 环境检测：一眼看清将使用哪个浏览器 */
/* 登录阶段进度条：点击后立即展示，明确告知当前步骤 */
.login-phase-track {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-bottom: 14px;
  padding: 0 2px;
}
.login-phase-pill {
  flex: 1;
  padding: 6px 4px;
  border-radius: 6px;
  background: var(--el-fill-color-lighter);
  color: var(--adm-text-secondary);
  font-size: clamp(10px, 0.75vw, 12px);
  text-align: center;
  white-space: nowrap;
  transition: background .2s, color .2s;
}
.login-phase-pill.is-active {
  background: var(--el-color-primary-light-9);
  color: var(--el-color-primary);
  font-weight: 600;
}
.login-phase-pill.is-done {
  background: var(--el-color-success-light-9);
  color: var(--el-color-success);
}
.login-phase-pill.is-skip {
  opacity: .5;
}
.login-phase-arrow {
  flex: 0 0 auto;
  color: var(--el-border-color);
  font-size: clamp(12px, 0.9vw, 14px);
}
.env-check {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  padding: 14px 12px;
  border-radius: 10px;
  background: var(--el-fill-color-light);
  color: var(--adm-text-secondary);
}
.env-check .el-icon {
  flex: 0 0 auto;
  margin-top: 2px;
  font-size: clamp(14px, 1vw, 16px);
  color: var(--el-color-primary);
}
.env-check-title {
  font-size: clamp(11px, 0.8125vw, 13px);
  font-weight: 600;
  color: var(--adm-text-main, #334155);
}
.env-check-desc {
  margin-top: 4px;
  font-size: clamp(10.5px, 0.7812vw, 12.5px);
  color: var(--adm-text-secondary);
  line-height: 1.5;
}
/* 依赖缺失 / 自动修复：面向普通用户的傻瓜式引导，不出现任何命令 */
.env-deps-missing {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  padding: 14px 12px;
  border-radius: 10px;
  background: var(--el-color-warning-light-9, #fdf6ec);
  border: 1px solid var(--el-color-warning-light-7, #faecd8);
}
.env-deps-icon {
  flex: 0 0 30px;
  width: 30px;
  height: 30px;
  display: grid;
  place-items: center;
  border-radius: 50%;
  background: var(--el-color-warning, #e6a23c);
  color: #fff;
  font-size: 16px;
  font-weight: 700;
}
.env-deps-body { flex: 1; min-width: 0; }
.env-deps-title {
  font-size: clamp(12px, 0.9375vw, 15px);
  font-weight: 600;
  color: var(--adm-text-main, #334155);
}
.env-deps-desc {
  margin-top: 4px;
  font-size: clamp(10.5px, 0.7812vw, 12.5px);
  line-height: 1.6;
  color: var(--adm-text-secondary);
}
.env-deps-error {
  margin-top: 6px;
  font-size: clamp(10.5px, 0.7812vw, 12.5px);
  color: var(--el-color-danger, #f56c6c);
}
.env-deps-tip {
  margin-top: 6px;
  font-size: clamp(10px, 0.75vw, 12px);
  color: var(--adm-text-placeholder, #a8abb2);
}
.env-repairing {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  padding: 14px 12px;
  border-radius: 10px;
  background: var(--el-fill-color-light);
}
.env-repairing .el-icon {
  flex: 0 0 auto;
  margin-top: 2px;
  font-size: clamp(14px, 1vw, 16px);
  color: var(--el-color-primary);
}
.env-repair-log {
  margin-top: 4px;
  font-size: clamp(10px, 0.75vw, 12px);
  color: var(--adm-text-secondary);
  line-height: 1.5;
}
.env-result {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 12px 14px;
  border-radius: 10px;
  background: var(--el-color-success-light-9, #f0f9eb);
  border: 1px solid var(--el-color-success-light-7, #d9f0d0);
}
.env-result.is-builtin {
  background: var(--el-fill-color-light);
  border-color: var(--el-border-color-lighter);
}
.env-result-icon {
  flex: 0 0 30px;
  width: 30px;
  height: 30px;
  display: grid;
  place-items: center;
  border-radius: 50%;
  background: var(--el-color-success);
  color: #fff;
  font-size: 16px;
  font-weight: 700;
}
.env-result.is-builtin .env-result-icon { background: var(--el-color-info); }
.env-result-main { flex: 1; min-width: 0; }
.env-result-title {
  font-size: clamp(12px, 0.9375vw, 15px);
  font-weight: 600;
  color: var(--adm-text-main, #334155);
}
.env-result-tag {
  margin-left: 8px;
  padding: 1px 7px;
  border-radius: 8px;
  background: var(--el-color-primary-light-9, #eef4ff);
  color: var(--el-color-primary);
  font-size: clamp(9.5px, 0.7188vw, 11px);
  font-weight: 500;
}
.env-result-desc {
  margin-top: 3px;
  font-size: clamp(10.5px, 0.7812vw, 12.5px);
  color: var(--adm-text-secondary);
}
.env-install-hint {
  font-size: clamp(10.5px, 0.7812vw, 12.5px);
  line-height: 1.6;
  color: var(--adm-text-secondary);
}
.env-install-hint a {
  color: var(--el-color-primary);
  text-decoration: underline;
}
.browser-message {
  font-size: clamp(10.5px, 0.7812vw, 12.5px);
  line-height: 1.7;
  color: var(--el-color-primary);
}
.browser-qr-main {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
  padding: 12px 0 4px;
  border-top: 1px dashed var(--el-border-color-lighter);
}
.browser-qr-main-hint {
  font-size: clamp(10.5px, 0.7812vw, 12.5px);
  color: var(--adm-text-secondary);
  text-align: center;
  line-height: 1.6;
}
</style>

<style>
/* 弹窗 teleport 到 body，样式需全局 */
.note-tooltip {
  max-width: 340px;
  white-space: pre-line;
  line-height: 1.5;
}
.snapshot-dialog .snapshot-sub {
  margin-bottom: 12px;
  font-size: clamp(10.5px, 0.7812vw, 12.5px);
  color: var(--adm-text-secondary);
  line-height: 1.6;
}
.edit-dialog-footer {
  display: flex;
  justify-content: flex-end;
  gap: 10px;
  padding: 12px 20px 14px;
  border-top: 1px solid var(--el-border-color-lighter);
}
.manual-form { padding: 4px 6px 8px; }
.scan-body { display: flex; flex-direction: column; gap: 12px; }
.scan-tip { font-size: clamp(10.5px, 0.7812vw, 12.5px); color: var(--adm-text-secondary); line-height: 1.6; }
.scan-video-wrap {
  position: relative;
  width: 100%;
  aspect-ratio: 16 / 9;
  background: #0f1115;
  border-radius: 8px;
  overflow: hidden;
  display: flex;
  align-items: center;
  justify-content: center;
}
.scan-video { width: 100%; height: 100%; object-fit: cover; }
.scan-canvas { display: none; }
.scan-placeholder {
  position: absolute;
  inset: 0;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 8px;
  color: #8a94a6;
  font-size: clamp(10.5px, 0.7812vw, 12.5px);
}
.scan-corner {
  position: absolute;
  top: 10px;
  right: 10px;
  background: rgba(16, 185, 129, 0.92);
  color: #fff;
  font-size: clamp(9.5px, 0.7188vw, 11.5px);
  padding: 3px 9px;
  border-radius: 12px;
}
.scan-actions { display: flex; align-items: center; gap: 10px; }
.scan-or { font-size: clamp(10px, 0.75vw, 12px); color: var(--adm-text-placeholder); }
.scan-result {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: clamp(10.5px, 0.7812vw, 12.5px);
  color: var(--el-color-success);
}
</style>
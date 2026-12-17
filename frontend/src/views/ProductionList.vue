<template>
  <div class="stack">
    <PageHeader
      :icon="VideoCamera"
      title="视频创作"
      tone="lilac"
      desc="第二步 · 选择人物 / 场景 / 服装资产、创作平台与提示词；完成后状态更新为已发布"
    >
      <template #extra>
        <el-input v-model="keyword" placeholder="搜索名称" clearable style="width: 180px" @keyup.enter="load">
          <template #prefix><el-icon><Search /></el-icon></template>
        </el-input>
        <FilterSelect
          v-model="platform"
          placeholder="创作平台"
          all-value=""
          :options="settings.platformOptions.map((p) => ({ value: p.name, label: p.name, raw: p }))"
          :icon="Connection"
          style="width: 150px"
          @change="load"
        >
          <template #option="{ option }">
            <OptionBadge :name="option.raw.name" :color="option.raw.color" :image="option.raw.image" :display="option.raw.display" />
          </template>
        </FilterSelect>
        <FilterSelect
          v-model="creatorId"
          placeholder="创作成员"
          all-value="all"
          :options="creatorOptions.map((c) => ({ value: c.id, label: c.display_name }))"
          :icon="User"
          style="width: 150px"
          @change="load"
        />
        <el-button
          v-if="perm.can('productions.create')"
          type="primary"
          :icon="Plus"
          @click="openCreate"
        >新增创作</el-button>
      </template>
    </PageHeader>

    <div class="stat-row">
      <StatCard
        v-for="s in statCards"
        :key="s.label"
        :label="s.label"
        :value="s.value"
        :icon="s.icon"
        :tone="s.tone"
      />
    </div>

    <el-card shadow="never" class="adm-card adm-card--table" :class="{ 'is-loading': loading }">
      <GridSkeleton v-if="loading" :rows="8" :cols="6" />
      <div class="adm-table-wrap">
        <el-table :data="pagedList" stripe style="width: 100%" empty-text="还没有创作记录，可点右上角「新增创作」">
          <!-- 封面 + 参考视频（第二行作者 + 类别） -->
          <el-table-column label="封面" min-width="72" align="center">
            <template #default="{ row }">
              <div class="adm-cell-cover">
                <img
                  v-if="row.cover"
                  :src="row.cover"
                  class="adm-cover-thumb"
                  :alt="row.title"
                  :title="hasReferenceVideo(row) ? '参考视频封面' : '默认封面（无参考视频）'"
                />
                <img v-else src="/placeholder.svg" class="adm-cover-thumb is-empty" alt="暂无封面" />
              </div>
            </template>
          </el-table-column>

          <el-table-column label="参考视频" min-width="180" align="left">
            <template #default="{ row }">
              <div class="adm-cell-title-wrap">
                <span v-if="!hasReferenceVideo(row)" class="original-badge" title="无参考视频，自建创作">原创</span>
                <a
                  v-if="row.douyin_url"
                  :href="row.douyin_url"
                  target="_blank"
                  rel="noopener"
                  class="adm-cell-link adm-cell-text adm-cell-text--clamp2"
                  :title="(row.title || '未命名制作') + ' · 点击打开抖音'"
                >{{ row.title || '未命名制作' }}</a>
                <span v-else class="adm-cell-text adm-cell-text--clamp2" :title="row.title || '未命名制作'">
                  {{ row.title || '未命名制作' }}
                </span>
              </div>
              <div class="adm-cell-sub">
                <span
                  class="idea-author"
                  :title="hasReferenceVideo(row) ? (row.author || '未获取作者') : '无参考视频创作'"
                >@{{ hasReferenceVideo(row) ? (row.author || '未获取') : '无参考视频创作' }}</span>
                <OptionBadge
                  v-if="row.category_name"
                  :name="row.category_name"
                  :color="settings.option('category', row.category_name).color"
                  :image="settings.option('category', row.category_name).image"
                  :display="settings.option('category', row.category_name).display"
                />
                <span v-else class="adm-cell-empty">—</span>
              </div>
            </template>
          </el-table-column>

          <el-table-column label="人物模型" min-width="124" align="left">
            <template #default="{ row }">
              <div v-if="row.characters && row.characters.length" class="char-cell">
                <el-image
                  v-for="c in row.characters.slice(0, 3)"
                  :key="c.id"
                  :src="c.character_cover || '/placeholder.svg'"
                  fit="cover"
                  class="char-avatar"
                  :title="c.character_name + (c.role ? ' · ' + c.role : '')"
                >
                  <template #error><img src="/placeholder.svg" class="char-avatar" alt="暂无资产" /></template>
                </el-image>
              </div>
              <div v-else class="char-cell">
                <img src="/placeholder.svg" class="char-avatar is-empty" alt="未绑定人物模型" title="未绑定人物模型" />
              </div>
            </template>
          </el-table-column>

          <!-- 创作计划：来自创意灵感的排期，发布账号 + 计划发布时间 -->
          <el-table-column label="创作计划" min-width="132" align="center">
            <template #default="{ row }">
              <div class="prod-plan-cell">
                <span class="prod-plan-avatar-wrap" :title="row.publish_account_name || '未指定发布账号'">
                  <img v-if="row.publish_account_avatar" :src="row.publish_account_avatar" class="prod-plan-avatar" alt="" />
                  <span v-else class="prod-plan-avatar is-empty"><el-icon><User /></el-icon></span>
                </span>
                <span class="prod-plan-info">
                  <span class="prod-plan-owner" :style="personColorStyle(row.owner_color)" :title="row.owner_name || '未指定创作人'">
                    <img v-if="row.owner_avatar" :src="row.owner_avatar" class="prod-plan-owner-avatar" alt="" />
                    <span v-else class="prod-plan-owner-avatar is-empty"><el-icon><User /></el-icon></span>
                    <span class="prod-plan-owner-name">{{ row.owner_name || '未指定' }}</span>
                  </span>
                  <span class="prod-plan-date" :class="{ 'is-library': isPlanLibrary(row) }">
                    <el-icon :size="12"><component :is="isPlanLibrary(row) ? Collection : Calendar" /></el-icon>
                    {{ planDateLabel(row) }}
                  </span>
                </span>
              </div>
            </template>
          </el-table-column>

          <el-table-column label="创作信息" min-width="118" align="center">
            <template #default="{ row }">
              <div class="creation-info-cell">
                <div class="creation-info-row">
                  <OptionBadge
                    v-if="row.platform"
                    :name="row.platform"
                    :color="settings.option('platform', row.platform).color"
                    :image="settings.option('platform', row.platform).image"
                    :display="settings.option('platform', row.platform).display"
                  />
                  <span v-else class="adm-cell-empty">—</span>
                </div>
                <div class="creation-info-row">
                  <span class="creation-owner" :style="personColorStyle(row.owner_color)" :title="row.owner_name || '未指定'">
                    <img v-if="row.owner_avatar" :src="row.owner_avatar" class="creation-owner-avatar" alt="" />
                    <span v-else class="creation-owner-avatar is-empty"><el-icon><User /></el-icon></span>
                    <span>{{ row.owner_name || '未指定' }}</span>
                  </span>
                </div>
              </div>
            </template>
          </el-table-column>

          <el-table-column label="状态" min-width="100" align="center">
            <template #default="{ row }">
              <el-tag :type="productionStatusType(row.status)" size="small" effect="light">{{ productionStatusLabel(row.status) }}</el-tag>
            </template>
          </el-table-column>

          <el-table-column label="创作时间" min-width="140" align="left">
            <template #default="{ row }">
              <div class="prod-time-cell">
                <span class="prod-time-row is-start">
                  <el-icon :size="12"><VideoPlay /></el-icon>
                  <span>开始</span>
                  <span class="adm-cell-time">{{ row.produced_at ? formatDate(row.produced_at) : '—' }}</span>
                </span>
                <span class="prod-time-row is-done">
                  <el-icon :size="12"><CircleCheckFilled /></el-icon>
                  <span>完成</span>
                  <span class="adm-cell-time">{{ row.completed_at ? formatDate(row.completed_at) : '—' }}</span>
                </span>
              </div>
            </template>
          </el-table-column>

          <el-table-column label="提示词" min-width="92" align="left">
            <template #default="{ row }">
              <span v-if="promptToText(row.prompt)" class="prompt-cell">{{ promptToText(row.prompt) }}</span>
              <span v-else class="adm-cell-empty">—</span>
            </template>
          </el-table-column>

          <el-table-column label="操作" min-width="80" fixed="right" align="center">
            <template #default="{ row }">
              <div class="adm-cell-actions">
                <el-button
                  v-if="perm.can('productions.edit')"
                  type="text"
                  size="small"
                  :disabled="!canEditOwn(row)"
                  :title="canEditOwn(row) ? '发布制作' : '只能发布自己创建的创作'"
                  @click="openEdit(row)"
                >发布</el-button>
              </div>
            </template>
          </el-table-column>
          <template #empty>
            <el-empty :image-size="100" description="还没有创作记录" />
          </template>
        </el-table>
      </div>

      <AppPagination v-model:page="page" :total="list.length" v-model:page-size="PAGE_SIZE" />
    </el-card>

    <!-- 新建弹窗：无参考视频，手动创建创作记录 -->
    <el-dialog
      v-model="create.visible"
      width="min(640px, 52vw)"
      class="adm-dialog-detail edit-dialog"
      destroy-on-close
    >
      <template #header>
        <DialogHeader
          :icon="VideoCamera"
          title="新增视频创作"
          sub="无参考视频 · 封面使用默认图"
          tone="lilac"
        />
      </template>
      <div class="edit-dialog-body" v-loading="create.loading">
        <el-form label-width="96px" label-position="right">
          <section class="adm-drawer-section">
            <h4 class="adm-drawer-section-title"><span class="adm-drawer-bar is-primary" />基础信息</h4>
            <el-form-item label="视频名称" required>
              <el-input v-model="create.form.title" placeholder="请输入视频名称" maxlength="200" />
            </el-form-item>
            <el-form-item label="类型" required>
              <el-select v-model="create.form.category_id" placeholder="选择视频分类" clearable filterable style="width: 100%">
                <el-option v-for="c in settings.categoryOptions" :key="c.id" :label="c.name" :value="c.id">
                  <OptionBadge :name="c.name" :color="c.color" :image="c.image" display="full" />
                </el-option>
                <!-- 已选文本框同样显示图标 + 文字 -->
                <template #label="{ label }">
                  <OptionBadge
                    :name="label"
                    :color="categoryOptionByName(label)?.color"
                    :image="categoryOptionByName(label)?.image"
                    display="full"
                  />
                </template>
              </el-select>
            </el-form-item>
          </section>

          <section class="adm-drawer-section">
            <h4 class="adm-drawer-section-title"><span class="adm-drawer-bar is-mint" />制作信息</h4>
            <el-form-item label="人物模型" required>
              <div class="model-selected-list">
                <div v-for="a in selectedCreateCharacters" :key="a.id" class="model-selected-item" :title="a.name">
                  <el-image :src="characterCover(a)" fit="cover" class="model-selected-cover">
                    <template #error><img src="/placeholder.svg" class="model-selected-cover" alt="" /></template>
                  </el-image>
                  <span class="model-selected-name">{{ a.name }}</span>
                  <button type="button" class="model-remove" title="删除该人物模型" @click="removeCreateCharacter(a.id)">×</button>
                </div>
                <button type="button" class="model-add" title="选择人物模型" aria-label="选择人物模型" @click="openAssetPicker('create')">
                  <el-icon><Plus /></el-icon>
                </button>
              </div>
            </el-form-item>
            <el-form-item label="创作平台" required>
              <el-select v-model="create.form.platform" placeholder="选择平台" clearable filterable style="width: 100%">
                <template v-if="create.form.platform" #prefix>
                  <OptionBadge
                    :name="create.form.platform"
                    :color="settings.option('platform', create.form.platform).color"
                    :image="settings.option('platform', create.form.platform).image"
                    display="icon"
                    :size="16"
                  />
                </template>
                <el-option v-for="p in settings.platformOptions" :key="p.name" :label="p.name" :value="p.name">
                  <OptionBadge :name="p.name" :color="p.color" :image="p.image" :display="p.display" />
                </el-option>
              </el-select>
            </el-form-item>
            <el-form-item label="发布账号" required>
              <el-select
                v-model="create.form.publishAccountId"
                placeholder="选择发布账号"
                clearable
                filterable
                class="create-account-select"
                style="width: 100%"
              >
                <template v-if="selectedCreateAccount" #label>
                  <span class="create-account-option">
                    <img v-if="selectedCreateAccount.avatar" :src="selectedCreateAccount.avatar" class="create-account-avatar" alt="" />
                    <span v-else class="create-account-avatar is-empty"><el-icon><User /></el-icon></span>
                    <span class="create-account-name">{{ selectedCreateAccount.name }}</span>
                    <span class="create-account-rhythm">{{ selectedCreateAccount.update_rhythm || '日更' }}</span>
                  </span>
                </template>
                <el-option v-for="a in create.accounts" :key="a.id" :label="a.name" :value="a.id">
                  <span class="create-account-option">
                    <img v-if="a.avatar" :src="a.avatar" class="create-account-avatar" alt="" />
                    <span v-else class="create-account-avatar is-empty"><el-icon><User /></el-icon></span>
                    <span class="create-account-name">{{ a.name }}</span>
                    <span class="create-account-rhythm">{{ a.update_rhythm || '日更' }}</span>
                    <el-icon v-if="create.form.publishAccountId === a.id" class="create-account-check"><CircleCheckFilled /></el-icon>
                  </span>
                </el-option>
              </el-select>
            </el-form-item>
            <el-form-item label="提示词" required>
              <el-input
                v-model="create.form.promptText"
                type="textarea"
                :rows="5"
                maxlength="2500"
                show-word-limit
                placeholder="输入完整提示词（最多 2500 字）"
                class="prompt-textarea"
              />
            </el-form-item>
            <el-form-item label="备注">
              <el-input v-model="create.form.remark" type="textarea" :rows="2" placeholder="补充说明" />
            </el-form-item>
          </section>
        </el-form>

        <div class="edit-dialog-footer">
          <el-button type="primary" :icon="Plus" :loading="create.saving" @click="doCreate">创建</el-button>
        </div>
      </div>
    </el-dialog>

    <!-- 编辑弹窗：直接编辑制作字段，无需跳转详情页 -->
    <el-dialog
      v-model="edit.visible"
      width="min(640px, 52vw)"
      class="adm-dialog-detail edit-dialog"
      destroy-on-close
    >
      <template #header>
        <DialogHeader
          :icon="VideoCamera"
          :title="edit.form.title || '发布制作'"
          sub="视频创作 · 编辑制作信息并推进发布流程"
          tone="lilac"
        />
      </template>

      <div class="edit-dialog-body" v-loading="edit.loading">
        <el-form label-width="96px" label-position="right">
          <section class="adm-drawer-section">
            <h4 class="adm-drawer-section-title"><span class="adm-drawer-bar is-primary" />参考视频</h4>
            <div class="ref-video-view">
              <img v-if="edit.form.cover" :src="edit.form.cover" class="ref-cover" alt="参考视频封面" />
              <img v-else src="/placeholder.svg" class="ref-cover is-empty" alt="暂无封面" />
              <div class="ref-video-info">
                <a
                  v-if="edit.form.douyin_url"
                  :href="edit.form.douyin_url"
                  target="_blank"
                  rel="noopener"
                  class="ref-title ref-title-link"
                  :title="`点击打开抖音：${edit.form.title || '未命名视频'}`"
                >{{ edit.form.title || '未命名视频' }}</a>
                <div v-else class="ref-title">{{ edit.form.title || '未命名视频' }}</div>
                <TagCell :tags="edit.form.tags || []" :max-lines="1" />
                <!-- 只读项：类型 / 制作人 / 状态，放在参考视频卡片内，不带小标题 -->
                <div class="readonly-row">
                  <div class="readonly-item">
                    <OptionBadge
                      v-if="categoryName(edit.form.category_id)"
                      :name="categoryName(edit.form.category_id)"
                      :color="settings.option('category', categoryName(edit.form.category_id)).color"
                      :image="settings.option('category', categoryName(edit.form.category_id)).image"
                      :display="settings.option('category', categoryName(edit.form.category_id)).display"
                    />
                    <span v-else class="adm-cell-empty">—</span>
                  </div>
                  <div class="readonly-item">
                    <span class="creation-owner" :style="personColorStyle(edit.form.ownerColor)" :title="edit.form.ownerName || '未指定'">
                      <img v-if="edit.form.ownerAvatar" :src="edit.form.ownerAvatar" class="creation-owner-avatar" alt="" />
                      <span v-else class="creation-owner-avatar is-empty"><el-icon><User /></el-icon></span>
                      <span>{{ edit.form.ownerName || '未指定' }}</span>
                    </span>
                  </div>
                  <div class="readonly-item">
                    <el-tag :type="productionStatusType(edit.form.status)" size="small" effect="light">{{ productionStatusLabel(edit.form.status) }}</el-tag>
                  </div>
                </div>
              </div>
            </div>
          </section>

          <section class="adm-drawer-section">
            <h4 class="adm-drawer-section-title"><span class="adm-drawer-bar is-primary" />发布信息</h4>
            <div class="publish-info-view">
              <img v-if="editSelectedAccount?.avatar" :src="editSelectedAccount.avatar" class="publish-info-avatar" alt="" />
              <span v-else class="publish-info-avatar is-empty"><el-icon><User /></el-icon></span>
              <span class="publish-info-name">{{ editSelectedAccount?.name || edit.row?.publish_account_name || '未指定发布账号' }}</span>
              <span class="publish-info-rhythm">{{ editSelectedAccount?.update_rhythm || '日更' }}</span>
              <span class="publish-info-plan">{{ editPlanTime ? `计划发布 ${editPlanTime}` : '已加入创作库' }}</span>
            </div>
          </section>

          <section class="adm-drawer-section">
            <h4 class="adm-drawer-section-title"><span class="adm-drawer-bar is-mint" />制作信息</h4>
            <el-form-item label="人物模型" required>
              <div class="model-selected-list">
                <div v-for="a in selectedEditCharacters" :key="a.id" class="model-selected-item" :title="a.name">
                  <el-image :src="characterCover(a)" fit="cover" class="model-selected-cover">
                    <template #error><img src="/placeholder.svg" class="model-selected-cover" alt="" /></template>
                  </el-image>
                  <span class="model-selected-name">{{ a.name }}</span>
                  <button type="button" class="model-remove" title="删除该人物模型" @click="removeEditCharacter(a.id)">×</button>
                </div>
                <button type="button" class="model-add" title="选择人物模型" aria-label="选择人物模型" @click="openAssetPicker('edit')">
                  <el-icon><Plus /></el-icon>
                </button>
              </div>
            </el-form-item>
            <el-form-item label="创作平台" required>
              <el-select v-model="edit.form.platform" placeholder="选择平台" clearable filterable style="width: 100%">
                <template v-if="edit.form.platform" #prefix>
                  <OptionBadge
                    :name="edit.form.platform"
                    :color="settings.option('platform', edit.form.platform).color"
                    :image="settings.option('platform', edit.form.platform).image"
                    display="icon"
                    :size="16"
                  />
                </template>
                <el-option v-for="p in settings.platformOptions" :key="p.name" :label="p.name" :value="p.name">
                  <OptionBadge :name="p.name" :color="p.color" :image="p.image" :display="p.display" />
                </el-option>
              </el-select>
            </el-form-item>
            <el-form-item label="提示词" required>
              <el-input
                v-model="edit.form.promptText"
                type="textarea"
                :rows="4"
                maxlength="2500"
                show-word-limit
                placeholder="输入完整提示词（最多 2500 字）"
                class="prompt-textarea"
              />
            </el-form-item>
            <el-form-item label="备注">
              <el-input v-model="edit.form.remark" type="textarea" :rows="2" placeholder="补充说明" />
            </el-form-item>
          </section>
        </el-form>

        <div class="edit-dialog-footer">
          <!-- 制作中：创作完成，推进到待发布 -->
          <el-button
            v-if="edit.row?.status === '制作中'"
            type="primary" :icon="CircleCheck" :loading="edit.saving" @click="doEditStatus('待发布')"
          >创作完成</el-button>
          <!-- 待发布：废弃（红色描边）/ 创作更新（回到制作中） -->
          <template v-else-if="edit.row?.status === '待发布'">
            <el-button
              type="danger" plain :icon="WarningFilled" :loading="edit.saving" @click="doEditStatus('废弃')"
            >废弃</el-button>
            <el-button
              type="primary" :icon="EditPen" :loading="edit.saving" @click="doEditStatus('制作中')"
            >创作更新</el-button>
          </template>
          <!-- 废弃：还原发布（发布日期退回创作库） -->
          <el-button
            v-else-if="edit.row?.status === '废弃'"
            type="warning" plain :icon="Refresh" :loading="edit.saving" @click="doEditStatus('待发布')"
          >还原发布</el-button>
          <!-- 已发布 / 废弃等状态：保存按钮统一为「创作更新」 -->
          <el-button
            v-if="!['制作中', '待发布'].includes(edit.row?.status)"
            type="primary" :icon="EditPen" :loading="edit.saving" @click="doEdit"
          >创作更新</el-button>
          <!-- 制作中 / 待发布：删除制作记录（红色实底，与「废弃」描边样式明确区分） -->
          <el-button
            v-if="['制作中', '待发布'].includes(edit.row?.status)"
            type="danger" :icon="Delete" :loading="confirm.loading" @click="openDeleteProduction"
          >创作删除</el-button>
        </div>
      </div>
    </el-dialog>

    <!-- 人物模型选择：展示全部人物资产，点击选中/取消，确定后写回编辑表单 -->
    <el-dialog
      v-model="assetPicker.visible"
      width="min(760px, 52vw)"
      class="adm-dialog-detail model-picker-dialog"
      append-to-body
      destroy-on-close
    >
      <template #header>
        <DialogHeader
          :icon="User"
          title="选择人物模型"
          sub="点击图片选中或取消人物资产，确定后写回制作信息"
          tone="lilac"
        />
      </template>
      <div class="model-picker-grid">
        <button
          v-for="a in characterOptions"
          :key="a.id"
          type="button"
          class="model-picker-item"
          :class="{ 'is-selected': assetPicker.selected.includes(a.id) }"
          :title="a.name"
          @click="toggleAssetPicker(a.id)"
        >
          <el-image :src="characterCover(a)" fit="cover" class="model-picker-cover">
            <template #error><img src="/placeholder.svg" class="model-picker-cover" alt="" /></template>
          </el-image>
          <span class="model-picker-name">{{ a.name }}</span>
          <span v-if="assetPicker.selected.includes(a.id)" class="model-picker-check"><el-icon><CircleCheckFilled /></el-icon></span>
        </button>
      </div>
      <div v-if="!characterOptions.length" class="model-picker-empty">暂无人物资产，请先在「人物资产」页面添加。</div>
      <template #footer>
        <el-button type="primary" :icon="CircleCheck" @click="confirmAssetPicker">确定（{{ assetPicker.selected.length }}）</el-button>
      </template>
    </el-dialog>

    <!-- 状态确认：制作中确认完成→待发布；待发布确认还原→制作中 -->
    <ConfirmDialog
      v-model="statusConfirm.visible"
      :title="statusConfirm.title"
      :message="statusConfirm.message"
      :loading="statusConfirm.loading"
      :confirm-text="statusConfirm.confirmText"
      :variant="statusConfirm.variant"
      :icon="statusConfirm.icon"
      @confirm="doChangeStatus"
    />

    <!-- 待发布→创作更新 / 废弃：参考编辑弹窗展示创意视频 -->
    <el-dialog
      v-model="statusChoice.visible"
      width="min(520px, 52vw)"
      class="adm-dialog-detail status-choice-dialog"
      append-to-body
    >
      <template #header>
        <DialogHeader
          :icon="VideoCamera"
          title="待发布视频处理"
          sub="确认创作更新或废弃该题材，操作后立即生效"
          tone="amber"
        />
      </template>
      <div class="status-choice-body">
        <div class="status-choice-label">创意视频</div>
        <div class="complete-ref-video">
          <img
            v-if="statusChoice.row?.cover"
            :src="statusChoice.row.cover"
            class="complete-ref-cover"
            alt="创意视频封面"
          />
          <img v-else src="/placeholder.svg" class="complete-ref-cover is-empty" alt="暂无封面" />
          <div class="complete-ref-info">
            <div class="complete-ref-title">{{ statusChoice.row?.title || '未命名视频' }}</div>
            <TagCell :tags="statusChoice.row?.tags || []" :max-lines="1" />
            <div class="complete-ref-readonly">
              <OptionBadge
                v-if="statusChoice.row?.category_name"
                :name="statusChoice.row.category_name"
                :color="settings.option('category', statusChoice.row.category_name).color"
                :image="settings.option('category', statusChoice.row.category_name).image"
                :display="settings.option('category', statusChoice.row.category_name).display"
              />
              <span v-else class="adm-cell-empty">—</span>
              <span class="creation-owner" :style="personColorStyle(statusChoice.row?.owner_color)" :title="statusChoice.row?.owner_name || '未指定'">
                <img v-if="statusChoice.row?.owner_avatar" :src="statusChoice.row.owner_avatar" class="creation-owner-avatar" alt="" />
                <span v-else class="creation-owner-avatar is-empty"><el-icon><User /></el-icon></span>
                <span>{{ statusChoice.row?.owner_name || '未指定' }}</span>
              </span>
              <el-tag :type="productionStatusType(statusChoice.row?.status)" size="small" effect="light">
                {{ productionStatusLabel(statusChoice.row?.status) }}
              </el-tag>
            </div>
          </div>
        </div>
        <p class="status-choice-tip">视频已制作完成，等待确认；若需修改制作请选择「创作更新」，若题材废弃请选择「废弃」。废弃后可再点状态还原为待发布。</p>
      </div>
      <template #footer>
        <el-button type="danger" plain :icon="WarningFilled" :loading="statusChoice.loading" @click="doStatusChoice('废弃')">废弃</el-button>
        <el-button type="primary" :icon="EditPen" :loading="statusChoice.loading" @click="doStatusChoice('制作中')">创作更新</el-button>
      </template>
    </el-dialog>

    <!-- 制作中→确认完成：选择完成时间（默认今天，只选日期） -->
    <el-dialog
      v-model="completeDialog.visible"
      width="min(420px, 52vw)"
      append-to-body
      class="adm-dialog-detail complete-dialog"
    >
      <template #header>
        <DialogHeader
          :icon="CircleCheck"
          title="确认完成制作"
          sub="选择发布账号并确认完成，制作记录将进入待发布"
          tone="mint"
        />
      </template>
      <div class="complete-body">
        <div class="complete-ref-video">
          <img
            v-if="completeDialog.row?.cover"
            :src="completeDialog.row.cover"
            class="complete-ref-cover"
            alt="参考视频封面"
          />
          <img v-else src="/placeholder.svg" class="complete-ref-cover is-empty" alt="暂无封面" />
          <div class="complete-ref-info">
            <div class="complete-ref-title">{{ completeDialog.row?.title || '未命名视频' }}</div>
            <TagCell :tags="completeDialog.row?.tags || []" :max-lines="1" />
            <div class="complete-ref-readonly">
              <OptionBadge
                v-if="completeDialog.row?.category_name"
                :name="completeDialog.row.category_name"
                :color="settings.option('category', completeDialog.row.category_name).color"
                :image="settings.option('category', completeDialog.row.category_name).image"
                :display="settings.option('category', completeDialog.row.category_name).display"
              />
              <span v-else class="adm-cell-empty">—</span>
              <span class="creation-owner" :style="personColorStyle(completeDialog.row?.owner_color)" :title="completeDialog.row?.owner_name || '未指定'">
                <img v-if="completeDialog.row?.owner_avatar" :src="completeDialog.row.owner_avatar" class="creation-owner-avatar" alt="" />
                <span v-else class="creation-owner-avatar is-empty"><el-icon><User /></el-icon></span>
                <span>{{ completeDialog.row?.owner_name || '未指定' }}</span>
              </span>
              <el-tag :type="productionStatusType(completeDialog.row?.status)" size="small" effect="light">
                {{ productionStatusLabel(completeDialog.row?.status) }}
              </el-tag>
            </div>
          </div>
        </div>
        <div class="complete-field">
          <label>发布账号 <span class="complete-optional">选填</span></label>
          <el-select
            v-model="completeDialog.publishAccountId"
            placeholder="选择发布账号（头像 + 名称）"
            clearable
            filterable
            class="complete-account-select"
          >
            <el-option
              v-for="a in completeDialog.accounts"
              :key="a.id"
              :label="a.name"
              :value="a.id"
            >
              <div class="account-option-row">
                <img v-if="a.avatar" :src="a.avatar" class="account-option-avatar" alt="" />
                <span v-else class="account-option-avatar is-empty"><el-icon><User /></el-icon></span>
                <span class="account-option-name">{{ a.name }}</span>
                <span class="account-option-rhythm">{{ a.update_rhythm || '日更' }}</span>
              </div>
            </el-option>
          </el-select>
        </div>
        <div v-if="selectedCompleteAccount" class="complete-account-card">
          <img
            v-if="selectedCompleteAccount.avatar"
            :src="selectedCompleteAccount.avatar"
            class="complete-account-avatar"
            alt=""
          />
          <span v-else class="complete-account-avatar is-empty"><el-icon><User /></el-icon></span>
          <div class="complete-account-info">
            <div class="complete-account-name">{{ selectedCompleteAccount.name }}</div>
            <div class="complete-account-meta">
              <span class="complete-account-rhythm">{{ selectedCompleteAccount.update_rhythm || '日更' }}</span>
              <span class="complete-account-plan-time">计划发布时间：{{ completePlanTime || '未设置' }}</span>
            </div>
          </div>
        </div>
        <div class="complete-field">
          <label>完成时间</label>
          <div class="complete-time-auto">确认后自动记录为当前时间</div>
        </div>
        <p class="complete-tip">完成时间指从「制作中」转为「待发布」的时刻，由系统自动记录，不可手动回填。发布账号用于关联发布计划的账号归属。</p>
      </div>
      <template #footer>
        <el-button type="primary" :icon="CircleCheck" :loading="completeDialog.loading" @click="doCompleteProduction">确认完成</el-button>
      </template>
    </el-dialog>

    <!-- 删除确认 -->
    <ConfirmDialog
      v-model="confirm.visible"
      :title="confirm.title"
      :message="confirm.message"
      :loading="confirm.loading"
      @confirm="doRemove"
    />
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { Calendar, CircleCheck, CircleCheckFilled, Collection, Connection, Delete, EditPen, Loading, Plus, Refresh, Search, Timer, User, VideoCamera, VideoPlay, Warning, WarningFilled } from '@element-plus/icons-vue'
import PageHeader from '../components/PageHeader.vue'
import AppPagination from '../components/ui/AppPagination.vue'
import ConfirmDialog from '../components/ui/ConfirmDialog.vue'
import DialogHeader from '../components/ui/DialogHeader.vue'
import FilterSelect from '../components/ui/FilterSelect.vue'
import OptionBadge from '../components/ui/OptionBadge.vue'
import StatCard from '../components/ui/StatCard.vue'
import TagCell from '../components/ui/TagCell.vue'
import { api, formatDate, personColorStyle, productionStatusLabel, productionStatusType } from '../api'
import { useAuthStore } from '../stores/auth'
import { usePermissionStore } from '../stores/permission'
import { useSettingsStore } from '../stores/settings'

const auth = useAuthStore()
const perm = usePermissionStore()
const settings = useSettingsStore()
const router = useRouter()

const PAGE_SIZE = ref(12)

const loading = ref(false)
const list = ref([])
const keyword = ref('')
const platform = ref('')
const creatorId = ref('all')
const creatorOptions = ref([])
const page = ref(1)
const characterOptions = ref([])
const confirm = reactive({ visible: false, loading: false, title: '', message: '', id: null, mode: 'hide' })
const statusConfirm = reactive({
  visible: false, loading: false, row: null, target: '',
  title: '', message: '', confirmText: '', variant: 'success', icon: 'success'
})
// 待发布→返工 / 废弃：底部两个按钮直接决定目标状态
const statusChoice = reactive({ visible: false, loading: false, row: null })
// 制作中→待发布：完成时间由后端按状态流转时刻自动记录，无需手选
const completeDialog = reactive({
  visible: false, loading: false, row: null,
  accounts: [], publishAccountId: null
})
// 发布账号下拉：头像 + 名称；选中后展示更新频率与创意计划发布时间
const selectedCompleteAccount = computed(
  () => completeDialog.accounts.find((a) => a.id === completeDialog.publishAccountId) || null
)
const completePlanTime = computed(() => {
  const idea = completeDialog.row?.idea
  const raw = completeDialog.row?.idea_planned_at || idea?.planned_at || ''
  if (!raw) return ''
  const d = new Date(raw)
  return Number.isNaN(d.getTime()) ? String(raw).slice(0, 10) : d.toLocaleDateString('zh-CN')
})
// 五项统计：内部「废弃 / 已完成」展示为「已废弃 / 已发布」
const counts = computed(() => {
  const all = list.value
  return {
    total: all.length,
    making: all.filter((i) => i.status === '制作中').length,
    pending: all.filter((i) => i.status === '待发布').length,
    abandoned: all.filter((i) => i.status === '废弃').length,
    published: all.filter((i) => i.status === '已完成').length
  }
})

const statCards = computed(() => [
  { label: '创作总量', value: counts.value.total, icon: VideoCamera, tone: 'blue' },
  { label: '制作中', value: counts.value.making, icon: Loading, tone: 'lilac' },
  { label: '待发布', value: counts.value.pending, icon: Timer, tone: 'amber' },
  { label: '已废弃', value: counts.value.abandoned, icon: Warning, tone: 'amber' },
  { label: '已发布', value: counts.value.published, icon: CircleCheckFilled, tone: 'mint' }
])

const edit = reactive({
  visible: false, loading: false, saving: false, id: null,
  row: null, publishAccountId: null,
  form: emptyEditForm()
})
// 发布弹窗：发布账号选中信息（头像/名称/更新频率/计划发布时间）
const editSelectedAccount = computed(
  () => completeDialog.accounts.find((a) => a.id === edit.publishAccountId) || null
)
const editPlanTime = computed(() => {
  const raw = edit.row?.idea_planned_at || ''
  if (!raw) return ''
  const d = new Date(raw)
  return Number.isNaN(d.getTime()) ? String(raw).slice(0, 10) : d.toLocaleDateString('zh-CN')
})

// 列表「创作计划」列：创作库标记显示中文（含无发布日期的临时创作态），日期按 YYYY-MM-DD 展示
function planDateLabel(row) {
  if (!row) return '—'
  const raw = row.idea_planned_at || ''
  if (raw === 'cz' || !raw) return '创作库'
  return formatDate(raw)
}
function isPlanLibrary(row) {
  const raw = row?.idea_planned_at || ''
  return raw === 'cz' || !raw
}
const create = reactive({
  visible: false, loading: false, saving: false,
  accounts: [],
  form: emptyCreateForm()
})
// 新增创作：发布账号下拉选中项（头像 + 名称 + 更新频率）
const selectedCreateAccount = computed(
  () => create.accounts.find((a) => a.id === create.form.publishAccountId) || null
)

function emptyCreateForm() {
  return {
    title: '', category_id: null, characterIds: [], platform: '',
    publishAccountId: null, promptText: '', remark: ''
  }
}

function emptyEditForm() {
  return {
    title: '', cover: '', tags: [], douyin_url: '', category_id: null,
    characterIds: [], platform: '', promptText: '',
    owner_id: null, ownerName: '', ownerAvatar: '', ownerColor: '', status: '制作中', remark: ''
  }
}

// 分段提示词 → 单段文字（兼容历史数据：多段用换行拼接）
function promptToText(prompt) {
  if (!prompt || !prompt.length) return ''
  return prompt.map((p) => p.text || '').filter(Boolean).join('\n').slice(0, 2500)
}

function categoryName(id) {
  if (!id) return ''
  const c = settings.categoryOptions.find((x) => x.id === id)
  return c ? c.name : ''
}

// 下拉已选项要显示图标 + 文字，按名称回查配置的图标信息
function categoryOptionByName(name) {
  return settings.categoryOptions.find((x) => x.name === name) || {}
}

// 区分「由参考视频创建」与「新增创作（无参考视频）」
function hasReferenceVideo(row) {
  return !!(row.idea_id || row.douyin_url)
}

// 新增创作：创作者默认当前登录，发布日期默认创作库（无发布日期即展示创作库）；
// 发布账号下拉数据与确认完成弹窗共用同一口径（头像 + 名称 + 更新频率）
function openCreate() {
  Object.assign(create.form, emptyCreateForm())
  create.visible = true
  if (!create.accounts.length) loadCompleteAccounts()
}

async function doCreate() {
  const f = create.form
  if (!f.title.trim()) return ElMessage.warning('请填写视频名称')
  if (!f.category_id) return ElMessage.warning('请选择类型')
  if (!f.characterIds.length) return ElMessage.warning('请选择人物模型')
  if (!f.platform) return ElMessage.warning('请选择创作平台')
  if (!f.publishAccountId) return ElMessage.warning('请选择发布账号')
  if (!f.promptText.trim()) return ElMessage.warning('请填写提示词')
  create.saving = true
  try {
    const payload = {
      title: f.title.trim(),
      cover: '/placeholder.svg',
      author: auth.displayName,
      category_id: f.category_id,
      platform: f.platform,
      // 发布账号：必填，列表「创作计划」列按此显示账号头像
      publish_account_id: f.publishAccountId,
      prompt: [{ seg: '', text: f.promptText.trim() }],
      status: '制作中',
      remark: f.remark,
      characters: f.characterIds.map((id, i) => ({ character_id: id, role: i === 0 ? '主角' : '配角', sort: i }))
    }
    await api.post('/productions', payload)
    ElMessage.success('创建成功，已进入制作中')
    create.visible = false
    await load()
  } catch (e) {
    ElMessage.error(e.response?.data?.detail || '创建失败')
  } finally {
    create.saving = false
  }
}

// 客户端分页
const pagedList = computed(() => {
  const start = (page.value - 1) * PAGE_SIZE.value
  return list.value.slice(start, start + PAGE_SIZE.value)
})

async function load() {
  loading.value = true
  try {
    // 展示全部创作记录，四项统计直接由当前可见范围计算
    const { data } = await api.get('/productions', {
      params: {
        keyword: keyword.value,
        platform: platform.value,
        scope: 'all',
        owner_id: creatorId.value === 'all' ? undefined : creatorId.value,
        page_size: 200
      }
    })
    list.value = data.items || []
  } catch (e) {
    ElMessage.error(e.response?.data?.detail || '加载失败，请重试')
  } finally {
    loading.value = false
  }
}

async function loadCharacters() {
  try {
    const { data } = await api.get('/characters', { params: { scope: 'all' } })
    characterOptions.value = (data || []).filter((a) => (a.asset_type || 'character') === 'character')
  } catch (e) {
    characterOptions.value = []
  }
}

// 创作成员：全部「创作」角色的活跃成员，供表格内筛选
async function loadCreators() {
  try {
    const { data } = await api.get('/ideas/creator-options')
    creatorOptions.value = Array.isArray(data) ? data : []
  } catch (e) {
    creatorOptions.value = []
  }
}

/* 人物模型：资产封面取第一张人物图片，缺失时用默认图 */
function characterCover(asset) {
  return asset?.images?.[0]?.file_path || asset?.cover || '/placeholder.svg'
}

const selectedEditCharacters = computed(() =>
  characterOptions.value.filter((a) => edit.form.characterIds.includes(a.id))
)
const selectedCreateCharacters = computed(() =>
  characterOptions.value.filter((a) => create.form.characterIds.includes(a.id))
)

// 同一个选择器同时服务新增与编辑弹窗；target 决定确定后写回哪个表单
const assetPicker = reactive({ visible: false, target: 'edit', selected: [] })

function openAssetPicker(target = 'edit') {
  assetPicker.target = target
  assetPicker.selected = [...(target === 'create' ? create.form.characterIds : edit.form.characterIds)]
  assetPicker.visible = true
}

function toggleAssetPicker(id) {
  const idx = assetPicker.selected.indexOf(id)
  if (idx >= 0) assetPicker.selected.splice(idx, 1)
  else assetPicker.selected.push(id)
}

function confirmAssetPicker() {
  const form = assetPicker.target === 'create' ? create.form : edit.form
  form.characterIds = [...assetPicker.selected]
  assetPicker.visible = false
}

function removeEditCharacter(id) {
  edit.form.characterIds = edit.form.characterIds.filter((x) => x !== id)
}

function removeCreateCharacter(id) {
  create.form.characterIds = create.form.characterIds.filter((x) => x !== id)
}

// 视频创作：只有归属人或管理员可编辑/删除；他人按钮显示但禁用
function canEditOwn(row) {
  return !!(row.is_owner || auth.isAdmin)
}

// 制作中/待发布/废弃状态可点击流转；同时限定归属人
function canChangeStatus(row) {
  return perm.can('productions.edit') && canEditOwn(row)
}

function statusClickTitle(row) {
  if (!perm.can('productions.edit')) return '需要有编辑制作权限'
  if (!canEditOwn(row)) return '只能修改自己创建的创作'
  if (row.status === '制作中') return '点击确认完成并进入待发布'
  if (row.status === '待发布') return '点击选择创作更新或废弃'
  if (row.status === '废弃') return '点击确认还原为待发布'
  return `${productionStatusLabel(row.status)}（已关联发布数据，状态不可修改）`
}

// 制作中→待发布前的信息完整性校验：创作平台 + 提示词内容必填
function missingProductionInfo(row) {
  const missing = []
  if (!row.platform) missing.push('创作平台')
  const promptText = (row.prompt || []).map((p) => p.text || '').join('').trim()
  if (!promptText) missing.push('提示词')
  return missing
}

// 制作中点状态：确认完成→待发布；待发布点状态：返工/废弃；废弃点状态：还原为待发布
function openStatusConfirm(row) {
  if (!canChangeStatus(row)) return
  if (row.status === '制作中') {
    const missing = missingProductionInfo(row)
    if (missing.length) {
      ElMessage.warning(`请先补全制作信息：${missing.join('、')}，再确认完成`)
      return
    }
    // 制作中→待发布：确认弹窗（完成时间自动记录）
    completeDialog.row = row
    completeDialog.publishAccountId = row.publish_account_id || null
    completeDialog.visible = true
    loadCompleteAccounts()
    return
  } else if (row.status === '待发布') {
    // 待发布→返工 / 废弃，两个按钮直接决定目标状态
    statusChoice.row = row
    statusChoice.visible = true
    return
  } else if (row.status === '废弃') {
    statusConfirm.target = '待发布'
    statusConfirm.title = '还原发布'
    statusConfirm.message = `确定将「${row.title || '该视频'}」从已废弃还原为「待发布」吗？还原后发布日期将退回创作库。`
    statusConfirm.confirmText = '确认还原发布'
    statusConfirm.variant = 'warning'
    statusConfirm.icon = 'warning'
  } else {
    return
  }
  statusConfirm.row = row
  statusConfirm.visible = true
}

async function doChangeStatus() {
  const row = statusConfirm.row
  if (!row) return
  statusConfirm.loading = true
  try {
    const { data } = await api.put(`/productions/${row.id}`, { status: statusConfirm.target })
    row.status = data.status
    row.produced_at = data.produced_at
    row.completed_at = data.completed_at
    ElMessage.success(`状态已改为「${productionStatusLabel(data.status)}」`)
    statusConfirm.visible = false
  } catch (e) {
    ElMessage.error(e.response?.data?.detail || '状态修改失败')
  } finally {
    statusConfirm.loading = false
  }
}

// 待发布选择「返工 / 废弃」后写入状态
async function doStatusChoice(target) {
  const row = statusChoice.row
  if (!row) return
  statusChoice.loading = true
  try {
    const { data } = await api.put(`/productions/${row.id}`, { status: target })
    row.status = data.status
    row.produced_at = data.produced_at
    row.completed_at = data.completed_at
    ElMessage.success(`状态已改为「${productionStatusLabel(data.status)}」`)
    statusChoice.visible = false
  } catch (e) {
    ElMessage.error(e.response?.data?.detail || '状态修改失败')
  } finally {
    statusChoice.loading = false
  }
}

// 发布账号下拉（头像 + 名称 + 更新频率）：确认完成 / 新增创作弹窗共用
async function loadCompleteAccounts() {
  try {
    const { data } = await api.get('/publish-accounts', { params: { scope: 'all' } })
    const accounts = (data || []).filter((a) => a.status !== '废弃')
    completeDialog.accounts = accounts
    create.accounts = accounts
  } catch (e) {
    completeDialog.accounts = []
    create.accounts = []
  }
}

// 制作中确认完成：只改状态，完成时间由后端按实际流转时刻自动写入
async function doCompleteProduction() {
  const row = completeDialog.row
  if (!row) return
  completeDialog.loading = true
  try {
    const payload = { status: '待发布', publish_account_id: completeDialog.publishAccountId || null }
    const { data } = await api.put(`/productions/${row.id}`, payload)
    row.status = data.status
    row.produced_at = data.produced_at
    row.completed_at = data.completed_at
    row.publish_account_id = data.publish_account_id
    row.publish_account_name = data.publish_account_name || ''
    ElMessage.success(`状态已改为「${data.status}」`)
    completeDialog.visible = false
  } catch (e) {
    ElMessage.error(e.response?.data?.detail || '状态修改失败')
  } finally {
    completeDialog.loading = false
  }
}

async function openEdit(row) {
  edit.id = row.id
  edit.row = row
  edit.loading = true
  edit.form = emptyEditForm()
  edit.publishAccountId = row.publish_account_id || null
  edit.visible = true
  // 发布账号下拉数据（头像 + 名称）
  if (!completeDialog.accounts.length) await loadCompleteAccounts()
  try {
    const { data } = await api.get(`/productions/${row.id}`)
    Object.assign(edit.form, {
      title: data.title || '',
      cover: data.cover || '',
      tags: [...(data.tags || [])],
      douyin_url: data.douyin_url || '',
      category_id: data.category_id || null,
      characterIds: (data.characters || []).map((c) => c.character_id),
      platform: data.platform || '',
      promptText: promptToText(data.prompt),
      owner_id: data.owner_id || null,
      ownerName: data.owner_name || '未指定',
      ownerAvatar: data.owner_avatar || '',
      ownerColor: data.owner_color || '',
      status: data.status || '制作中',
      remark: data.remark || ''
    })
  } catch (e) {
    ElMessage.error(e.response?.data?.detail || '加载详情失败')
  } finally {
    edit.loading = false
  }
}

// 编辑弹窗必填校验：人物模型 / 创作平台 / 提示词均必填，备注可选（发布账号只读）
function validateEditForm() {
  if (!edit.form.characterIds.length) {
    ElMessage.warning('请选择人物模型')
    return false
  }
  if (!edit.form.platform) {
    ElMessage.warning('请选择创作平台')
    return false
  }
  if (!edit.form.promptText.trim()) {
    ElMessage.warning('请填写提示词')
    return false
  }
  return true
}

async function doEdit() {
  if (!validateEditForm()) return
  edit.saving = true
  try {
    // 参考视频信息 / 制作人 / 状态均为只读，不再提交，仅保存可编辑的制作字段
    const payload = {
      platform: edit.form.platform,
      prompt: [{ seg: '', text: edit.form.promptText }],
      remark: edit.form.remark,
      characters: edit.form.characterIds.map((id, i) => ({ character_id: id, role: i === 0 ? '主角' : '配角', sort: i }))
    }
    // 发布账号来自创意排期计划，这里只读展示，不随制作信息提交
    await api.put(`/productions/${edit.id}`, payload)
    ElMessage.success('已保存')
    edit.visible = false
    load()
  } catch (e) {
    ElMessage.error(e.response?.data?.detail || '保存失败')
  } finally {
    edit.saving = false
  }
}

// 发布弹窗内的状态流转：制作中→完成、待发布→返工/废弃、废弃→还原
async function doEditStatus(target) {
  const row = edit.row
  if (!row) return
  if (!validateEditForm()) return
  edit.saving = true
  try {
    const payload = { status: target }
    if (target === '待发布' || row.status === '待发布') {
      // 制作信息已在弹窗编辑，先保存再流转
      payload.platform = edit.form.platform
      payload.prompt = [{ seg: '', text: edit.form.promptText }]
      payload.remark = edit.form.remark
      payload.characters = edit.form.characterIds.map((id, i) => ({ character_id: id, role: i === 0 ? '主角' : '配角', sort: i }))
    }
    const { data } = await api.put(`/productions/${row.id}`, payload)
    row.status = data.status
    row.produced_at = data.produced_at
    row.completed_at = data.completed_at
    row.publish_account_id = data.publish_account_id
    ElMessage.success(`状态已改为「${productionStatusLabel(data.status)}」`)
    edit.visible = false
    load()
  } catch (e) {
    ElMessage.error(e.response?.data?.detail || '状态修改失败')
  } finally {
    edit.saving = false
  }
}

function remove(row) {
  // 删除前提校验放在确认弹窗之前：已关联发布数据的创作直接提示拦截
  if (row.can_delete === false) {
    ElMessage.warning(row.delete_blocked_reason || '该创作已进入下一流程，无法删除')
    return
  }
  confirm.mode = 'hide'
  confirm.title = '隐藏制作记录'
  confirm.message = `确定隐藏「${row.title || '未命名制作'}」吗？隐藏后将不再显示，数据仍保留。`
  confirm.id = row.id
  confirm.visible = true
}

// 制作中 / 待发布弹窗的「创作删除」：有来源创意时走取消计划，删除制作记录并回退创意状态
function openDeleteProduction() {
  const row = edit.row
  if (!row) return
  if (row.can_delete === false) {
    ElMessage.warning(row.delete_blocked_reason || '该创作已关联发布数据，无法删除')
    return
  }
  const title = row.title || '未命名制作'
  if (row.idea_id) {
    confirm.mode = 'cancel-plan'
    confirm.id = row.idea_id
    confirm.message = `确定删除「${title}」的创作记录吗？关联创意在「创意灵感」中回归「未使用」，且不可恢复。`
  } else {
    confirm.mode = 'hide'
    confirm.id = row.id
    confirm.message = `确定隐藏「${title}」吗？隐藏后将不再显示，数据仍保留。`
  }
  confirm.title = '创作删除'
  confirm.visible = true
}

async function doRemove() {
  confirm.loading = true
  try {
    if (confirm.mode === 'cancel-plan') {
      const { data } = await api.post(`/ideas/${confirm.id}/cancel-plan`)
      ElMessage.success(`创作记录已删除，关联创意已回归「${data.status}」`)
      edit.visible = false
    } else {
      await api.delete(`/productions/${confirm.id}`)
      ElMessage.success('已隐藏')
    }
    confirm.visible = false
    load()
  } catch (e) {
    ElMessage.error(e.response?.data?.detail || '删除失败')
  } finally {
    confirm.loading = false
  }
}

onMounted(async () => {
  await settings.load()
  await Promise.all([loadCharacters(), loadCreators()])
  load()
})
</script>

<style scoped>
/* 状态按钮：制作中/待发布可点击确认流转 */
.prod-status-btn {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  padding: 2px 4px;
  border: 1px solid transparent;
  border-radius: 7px;
  background: transparent;
  line-height: 1;
  cursor: pointer;
  transition: all 0.2s ease;
}
.prod-status-btn:hover:not(:disabled) {
  border-color: var(--el-color-primary-light-7, #d9ecff);
  background: var(--adm-blue-bg, #eef4ff);
}
.prod-status-btn:disabled { cursor: default; }

/* 待发布→返工/废弃：与编辑弹窗一致的创意视频卡片 + 双按钮 */
.status-choice-body { display: flex; flex-direction: column; gap: 10px; padding: 4px 0; }
.status-choice-label { font-size: clamp(11px, 0.8125vw, 13px); font-weight: 600; color: var(--adm-text-regular); }
.status-choice-tip { margin: 0; font-size: clamp(10px, 0.75vw, 12px); line-height: 1.6; color: var(--adm-text-secondary); }

.char-cell { display: flex; align-items: center; gap: 5px; flex-wrap: wrap; }
.char-avatar { width: 48px; height: 48px; border-radius: 10px; border: 1px solid rgba(123, 163, 209, 0.2); display: block; flex-shrink: 0; background: var(--adm-panel-soft); }
.char-avatar.is-empty { opacity: 0.55; }

/* 创作时间：开始 / 完成上下两行，图标区分 */
.prod-time-cell { display: flex; flex-direction: column; gap: 3px; width: 100%; }
.prod-time-row { display: inline-flex; align-items: center; gap: 4px; font-size: clamp(9px, 0.6875vw, 11px); color: var(--adm-text-secondary); }
.prod-time-row.is-start .el-icon { color: #409eff; }
.prod-time-row.is-done .el-icon { color: #3da377; }
.prod-time-row > span:first-of-type { color: var(--adm-text-tertiary); }
.prod-time-row .adm-cell-time { font-size: clamp(9px, 0.6875vw, 11px); }

/* 提示词列：最多两行，溢出省略，不做悬浮提示 */
.prompt-cell {
  display: -webkit-box;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
  overflow: hidden;
  word-break: break-word;
  line-height: 1.4;
  font-size: clamp(10.5px, 0.7812vw, 12.5px);
  color: var(--adm-text-secondary);
  white-space: pre-line;
}

/* 制作中确认完成弹窗：参考视频卡片（与编辑弹窗参考视频一致）+ 完成日期选择 */
.complete-body { padding: 4px 0; }
.complete-ref-video {
  display: flex;
  gap: 12px;
  align-items: flex-start;
  width: 100%;
  box-sizing: border-box;
  padding: 10px 12px;
  margin-bottom: 16px;
  border: 1px solid var(--adm-border);
  border-radius: 10px;
  background: var(--adm-panel-soft, #f8fafc);
}
.complete-ref-cover {
  width: 72px;
  height: 72px;
  border-radius: 8px;
  object-fit: cover;
  flex-shrink: 0;
  border: 1px solid var(--adm-border);
  background: var(--adm-panel);
}
.complete-ref-cover.is-empty { opacity: 0.6; }
.complete-ref-info {
  display: flex;
  flex-direction: column;
  justify-content: flex-start;
  gap: 5px;
  min-height: 72px;
  min-width: 0;
  flex: 1;
}
.complete-ref-title {
  flex-shrink: 0;
  font-size: clamp(11px, 0.8125vw, 13px);
  font-weight: 600;
  color: var(--adm-text-primary);
  line-height: 1.35;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.complete-ref-readonly { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; flex-shrink: 0; }
/* 标签区：单行折叠，超出显示 +N，标题不被挤压 */
.complete-ref-info :deep(.tag-cell-root),
.ref-video-info :deep(.tag-cell-root) { flex-shrink: 0; }
.complete-field label {
  display: block;
  margin-bottom: 6px;
  font-size: clamp(11px, 0.8125vw, 13px);
  font-weight: 600;
  color: var(--adm-text-regular);
}
.complete-time-auto {
  width: 100%;
  padding: 7px 11px;
  border: 1px solid var(--adm-border);
  border-radius: 6px;
  background: var(--adm-panel-soft, #f8fafc);
  color: var(--adm-text-regular);
  font-size: clamp(11px, 0.8125vw, 13px);
  line-height: 20px;
  box-sizing: border-box;
}
.complete-tip { margin: 10px 0 0; font-size: clamp(10px, 0.75vw, 12px); color: var(--adm-text-placeholder); line-height: 1.5; }
/* 确认完成弹窗：发布账号下拉（头像 + 名称）+ 选中信息卡 */
.complete-optional { margin-left: 4px; font-weight: 400; font-size: clamp(10px, 0.72vw, 11px); color: var(--adm-text-placeholder); }
.complete-account-select { width: 100%; }
.account-option-row { display: flex; align-items: center; gap: 8px; min-width: 0; }
.account-option-avatar {
  width: 24px; height: 24px; border-radius: 6px; object-fit: cover; flex-shrink: 0;
  display: inline-flex; align-items: center; justify-content: center;
}
.account-option-avatar.is-empty { background: var(--adm-panel-soft, #f1f5f9); color: var(--adm-text-placeholder); }
.account-option-name { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.account-option-rhythm {
  flex-shrink: 0; padding: 0 6px; border-radius: 999px;
  background: var(--adm-blue-bg, #eef4ff); color: var(--adm-blue, #2563eb);
  font-size: clamp(9px, 0.68vw, 11px); line-height: 18px;
}
.complete-account-card {
  display: flex; align-items: center; gap: 10px;
  margin-top: 8px; padding: 9px 11px;
  border: 1px solid var(--adm-border); border-radius: 8px;
  background: var(--adm-panel-soft, #f8fafc);
}
.complete-account-avatar {
  width: 38px; height: 38px; border-radius: 10px; object-fit: cover; flex-shrink: 0;
  display: inline-flex; align-items: center; justify-content: center;
}
.complete-account-avatar.is-empty { background: var(--adm-panel-soft, #f1f5f9); color: var(--adm-text-placeholder); }
.complete-account-info { min-width: 0; flex: 1; }
.complete-account-name { font-size: clamp(12px, 0.875vw, 14px); font-weight: 600; color: var(--adm-text-primary); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.complete-account-meta { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 3px; }
.complete-account-rhythm {
  padding: 0 6px; border-radius: 999px; background: var(--adm-blue-bg, #eef4ff); color: var(--adm-blue, #2563eb);
  font-size: clamp(9px, 0.68vw, 11px); line-height: 18px;
}
.complete-account-plan-time { font-size: clamp(10px, 0.72vw, 11px); color: var(--adm-text-secondary); line-height: 18px; }

/* 新增创作弹窗：发布账号下拉（头像 + 名称 + 更新频率，与创作计划弹窗同款） */
.create-account-select { width: 100%; }
.create-account-option { display: inline-flex; align-items: center; gap: 7px; min-width: 0; width: 100%; }
.create-account-check { margin-left: auto; color: var(--el-color-primary); }
.create-account-avatar {
  flex-shrink: 0; width: 24px; height: 24px; border-radius: 6px; object-fit: cover;
  display: inline-flex; align-items: center; justify-content: center;
}
.create-account-avatar.is-empty { background: var(--adm-panel-soft, #f1f5f9); color: var(--adm-text-placeholder); }
.create-account-name { font-size: clamp(11px, 0.8125vw, 13px); font-weight: 600; color: var(--adm-text-primary); white-space: nowrap; }
.create-account-rhythm { font-size: clamp(9.5px, 0.7vw, 11.5px); color: var(--adm-text-secondary); white-space: nowrap; }

/* 参考视频列：无参考视频的自建创作在标题前显示原创标记 */
.adm-cell-title-wrap { display: flex; align-items: flex-start; gap: 5px; min-width: 0; }
.original-badge {
  flex-shrink: 0;
  padding: 0 5px;
  border-radius: 4px;
  background: var(--adm-coral-bg);
  color: var(--adm-coral);
  font-size: clamp(9px, 0.6875vw, 11px);
  font-weight: 600;
  line-height: 16px;
  white-space: nowrap;
}
/* 视频名称第二行：作者 + 类别（复刻创意灵感） */
.idea-author { color: var(--adm-text-secondary); margin-right: 6px; }
/* 话题标签：最多两行换行显示（与创意灵感一致） */
.idea-tags { max-height: 56px; overflow: hidden; }

/* 编辑弹窗：沿用全局公共弹窗视觉令牌，仅补充表单区布局 */
/* 弹窗限高与 flex 布局见 style.css 的 .edit-dialog.el-dialog 全局规则 */
.edit-dialog-body { padding: 4px 2px; height: 100%; overflow-y: auto; }
.edit-dialog-footer {
  display: flex;
  justify-content: flex-end;
  gap: 10px;
  flex-wrap: wrap;
  padding: 12px 4px 4px;
  margin-top: 6px;
  /* 矮屏下吸附在弹窗内容区底部，避免按钮随长表单滚出视口；
     不铺白色背景，避免按钮后方出现明显色块 */
  position: sticky;
  bottom: 0;
  z-index: 2;
  background: transparent;
}
/* 底部按钮统一样式：胶囊、同高、主色系（尺寸由全局弹窗按钮规则统一控制） */
.edit-dialog-footer .el-button {
  border-radius: 999px;
  font-weight: 600;
}
/* 人物模型：已选资产图片卡片（可删除）+ 选择入口 */
.model-selected-list { display: flex; flex-wrap: wrap; align-items: stretch; gap: 8px; width: 100%; }
.model-selected-item {
  position: relative; display: flex; flex-direction: column; align-items: center; gap: 3px;
  width: 72px; padding: 6px 4px; border: 1px solid var(--adm-border); border-radius: 8px;
  background: var(--adm-panel-soft, #f8fafc);
}
.model-selected-cover { width: 56px; height: 56px; border-radius: 6px; object-fit: cover; background: var(--adm-panel); }
.model-selected-name { max-width: 64px; font-size: clamp(9px, 0.6875vw, 11px); line-height: 1.3; color: var(--adm-text-secondary); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.model-remove {
  position: absolute; top: -6px; right: -6px; width: 18px; height: 18px; padding: 0;
  border: none; border-radius: 50%; background: #e28a8a; color: #fff;
  font-size: clamp(12px, 0.875vw, 14px); line-height: 16px; cursor: pointer;
}
.model-remove:hover { background: #d37272; }
/* 选择入口与左侧图片卡片同尺寸，只保留一个加号图标，避免文字撑高表单 */
.model-add {
  display: inline-flex; align-items: center; justify-content: center;
  box-sizing: border-box; width: 82px; height: 88px; padding: 0;
  border: 1px dashed var(--el-color-primary-light-5, #b3d1ee); border-radius: 8px;
  background: var(--adm-blue-bg, #eef4ff); color: var(--el-color-primary, #4a7cc4);
  font-size: clamp(20px, 1.5vw, 26px); line-height: 1; cursor: pointer;
}
.model-add:hover { background: #e3eeff; }
/* 人物模型选择弹窗：全部人物资产图片卡片 */
.model-picker-grid {
  display: grid; grid-template-columns: repeat(auto-fill, minmax(120px, 1fr)); gap: 12px;
  max-height: 52vh; overflow-y: auto; padding: 4px 2px;
}
.model-picker-item {
  position: relative; display: flex; flex-direction: column; align-items: center; gap: 6px;
  padding: 8px 6px; border: 1px solid var(--adm-border); border-radius: 10px;
  background: var(--adm-panel, #fff); color: inherit; cursor: pointer;
}
.model-picker-item:hover { border-color: var(--el-color-primary-light-5, #b3d1ee); background: var(--adm-panel-soft, #f8fafc); }
.model-picker-item.is-selected { border-color: var(--el-color-primary, #4a7cc4); background: var(--adm-blue-bg, #eef4ff); }
.model-picker-cover { width: 96px; height: 96px; border-radius: 8px; object-fit: cover; background: var(--adm-panel-soft, #f8fafc); }
.model-picker-name { max-width: 100%; font-size: clamp(10px, 0.75vw, 12px); color: var(--adm-text-regular, #303133); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.model-picker-check { position: absolute; top: 4px; right: 6px; color: var(--el-color-primary, #4a7cc4); font-size: clamp(15px, 1.125vw, 18px); line-height: 1; }
.model-picker-empty { padding: 32px 0; text-align: center; color: var(--adm-text-placeholder, #a8abb2); font-size: clamp(11px, 0.8125vw, 13px); }

/* 只读项：类型 / 制作人 / 状态，横向排列在参考视频卡片内，无小标题 */
.readonly-row { display: flex; flex-wrap: wrap; align-items: center; gap: 12px; }
.readonly-item { display: inline-flex; align-items: center; }
.edit-dialog :deep(.adm-drawer-section) { margin-bottom: 4px; }
.edit-dialog :deep(.el-form-item) { margin-bottom: 14px; }
/* 参考视频：只读展示（封面 + 可点击标题 / 标签），抖音链接不再单独显示 */
.ref-video-view {
  display: flex;
  gap: 14px;
  align-items: flex-start;
  width: 100%;
  box-sizing: border-box;
  padding: 10px 12px;
  border: 1px solid var(--adm-border);
  border-radius: 10px;
  background: var(--adm-panel-soft, #f8fafc);
}
.ref-cover {
  width: 68px;
  height: 68px;
  border-radius: 8px;
  object-fit: cover;
  flex-shrink: 0;
  border: 1px solid var(--adm-border);
  background: var(--adm-panel);
}
.ref-cover.is-empty { opacity: 0.6; }
/* 新建弹窗：封面默认图 + 作者/创作人只读提示 */
/* 右侧三行（标题 / 标签 / 只读项）与左侧 68px 封面等高，避免封面把弹窗撑高 */
.ref-video-info {
  display: flex;
  flex-direction: column;
  justify-content: flex-start;
  gap: 4px;
  min-height: 68px;
  min-width: 0;
  flex: 1;
}
.ref-title { flex-shrink: 0; font-size: clamp(12px, 0.875vw, 14px); font-weight: 600; color: var(--adm-text-primary); line-height: 1.4; }
.ref-title-link { text-decoration: none; cursor: pointer; }
.ref-title-link:hover { text-decoration: underline; color: var(--el-color-primary); }
.prompt-textarea { width: 100%; }
/* 创作计划列：整体居中；左侧账号头像占两行，右侧上创作者头像+名称 / 下日期内部左对齐 */
.prod-plan-cell { display: flex; flex-direction: row; align-items: center; justify-content: center; gap: 7px; width: 100%; min-width: 0; box-sizing: border-box; }
.prod-plan-avatar-wrap { flex: 0 0 auto; width: 26px; height: 26px; display: grid; place-items: center; }
.prod-plan-avatar {
  width: 26px; height: 26px; border-radius: 50%; object-fit: cover;
  display: grid; place-items: center; background: var(--adm-panel-soft, #f8fafc); color: var(--adm-text-placeholder);
}
/* 右侧信息区固定宽度：上下两行内容长短不一时仍保持整列对齐 */
.prod-plan-info { flex: 0 0 96px; width: 96px; box-sizing: border-box; display: flex; flex-direction: column; align-items: flex-start; gap: 3px; }
.prod-plan-owner {
  display: inline-flex; align-items: center; gap: 4px;
  width: 96px; box-sizing: border-box;
  font-size: clamp(10px, 0.75vw, 12px); font-weight: 600; color: var(--adm-text-regular);
}
.prod-plan-owner-avatar {
  flex-shrink: 0; width: 15px; height: 15px; border-radius: 50%; object-fit: cover; background: #fff;
}
/* 空创作人头像占位：与真实头像同为 15px 圆形实心，避免视觉上错位 */
.prod-plan-owner-avatar.is-empty {
  display: grid; place-items: center; box-sizing: border-box;
  background: var(--adm-panel-soft, #eef2f7);
  border: 1px solid var(--adm-border, #e3e9f2);
  color: var(--adm-text-placeholder, #a8abb2);
}
.prod-plan-owner-avatar.is-empty .el-icon { font-size: 11px; }
.prod-plan-owner-name { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.prod-plan-date {
  display: inline-flex; align-items: center;
  /* 与创作人行保持相同前置几何：15px 图标槽 + 4px 间距 → 文字左边缘严格对齐 */
  gap: 4px; box-sizing: border-box;
  width: 96px; overflow: hidden; white-space: nowrap;
  font-size: clamp(9.5px, 0.7vw, 11.5px); color: var(--el-color-primary, #4d7fe6);
}
/* 日期图标占 15px 槽位并居中，与 15px 创作人头像对齐 */
.prod-plan-date .el-icon { flex-shrink: 0; width: 15px; display: inline-flex; justify-content: center; }
/* 创作信息列：创作平台 / 创作人上下两行，创作人头像 + 名字无边框 */
.creation-info-cell { display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 5px; min-width: 0; }
.creation-info-row { display: flex; align-items: center; justify-content: center; max-width: 100%; min-height: 20px; }
.creation-owner {
  display: inline-flex; align-items: center; gap: 5px; min-width: 0; max-width: 100%;
  font-size: clamp(10px, 0.75vw, 12px); font-weight: 600; color: var(--adm-text-regular);
}
.creation-owner-avatar {
  flex-shrink: 0; width: 18px; height: 18px; border-radius: 50%; object-fit: cover;
  display: grid; place-items: center; background: var(--adm-panel-soft, #f8fafc); color: var(--adm-text-placeholder);
}
/* 发布信息：从创意排期带来，编辑弹窗只读展示 */
.publish-info-view {
  display: flex; align-items: center; gap: 8px; min-width: 0;
  padding: 7px 10px; border-radius: 8px; background: var(--adm-panel-soft, #f8fafc);
}
.publish-info-avatar {
  flex-shrink: 0; width: 26px; height: 26px; border-radius: 50%; object-fit: cover;
  display: grid; place-items: center; background: var(--adm-panel, #fff); color: var(--adm-text-placeholder);
}
.publish-info-name { font-size: clamp(11px, 0.8125vw, 13px); font-weight: 600; color: var(--adm-text-primary); white-space: nowrap; }
.publish-info-rhythm { font-size: clamp(9.5px, 0.7vw, 11.5px); color: var(--adm-text-secondary); white-space: nowrap; }
.publish-info-plan {
  margin-left: auto; padding-left: 8px; white-space: nowrap;
  font-size: clamp(9.5px, 0.7vw, 11.5px); font-weight: 600; color: var(--el-color-primary);
}
</style>

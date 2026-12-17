<template>
  <el-select
    :model-value="innerValue"
    :placeholder="placeholder"
    :clearable="clearable"
    :class="['filter-select-unified', `filter-select-unified--${variant}`]"
    :style="width ? { width } : undefined"
    v-bind="$attrs"
    @update:model-value="onUpdate"
    @clear="onClear"
  >
    <template #prefix>
      <slot name="prefix">
        <el-icon v-if="icon" class="fsu-prefix-icon"><component :is="icon" /></el-icon>
      </slot>
    </template>
    <slot name="options" :options="options">
      <el-option
        v-for="opt in options"
        :key="opt.value"
        :value="opt.value"
        :label="opt.label"
      >
        <slot name="option" :option="opt">
          <span class="fsu-option-label">{{ opt.label }}</span>
        </slot>
      </el-option>
    </slot>
  </el-select>
</template>

<script setup>
import { computed } from 'vue'

/**
 * 统一的「带全部」筛选下拉。
 * - allValue：代表「全部 / 未选择」的哨兵值，内部映射为空值以显示占位筛选名称
 * - options：不含「全部」项的选项数组，由调用方传入
 * - 选中后 el-select 自带清除图标（×），点击回到 allValue
 * - variant：default 胶囊样式 / ghost 透明无边框（首页卡片内）
 */
const props = defineProps({
  modelValue: { type: [String, Number], default: '' },
  allValue: { type: [String, Number], default: '' },
  placeholder: { type: String, default: '' },
  options: { type: Array, default: () => [] },
  icon: { type: [Object, Function], default: null },
  variant: { type: String, default: 'default' },
  width: { type: String, default: '' },
  clearable: { type: Boolean, default: true }
})

const emit = defineEmits(['update:modelValue', 'change'])

// 全部态映射为空值：el-select 因而展示 placeholder（筛选名称），而非「全部」字样
const innerValue = computed(() => {
  const v = props.modelValue
  return v === props.allValue || v === '' || v === null || v === undefined ? '' : v
})

function onUpdate(val) {
  // 清除后 el-select 给出空值，转成 allValue 回归初始态
  const next = val === '' || val === null || val === undefined ? props.allValue : val
  emit('update:modelValue', next)
  emit('change', next)
}

function onClear() {
  emit('update:modelValue', props.allValue)
  emit('change', props.allValue)
}
</script>

<style scoped>
.filter-select-unified :deep(.el-select__wrapper) {
  background-color: var(--adm-input-bg);
  box-shadow: 0 0 0 1px var(--adm-border-dark) inset;
  border-radius: 12px;
  transition: box-shadow 0.18s ease, background 0.18s ease;
}
.filter-select-unified :deep(.el-select__wrapper:hover) {
  box-shadow: 0 0 0 1px var(--adm-border-deep) inset;
}
.filter-select-unified :deep(.el-select__wrapper.is-focused) {
  box-shadow: 0 0 0 2px rgba(64, 158, 255, 0.42) inset;
}
/* 占位态（未选择 is-transparent）：浅灰筛选名称；已选择态用常规文字色 */
.filter-select-unified :deep(.el-select__placeholder.is-transparent) {
  color: var(--adm-text-placeholder);
}
.filter-select-unified :deep(.el-select__placeholder:not(.is-transparent)) {
  color: var(--adm-text-regular);
}
.filter-select-unified :deep(.el-select__selected-item) {
  color: var(--adm-text-regular);
}
/* 选中后清除图标（×）常驻显示，Element Plus 默认仅 hover 可见 */
.filter-select-unified :deep(.el-select__clear) {
  opacity: 1;
}
/* 前缀语义图标 */
.fsu-prefix-icon {
  font-size: 14px;
  color: var(--adm-text-secondary);
  margin-right: 2px;
}
.fsu-option-label {
  font-size: 12px;
}

/* 首页卡片内：透明无边框，保留头像/文字/箭头（格式规则一致，外观沿用原样） */
.filter-select-unified--ghost :deep(.el-select__wrapper) {
  min-height: 28px;
  padding: 0 2px;
  border-radius: 0;
  background: transparent;
  box-shadow: none;
}
.filter-select-unified--ghost :deep(.el-select__wrapper:hover),
.filter-select-unified--ghost :deep(.el-select__wrapper.is-focused) {
  background: transparent;
  box-shadow: none;
}
.filter-select-unified--ghost :deep(.el-select__selected-item) {
  font-size: clamp(9.5px, 0.7188vw, 11.5px);
  font-weight: 600;
  color: var(--adm-text-secondary);
}
.filter-select-unified--ghost :deep(.el-select__placeholder) {
  font-size: clamp(9.5px, 0.7188vw, 11.5px);
  font-weight: 600;
}
.filter-select-unified--ghost :deep(.el-select__placeholder.is-transparent) {
  color: var(--adm-text-secondary);
}
.filter-select-unified--ghost :deep(.el-select__placeholder:not(.is-transparent)) {
  color: var(--adm-text-secondary);
}
.filter-select-unified--ghost :deep(.el-select__caret) {
  color: var(--adm-text-placeholder);
}
.filter-select-unified--ghost .fsu-prefix-icon {
  font-size: 12px;
}
</style>

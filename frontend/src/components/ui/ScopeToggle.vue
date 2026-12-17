<template>
  <div class="scope-toggle" role="group" aria-label="查看范围">
    <button
      type="button"
      class="scope-toggle-btn"
      :class="{ 'is-active': modelValue === 'all' }"
      :aria-pressed="modelValue === 'all'"
      @click="select('all')"
    >全部</button>
    <button
      type="button"
      class="scope-toggle-btn"
      :class="{ 'is-active': modelValue === 'mine' }"
      :aria-pressed="modelValue === 'mine'"
      @click="select('mine')"
    >
      <el-icon :size="13"><User /></el-icon>
      仅我的
    </button>
  </div>
</template>

<script setup>
import { User } from '@element-plus/icons-vue'

const props = defineProps({
  modelValue: { type: String, default: 'all' }
})
const emit = defineEmits(['update:modelValue', 'change'])

function select(value) {
  if (props.modelValue === value) return
  emit('update:modelValue', value)
  emit('change', value)
}
</script>

<style scoped>
.scope-toggle {
  display: inline-flex;
  align-items: center;
  gap: 2px;
  padding: 3px;
  border-radius: 999px;
  border: 1px solid var(--adm-border);
  background: var(--adm-panel-soft);
}
.scope-toggle-btn {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  height: 25px;
  padding: 0 12px;
  border: 0;
  border-radius: 999px;
  background: transparent;
  color: var(--adm-text-secondary);
  font-size: clamp(10.5px, 0.7812vw, 12.5px);
  font-weight: 600;
  white-space: nowrap;
  cursor: pointer;
  transition: background 0.18s ease, color 0.18s ease, box-shadow 0.18s ease;
}
.scope-toggle-btn:hover { color: var(--adm-text-primary); }
.scope-toggle-btn.is-active {
  color: var(--adm-blue);
  background: var(--adm-panel-strong);
  box-shadow: 0 1px 4px rgba(31, 71, 117, 0.12);
}
</style>

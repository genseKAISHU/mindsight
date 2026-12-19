<script setup>
/**
 * 知识卡编辑模式切换: Markdown 原文与富文本预览共用同一份正文。
 */
import AppIcon from './icons/AppIcons.vue'

defineProps({
  modelValue: { type: String, default: 'md' }
})

const emit = defineEmits(['update:modelValue'])

function choose(mode) {
  emit('update:modelValue', mode)
}
</script>

<template>
  <div class="mode-switch" role="tablist" aria-label="内容格式">
    <button
      type="button"
      class="mode-btn"
      :class="{ on: modelValue === 'rich' }"
      title="富文本预览"
      @click="choose('rich')"
    >
      <AppIcon name="preview" :size="13" />
      富文本
    </button>
    <button
      type="button"
      class="mode-btn"
      :class="{ on: modelValue === 'md' }"
      title="编辑 Markdown 原文"
      @click="choose('md')"
    >
      <AppIcon name="code" :size="13" />
      Markdown
    </button>
  </div>
</template>

<style scoped>
.mode-switch {
  display: inline-flex;
  align-items: center;
  gap: 2px;
  padding: 3px;
  border: 1px solid var(--line);
  border-radius: var(--radius-md);
  background: var(--bg-sunken);
}

.mode-btn {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  min-height: 26px;
  border: none;
  border-radius: var(--radius-sm);
  padding: 4px 9px;
  background: transparent;
  color: var(--ink-3);
  font-family: var(--font-body);
  font-size: 11.5px;
  cursor: pointer;
  transition: all var(--dur-fast);
}

.mode-btn:hover {
  color: var(--ink-2);
}

.mode-btn.on {
  background: var(--bg-raised);
  color: var(--primary);
  font-weight: 600;
  box-shadow: var(--shadow-sm);
}
</style>

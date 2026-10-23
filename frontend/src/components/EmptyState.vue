<script setup>
/**
 * 空状态插画: 手绘感线稿(漂浮的卡片与星点) + 标题/副文案。
 */
defineProps({
  title: { type: String, default: '这里还空空的' },
  hint: { type: String, default: '' }
})
</script>

<template>
  <div class="empty">
    <svg class="empty-art" width="128" height="96" viewBox="0 0 128 96" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round">
      <!-- 三张错落的卡 -->
      <rect x="18" y="26" width="44" height="54" rx="6" transform="rotate(-8 40 53)" opacity="0.45" />
      <rect x="40" y="18" width="48" height="58" rx="6" transform="rotate(3 64 47)" opacity="0.75" />
      <rect x="66" y="24" width="44" height="50" rx="6" transform="rotate(9 88 49)" />
      <!-- 卡上的笔画 -->
      <path d="M76 38h22M76 47h16" opacity="0.8" />
      <!-- 星点 -->
      <path d="M22 14l1.5 3.2 3.2 1.5-3.2 1.5L22 23.4l-1.5-3.2-3.2-1.5 3.2-1.5z" stroke-width="1" />
      <circle cx="110" cy="18" r="1.6" stroke-width="1" />
      <circle cx="12" cy="70" r="1.4" stroke-width="1" />
      <path d="M104 78l1.2 2.6 2.6 1.2-2.6 1.2-1.2 2.6-1.2-2.6-2.6-1.2 2.6-1.2z" stroke-width="1" />
    </svg>
    <p class="empty-title font-display">{{ title }}</p>
    <p v-if="hint" class="empty-hint">{{ hint }}</p>
    <slot />
  </div>
</template>

<style scoped>
.empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
  padding: 56px 20px 64px;
  color: var(--ink-3);
}

.empty-art {
  margin-bottom: 10px;
  animation: float 5s ease-in-out infinite;
}

@keyframes float {
  0%, 100% { transform: translateY(0); }
  50% { transform: translateY(-7px); }
}

.empty-title {
  font-size: 17px;
  letter-spacing: 0.1em;
  color: var(--ink-2);
}

.empty-hint {
  font-size: 13px;
  color: var(--ink-3);
}
</style>

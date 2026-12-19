<script setup>
/**
 * 笔记卡片: 心情卡与知识卡共用。
 * 左缘色条区分类型(知识=洒金,心情=情绪色),悬浮时轻浮起。
 */
import { computed, ref } from 'vue'
import AppIcon from './icons/AppIcons.vue'
import { moodColor, isKnownMood } from '../constants/moods'
import { relativeTime, clockTime, isToday } from '../utils/time'
import { renderMarkdown } from '../utils/md'

const props = defineProps({
  card: { type: Object, required: true },
  /** 列表中的序号,用于入场交错动画 */
  index: { type: Number, default: 0 },
  /** 紧凑模式(漫步/引用场景) */
  compact: { type: Boolean, default: false },
  /** 显示完整时间而非相对时间 */
  showFullTime: { type: Boolean, default: false },
  /** 搜索命中关键词,用于内容高亮 */
  highlight: { type: String, default: '' }
})

const emit = defineEmits(['edit', 'delete', 'click-tag', 'tag-dropped'])

/* —— 拖标签到卡片上打标签 —— */
const dropOn = ref(false)
const hovering = ref(false)

function onDragOver(e) {
  const types = e.dataTransfer?.types || []
  if (!types.includes('application/x-mindsight-tag')) return
  e.preventDefault()
  e.dataTransfer.dropEffect = 'copy'
  dropOn.value = true
}

function onDragLeave() {
  dropOn.value = false
}

function onDrop(e) {
  dropOn.value = false
  const tag = e.dataTransfer.getData('application/x-mindsight-tag')
  if (tag && !props.card.tag_names.includes(tag)) {
    emit('tag-dropped', tag)
  }
}

const isMood = computed(() => props.card.type === 'mood')
const showMarkdown = computed(() => !isMood.value && !props.highlight)

const stripeColor = computed(() => {
  if (isMood.value) return props.card.mood ? moodColor(props.card.mood) : 'var(--ink-3)'
  return 'var(--gold)'
})

const timeText = computed(() => {
  if (props.showFullTime || !isToday(props.card.created_at)) return clockTime(props.card.created_at)
  return relativeTime(props.card.created_at)
})

/** 关键词高亮片段: 转义后按关键词切分 */
const segments = computed(() => {
  const text = props.card.content || ''
  const kw = (props.highlight || '').trim()
  if (!kw) return [{ text, hit: false }]
  const escaped = kw.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
  const parts = text.split(new RegExp(`(${escaped})`, 'gi'))
  return parts.filter((p) => p !== '').map((p) => ({ text: p, hit: p.toLowerCase() === kw.toLowerCase() }))
})
</script>

<template>
  <article
    class="note-card card-enter"
    :class="{ compact, 'drop-target': dropOn }"
    :style="{ animationDelay: `${Math.min(index, 12) * 45}ms` }"
    @dragover="onDragOver"
    @dragleave="onDragLeave"
    @drop="onDrop"
  >
    <span class="stripe" :style="{ background: stripeColor }"></span>
    <span v-if="dropOn" class="drop-hint">松手打上标签</span>

    <div class="card-body">
      <header class="card-head">
        <span class="type-chip" :class="isMood ? 'mood' : 'note'">
          <AppIcon :name="isMood ? 'mood' : 'note'" :size="13" />
          {{ isMood ? '心情' : '知识' }}
        </span>
        <span v-if="isMood && card.mood" class="mood-word" :style="{ color: moodColor(card.mood) }">
          <i class="mood-dot" :style="{ background: moodColor(card.mood) }"></i>
          <span class="font-display">{{ card.mood }}</span>
          <em v-if="!isKnownMood(card.mood)" class="mood-unknown">自定义</em>
        </span>
        <span class="card-time mono">{{ timeText }}</span>
      </header>

      <div v-if="showMarkdown" class="card-content md-card-content md-body" v-html="renderMarkdown(card.content)"></div>
      <p v-else class="card-content">
        <template v-for="(seg, i) in segments" :key="i">
          <mark v-if="seg.hit" class="hit">{{ seg.text }}</mark>
          <template v-else>{{ seg.text }}</template>
        </template>
      </p>

      <footer class="card-foot">
        <div class="card-tags">
          <button v-for="tag in card.tag_names" :key="tag" class="tag-chip" @click="$emit('click-tag', tag)">
            #{{ tag }}
          </button>
        </div>
        <div class="card-actions" v-if="!compact">
          <button class="ghost-btn" title="编辑" @click.stop="$emit('edit', card)">
            <AppIcon name="edit" :size="15" />
          </button>
          <button class="ghost-btn danger" title="删除" @click.stop="$emit('delete', card)">
            <AppIcon name="trash" :size="15" />
          </button>
        </div>
      </footer>
    </div>
  </article>
</template>

<script>
export default { name: 'NoteCard' }
</script>

<style scoped>
.note-card {
  position: relative;
  background: var(--bg-raised);
  border: 1px solid var(--line);
  border-radius: var(--radius-card);
  box-shadow: var(--shadow-sm);
  padding: 16px 18px 13px 26px;
  transition:
    transform var(--dur-mid) var(--ease-out),
    box-shadow var(--dur-mid) var(--ease-out),
    border-color var(--dur-mid);
}

.note-card:hover {
  transform: translateY(-3px);
  box-shadow: var(--shadow-md);
  border-color: var(--line-strong);
}

/* 悬停时左缘色条轻轻生长 */
.stripe {
  position: absolute;
  left: 10px;
  top: 18px;
  bottom: 16px;
  width: 4px;
  border-radius: 4px;
  opacity: 0.85;
  transition: top var(--dur-mid) var(--ease-out), bottom var(--dur-mid) var(--ease-out), box-shadow var(--dur-mid);
}

.note-card:hover .stripe {
  top: 12px;
  bottom: 11px;
  box-shadow: 0 0 10px -1px currentColor;
}

/* 拖标签落点态 */
.drop-target {
  outline: 2px dashed var(--primary);
  outline-offset: 3px;
  background: color-mix(in srgb, var(--bg-raised) 88%, var(--primary-soft));
}

.drop-hint {
  position: absolute;
  right: 12px;
  top: 10px;
  font-size: 11px;
  letter-spacing: 0.1em;
  color: var(--primary);
  background: var(--primary-soft);
  padding: 2px 10px;
  border-radius: 99px;
  pointer-events: none;
  animation: hint-pulse 1.1s ease-in-out infinite;
}

@keyframes hint-pulse {
  0%, 100% { opacity: 0.65; }
  50% { opacity: 1; }
}

.card-body {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.card-head {
  display: flex;
  align-items: center;
  gap: 10px;
}

.type-chip {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  font-size: 11.5px;
  letter-spacing: 0.08em;
  padding: 2px 8px;
  border-radius: 99px;
  color: var(--ink-2);
  background: var(--bg-sunken);
  border: 1px solid var(--line);
}

.type-chip.mood {
  color: var(--ink-2);
}

.type-chip.note {
  color: var(--gold);
  background: var(--gold-soft);
  border-color: transparent;
}

.mood-word {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 13.5px;
  font-weight: 600;
}

.mood-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
}

.mood-unknown {
  font-style: normal;
  font-size: 10px;
  color: var(--ink-3);
  border: 1px dashed var(--line-strong);
  padding: 0 5px;
  border-radius: 99px;
}

.card-time {
  margin-left: auto;
  font-size: 11.5px;
  color: var(--ink-3);
  letter-spacing: 0.04em;
}

.card-content {
  font-size: 15px;
  line-height: 1.85;
  color: var(--ink);
  word-break: break-word;
}

.card-content.md-card-content :deep(.md-p) {
  margin: 0 0 7px;
}

.card-content.md-card-content :deep(.md-p:last-child) {
  margin-bottom: 0;
}

.card-content.md-card-content :deep(.md-h) {
  margin: 8px 0 5px;
  color: var(--ink);
  font-family: var(--font-display);
  font-weight: 700;
  line-height: 1.4;
}

.card-content.md-card-content :deep(.md-h-1) {
  font-size: 20px;
}

.card-content.md-card-content :deep(.md-h-2) {
  font-size: 17px;
}

.card-content.md-card-content :deep(.md-h-3),
.card-content.md-card-content :deep(.md-h-4) {
  font-size: 15px;
}

.card-content.md-card-content :deep(.md-ul),
.card-content.md-card-content :deep(.md-ol) {
  margin: 4px 0 8px;
  padding-left: 22px;
}

.card-content.md-card-content :deep(.md-li) {
  margin: 2px 0;
}

.card-content.md-card-content :deep(.md-blockquote) {
  margin: 8px 0;
  padding: 5px 12px;
  border-left: 3px solid var(--gold);
  color: var(--ink-2);
  background: var(--gold-soft);
}

.card-content.md-card-content :deep(.md-code) {
  padding: 1px 5px;
  border-radius: 4px;
  background: var(--code-bg);
  color: var(--code-ink);
  font-family: var(--font-mono);
  font-size: 0.88em;
}

.card-content.md-card-content :deep(.md-pre) {
  max-width: 100%;
  margin: 8px 0;
  padding: 9px 11px;
  overflow-x: auto;
  border-radius: var(--radius-sm);
  background: var(--code-bg);
  color: var(--code-ink);
  font-family: var(--font-mono);
  font-size: 12px;
  line-height: 1.6;
}

.card-content.md-card-content :deep(.md-hr) {
  margin: 10px 0;
  border: 0;
  border-top: 1px solid var(--line);
}

.card-content.md-card-content :deep(.md-link) {
  color: var(--primary);
  text-decoration: underline;
  text-underline-offset: 2px;
}

.hit {
  background: var(--gold-soft);
  color: var(--gold);
  border-radius: 3px;
  padding: 0 2px;
  font-weight: 600;
}

.compact .card-content {
  font-size: 13.5px;
  line-height: 1.7;
  overflow: hidden;
}

.compact .card-content:not(.md-card-content) {
  display: -webkit-box;
  -webkit-line-clamp: 4;
  -webkit-box-orient: vertical;
}

.compact .md-card-content {
  max-height: 7.2em;
}

.card-foot {
  display: flex;
  align-items: flex-end;
  gap: 8px;
}

.card-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  flex: 1;
}

.tag-chip {
  border: none;
  background: transparent;
  font-family: var(--font-body);
  font-size: 12px;
  color: var(--ink-3);
  padding: 1px 7px;
  border-radius: 99px;
  cursor: pointer;
  transition: all var(--dur-fast);
}

.tag-chip:hover {
  background: var(--primary-soft);
  color: var(--primary);
}

.card-actions {
  display: flex;
  gap: 4px;
  opacity: 0;
  transition: opacity var(--dur-fast);
}

.note-card:hover .card-actions {
  opacity: 1;
}

.ghost-btn {
  display: grid;
  place-items: center;
  width: 28px;
  height: 28px;
  border: none;
  border-radius: var(--radius-sm);
  background: transparent;
  color: var(--ink-3);
  cursor: pointer;
  transition: all var(--dur-fast);
}

.ghost-btn:hover {
  background: var(--bg-hover);
  color: var(--primary);
}

.ghost-btn.danger:hover {
  background: var(--danger-soft);
  color: var(--danger);
}
</style>

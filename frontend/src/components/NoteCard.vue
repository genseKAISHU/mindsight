<script setup>
/**
 * 笔记卡片: 心情卡与知识卡共用。
 * 左缘色条区分类型(知识=洒金,心情=情绪色),悬浮时轻浮起。
 */
import { computed } from 'vue'
import AppIcon from './icons/AppIcons.vue'
import { moodColor, isKnownMood } from '../constants/moods'
import { relativeTime, clockTime, isToday } from '../utils/time'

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

defineEmits(['edit', 'delete', 'click-tag'])

const isMood = computed(() => props.card.type === 'mood')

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
    :class="{ compact }"
    :style="{ animationDelay: `${Math.min(index, 12) * 45}ms` }"
  >
    <span class="stripe" :style="{ background: stripeColor }"></span>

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

      <p class="card-content">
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
  transform: translateY(-2px);
  box-shadow: var(--shadow-md);
  border-color: var(--line-strong);
}

.note-card.compact {
  padding: 12px 14px 10px 22px;
}

/* 左缘色条: 类型的呼吸 */
.stripe {
  position: absolute;
  left: 10px;
  top: 18px;
  bottom: 16px;
  width: 4px;
  border-radius: 4px;
  opacity: 0.85;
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
  white-space: pre-wrap;
  word-break: break-word;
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
  display: -webkit-box;
  -webkit-line-clamp: 4;
  -webkit-box-orient: vertical;
  overflow: hidden;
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

<script setup>
/**
 * 快速录入器: 心情卡/知识卡切换 + 情绪色板 + 标签速记。
 * 心情卡不选情绪时,后端 LLM 会自动标注(M4)。
 * Ctrl/⌘ + Enter 提交。
 */
import { computed, nextTick, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import AppIcon from './icons/AppIcons.vue'
import { MOODS } from '../constants/moods'
import { createCard } from '../api/cards'
import { appState, notifyCardChanged } from '../store/appState'

const emit = defineEmits(['created'])

const type = ref('mood')
const content = ref('')
const mood = ref('')
const tagInput = ref('')
const tags = ref([])
const submitting = ref(false)
const textarea = ref(null)
const focused = ref(false)

const typeMeta = computed(() =>
  type.value === 'mood'
    ? { label: '心情卡', icon: 'mood', placeholder: '此刻的心情,一句话就好…' }
    : { label: '知识卡', icon: 'note', placeholder: '记下一个知识点、一段摘录…' }
)

/* 切换类型时清空情绪 */
watch(type, () => {
  if (type.value !== 'mood') mood.value = ''
})

function toggleMood(key) {
  mood.value = mood.value === key ? '' : key
}

/* 自适应高度 */
watch(content, async () => {
  await nextTick()
  const el = textarea.value
  if (!el) return
  el.style.height = 'auto'
  el.style.height = `${Math.min(el.scrollHeight, 320)}px`
})

/* 标签建议(从已有标签里筛,排除已选) */
const suggestions = computed(() => {
  const kw = tagInput.value.trim().toLowerCase()
  return appState.tags
    .filter((t) => !tags.value.includes(t.name))
    .filter((t) => (kw ? t.name.toLowerCase().includes(kw) : true))
    .slice(0, 6)
})

function addTag(name) {
  name = (name || '').trim().replace(/^#/, '')
  if (!name) return
  if (!tags.value.includes(name) && tags.value.length < 8) tags.value.push(name)
  tagInput.value = ''
}

function onTagEnter() {
  if (suggestions.value.length === 1 && tagInput.value.trim() && suggestions.value[0].name.startsWith(tagInput.value.trim())) {
    addTag(suggestions.value[0].name)
  } else {
    addTag(tagInput.value)
  }
}

function removeTag(i) {
  tags.value.splice(i, 1)
}

async function submit() {
  const text = content.value.trim()
  if (!text) {
    ElMessage.warning('写点什么再记下吧')
    textarea.value?.focus()
    return
  }
  submitting.value = true
  try {
    await createCard({
      type: type.value,
      content: text,
      mood: type.value === 'mood' ? mood.value || null : null,
      tag_names: tags.value
    })
    ElMessage.success({ message: type.value === 'mood' ? '心情已收好' : '知识已归档', duration: 1600 })
    content.value = ''
    mood.value = ''
    tags.value = []
    focused.value = false
    notifyCardChanged()
    emit('created')
  } catch (e) {
    ElMessage.error(e.message)
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <section class="composer" :class="{ focused, 'is-mood': type === 'mood' }">
    <!-- 类型切换 -->
    <div class="composer-top">
      <div class="type-switch" role="tablist">
        <button
          v-for="t in ['mood', 'note']"
          :key="t"
          class="type-btn"
          :class="{ on: type === t, note: t === 'note' }"
          @click="type = t"
        >
          <AppIcon :name="t === 'mood' ? 'mood' : 'note'" :size="14" />
          {{ t === 'mood' ? '心情卡' : '知识卡' }}
        </button>
      </div>
      <span class="date-hint mono">{{ new Date().getMonth() + 1 }}月{{ new Date().getDate() }}日</span>
    </div>

    <!-- 正文 -->
    <textarea
      ref="textarea"
      v-model="content"
      class="composer-input"
      :placeholder="typeMeta.placeholder"
      rows="3"
      maxlength="10000"
      @focus="focused = true"
      @keydown.ctrl.enter.prevent="submit"
      @keydown.meta.enter.prevent="submit"
    ></textarea>

    <!-- 情绪色板(心情卡) -->
    <div v-if="type === 'mood'" class="mood-bar">
      <button
        v-for="m in MOODS"
        :key="m.key"
        class="mood-cell"
        :class="{ on: mood === m.key }"
        :style="{ '--mc': `var(${m.cssVar})` }"
        :title="`${m.key} · ${m.desc}`"
        @click="toggleMood(m.key)"
      >
        <i class="cell-dot"></i>
        <span class="cell-label">{{ m.key }}</span>
      </button>
      <span v-if="!mood" class="mood-auto text-faint">不选则由 AI 识别情绪</span>
      <button v-else class="mood-clear" @click="mood = ''">清除</button>
    </div>

    <!-- 标签 + 提交 -->
    <div class="composer-bottom">
      <div class="tag-area">
        <span v-for="(t, i) in tags" :key="t" class="chosen-tag">
          #{{ t }}
          <button class="chosen-x" @click="removeTag(i)"><AppIcon name="close" :size="10" /></button>
        </span>
        <input
          v-model="tagInput"
          class="tag-entry"
          type="text"
          placeholder="加标签…"
          @keydown.enter.prevent="onTagEnter"
          @keydown.delete="tags.length && !tagInput && removeTag(tags.length - 1)"
        />
      </div>
      <button class="submit-btn" :disabled="submitting" @click="submit">
        <AppIcon name="send" :size="15" />
        {{ submitting ? '记下…' : '记下' }}
        <kbd class="mono">⌘↵</kbd>
      </button>
    </div>

    <!-- 标签建议: 流内展开,推开下方内容,不遮挡情绪条 -->
    <transition name="suggest">
      <div
        v-if="focused && tagInput.trim() && suggestions.length"
        class="suggest-row"
      >
        <button v-for="s in suggestions" :key="s.id" class="suggest-btn" @click="addTag(s.name)">
          #{{ s.name }} <span class="mono s-count">{{ s.count ?? '' }}</span>
        </button>
      </div>
    </transition>
  </section>
</template>

<style scoped>
.composer {
  background: var(--bg-raised);
  border: 1px solid var(--line);
  border-radius: var(--radius-lg);
  padding: 14px 16px 12px;
  box-shadow: var(--shadow-sm);
  transition: box-shadow var(--dur-mid), border-color var(--dur-mid), transform var(--dur-mid);
}

.composer.focused {
  border-color: var(--line-strong);
  box-shadow: var(--shadow-md);
}

.composer-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 10px;
}

/* —— 类型切换 —— */
.type-switch {
  display: inline-flex;
  background: var(--bg-sunken);
  border-radius: 99px;
  padding: 3px;
  gap: 2px;
}

.type-btn {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  border: none;
  font-family: var(--font-body);
  font-size: 13px;
  color: var(--ink-2);
  background: transparent;
  padding: 5px 13px;
  border-radius: 99px;
  cursor: pointer;
  transition: all var(--dur-fast);
}

.type-btn.on {
  background: var(--bg-raised);
  color: var(--primary);
  font-weight: 600;
  box-shadow: var(--shadow-sm);
}

.type-btn.note.on {
  color: var(--gold);
}

.date-hint {
  font-size: 11px;
  color: var(--ink-3);
  letter-spacing: 0.1em;
}

/* —— 正文输入 —— */
.composer-input {
  width: 100%;
  border: none;
  outline: none;
  resize: none;
  background: transparent;
  font-family: var(--font-body);
  font-size: 15.5px;
  line-height: 1.8;
  color: var(--ink);
  min-height: 76px;
}

.composer-input::placeholder {
  color: var(--ink-3);
}

/* —— 情绪色板 —— */
.mood-bar {
  display: flex;
  align-items: center;
  gap: 2px;
  flex-wrap: wrap;
  margin: 2px 0 10px;
  padding: 6px 8px;
  background: var(--bg-sunken);
  border-radius: var(--radius-md);
}

.mood-cell {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  border: none;
  background: transparent;
  cursor: pointer;
  padding: 4px 9px;
  border-radius: 99px;
  transition: background var(--dur-fast);
}

.mood-cell:hover {
  background: var(--bg-hover);
}

.cell-dot {
  width: 10px;
  height: 10px;
  border-radius: 50%;
  background: var(--mc);
  opacity: 0.75;
  transition: all var(--dur-fast) var(--ease-spring);
}

.cell-label {
  font-size: 12px;
  color: var(--ink-3);
  transition: color var(--dur-fast);
}

.mood-cell:hover .cell-label {
  color: var(--ink-2);
}

.mood-cell.on {
  background: var(--bg-raised);
  box-shadow: var(--shadow-sm);
}

.mood-cell.on .cell-dot {
  opacity: 1;
  transform: scale(1.35);
  box-shadow: 0 0 0 3px color-mix(in srgb, var(--mc) 22%, transparent);
}

.mood-cell.on .cell-label {
  color: var(--mc);
  font-weight: 600;
}

.mood-auto {
  font-size: 11.5px;
  margin-left: 6px;
}

.mood-clear {
  margin-left: auto;
  border: none;
  background: transparent;
  color: var(--ink-3);
  font-size: 11.5px;
  cursor: pointer;
  padding: 4px 8px;
  border-radius: 99px;
}

.mood-clear:hover {
  color: var(--danger);
  background: var(--danger-soft);
}

/* —— 底栏 —— */
.composer-bottom {
  display: flex;
  align-items: center;
  gap: 10px;
  border-top: 1px dashed var(--line);
  padding-top: 10px;
  position: relative;
}

.tag-area {
  flex: 1;
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
  min-height: 30px;
}

.chosen-tag {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  font-size: 12.5px;
  color: var(--primary);
  background: var(--primary-soft);
  border-radius: 99px;
  padding: 2px 4px 2px 9px;
}

.chosen-x {
  display: grid;
  place-items: center;
  width: 16px;
  height: 16px;
  border: none;
  border-radius: 50%;
  background: transparent;
  color: var(--primary);
  cursor: pointer;
  opacity: 0.6;
}

.chosen-x:hover {
  opacity: 1;
  background: color-mix(in srgb, var(--primary) 16%, transparent);
}

.tag-entry {
  border: none;
  outline: none;
  background: transparent;
  min-width: 90px;
  flex: 1;
  font-family: var(--font-body);
  font-size: 13px;
  color: var(--ink);
  padding: 2px 4px;
}

.tag-entry::placeholder {
  color: var(--ink-3);
}

.suggest-row {
  display: flex;
  gap: 6px;
  flex-wrap: wrap;
  background: var(--bg-sunken);
  border: 1px dashed var(--line);
  border-radius: var(--radius-md);
  padding: 7px 9px;
  margin-top: 9px;
}

.suggest-enter-active,
.suggest-leave-active {
  transition: all var(--dur-fast) var(--ease-out);
}

.suggest-enter-from,
.suggest-leave-to {
  opacity: 0;
  transform: translateY(-4px);
}

.suggest-btn {
  border: 1px solid var(--line);
  background: var(--bg-raised);
  border-radius: 99px;
  font-family: var(--font-body);
  font-size: 12px;
  color: var(--ink-2);
  padding: 3px 10px;
  cursor: pointer;
  transition: all var(--dur-fast);
}

.suggest-btn:hover {
  color: var(--primary);
  border-color: var(--primary);
}

.s-count {
  font-size: 10px;
  color: var(--ink-3);
  margin-left: 3px;
}

.submit-btn {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  border: none;
  border-radius: 99px;
  padding: 8px 18px;
  font-family: var(--font-body);
  font-size: 14px;
  font-weight: 600;
  letter-spacing: 0.06em;
  color: var(--primary-ink);
  background: var(--primary);
  cursor: pointer;
  box-shadow: var(--shadow-sm);
  transition: all var(--dur-fast) var(--ease-out);
}

.submit-btn:hover {
  background: var(--primary-hover);
  transform: translateY(-1px);
  box-shadow: var(--shadow-md);
}

.submit-btn:active {
  transform: translateY(0);
}

.submit-btn:disabled {
  opacity: 0.6;
  cursor: wait;
}

.submit-btn kbd {
  font-size: 10px;
  opacity: 0.65;
  border: 1px solid rgba(255, 255, 255, 0.4);
  border-radius: 4px;
  padding: 0 4px;
}
</style>

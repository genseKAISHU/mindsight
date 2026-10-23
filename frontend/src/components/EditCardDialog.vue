<script setup>
/**
 * 卡片编辑弹窗: 自绘模态(毛玻璃遮罩 + 纸面卡窗)。
 * 编辑正文 / 情绪(心情卡) / 标签,删除入口也在角落。
 */
import { reactive, ref, watch, nextTick } from 'vue'
import { ElMessage } from 'element-plus'
import AppIcon from './icons/AppIcons.vue'
import { MOODS } from '../constants/moods'
import { updateCard } from '../api/cards'

const props = defineProps({
  card: { type: Object, default: null }
})

const emit = defineEmits(['close', 'saved'])

const form = reactive({ type: 'note', content: '', mood: '', tagInput: '', tags: [] })
const saving = ref(false)
const textareaEl = ref(null)

watch(
  () => props.card,
  async (c) => {
    if (!c) return
    form.type = c.type
    form.content = c.content
    form.mood = c.mood || ''
    form.tags = [...(c.tag_names || [])]
    form.tagInput = ''
    await nextTick()
    const el = textareaEl.value
    if (el) {
      el.style.height = 'auto'
      el.style.height = `${Math.min(el.scrollHeight, 360)}px`
      el.focus()
    }
  },
  { immediate: true }
)

function addTag() {
  const name = form.tagInput.trim().replace(/^#/, '')
  if (name && !form.tags.includes(name) && form.tags.length < 8) form.tags.push(name)
  form.tagInput = ''
}

function esc(e) {
  if (e.key === 'Escape') emit('close')
}

async function save() {
  if (!form.content.trim()) {
    ElMessage.warning('内容不能为空')
    return
  }
  saving.value = true
  try {
    const { data } = await updateCard(props.card.id, {
      type: form.type,
      content: form.content.trim(),
      mood: form.type === 'mood' ? form.mood || null : null,
      tag_names: form.tags
    })
    ElMessage.success({ message: '已更新', duration: 1400 })
    emit('saved', data)
  } catch (e2) {
    ElMessage.error(e2.message)
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <teleport to="body">
    <div class="modal-mask" @click.self="emit('close')" @keydown="esc">
      <div v-if="card" class="modal-card" role="dialog" aria-modal="true">
        <header class="modal-head">
          <div class="type-switch">
            <button class="mbtn" :class="{ on: form.type === 'mood' }" @click="form.type = 'mood'">心情卡</button>
            <button class="mbtn" :class="{ on: form.type === 'note' }" @click="form.type = 'note'">知识卡</button>
          </div>
          <button class="close-btn" @click="emit('close')"><AppIcon name="close" :size="16" /></button>
        </header>

        <textarea
          ref="textareaEl"
          v-model="form.content"
          class="edit-text"
          rows="6"
          maxlength="10000"
        ></textarea>

        <div v-if="form.type === 'mood'" class="edit-mood">
          <button
            v-for="m in MOODS"
            :key="m.key"
            class="mood-pill"
            :class="{ on: form.mood === m.key }"
            :style="{ '--mc': `var(${m.cssVar})` }"
            @click="form.mood = form.mood === m.key ? '' : m.key"
          >
            <i></i>{{ m.key }}
          </button>
        </div>

        <div class="edit-tags">
          <span v-for="(t, i) in form.tags" :key="t" class="etag">
            #{{ t }}
            <button @click="form.tags.splice(i, 1)"><AppIcon name="close" :size="9" /></button>
          </span>
          <input
            v-model="form.tagInput"
            class="etag-input"
            placeholder="回车添加标签"
            @keydown.enter.prevent="addTag"
          />
        </div>

        <footer class="modal-foot">
          <span class="mono time-hint">创建于 {{ new Date(card.created_at).toLocaleString('zh-CN', { hour12: false }) }}</span>
          <button class="save-btn" :disabled="saving" @click="save">
            {{ saving ? '保存中…' : '保存' }}
          </button>
        </footer>
      </div>
    </div>
  </teleport>
</template>

<style scoped>
.modal-mask {
  position: fixed;
  inset: 0;
  z-index: 100;
  background: var(--overlay);
  backdrop-filter: blur(6px);
  display: grid;
  place-items: center;
  padding: 24px;
  animation: mask-in 200ms var(--ease-out);
}

@keyframes mask-in {
  from { opacity: 0; }
}

.modal-card {
  width: min(640px, 100%);
  background: var(--bg-raised);
  border: 1px solid var(--line);
  border-radius: var(--radius-lg);
  box-shadow: var(--shadow-lg);
  padding: 18px 20px 16px;
  animation: card-pop 260ms var(--ease-spring);
}

@keyframes card-pop {
  from {
    opacity: 0;
    transform: translateY(16px) scale(0.97);
  }
}

.modal-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 12px;
}

.type-switch {
  display: inline-flex;
  background: var(--bg-sunken);
  border-radius: 99px;
  padding: 3px;
}

.mbtn {
  border: none;
  background: transparent;
  font-family: var(--font-body);
  font-size: 12.5px;
  color: var(--ink-2);
  padding: 4px 12px;
  border-radius: 99px;
  cursor: pointer;
}

.mbtn.on {
  background: var(--bg-raised);
  color: var(--primary);
  font-weight: 600;
  box-shadow: var(--shadow-sm);
}

.close-btn {
  display: grid;
  place-items: center;
  width: 30px;
  height: 30px;
  border: none;
  border-radius: 50%;
  background: transparent;
  color: var(--ink-3);
  cursor: pointer;
  transition: all var(--dur-fast);
}

.close-btn:hover {
  background: var(--bg-hover);
  color: var(--ink);
}

.edit-text {
  width: 100%;
  border: none;
  outline: none;
  resize: none;
  background: transparent;
  font-family: var(--font-body);
  font-size: 15.5px;
  line-height: 1.85;
  color: var(--ink);
  min-height: 140px;
  border-bottom: 1px dashed var(--line);
  padding-bottom: 10px;
}

.edit-mood {
  display: flex;
  gap: 4px;
  flex-wrap: wrap;
  margin: 12px 0 4px;
}

.mood-pill {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  border: 1px solid var(--line);
  background: transparent;
  font-family: var(--font-body);
  font-size: 12px;
  color: var(--ink-2);
  padding: 3px 11px;
  border-radius: 99px;
  cursor: pointer;
  transition: all var(--dur-fast);
}

.mood-pill i {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: var(--mc);
}

.mood-pill.on {
  border-color: var(--mc);
  color: var(--mc);
  background: color-mix(in srgb, var(--mc) 10%, transparent);
  font-weight: 600;
}

.edit-tags {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 12px;
  min-height: 32px;
}

.etag {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  font-size: 12.5px;
  color: var(--primary);
  background: var(--primary-soft);
  border-radius: 99px;
  padding: 2px 4px 2px 9px;
}

.etag button {
  display: grid;
  place-items: center;
  width: 15px;
  height: 15px;
  border: none;
  border-radius: 50%;
  background: transparent;
  color: var(--primary);
  cursor: pointer;
  opacity: 0.6;
}

.etag button:hover {
  opacity: 1;
}

.etag-input {
  border: none;
  outline: none;
  background: transparent;
  font-family: var(--font-body);
  font-size: 13px;
  color: var(--ink);
  padding: 2px 4px;
  min-width: 120px;
}

.modal-foot {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-top: 14px;
  padding-top: 12px;
  border-top: 1px solid var(--line);
}

.time-hint {
  font-size: 11px;
  color: var(--ink-3);
}

.save-btn {
  border: none;
  border-radius: 99px;
  font-family: var(--font-body);
  font-size: 14px;
  font-weight: 600;
  color: var(--primary-ink);
  background: var(--primary);
  padding: 7px 26px;
  cursor: pointer;
  transition: all var(--dur-fast);
}

.save-btn:hover {
  background: var(--primary-hover);
}

.save-btn:disabled {
  opacity: 0.6;
  cursor: wait;
}
</style>

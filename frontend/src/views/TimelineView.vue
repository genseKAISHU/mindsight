<script setup>
/**
 * 时间流页(/timeline): 按日期分组的长河。
 * 支持类型/标签过滤(标签来自侧边栏跳转),无限滚动加载。
 */
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import NoteCard from '../components/NoteCard.vue'
import EditCardDialog from '../components/EditCardDialog.vue'
import EmptyState from '../components/EmptyState.vue'
import AppIcon from '../components/icons/AppIcons.vue'
import { listCards, deleteCard } from '../api/cards'
import { notifyCardChanged } from '../store/appState'
import { applyDroppedTag } from '../composables/useTagDrop'
import { friendlyDate, dayKey } from '../utils/time'

const route = useRoute()

const cards = ref([])
const total = ref(0)
const page = ref(1)
const pageSize = 30
const loading = ref(false)
const done = ref(false)

const typeFilter = ref('all')
const tagFilter = ref('')

const editing = ref(null)
const sentinel = ref(null)
let observer = null

async function load(append = false) {
  if (loading.value) return
  if (append && done.value) return
  loading.value = true
  try {
    const params = { page: page.value, page_size: pageSize }
    if (typeFilter.value !== 'all') params.type = typeFilter.value
    if (tagFilter.value) params.tag = tagFilter.value
    const { data } = await listCards(params)
    total.value = data.total
    cards.value = append ? [...cards.value, ...data.items] : data.items
    done.value = cards.value.length >= data.total
    if (!done.value) page.value += append ? 0 : 0
  } catch (e) {
    ElMessage.error(e.message)
  } finally {
    loading.value = false
  }
}

function loadMore() {
  if (done.value || loading.value) return
  page.value += 1
  load(true)
}

/* 日期分组 */
const groups = computed(() => {
  const map = new Map()
  for (const c of cards.value) {
    const key = dayKey(c.created_at)
    if (!map.has(key)) map.set(key, { key, label: friendlyDate(c.created_at), cards: [] })
    map.get(key).cards.push(c)
  }
  return [...map.values()]
})

/* 过滤变化重新加载 */
watch([typeFilter, tagFilter], () => {
  page.value = 1
  done.value = false
  cards.value = []
  load()
})

/* 侧边栏点标签跳转过来 */
watch(
  () => route.query.tag,
  (t) => {
    tagFilter.value = typeof t === 'string' ? t : ''
  },
  { immediate: true }
)

async function onDelete(card) {
  try {
    await ElMessageBox.confirm('这张卡片会被撕掉,确定吗?', '删除卡片', {
      type: 'warning',
      confirmButtonText: '撕掉',
      cancelButtonText: '留下'
    })
  } catch {
    return
  }
  try {
    await deleteCard(card.id)
    cards.value = cards.value.filter((c) => c.id !== card.id)
    total.value -= 1
    ElMessage.success({ message: '已删除', duration: 1400 })
    notifyCardChanged()
  } catch (e) {
    ElMessage.error(e.message)
  }
}

function onSaved(updated) {
  const i = cards.value.findIndex((c) => c.id === updated.id)
  if (i >= 0) cards.value[i] = updated
  editing.value = null
  notifyCardChanged()
}

function onTagDropped(card, tag) {
  applyDroppedTag(card, tag, (updated) => {
    const i = cards.value.findIndex((c) => c.id === updated.id)
    if (i >= 0) cards.value[i] = updated
  })
}

onMounted(() => {
  load()
  observer = new IntersectionObserver(
    (entries) => {
      if (entries[0].isIntersecting) loadMore()
    },
    { rootMargin: '400px' }
  )
  if (sentinel.value) observer.observe(sentinel.value)
})

onUnmounted(() => observer?.disconnect())
</script>

<template>
  <div class="page">
    <!-- 过滤栏 -->
    <header class="filter-bar">
      <h1 class="page-title">时间流</h1>
      <div class="filters">
        <div class="seg">
          <button
            v-for="opt in [
              { v: 'all', l: '全部' },
              { v: 'mood', l: '心情' },
              { v: 'note', l: '知识' }
            ]"
            :key="opt.v"
            class="seg-btn"
            :class="{ on: typeFilter === opt.v }"
            @click="typeFilter = opt.v"
          >
            {{ opt.l }}
          </button>
        </div>
        <span v-if="tagFilter" class="active-tag">
          #{{ tagFilter }}
          <button @click="tagFilter = ''" class="x"><AppIcon name="close" :size="9" /></button>
        </span>
        <span class="total mono">{{ total }} 张</span>
      </div>
    </header>

    <!-- 分组卡片 -->
    <section v-for="g in groups" :key="g.key" class="day-group">
      <div class="group-title">{{ g.label }}<span class="mono g-cnt">{{ g.cards.length }}</span></div>
      <div class="cards">
        <NoteCard
          v-for="(card, i) in g.cards"
          :key="card.id"
          :card="card"
          :index="i"
          show-full-time
          @edit="editing = $event"
          @delete="onDelete"
          @click-tag="(t) => (tagFilter = t)"
          @tag-dropped="(t) => onTagDropped(card, t)"
        />
      </div>
    </section>

    <EmptyState
      v-if="!loading && cards.length === 0"
      :title="tagFilter ? `没有带 #${tagFilter} 的卡片` : '时间之河还没有卡片'"
      :hint="tagFilter ? '换个标签试试' : '去「今日」写下第一张吧'"
    />

    <div ref="sentinel" class="sentinel">
      <span v-if="loading" class="loading-ink"><i></i><i></i><i></i></span>
      <span v-else-if="done && cards.length" class="end-note mono">— 到底啦 —</span>
    </div>

    <EditCardDialog :card="editing" @close="editing = null" @saved="onSaved" />
  </div>
</template>

<style scoped>
.filter-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
  margin-bottom: 20px;
  flex-wrap: wrap;
}

.page-title {
  margin: 0;
}

.filters {
  display: flex;
  align-items: center;
  gap: 10px;
}

.seg {
  display: inline-flex;
  background: var(--bg-sunken);
  border-radius: 99px;
  padding: 3px;
}

.seg-btn {
  border: none;
  background: transparent;
  font-family: var(--font-body);
  font-size: 13px;
  color: var(--ink-2);
  padding: 5px 14px;
  border-radius: 99px;
  cursor: pointer;
  transition: all var(--dur-fast);
}

.seg-btn.on {
  background: var(--bg-raised);
  color: var(--primary);
  font-weight: 600;
  box-shadow: var(--shadow-sm);
}

.active-tag {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  font-size: 13px;
  color: var(--primary);
  background: var(--primary-soft);
  border-radius: 99px;
  padding: 4px 6px 4px 12px;
}

.active-tag .x {
  display: grid;
  place-items: center;
  width: 18px;
  height: 18px;
  border: none;
  border-radius: 50%;
  background: transparent;
  color: var(--primary);
  cursor: pointer;
}

.total {
  font-size: 11.5px;
  color: var(--ink-3);
}

.day-group {
  margin-bottom: 6px;
}

.g-cnt {
  font-size: 11px;
  color: var(--ink-3);
}

.cards {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.sentinel {
  display: flex;
  justify-content: center;
  padding: 28px 0 10px;
  min-height: 60px;
  align-items: center;
}

/* 墨点加载动画 */
.loading-ink {
  display: inline-flex;
  gap: 6px;
}

.loading-ink i {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: var(--ink-3);
  animation: ink-bounce 1s ease-in-out infinite;
}

.loading-ink i:nth-child(2) { animation-delay: 0.15s; }
.loading-ink i:nth-child(3) { animation-delay: 0.3s; }

@keyframes ink-bounce {
  0%, 100% { transform: translateY(0); opacity: 0.5; }
  50% { transform: translateY(-6px); opacity: 1; }
}

.end-note {
  font-size: 11px;
  color: var(--ink-3);
  letter-spacing: 0.3em;
}
</style>

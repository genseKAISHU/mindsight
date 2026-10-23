<script setup>
/**
 * 今日页(/): 问候 + 快速录入 + 时间浪回顾 + 今日卡片。
 */
import { computed, onMounted, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import CardComposer from '../components/CardComposer.vue'
import NoteCard from '../components/NoteCard.vue'
import EmptyState from '../components/EmptyState.vue'
import AppIcon from '../components/icons/AppIcons.vue'
import { listCards, deleteCard } from '../api/cards'
import { getDailyReview } from '../api/review'
import { applyDroppedTag } from '../composables/useTagDrop'
import { notifyCardChanged, appState, refreshTodayCount } from '../store/appState'
import { friendlyDate, relativeTime } from '../utils/time'
import { useRoute } from 'vue-router'

const route = useRoute()

const todayCards = ref([])
const loading = ref(false)
const resurfaced = ref(null)
const reviewLoaded = ref(false)

const greeting = computed(() => {
  const h = new Date().getHours()
  if (h < 5) return '夜深了'
  if (h < 11) return '早上好'
  if (h < 14) return '午安'
  if (h < 18) return '下午好'
  if (h < 23) return '晚上好'
  return '夜深了'
})

async function loadToday() {
  loading.value = true
  try {
    const { data } = await listCards({ page: 1, page_size: 50 })
    const today = new Date().toDateString()
    todayCards.value = data.items.filter((c) => new Date(c.created_at).toDateString() === today)
  } catch (e) {
    ElMessage.error(e.message)
  } finally {
    loading.value = false
  }
}

async function loadReview() {
  try {
    const { data } = await getDailyReview()
    resurfaced.value = data.resurfaced
    reviewLoaded.value = true
  } catch {
    reviewLoaded.value = false
  }
}

async function onDelete(card) {
  try {
    await ElMessageBox.confirm('这张卡片会被撕掉,确定吗?', '删除卡片', {
      type: 'warning',
      confirmButtonText: '撕掉',
      cancelButtonText: '留下',
      confirmButtonClass: 'el-button--danger'
    })
  } catch {
    return
  }
  try {
    await deleteCard(card.id)
    ElMessage.success({ message: '已删除', duration: 1400 })
    await loadToday()
    notifyCardChanged()
  } catch (e) {
    ElMessage.error(e.message)
  }
}

function refreshAll() {
  loadToday()
  refreshTodayCount()
}

onMounted(() => {
  loadToday()
  loadReview()
})
</script>

<template>
  <div class="page">
    <!-- 问候 -->
    <header class="hello">
      <h1 class="hello-title font-display">{{ greeting }}<span class="hello-dot">。</span></h1>
      <p class="hello-date">{{ friendlyDate(new Date()) }}<template v-if="appState.todayCount"> · 今天已记 {{ appState.todayCount }} 张</template></p>
    </header>

    <!-- 录入 -->
    <CardComposer @created="refreshAll" />

    <!-- 时间浪: 一张旧卡被冲回 -->
    <section v-if="resurfaced" class="resurface">
      <div class="group-title">
        <AppIcon name="stroll" :size="15" />
        时间浪冲回的一张旧卡
        <span class="mono when">{{ relativeTime(resurfaced.created_at) }}</span>
      </div>
      <NoteCard :card="resurfaced" :compact="true" class="resurface-card" />
    </section>

    <!-- 今日卡片 -->
    <section class="today-list">
      <div class="group-title">今天的卡片<span class="mono cnt">{{ todayCards.length }}</span></div>
      <div v-if="todayCards.length" class="cards">
        <NoteCard
          v-for="(card, i) in todayCards"
          :key="card.id"
          :card="card"
          :index="i"
          @delete="onDelete"
          @click-tag="(t) => $router.push({ path: '/timeline', query: { tag: t } })"
          @tag-dropped="(t) => applyDroppedTag(card, t, (u) => Object.assign(card, u))"
        />
      </div>
      <EmptyState
        v-else-if="!loading"
        title="今天还是一张白纸"
        hint="上面的输入框里,写下第一张卡片吧"
      />
    </section>
  </div>
</template>

<style scoped>
.hello {
  margin-bottom: 20px;
}

.hello-title {
  font-size: 30px;
  font-weight: 700;
  letter-spacing: 0.06em;
  color: var(--ink);
  line-height: 1.3;
}

.hello-dot {
  color: var(--primary);
}

.hello-date {
  margin-top: 4px;
  font-size: 13px;
  color: var(--ink-3);
  letter-spacing: 0.08em;
}

.resurface {
  margin-top: 6px;
}

.when {
  font-size: 11px;
  color: var(--ink-3);
}

.resurface-card {
  background: color-mix(in srgb, var(--bg-raised) 82%, var(--gold-soft));
}

.today-list {
  margin-top: 8px;
}

.cnt {
  font-size: 11px;
  color: var(--ink-3);
}

.cards {
  display: flex;
  flex-direction: column;
  gap: 12px;
}
</style>

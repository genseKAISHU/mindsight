<script setup>
/**
 * 漫步页(/stroll): MMR 多样化的线索流。
 * 从一张随机的"起点卡"出发,沿向量近邻与共同标签游走,
 * 每张卡标注它与上一张的缘分。
 */
import { onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import NoteCard from '../components/NoteCard.vue'
import EmptyState from '../components/EmptyState.vue'
import AppIcon from '../components/icons/AppIcons.vue'
import { getStroll } from '../api/review'
import { friendlyDate, relativeTime } from '../utils/time'

const trail = ref([])
const loading = ref(false)

const REASON_TEXT = {
  start: '起点 · 随机拾起',
  vector: '语义相近',
  tag: '标签相交',
  time: '时间的回声'
}

async function walk() {
  loading.value = true
  trail.value = []
  try {
    const { data } = await getStroll(9)
    trail.value = data.trail
  } catch (e) {
    ElMessage.error(e.message)
  } finally {
    loading.value = false
  }
}

function reasonText(node) {
  if (node.reason === 'tag' && node.via_tag) return `共同标签 #${node.via_tag}`
  if (node.reason === 'time') return `时间的回声 · ${relativeTime(node.card.created_at)}`
  return REASON_TEXT[node.reason] || '偶然的相遇'
}

onMounted(walk)
</script>

<template>
  <div class="page page-wide stroll-page">
    <header class="stroll-head">
      <div>
        <h1 class="page-title">随机漫步</h1>
        <p class="stroll-sub">不预设目的地,让卡片自己带路</p>
      </div>
      <button class="rewalk" :disabled="loading" @click="walk">
        <AppIcon name="stroll" :size="15" />
        {{ loading ? '漫步中…' : '再走一条' }}
      </button>
    </header>

    <EmptyState
      v-if="!loading && trail.length === 0"
      title="路还没铺好"
      hint="先多写几张卡片,小径自然会出现"
    />

    <!-- 线索流: 中央虚线主脊 + 左右交错 -->
    <div v-if="trail.length" class="trail">
      <div
        v-for="(node, i) in trail"
        :key="node.card.id"
        class="trail-node"
        :class="i % 2 === 0 ? 'left' : 'right'"
      >
        <!-- 缘分标记(非起点) -->
        <div class="link-badge" v-if="i > 0">
          <span class="link-line"></span>
          <span class="link-text">{{ reasonText(node) }}</span>
          <span class="link-line"></span>
        </div>
        <NoteCard
          :card="node.card"
          :index="i"
          :compact="i > 0"
          :class="{ origin: i === 0 }"
          @click-tag="(t) => $router.push({ path: '/timeline', query: { tag: t } })"
        />
      </div>
    </div>
  </div>
</template>

<style scoped>
.stroll-head {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  margin-bottom: 26px;
}

.stroll-sub {
  margin-top: 6px;
  font-size: 13.5px;
  color: var(--ink-3);
  letter-spacing: 0.08em;
}

.rewalk {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  border: 1px solid var(--primary);
  background: var(--primary-soft);
  color: var(--primary);
  font-family: var(--font-body);
  font-size: 13.5px;
  font-weight: 600;
  padding: 8px 18px;
  border-radius: 99px;
  cursor: pointer;
  box-shadow: var(--shadow-sm);
  transition: all var(--dur-fast);
}

.rewalk:hover {
  background: var(--primary);
  color: var(--primary-ink);
  transform: translateY(-1px);
  box-shadow: var(--shadow-md);
}

.rewalk:disabled {
  opacity: 0.6;
  cursor: wait;
}

/* —— 主脊线索流 —— */
.trail {
  position: relative;
  padding: 0 12px;
}

.trail::before {
  content: '';
  position: absolute;
  left: 50%;
  top: 24px;
  bottom: 40px;
  border-left: 2px dashed var(--line-strong);
  transform: translateX(-1px);
  opacity: 0.65;
}

.trail-node {
  width: calc(50% - 34px);
  margin-bottom: 26px;
  position: relative;
}

.trail-node.left {
  margin-right: auto;
}

.trail-node.right {
  margin-left: auto;
}

/* 与主脊相连的节点圆点 */
.trail-node::after {
  content: '';
  position: absolute;
  top: 30px;
  width: 10px;
  height: 10px;
  border-radius: 50%;
  background: var(--bg-base);
  border: 2.5px solid var(--line-strong);
  z-index: 1;
}

.trail-node.left::after {
  right: -40px;
}

.trail-node.right::after {
  left: -40px;
}

.trail-node:first-child::after {
  border-color: var(--primary);
  box-shadow: 0 0 0 5px var(--primary-soft);
}

/* 缘分标记 */
.link-badge {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 10px;
}

.link-line {
  flex: 0 0 26px;
  height: 1px;
  background: var(--line-strong);
}

.link-text {
  font-size: 11.5px;
  letter-spacing: 0.1em;
  color: var(--ink-3);
  background: var(--bg-base);
  padding: 2px 10px;
  border: 1px dashed var(--line-strong);
  border-radius: 99px;
  white-space: nowrap;
}

/* 起点卡: 呼吸光晕 */
.origin {
  animation: breathe 3.5s ease-in-out infinite;
  border-color: var(--primary);
}

.trail-node.right .link-badge {
  justify-content: flex-start;
}

.trail-node.left .link-badge {
  justify-content: flex-end;
}

/* 窄屏: 退化为单列 */
@media (max-width: 860px) {
  .trail::before {
    left: 16px;
  }

  .trail-node,
  .trail-node.left,
  .trail-node.right {
    width: auto;
    margin-left: 44px;
    margin-right: 0;
  }

  .trail-node.left::after,
  .trail-node.right::after {
    left: -37px;
    right: auto;
  }

  .trail-node.left .link-badge {
    justify-content: flex-start;
  }
}
</style>

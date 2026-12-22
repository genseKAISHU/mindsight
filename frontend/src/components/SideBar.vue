<script setup>
import { onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { useRouter } from 'vue-router'
import AppIcon from './icons/AppIcons.vue'
import { useTheme } from '../composables/useTheme'
import { appState, refreshAppState, refreshTodayCount } from '../store/appState'

const route = useRoute()
const router = useRouter()
const { preference, resolved, setPreference } = useTheme()

const navItems = [
  { path: '/', name: 'portfolios', label: '经历档案', icon: 'timeline', match: (p) => p === '/' },
  { path: '/materials', name: 'materials', label: '学习资料', icon: 'search' },
  { path: '/today', name: 'today', label: '日常速记', icon: 'today' },
  { path: '/timeline', name: 'timeline', label: '时间流', icon: 'timeline' },
  { path: '/search', name: 'search', label: '搜索', icon: 'search' },
  { path: '/chat', name: 'chat', label: '对话', icon: 'chat' },
  { path: '/stroll', name: 'stroll', label: '漫步', icon: 'stroll' },
  { path: '/insights', name: 'insights', label: '洞察', icon: 'insights' },
  { path: '/settings', name: 'settings', label: '设置', icon: 'gear' }
]

const tagFilter = ref('')

function isActive(item) {
  return item.match ? item.match(route.path) : route.path.startsWith(item.path)
}

function goTag(tag) {
  router.push({ path: '/timeline', query: { tag: tag.name } })
}

/* 拖拽打标签: 标签行作为拖拽源 */
function onTagDragStart(e, tag) {
  e.dataTransfer.setData('application/x-mindsight-tag', tag.name)
  e.dataTransfer.effectAllowed = 'copy'
}

const visibleTags = ref([])
watch(
  () => [appState.tags, tagFilter.value],
  () => {
    const kw = tagFilter.value.trim().toLowerCase()
    visibleTags.value = kw
      ? appState.tags.filter((t) => t.name.toLowerCase().includes(kw))
      : [...appState.tags].sort((a, b) => (b.count ?? 0) - (a.count ?? 0))
  },
  { immediate: true }
)

watch(
  () => appState.version,
  () => {
    refreshTodayCount()
  }
)

onMounted(() => {
  refreshAppState()
  refreshTodayCount()
})
</script>

<template>
  <aside class="sidebar">
    <!-- 品牌 -->
    <div class="brand" @click="router.push('/')">
      <span class="brand-mark"><AppIcon name="brand" :size="22" /></span>
      <span class="brand-text">
        <span class="brand-name">心知</span>
        <span class="brand-sub mono">MindSight</span>
      </span>
    </div>

    <!-- 导航 -->
    <nav class="nav">
      <router-link
        v-for="item in navItems"
        :key="item.name"
        :to="item.path"
        class="nav-item"
        :class="{ active: isActive(item) }"
      >
        <AppIcon :name="item.icon" :size="19" class="nav-icon" />
        <span class="nav-label">{{ item.label }}</span>
        <span v-if="item.name === 'today' && appState.todayCount > 0" class="nav-badge mono">
          {{ appState.todayCount }}
        </span>
      </router-link>
    </nav>

    <!-- 标签树 -->
    <div class="tag-section">
      <div class="section-head">
        <span class="section-title"><AppIcon name="tag" :size="13" /> 标签</span>
        <span class="section-count mono">{{ appState.tags.length }}</span>
      </div>
      <div class="tag-filter-wrap">
        <input v-model="tagFilter" class="tag-filter" type="text" placeholder="筛选标签…" />
      </div>
      <div class="tag-list">
        <button
          v-for="tag in visibleTags"
          :key="tag.id"
          class="tag-row"
          draggable="true"
          :class="{ 'tag-active': route.query.tag === tag.name }"
          :title="`点击筛选 · 拖到卡片上打标签`"
          @click="goTag(tag)"
          @dragstart="onTagDragStart($event, tag)"
        >
          <span class="tag-hash">#</span>
          <span class="tag-name">{{ tag.name }}</span>
          <span class="tag-count mono">{{ tag.count ?? '·' }}</span>
        </button>
        <p v-if="appState.loaded && visibleTags.length === 0" class="tag-empty text-faint">
          {{ tagFilter ? '没有匹配的标签' : '还没有标签,写卡片时加上一个吧' }}
        </p>
        <p v-if="appState.loaded && visibleTags.length" class="tag-tip text-faint">
          ✧ 标签可拖到卡片上
        </p>
      </div>
    </div>

    <!-- 底部: 主题三态 -->
    <div class="side-foot">
      <div class="theme-switch" role="group" aria-label="主题切换">
        <button
          class="theme-btn"
          :class="{ on: preference === 'light' }"
          title="纸墨 · 浅色"
          @click="setPreference('light')"
        >
          <AppIcon name="sun" :size="15" />
        </button>
        <button
          class="theme-btn"
          :class="{ on: preference === 'auto' }"
          title="跟随系统"
          @click="setPreference('auto')"
        >
          <span class="auto-dot" :class="resolved"></span>
        </button>
        <button
          class="theme-btn"
          :class="{ on: preference === 'dark' }"
          title="暗夜 · 深色"
          @click="setPreference('dark')"
        >
          <AppIcon name="moon" :size="15" />
        </button>
      </div>
      <span class="foot-note mono">{{ resolved === 'dark' ? 'NIGHT' : 'DAY' }}</span>
    </div>
  </aside>
</template>

<style scoped>
.sidebar {
  width: var(--sidebar-w);
  flex-shrink: 0;
  height: 100vh;
  position: sticky;
  top: 0;
  display: flex;
  flex-direction: column;
  background: var(--bg-sunken);
  border-right: 1px solid var(--line);
  padding: 20px 14px 16px;
  transition: background-color var(--dur-mid) var(--ease-out), border-color var(--dur-mid);
}

/* —— 品牌 —— */
.brand {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 4px 8px 16px;
  cursor: pointer;
  user-select: none;
}

.brand-mark {
  display: grid;
  place-items: center;
  width: 38px;
  height: 38px;
  border-radius: 11px;
  color: var(--primary);
  background: var(--bg-raised);
  border: 1px solid var(--line);
  box-shadow: var(--shadow-sm);
  transition: transform var(--dur-mid) var(--ease-spring);
}

.brand:hover .brand-mark {
  transform: rotate(-4deg) scale(1.04);
}

.brand-text {
  display: flex;
  flex-direction: column;
  line-height: 1.15;
}

.brand-name {
  font-family: var(--font-display);
  font-size: 21px;
  font-weight: 700;
  letter-spacing: 0.14em;
  color: var(--ink);
}

.brand-sub {
  font-size: 10px;
  letter-spacing: 0.22em;
  color: var(--ink-3);
  text-transform: uppercase;
}

/* —— 导航 —— */
.nav {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.nav-item {
  display: flex;
  align-items: center;
  gap: 11px;
  padding: 9px 12px;
  border-radius: var(--radius-md);
  color: var(--ink-2);
  font-size: 14.5px;
  letter-spacing: 0.04em;
  position: relative;
  transition: background var(--dur-fast), color var(--dur-fast);
}

.nav-item:hover {
  background: var(--bg-hover);
  color: var(--ink);
}

.nav-item.active {
  background: var(--bg-raised);
  color: var(--primary);
  font-weight: 600;
  box-shadow: var(--shadow-sm);
}

.nav-item.active::before {
  content: '';
  position: absolute;
  left: -14px;
  top: 22%;
  height: 56%;
  width: 3px;
  border-radius: 3px;
  background: var(--primary);
}

.nav-icon {
  flex-shrink: 0;
}

.nav-badge {
  margin-left: auto;
  font-size: 11px;
  padding: 1px 7px;
  border-radius: 99px;
  background: var(--primary-soft);
  color: var(--primary);
}

/* —— 标签区 —— */
.tag-section {
  margin-top: 18px;
  flex: 1;
  display: flex;
  flex-direction: column;
  min-height: 0;
}

.section-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0 10px 8px;
}

.section-title {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  font-size: 12px;
  letter-spacing: 0.12em;
  color: var(--ink-3);
}

.section-count {
  font-size: 11px;
  color: var(--ink-3);
}

.tag-filter-wrap {
  padding: 0 6px 8px;
}

.tag-filter {
  width: 100%;
  border: none;
  outline: none;
  background: transparent;
  font-family: var(--font-body);
  font-size: 13px;
  color: var(--ink);
  padding: 5px 8px;
  border-radius: var(--radius-sm);
  border-bottom: 1px dashed var(--line-strong);
  transition: border-color var(--dur-fast);
}

.tag-filter:focus {
  border-bottom-color: var(--primary);
}

.tag-filter::placeholder {
  color: var(--ink-3);
}

.tag-list {
  flex: 1;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  gap: 1px;
  padding: 0 4px 8px;
}

.tag-row {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 6px 10px;
  border: none;
  background: transparent;
  border-radius: var(--radius-sm);
  font-family: var(--font-body);
  font-size: 13.5px;
  color: var(--ink-2);
  cursor: grab;
  text-align: left;
  transition: background var(--dur-fast), color var(--dur-fast), transform var(--dur-fast) var(--ease-out);
}

.tag-row:hover {
  background: var(--bg-hover);
  color: var(--ink);
  transform: translateX(3px);
}

.tag-row:active {
  cursor: grabbing;
}

.tag-tip {
  font-size: 11px;
  padding: 10px 10px 4px;
  letter-spacing: 0.06em;
  opacity: 0.8;
}

.tag-active {
  background: var(--primary-soft);
  color: var(--primary);
}

.tag-hash {
  color: var(--ink-3);
  font-size: 12px;
}

.tag-active .tag-hash {
  color: var(--primary);
}

.tag-name {
  flex: 1;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.tag-count {
  font-size: 11px;
  color: var(--ink-3);
}

.tag-empty {
  font-size: 12.5px;
  padding: 8px 10px;
  line-height: 1.6;
}

/* —— 底部 —— */
.side-foot {
  border-top: 1px solid var(--line);
  padding-top: 12px;
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.theme-switch {
  display: flex;
  gap: 3px;
  background: var(--bg-hover);
  padding: 3px;
  border-radius: 99px;
}

.theme-btn {
  display: grid;
  place-items: center;
  width: 30px;
  height: 26px;
  border: none;
  border-radius: 99px;
  background: transparent;
  color: var(--ink-3);
  cursor: pointer;
  transition: all var(--dur-fast);
}

.theme-btn:hover {
  color: var(--ink);
}

.theme-btn.on {
  background: var(--bg-raised);
  color: var(--primary);
  box-shadow: var(--shadow-sm);
}

.auto-dot {
  width: 13px;
  height: 13px;
  border-radius: 50%;
  border: 1.7px solid currentColor;
  position: relative;
  overflow: hidden;
}

.auto-dot::after {
  content: '';
  position: absolute;
  inset: -1px;
  left: 55%;
  background: currentColor;
  opacity: 0;
  transition: opacity var(--dur-fast);
}

.auto-dot.dark::after {
  opacity: 0.9;
}

.foot-note {
  font-size: 10px;
  letter-spacing: 0.3em;
  color: var(--ink-3);
}
</style>

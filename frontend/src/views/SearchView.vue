<script setup>
/**
 * 搜索页(/search): 全文检索(MySQL ngram) + 标签过滤。
 * 大搜索框居中,输入即搜(防抖),结果高亮关键词。
 */
import { ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { ElMessage } from 'element-plus'
import NoteCard from '../components/NoteCard.vue'
import EmptyState from '../components/EmptyState.vue'
import { searchCards } from '../api/search'
import { appState } from '../store/appState'

const route = useRoute()

const q = ref('')
const tag = ref('')
const results = ref([])
const total = ref(0)
const searching = ref(false)
const searched = ref(false)
const inputEl = ref(null)

let timer = null

async function run() {
  const kw = q.value.trim()
  if (!kw && !tag.value) {
    searched.value = false
    results.value = []
    return
  }
  searching.value = true
  try {
    const { data } = await searchCards({ q: kw, tag: tag.value || undefined, page: 1, page_size: 50 })
    results.value = data.items
    total.value = data.total
    searched.value = true
  } catch (e) {
    ElMessage.error(e.message)
  } finally {
    searching.value = false
  }
}

watch(q, () => {
  clearTimeout(timer)
  timer = setTimeout(run, 320)
})

watch(
  () => route.query,
  (r) => {
    if (typeof r.q === 'string' && r.q) {
      q.value = r.q
      run()
    }
    if (typeof r.tag === 'string' && r.tag) {
      tag.value = r.tag
      run()
    }
  },
  { immediate: true }
)

watch(tag, () => run())

/** 热门标签(前 10) */
import { computed } from 'vue'
const hotTags = computed(() => [...appState.tags].sort((a, b) => (b.count ?? 0) - (a.count ?? 0)).slice(0, 10))
</script>

<template>
  <div class="page">
    <!-- 搜索主体 -->
    <header class="search-hero" :class="{ shrink: searched }">
      <h1 class="hero-title font-display">在字里行间<span class="accent">寻找</span></h1>
      <div class="search-box" :class="{ focus: false }">
        <svg class="s-icon" width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round">
          <circle cx="10.5" cy="10.5" r="6" /><path d="M15.2 15.2L20 20" />
        </svg>
        <input
          ref="inputEl"
          v-model="q"
          class="s-input"
          type="text"
          placeholder="搜索你的卡片…"
          @keydown.enter.prevent="run"
        />
        <button v-if="q" class="s-clear" @click="q = ''; inputEl?.focus()">
          <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"><path d="M6 6l12 12M18 6L6 18" /></svg>
        </button>
      </div>

      <!-- 热门标签 -->
      <div class="hot-tags" v-if="!searched">
        <button
          v-for="t in hotTags"
          :key="t.id"
          class="hot-tag"
          @click=";[(q = ''), (tag = t.name)]"
        >
          #{{ t.name }} <span class="mono">{{ t.count }}</span>
        </button>
      </div>
      <div class="tag-line" v-else>
        <button class="hot-tag" :class="{ on: !tag }" @click="tag = ''">全部</button>
        <button
          v-for="t in hotTags"
          :key="t.id"
          class="hot-tag"
          :class="{ on: tag === t.name }"
          @click="tag = t.name"
        >
          #{{ t.name }}
        </button>
      </div>
    </header>

    <!-- 结果 -->
    <p v-if="searched" class="result-meta">
      「{{ q || '#' + tag }}」共 <b class="mono">{{ total }}</b> 张
      <span v-if="total > 50" class="text-faint">(显示前 50)</span>
    </p>

    <div v-if="results.length" class="cards">
      <NoteCard
        v-for="(card, i) in results"
        :key="card.id"
        :card="card"
        :index="i"
        :highlight="q"
        show-full-time
        @click-tag="(t) => (tag = t)"
      />
    </div>

    <EmptyState
      v-else-if="searched && !searching"
      title="没有找到相关卡片"
      hint="换个词试试,或者先去记一张?"
    />

    <div v-else-if="!searched && !searching" class="idle-art">
      <EmptyState title="每张卡片都记得" hint="输入关键词,或点上面的标签开始" />
    </div>
  </div>
</template>

<style scoped>
.search-hero {
  text-align: center;
  padding: 44px 0 8px;
  transition: padding var(--dur-mid) var(--ease-out);
}

.search-hero.shrink {
  padding: 12px 0 4px;
}

.hero-title {
  font-size: 27px;
  font-weight: 700;
  letter-spacing: 0.12em;
  color: var(--ink);
  margin-bottom: 22px;
}

.search-hero.shrink .hero-title {
  font-size: 19px;
  margin-bottom: 14px;
}

.accent {
  color: var(--primary);
}

/* —— 搜索框 —— */
.search-box {
  max-width: 560px;
  margin: 0 auto;
  display: flex;
  align-items: center;
  gap: 10px;
  background: var(--bg-raised);
  border: 1px solid var(--line-strong);
  border-radius: 99px;
  padding: 12px 20px;
  box-shadow: var(--shadow-sm);
  transition: all var(--dur-mid) var(--ease-out);
}

.search-box:focus-within {
  border-color: var(--primary);
  box-shadow: 0 0 0 4px var(--primary-soft), var(--shadow-md);
}

.s-icon {
  color: var(--ink-3);
  flex-shrink: 0;
}

.s-input {
  flex: 1;
  border: none;
  outline: none;
  background: transparent;
  font-family: var(--font-body);
  font-size: 16px;
  color: var(--ink);
}

.s-input::placeholder {
  color: var(--ink-3);
}

.s-clear {
  display: grid;
  place-items: center;
  width: 24px;
  height: 24px;
  border: none;
  border-radius: 50%;
  background: var(--bg-sunken);
  color: var(--ink-3);
  cursor: pointer;
}

.s-clear:hover {
  color: var(--ink);
}

/* —— 标签行 —— */
.hot-tags,
.tag-line {
  display: flex;
  justify-content: center;
  flex-wrap: wrap;
  gap: 7px;
  margin-top: 18px;
}

.hot-tag {
  border: 1px solid var(--line);
  background: var(--bg-raised);
  font-family: var(--font-body);
  font-size: 12.5px;
  color: var(--ink-2);
  border-radius: 99px;
  padding: 3px 12px;
  cursor: pointer;
  transition: all var(--dur-fast);
}

.hot-tag:hover {
  color: var(--primary);
  border-color: var(--primary);
}

.hot-tag.on {
  background: var(--primary);
  border-color: var(--primary);
  color: var(--primary-ink);
}

.hot-tag .mono {
  font-size: 10px;
  color: var(--ink-3);
}

.result-meta {
  text-align: center;
  font-size: 13px;
  color: var(--ink-2);
  margin: 26px 0 16px;
}

.result-meta b {
  color: var(--primary);
  font-size: 15px;
}

.cards {
  display: flex;
  flex-direction: column;
  gap: 12px;
}
</style>

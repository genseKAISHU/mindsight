<script setup>
import { computed, onMounted, ref } from 'vue'
import http from '../api/http'

const archives = ref([])
const selected = ref('')
const search = ref('')
const entries = ref([])
const loading = ref(true)
const error = ref('')
const failed = ref([])
const visible = computed(() => {
  const term = search.value.trim().toLowerCase()
  return entries.value.filter(item => (!selected.value || item.portfolioId === Number(selected.value))
    && (!term || [item.title, item.location, item.content, item.portfolioTitle].some(value => value?.toLowerCase().includes(term))))
})
async function load() {
  loading.value = true
  error.value = ''
  failed.value = []
  try {
    archives.value = (await http.get('/portfolios')).data
    const results = await Promise.allSettled(archives.value.map(item => http.get('/portfolios/' + item.id)))
    entries.value = results.flatMap((result, index) => {
      if (result.status === 'rejected') {
        failed.value.push(archives.value[index].title)
        return []
      }
      const archive = result.value.data
      return archive.entries.map(entry => ({ ...entry, portfolioId: archive.id, portfolioTitle: archive.title }))
    })
  } catch (e) {
    error.value = e.message
  } finally {
    loading.value = false
  }
}
onMounted(load)
</script>

<template>
  <main class="page materials">
    <header class="page-head">
      <div><h1 class="page-title">学习资料</h1><p>从课程、项目和竞赛中找回笔记与材料</p></div>
      <router-link class="new-link" :to="{ path: '/', query: { create: 'course' } }">新建课程</router-link>
    </header>
    <div class="filters">
      <label>查找资料<input v-model="search" type="search" placeholder="搜索标题、正文或路径"></label>
      <label>所属经历
        <el-select v-model="selected" aria-label="所属经历">
          <el-option label="全部经历" value="" />
          <el-option v-for="item in archives" :key="item.id" :label="item.title" :value="item.id" />
        </el-select>
      </label>
    </div>
    <div v-if="selected" class="course-actions">
      <router-link :to="{ path: '/', query: { portfolio: selected } }">管理这份经历</router-link>
      <router-link :to="{ path: '/chat', query: { portfolio: selected, title: archives.find(a => a.id === Number(selected))?.title } }">和资料对话 →</router-link>
    </div>
    <p role="status" class="status">
      <template v-if="loading">正在读取资料…</template>
      <template v-else-if="error">{{ error }} <button type="button" @click="load">重试</button></template>
      <template v-else>共 {{ visible.length }} 条资料</template>
    </p>
    <p v-if="failed.length" class="status">以下经历暂时无法读取：{{ failed.join('、') }} <button @click="load">重试</button></p>
    <div v-if="!loading && !error && !visible.length" class="empty">没有找到资料。可先在经历中添加笔记或材料。</div>
    <div class="list">
      <article v-for="entry in visible" :key="entry.portfolioId + '-' + entry.id">
        <div class="meta">{{ entry.portfolioTitle }} · {{ entry.kind === 'note' ? '笔记' : '材料' }}</div>
        <h2>{{ entry.title }}</h2>
        <p class="location" v-if="entry.location">{{ entry.location }}</p>
        <p class="excerpt">{{ entry.content }}</p>
        <router-link :to="{ path: '/', query: { portfolio: entry.portfolioId, source: entry.id } }">查看原文 →</router-link>
      </article>
    </div>
  </main>
</template>

<style scoped>
.page-head { justify-content:space-between; align-items:start; gap:20px; flex-wrap:wrap; }
.page-head p, .status, .meta, .location { color:var(--ink-2); font-size:13px; }
.new-link { color:var(--primary); padding:8px 0; }
.filters { display:flex; gap:16px; flex-wrap:wrap; margin:26px 0 16px; }
.course-actions { display:flex; gap:20px; margin:12px 0; color:var(--primary); }
.filters label { display:grid; gap:6px; flex:1; min-width:200px; color:var(--ink-2); font-size:13px; }
input { padding:9px 12px; border:1px solid var(--line); border-radius:var(--radius-sm); background:var(--bg-raised); color:var(--ink); font:inherit; }
.status { margin:16px 0; }
.list { display:grid; grid-template-columns:repeat(auto-fill,minmax(min(100%,300px),1fr)); gap:12px; }
article { padding:18px; border:1px solid var(--line); border-radius:var(--radius-lg); background:var(--bg-raised); box-shadow:var(--shadow-sm); }
h2 { font:600 18px var(--font-display); margin:8px 0; }
.location { overflow-wrap:anywhere; }
.excerpt { color:var(--ink-2); white-space:pre-wrap; overflow:hidden; display:-webkit-box; -webkit-line-clamp:4; -webkit-box-orient:vertical; line-height:1.7; }
article a { display:inline-block; margin-top:10px; color:var(--primary); }
.empty { padding:40px 0; color:var(--ink-2); }
</style>

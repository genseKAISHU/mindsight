<script setup>
import { computed, onMounted, onBeforeUnmount, ref } from 'vue'
import { onBeforeRouteLeave } from 'vue-router'
import http from '../api/http'

const labels = { course: '课程', competition: '竞赛', project: '项目', research: '科研', other: '其他' }
const documents = ref([])
const doc = ref(null)
const baseline = ref('')
const category = ref('')
const sourceId = ref('')
const busy = ref(false)
const notice = ref('')
const visible = computed(() => documents.value.filter(d => !category.value || d.categories.includes(category.value)))
const savedEntryIds = computed(() => new Set(baseline.value ? JSON.parse(baseline.value).entries.map(e => e.id) : []))
const dirty = computed(() => doc.value && JSON.stringify(doc.value) !== baseline.value)
const canLeave = () => !busy.value && (!dirty.value || window.confirm('放弃未保存的修改？'))
onBeforeRouteLeave(canLeave)
function beforeUnload(event) {
  if (dirty.value) event.preventDefault()
}
onMounted(() => {
  window.addEventListener('beforeunload', beforeUnload)
  run(refresh)
})
onBeforeUnmount(() => window.removeEventListener('beforeunload', beforeUnload))

async function run(action) {
  if (busy.value) return
  busy.value = true
  notice.value = ''
  try { await action() }
  catch (error) { notice.value = error.message }
  finally { busy.value = false }
}
async function refresh() {
  documents.value = (await http.get('/portfolios')).data
}
function load(value) {
  doc.value = value
  baseline.value = JSON.stringify(value)
  sourceId.value = value.entries[0]?.id || ''
}
function create() {
  if (canLeave()) {
    load({ title: '', categories: [], overview: '', entries: [], draft: '' })
    notice.value = ''
  }
}
function open(id) {
  if (canLeave()) run(async () => load((await http.get('/portfolios/' + id)).data))
}
function documentScroll(id) {
  document.getElementById(id)?.scrollIntoView({ block: 'center' })
}
function discardNewEntry(id) {
  doc.value.entries = doc.value.entries.filter(entry => entry.id !== id)
  if (sourceId.value === id) sourceId.value = doc.value.entries[0]?.id || ''
}
function add(kind) {
  const id = crypto.randomUUID()
  doc.value.entries.push({ id, kind, title: '', content: '', location: '' })
  sourceId.value = id
}
async function save() {
  const d = doc.value
  const response = d.id ? await http.put('/portfolios/' + d.id, d) : await http.post('/portfolios', d)
  const selected = sourceId.value
  load(response.data)
  if (selected) sourceId.value = selected
  await refresh()
  notice.value = '已保存'
}
async function generate(purpose) {
  if (!doc.value.id || dirty.value) await save()
  const {data} = await http.post('/portfolios/' + doc.value.id + '/draft', {
    revision: doc.value.revision, purpose, source_id: sourceId.value
  }, { timeout: 240000 })
  const label = document.getElementById(data.source_id)?.querySelector('legend')?.textContent || '来源'
  const citation = label + '《' + data.source_title + '》'
  doc.value.draft = [doc.value.draft, data.text + '\n来源：' + citation].filter(Boolean).join('\n\n')
  notice.value = '已追加候选表述，请对照原文核实后保存'
}
</script>

<template>
  <div class="workspace">
    <header><h1>经历档案</h1><button :disabled="busy" @click="create">新建经历</button></header>
    <label>浏览分类
      <select v-model="category"><option value="">全部经历</option><option v-for="(name,key) in labels" :key="key" :value="key">{{ name }}</option></select>
    </label>
    <nav aria-label="最近编辑的经历">
      <button v-for="item in visible" :key="item.id" :disabled="busy" :aria-pressed="doc?.id === item.id" @click="open(item.id)">{{ item.title }}</button>
      <p v-if="!visible.length && !busy">{{ documents.length ? '这个分类下还没有经历。' : '从一次竞赛、一个项目或一段学习经历开始建档。' }}</p>
    </nav>
    <p role="status" aria-live="polite">{{ busy ? '处理中…' : notice }}</p>
    <form v-if="doc" @submit.prevent="run(save)">
      <fieldset :disabled="busy" class="editor">
        <label>经历名称<input v-model.trim="doc.title" required maxlength="200" placeholder="例如：智能车竞赛"></label>
        <div class="categories"><label v-for="(name,key) in labels" :key="key"><input v-model="doc.categories" type="checkbox" :value="key">{{ name }}</label></div>
        <label>经历概况<textarea v-model="doc.overview" rows="3" maxlength="10000" placeholder="时间、团队、个人分工与成果"></textarea></label>
        <fieldset v-for="(entry,i) in doc.entries" :id="entry.id" :key="entry.id">
          <legend>{{ entry.kind === 'note' ? '笔记' : '材料' }} {{ i + 1 }}</legend>
          <button v-if="!savedEntryIds.has(entry.id)" type="button" @click="discardNewEntry(entry.id)">移除未保存条目</button>
          <label>标题<input v-model.trim="entry.title" required maxlength="200"></label>
          <label v-if="entry.kind === 'material'">文件路径或网址<input v-model="entry.location" maxlength="2048" placeholder="源码目录、报告路径或仓库地址"></label>
          <label>{{ entry.kind === 'note' ? '正文' : '材料说明' }}<textarea v-model.trim="entry.content" required maxlength="100000" :rows="entry.kind === 'note' ? 9 : 3"></textarea></label>
        </fieldset>
        <div class="actions"><button type="button" @click="add('note')">添加长笔记</button><button type="button" @click="add('material')">添加材料</button></div>
        <section v-if="doc.entries.length"><h2>经验与简历草稿</h2>
          <label>生成依据（取正文前 8000 字）<select v-model="sourceId"><option v-for="(e,i) in doc.entries" :key="e.id" :value="e.id">{{ i + 1 }} · {{ e.title || '待填写标题' }}</option></select></label>
          <a v-if="sourceId" :href="'#' + sourceId" @click.prevent="documentScroll(sourceId)">查看所选原文</a>
          <div class="actions"><button v-for="(name,key) in {resume:'整理简历表述',review:'归纳可复用经验'}" :key="key" type="button" @click="$event.target.form.reportValidity() && run(() => generate(key))">{{ name }}</button></div>
          <label>可编辑草稿<textarea v-model="doc.draft" rows="7" maxlength="30000"></textarea></label>
        </section>
        <button class="save" type="submit">保存档案</button>
      </fieldset>
    </form>
  </div>
</template>

<style scoped>
.workspace { max-width: 920px; margin: auto; padding: clamp(20px, 4vw, 54px); color: var(--ink); }
header, nav, .categories, .actions { display:flex; gap:12px; flex-wrap:wrap; align-items:center; }
header { justify-content:space-between; margin-bottom:24px; }
h1, h2 { font-family:var(--font-display); }
h2 { font-size:20px; }
nav, section, .actions { margin:16px 0; }
label { display:grid; gap:6px; margin:10px 0; }
.categories label { display:flex; gap:5px; align-items:center; }
button, input, select, textarea { font:inherit; color:var(--ink); background:var(--bg-raised); border:1px solid var(--line-strong); border-radius:7px; padding:8px 12px; }
textarea { resize:vertical; line-height:1.65; }
button { cursor:pointer; }
button[aria-pressed=true], .save { color:var(--primary); border-color:var(--primary); }
fieldset { min-width:0; border:1px solid var(--line); border-radius:10px; margin:16px 0; padding:12px 18px; }
fieldset.editor { padding:0; border:0; }
legend, a { color:var(--primary); }
[role=status] { color:var(--ink-2); }
</style>


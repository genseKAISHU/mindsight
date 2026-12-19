<script setup>
import EmptyState from '../components/EmptyState.vue'
import AppIcon from '../components/icons/AppIcons.vue'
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
  <div class="page archive">
    <header class="page-head">
      <h1 class="page-title">经历档案</h1>
      <button class="primary" :disabled="busy" @click="create"><AppIcon name="today" :size="16" />新建经历</button>
    </header>
    <div class="archive-filters" role="group" aria-label="浏览分类">
      <button v-for="(name,key) in {'': '全部经历', ...labels}" :key="key"
        :aria-pressed="category === key" @click="category = key">{{ name }}</button>
    </div>
    <h2 class="group-title">最近编辑<span class="mono">{{ visible.length }}</span></h2>
    <nav class="directory" aria-label="最近编辑的经历">
      <button v-for="item in visible" :key="item.id" :disabled="busy"
        :aria-pressed="doc?.id === item.id" @click="open(item.id)">
        <strong class="font-display">{{ item.title }}</strong>
        <span>{{ item.categories.map(key => labels[key]).join(' · ') || '未分类' }}</span>
      </button>
    </nav>
    <EmptyState v-if="!visible.length && !busy && !doc && !notice"
      :title="documents.length ? '这个分类下还没有经历' : '还没有经历档案'"
      :hint="documents.length ? '可以切换到其他分类查看。' : '点「新建经历」，从一个项目或一场比赛开始。'" />
    <p role="status" aria-live="polite">{{ busy ? '处理中…' : notice }}</p>
    <form v-if="doc" @submit.prevent="run(save)">
      <fieldset :disabled="busy" class="editor card-enter">
        <label class="title-field">经历名称<input v-model.trim="doc.title" required maxlength="200" placeholder="例如：智能车竞赛"></label>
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
          <label>生成依据（取正文前 8000 字）<el-select v-model="sourceId" aria-label="生成依据" :disabled="busy"><el-option v-for="(e,i) in doc.entries" :key="e.id" :value="e.id" :label="(i + 1) + ' · ' + (e.title || '待填写标题')" /></el-select></label>
          <a v-if="sourceId" :href="'#' + sourceId" @click.prevent="documentScroll(sourceId)">查看所选原文</a>
          <div class="actions"><button v-for="(name,key) in {resume:'整理简历表述',review:'归纳可复用经验'}" :key="key" type="button" @click="$event.target.form.reportValidity() && run(() => generate(key))">{{ name }}</button></div>
          <label>可编辑草稿<textarea v-model="doc.draft" rows="7" maxlength="30000"></textarea></label>
        </section>
        <button class="primary" type="submit">保存档案</button>
      </fieldset>
    </form>
  </div>
</template>

<style scoped>
.page-head { justify-content:space-between; align-items:center; flex-wrap:wrap; }
button, input, textarea { font:inherit; color:var(--ink); }
button { cursor:pointer; border:1px solid var(--line); background:var(--bg-raised);
  padding:6px 14px; border-radius:var(--radius-md); transition:background var(--dur-fast), box-shadow var(--dur-fast); }
button:hover { background:var(--bg-hover); }
button:disabled { opacity:.6; cursor:wait; }
button:focus-visible, input:focus-visible, textarea:focus-visible { outline:2px solid var(--primary); outline-offset:2px; }
.primary { display:inline-flex; align-items:center; gap:7px; border:0; background:var(--primary); color:var(--primary-ink); }
.primary:hover { background:var(--primary-hover); }
.archive-filters { display:inline-flex; flex-wrap:wrap; gap:2px; padding:3px; background:var(--bg-sunken); border-radius:var(--radius-lg); }
.archive-filters button { border:0; border-radius:99px; padding:5px 12px; font-size:13px; background:transparent; color:var(--ink-2); }
.archive-filters button[aria-pressed=true] { color:var(--primary); background:var(--bg-raised); box-shadow:var(--shadow-sm); font-weight:600; }
.group-title .mono { font-size:12px; }
.directory { display:grid; gap:10px; }
.directory button { display:flex; align-items:baseline; justify-content:space-between; flex-wrap:wrap;
  gap:8px; padding:14px 18px; text-align:left; box-shadow:var(--shadow-sm); }
.directory button[aria-pressed=true] { border-color:var(--primary); }
.directory span, [role=status] { color:var(--ink-2); font-size:13px; }
[role=status]:not(:empty) { margin:14px 0; }
.editor { margin:18px 0; padding:clamp(16px,3vw,28px); min-width:0; border:1px solid var(--line);
  border-radius:var(--radius-lg); background:var(--bg-raised); box-shadow:var(--shadow-sm); }
.editor label { display:grid; gap:6px; margin:14px 0; font-size:13px; color:var(--ink-2); }
.editor input:not([type=checkbox]), textarea { width:100%; padding:8px 10px; border:1px solid var(--line); border-radius:var(--radius-sm); background:var(--bg-base); font-size:15px; }
.editor .title-field input { border:0; border-bottom:1px solid var(--line); border-radius:0; background:transparent; padding:4px 0 10px; font:600 24px var(--font-display); }
textarea { resize:vertical; line-height:1.8; }
.categories, .actions { display:flex; flex-wrap:wrap; gap:10px; }
.categories label { display:inline-flex; align-items:center; margin:6px 0; }
.categories input { accent-color:var(--primary); }
.editor fieldset { min-width:0; padding:12px 16px; margin:16px 0; border:1px solid var(--line); border-radius:var(--radius-md); }
legend, section h2 { font-family:var(--font-display); color:var(--ink); }
section h2 { font-size:19px; }
.actions { margin:16px 0; }
</style>

<script setup>
import { computed, onBeforeUnmount, ref, shallowRef, watch } from 'vue'
import { documentFormat, evidenceKey, folderCandidates, searchFolder, sourcePath } from '../utils/folderEvidence'
import http from '../api/http'

const props = defineProps({ entries: { type: Array, required: true }, portfolioId: Number, revision: Number })
const emit = defineEmits(['add', 'discuss', 'organize'])
const files = shallowRef([])
const folder = ref('')
const query = ref('')
const question = ref('我在这段经历里具体做了什么？')
const trace = ref([])
const phase = ref('')
const result = shallowRef(null)
const working = ref(false)
const error = ref('')
const selected = ref([])
const draft = ref(null)
const consent = ref(false)
const storageError = ref('')
const storageKey = 'mindsight-organize-v1-' + props.portfolioId
if (props.portfolioId) {
  try {
    const saved = JSON.parse(localStorage.getItem(storageKey) || 'null')
    if (saved?.version === 1) {
      question.value = saved.question || question.value
      trace.value = saved.trace || []
      result.value = saved.result || null
      selected.value = saved.selected || []
      draft.value = saved.draft || null
    }
  } catch { storageError.value = '无法恢复本机暂存，请重新选择材料。' }
}
watch([question, trace, result, selected, draft], () => {
  if (!props.portfolioId) return
  try {
    localStorage.setItem(storageKey, JSON.stringify({ version: 1, question: question.value,
      trace: trace.value, result: result.value, selected: selected.value, draft: draft.value }))
    storageError.value = ''
  } catch { storageError.value = '本机暂存失败，关闭页面后任务可能丢失。' }
}, { deep: true })
let controller
const added = computed(() => new Set(props.entries.map(evidenceKey)))
function cancel() {
  controller?.abort()
  working.value = false
}
function resetSearch() {
  cancel()
  error.value = ''
  result.value = null
  trace.value = []
  phase.value = ''
}
function pick(event) {
  resetSearch()
  const selection = event.target.files
  folder.value = selection[0]?.webkitRelativePath.split('/')[0] || (selection.length ? '已选文件' : '')
  files.value = folderCandidates(selection)
  event.target.value = ''
}
async function search() {
  resetSearch()
  if (!query.value.trim()) return
  const task = new AbortController()
  controller = task
  working.value = true
  try {
    const found = await searchFolder(files.value, query.value, task.signal)
    if (!task.signal.aborted) result.value = found
  } catch {
    if (!task.signal.aborted) error.value = '查找中断，请重新选择目录后再试。'
  } finally {
    if (controller === task) working.value = false
  }
}
async function inspect() {
  if (working.value || !question.value.trim() || !consent.value) return
  resetSearch()
  const task = new AbortController()
  controller = task
  working.value = true
  try {
    const names = files.value.filter(f => sourcePath(f).length <= 2048)
    // 模型目录优先保留项目说明、应用入口和较浅层文件，手动检索仍覆盖全部候选。
    const priority = f => documentFormat(f.name) || /^(readme\b|main\.|index\.|分工|总结|复盘)/i.test(f.name) ? 0 : 1
    const catalog = names.sort((a, b) => priority(a) - priority(b)
      || sourcePath(a).split('/').length - sourcePath(b).split('/').length
      || sourcePath(a).localeCompare(sourcePath(b))).slice(0, 120)
    trace.value = [`本轮目录包含 ${catalog.length} / ${files.value.length} 个候选路径`]
    const hits = []
    const attempted = new Set()
    let unreadable = 0, scanned = 0
    for (let round = 0; round < 2; round++) {
      const remaining = catalog.filter(file => !attempted.has(sourcePath(file)))
      if (!remaining.length || (round && !hits.length)) break
      phase.value = round ? '正在根据已读片段补充选材…' : '正在按问题选择文件…'
      const { data } = await http.post('/portfolios/' + props.portfolioId + '/inspect-folder', {
        question: question.value.trim(), paths: remaining.map(sourcePath), limit: 2,
        observed: hits.map(hit => ({ path: hit.location, excerpt: hit.content }))
      }, { signal: task.signal, timeout: 180000 })
      task.signal.throwIfAborted()
      if (data.shown) trace.value.push(`本轮按输入预算实际展示 ${data.shown} / ${remaining.length} 条路径`)
      trace.value.push(`第 ${round + 1} 轮选中 ${data.files.length} 份文件`)
      for (const { number, keyword } of data.files) {
        const file = remaining[number - 1]
        if (!file) continue
        attempted.add(sourcePath(file))
        phase.value = '正在本机读取 ' + file.name
        let read = await searchFolder([file], keyword, task.signal, { bodyOnly: true, previewStart: !keyword, previewDocumentOnMiss: true })
        let reason = keyword ? '检索 ' + keyword : '查看文件开头'
        if (read.hits[0]?.previewedOnMiss) reason += '，未命中，查看首段文字'
        if (keyword && !read.total && !read.unreadable) {
          read = await searchFolder([file], '', task.signal, { previewStart: true })
          reason += '，未命中，查看开头'
        }
        unreadable += read.unreadable
        scanned += read.scanned
        hits.push(...read.hits)
        trace.value.push(read.errors[0] || sourcePath(file) + ' · ' + reason + (read.hits.length ? ' · 已读取' : ' · 无可用片段'))
        result.value = { hits: [...hits], total: hits.length, scanned, unreadable, pending: 0 }
      }
    }
    task.signal.throwIfAborted()
    result.value = { hits, total: hits.length, scanned, unreadable, pending: 0 }
  } catch (e) {
    if (!task.signal.aborted) error.value = e.message
  } finally {
    if (controller === task) working.value = false
  }
}
function add(hit) {
  emit('add', { id: crypto.randomUUID(), kind: 'material', title: hit.title,
    location: hit.location, content: hit.content })
}
function toggleHit(hit, checked) {
  if (checked) selected.value.push({ id: crypto.randomUUID(), kind: 'material', title: hit.title,
    location: hit.location, content: hit.content })
  else selected.value = selected.value.filter(item => evidenceKey(item) !== evidenceKey(hit))
}
function toggleEntry(entry, checked) {
  if (checked) selected.value.push({ ...entry })
  else selected.value = selected.value.filter(item => item.id !== entry.id)
}
async function organize() {
  if (!consent.value || !selected.value.length || working.value) return
  const task = new AbortController()
  controller = task
  working.value = true
  error.value = ''
  try {
    const sources = selected.value.map(item => ({ ...item }))
    const { data } = await http.post('/portfolios/' + props.portfolioId + '/organize', {
      revision: props.revision, question: question.value.trim(), sources
    }, { signal: task.signal, timeout: 240000 })
    if (!task.signal.aborted) draft.value = { candidate: data, sources }
  } catch (e) {
    if (!task.signal.aborted) error.value = e.response?.data?.detail || e.message
  } finally { if (controller === task) working.value = false }
}
function keepDraft() {
  emit('organize', draft.value)
}
function clearTask() {
  selected.value = []
  draft.value = null
  trace.value = []
  result.value = null
  error.value = ''
  question.value = '我在这段经历里具体做了什么？'
}
onBeforeUnmount(cancel)
</script>

<template>
  <details class="folder-evidence" :open="!!draft || !!result">
    <summary>整理学习与竞赛资料</summary>
    <p>笔记、源码和 Notebook 在浏览器中读取，PDF、Word（.docx）和 PowerPoint（.pptx）由本机服务提取文字。选中的片段可随档案保存。</p>
    <label>选择项目或比赛文件夹<input type="file" webkitdirectory multiple @change="pick"></label>
    <label>或选择文档<input type="file" multiple accept=".pdf,.docx,.pptx,.ipynb,.md,.txt,.py" @change="pick"></label>
    <label v-if="portfolioId">整理任务
      <input v-model="question" type="text" maxlength="2000" placeholder="例如：整理本次比赛的分工和待确认事项" @keydown.enter.prevent>
    </label>
    <label v-if="portfolioId" class="choice"><input v-model="consent" type="checkbox">我确认可将任务、档案概况和笔记、候选路径及读取的片段发送给当前模型服务；外部服务可能产生费用。</label>
    <template v-if="folder">
      <p>{{ folder }} · {{ files.length }} 份可检索文件（文档最多 32 MiB，源码和笔记最多 1 MiB）</p>
      <template v-if="portfolioId && files.length">
        <p>选材会把问题、已保存的经历概况、部分笔记、最多 120 个相对路径及第一轮读取的片段发给设置中的模型。文件在本机读取。</p>
        <button type="button" :disabled="working || !question.trim() || !consent" @click="inspect">让 Agent 找材料</button>
      </template>
      <p v-else-if="files.length">保存经历后，可以让 Agent 按问题选材。</p>
      <label v-if="files.length">在文件路径和正文中查找
        <input v-model="query" type="search" placeholder="例如 Modbus 或某个函数名" @input="resetSearch" @keydown.enter.prevent="search">
      </label>
      <button v-if="files.length" type="button" :disabled="working || !query.trim()" @click="search">查找片段</button>
      <button v-if="working" type="button" @click="cancel">停止查找</button>
    </template>
    <p role="status" aria-live="polite">
      <template v-if="working">{{ phase || '正在读取本地文件…' }}</template>
      <template v-else-if="result">已查 {{ result.scanned }} 份，匹配 {{ result.total }} 份。<span v-if="result.total > 20">显示前 20 份。</span>
        <span v-if="result.unreadable">{{ result.unreadable }} 份无法读取为文本。</span>
        <span v-if="result.pending">达到单次读取上限，还有 {{ result.pending }} 份未查。可改选更小的目录。</span>
      </template>
      {{ error }}
    </p>
    <details v-if="result?.errors?.length"><summary>查看未读取的文件</summary>
      <ul><li v-for="item in result.errors" :key="item">{{ item }}</li></ul>
    </details>
    <ul v-if="trace.length"><li v-for="item in trace" :key="item">{{ item }}</li></ul>
    <details v-for="hit in result?.hits" :key="hit.location">
      <summary>{{ hit.location }}</summary>
      <pre>{{ hit.content }}</pre>
      <button type="button" :disabled="added.has(evidenceKey(hit))" @click="add(hit)">
        {{ added.has(evidenceKey(hit)) ? '已在档案中' : '把这段加入材料' }}
      </button>
      <label><input type="checkbox" :checked="selected.some(item => evidenceKey(item) === evidenceKey(hit))"
        :disabled="selected.length >= 4 && !selected.some(item => evidenceKey(item) === evidenceKey(hit))"
        @change="toggleHit(hit, $event.target.checked)">用这段整理任务</label>
    </details>
    <button v-if="trace.length && result?.hits.some(hit => added.has(evidenceKey(hit)))"
      type="button" @click="$event.target.form.reportValidity() && emit('discuss', question.trim())">保存档案并带着问题进入对话</button>
    <section v-if="portfolioId">
      <h3>整理依据 · {{ selected.length }}/4</h3>
      <p>也可选择已登记的笔记或材料；个人分工应有明确记录，源码本身无法证明作者。</p>
      <label v-for="entry in entries" :key="entry.id" class="choice">
        <input type="checkbox" :checked="selected.some(item => item.id === entry.id)"
          :disabled="selected.length >= 4 && !selected.some(item => item.id === entry.id)"
          @change="toggleEntry(entry, $event.target.checked)">{{ entry.kind === 'note' ? '笔记' : '材料' }} · {{ entry.title }}
      </label>
      <ul><li v-for="(item, index) in selected" :key="item.id">[{{ index + 1 }}] {{ item.location || item.title }}
        <button type="button" @click="selected.splice(index, 1)">移除</button></li></ul>
      <button type="button" :disabled="working || !consent || !selected.length || !question.trim()" @click="organize">生成整理草稿</button>
      <button type="button" :disabled="working" @click="clearTask">清空本机任务</button>
      <p>{{ storageError }} 任务与片段暂存在此浏览器；重新打开后可继续审阅，文件需重新选择才能再次查找。</p>
      <div v-if="draft">
        <label>整理草稿（请核对事实和个人归属）<textarea v-model="draft.candidate.text" rows="8" maxlength="30000"></textarea></label>
        <details v-for="(source, i) in [draft.candidate, ...draft.candidate.additional_sources]" :key="source.source_id">
          <summary>依据 [{{ i + 1 }}] · {{ source.source_title }}</summary><pre>{{ source.excerpt }}</pre>
        </details>
        <button type="button" @click="keepDraft">加入档案待保存</button>
        <p>加入后仍需点击页面底部“保存档案”；保存时会检查档案版本。</p>
      </div>
    </section>
  </details>
</template>

<style scoped>
.folder-evidence { overflow-wrap:anywhere; }
p { color:var(--ink-2); font-size:13px; }
label { display:grid; gap:6px; margin:12px 0; }
.choice { display:flex; align-items:center; gap:8px; }
button, input { font:inherit; color:var(--ink); }
button, input[type=search] { padding:6px 12px; border:1px solid var(--line); border-radius:var(--radius-md); background:var(--bg-raised); }
button:enabled, summary { cursor:pointer; }
details details { margin:10px 0; padding:8px; border-top:1px solid var(--line); }
pre { white-space:pre-wrap; font-size:13px; }
</style>

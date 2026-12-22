<script setup>
import { computed, onBeforeUnmount, ref, shallowRef } from 'vue'
import { documentFormat, folderCandidates, searchFolder, sourcePath } from '../utils/folderEvidence'
import http from '../api/http'

const props = defineProps({ entries: { type: Array, required: true }, portfolioId: Number })
const emit = defineEmits(['add', 'discuss'])
const files = shallowRef([])
const folder = ref('')
const query = ref('')
const question = ref('我在这段经历里具体做了什么？')
const trace = ref([])
const phase = ref('')
const result = shallowRef(null)
const working = ref(false)
const error = ref('')
let controller
const added = computed(() => new Set(props.entries.map(entry => entry.location + '\n' + entry.content)))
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
  if (working.value || !question.value.trim()) return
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
    phase.value = '正在按问题选择文件…'
    const { data } = await http.post('/portfolios/' + props.portfolioId + '/inspect-folder', {
      question: question.value.trim(), paths: catalog.map(sourcePath)
    }, { signal: task.signal, timeout: 180000 })
    task.signal.throwIfAborted()
    trace.value = [`已向模型提供 ${catalog.length} / ${files.value.length} 个候选路径`]
    const hits = []
    let unreadable = 0
    for (const { number, keyword } of data.files) {
      const file = catalog[number - 1]
      phase.value = '正在本机读取 ' + file.name
      let read = await searchFolder([file], keyword, task.signal, { bodyOnly: true, previewStart: !keyword, previewDocumentOnMiss: true })
      let reason = keyword ? '检索 ' + keyword : '查看文件开头'
      if (read.hits[0]?.previewedOnMiss) reason += '，未命中，查看首段文字'
      if (keyword && !read.total && !read.unreadable) {
        read = await searchFolder([file], '', task.signal, { previewStart: true })
        reason += '，未命中，查看开头'
      }
      unreadable += read.unreadable
      hits.push(...read.hits)
      trace.value.push(read.errors[0] || sourcePath(file) + ' · ' + reason)
    }
    task.signal.throwIfAborted()
    result.value = { hits, total: hits.length, scanned: data.files.length - unreadable, unreadable, pending: 0 }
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
onBeforeUnmount(cancel)
</script>

<template>
  <details class="folder-evidence">
    <summary>从本地文件夹找材料</summary>
    <p>笔记、源码和 Notebook 在浏览器中读取，PDF、Word（.docx）和 PowerPoint（.pptx）由本机服务提取文字。选中的片段可随档案保存。</p>
    <label>选择项目或比赛文件夹<input type="file" webkitdirectory multiple @change="pick"></label>
    <label>或选择文档<input type="file" multiple accept=".pdf,.docx,.pptx,.ipynb,.md,.txt,.py" @change="pick"></label>
    <template v-if="folder">
      <p>{{ folder }} · {{ files.length }} 份可检索文件（文档最多 32 MiB，源码和笔记最多 1 MiB）</p>
      <template v-if="portfolioId && files.length">
        <label>想从这份经历里弄清什么？
          <input v-model="question" type="text" maxlength="2000" @input="resetSearch" @keydown.enter.prevent="inspect">
        </label>
        <p>选材会把问题、已保存的经历概况、部分笔记和最多 120 个相对路径发给设置中的模型。文件正文在本机读取。</p>
        <button type="button" :disabled="working || !question.trim()" @click="inspect">让 Agent 找材料</button>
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
      <button type="button" :disabled="added.has(hit.location + '\n' + hit.content)" @click="add(hit)">
        {{ added.has(hit.location + '\n' + hit.content) ? '已在档案中' : '把这段加入材料' }}
      </button>
    </details>
    <button v-if="trace.length && result?.hits.some(hit => added.has(hit.location + '\n' + hit.content))"
      type="button" @click="$event.target.form.reportValidity() && emit('discuss', question.trim())">保存档案并带着问题进入对话</button>
  </details>
</template>

<style scoped>
.folder-evidence { overflow-wrap:anywhere; }
p { color:var(--ink-2); font-size:13px; }
label { display:grid; gap:6px; margin:12px 0; }
button, input { font:inherit; color:var(--ink); }
button, input[type=search] { padding:6px 12px; border:1px solid var(--line); border-radius:var(--radius-md); background:var(--bg-raised); }
button:enabled, summary { cursor:pointer; }
details details { margin:10px 0; padding:8px; border-top:1px solid var(--line); }
pre { white-space:pre-wrap; font-size:13px; }
</style>

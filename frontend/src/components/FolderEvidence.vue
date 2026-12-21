<script setup>
import { computed, onBeforeUnmount, ref, shallowRef } from 'vue'
import { folderCandidates, searchFolder } from '../utils/folderEvidence'

const props = defineProps({ entries: { type: Array, required: true } })
const emit = defineEmits(['add'])
const files = shallowRef([])
const folder = ref('')
const query = ref('')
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
}
function pick(event) {
  resetSearch()
  const selection = event.target.files
  folder.value = selection[0]?.webkitRelativePath.split('/')[0] || ''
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
function add(hit) {
  emit('add', { id: crypto.randomUUID(), kind: 'material', title: hit.title,
    location: hit.location, content: hit.content })
}
onBeforeUnmount(cancel)
</script>

<template>
  <details class="folder-evidence">
    <summary>从本地文件夹找材料</summary>
    <p>在本机查找笔记和源码，支持 UTF-8 和 GB18030。选中的片段会加入当前草稿，保存档案后可供对话引用。</p>
    <label>选择项目或比赛文件夹<input type="file" webkitdirectory multiple @change="pick"></label>
    <template v-if="folder">
      <p>{{ folder }} · {{ files.length }} 份可检索文件（单文件最多 1 MiB，跳过依赖与构建目录）</p>
      <label v-if="files.length">在文件路径和正文中查找
        <input v-model="query" type="search" placeholder="例如 Modbus 或某个函数名" @input="resetSearch" @keydown.enter.prevent="search">
      </label>
      <button v-if="files.length" type="button" :disabled="working || !query.trim()" @click="search">查找片段</button>
      <button v-if="working" type="button" @click="cancel">停止查找</button>
    </template>
    <p role="status" aria-live="polite">
      <template v-if="working">正在读取本地文件…</template>
      <template v-else-if="result">已查 {{ result.scanned }} 份，匹配 {{ result.total }} 份。<span v-if="result.total > 20">显示前 20 份。</span>
        <span v-if="result.unreadable">{{ result.unreadable }} 份无法读取为文本。</span>
        <span v-if="result.pending">达到单次读取上限，还有 {{ result.pending }} 份未查。可改选更小的目录。</span>
      </template>
      {{ error }}
    </p>
    <details v-for="hit in result?.hits" :key="hit.location">
      <summary>{{ hit.location }}</summary>
      <pre>{{ hit.content }}</pre>
      <button type="button" :disabled="added.has(hit.location + '\n' + hit.content)" @click="add(hit)">
        {{ added.has(hit.location + '\n' + hit.content) ? '已在档案中' : '把这段加入材料' }}
      </button>
    </details>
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

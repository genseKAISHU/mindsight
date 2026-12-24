<script setup>
import { computed, onBeforeUnmount, ref, shallowRef, watch } from 'vue'
import { compareExcerpt, indexRelinkFolder, relinkRows } from '../utils/sourceRelink'

const props = defineProps({ entries: Array, revision: Number, dirty: Boolean, notice: String })
const emit = defineEmits(['confirm', 'reload'])
const index = shallowRef(null)
const selected = ref({})
const comparisons = ref({})
const comparing = ref('')
const rows = computed(() => relinkRows(props.entries, index.value || { names: new Map(), omitted: 0 }))
let activeComparison

function clearSelection() {
  activeComparison?.abort()
  selected.value = {}
  comparisons.value = {}
  comparing.value = ''
}
watch(() => props.revision, clearSelection)
onBeforeUnmount(() => activeComparison?.abort())

function pick(event) {
  clearSelection()
  const files = event.target.files
  if (files.length) index.value = indexRelinkFolder(files)
  event.target.value = ''
}

function selectExact() {
  for (const row of rows.value) {
    if (row.suggested && !selected.value[row.key]) selected.value[row.key] = row.suggested
  }
}

const pending = computed(() => rows.value.flatMap(row => {
  const candidate = row.candidates.find(item => item.key === selected.value[row.key])
  if (!candidate) return []
  return row.entries.map(entry => [entry.id, { root: candidate.root, path: candidate.path }])
}))

function confirm() {
  emit('confirm', { revision: props.revision, changes: Object.fromEntries(pending.value) })
}

async function compare(row, key) {
  const candidate = row.candidates.find(item => item.key === key)
  if (!candidate) return
  activeComparison?.abort()
  const controller = new AbortController()
  activeComparison = controller
  comparing.value = row.key
  const entry = row.entries[0]
  try {
    const result = await compareExcerpt(entry, candidate.file, controller.signal)
    if (!controller.signal.aborted) comparisons.value[row.key] = { ...result, key, old: entry.content }
  } catch {
    if (!controller.signal.aborted) comparisons.value[row.key] = { key, status: '无法读取候选原件', old: entry.content }
  } finally {
    if (activeComparison === controller) comparing.value = ''
  }
}

const labels = ['同名，需核对', '路径尾部相同，需核对', '完整相对路径匹配']
</script>

<template>
  <details v-if="rows.length" class="relink">
    <summary>重新定位原件</summary>
    <p>选择迁移后的比赛总目录或已复制的子目录。只更新你确认的材料位置，已存摘录和旧引用可以照常查看。</p>
    <label>选择迁移后的目录<input type="file" webkitdirectory multiple @change="pick"></label>
    <p v-if="dirty">当前档案有未保存的编辑，请先保存再确认新位置。</p>
    <p v-if="notice" role="status">{{ notice }}</p>
    <template v-if="index">
      <p role="status">已查看 {{ index.scanned }} 个文件路径。<span v-if="index.omitted">另有 {{ index.omitted }} 个路径未检查，可改选较小目录。</span></p>
      <div class="actions">
        <button v-if="rows.some(row => row.suggested)" type="button" @click="selectExact">选择唯一完整匹配</button>
        <button type="button" @click="emit('reload')" :disabled="dirty">重新读取档案并核对</button>
      </div>
      <ul class="rows">
        <li v-for="row in rows" :key="row.key">
          <strong>{{ row.entries[0].title }}<span v-if="row.entries.length > 1"> · {{ row.entries.length }} 条摘录</span></strong>
          <p>旧位置 · {{ row.location }}</p>
          <p v-if="row.previous">已登记位置 · {{ row.previous.root }}/{{ row.previous.path }}</p>
          <label v-if="row.candidates.length">新位置 · {{ row.candidates.length }} 个候选
            <select v-model="selected[row.key]" :aria-label="'新位置 · ' + row.entries[0].title">
              <option :value="undefined">暂不更新</option>
              <option v-for="candidate in row.candidates" :key="candidate.key" :value="candidate.key">
                {{ candidate.key }}（{{ labels[candidate.rank] }}）
              </option>
            </select>
          </label>
          <p v-else>{{ index.omitted ? '已检查路径未匹配，还有路径未查。' : '所选目录中未匹配，可以改选上一级目录。' }}</p>
          <button v-if="selected[row.key]" type="button" :disabled="comparing === row.key" @click="compare(row, selected[row.key])">对照已存摘录</button>
          <div v-if="comparisons[row.key]?.key === selected[row.key] && comparisons[row.key]" class="comparison">
            <p>{{ comparisons[row.key].status }}</p>
            <dl><dt>保存时摘录</dt><dd>{{ comparisons[row.key].old }}</dd>
              <template v-if="comparisons[row.key].current"><dt>当前文件片段</dt><dd>{{ comparisons[row.key].current }}</dd></template>
            </dl>
          </div>
        </li>
      </ul>
      <p v-if="pending.length > 500">单次最多更新 500 条材料，请分批确认。</p>
      <button type="button" :disabled="dirty || !pending.length || pending.length > 500" @click="confirm">确认更新 {{ pending.length }} 条材料位置</button>
    </template>
    <ul v-else class="rows"><li v-for="row in rows" :key="row.key">{{ row.entries[0].title }} · {{ row.location }}</li></ul>
  </details>
</template>

<style scoped>
.relink { overflow-wrap: anywhere; }
p, dt { color: var(--ink-2); font-size: 13px; }
.rows { list-style: none; padding: 0; }
.rows li { border-top: 1px solid var(--line); padding: 10px 0; }
label { display: grid; gap: 6px; margin: 8px 0; }
select, button { max-width: 100%; padding: 6px 10px; border: 1px solid var(--line); border-radius: var(--radius-md); font: inherit; color: var(--ink); background: var(--bg-raised); }
.actions { display: flex; flex-wrap: wrap; gap: 8px; }
dd { white-space: pre-wrap; max-height: 10rem; overflow: auto; margin: 5px 0 12px; font-size: 13px; }
</style>

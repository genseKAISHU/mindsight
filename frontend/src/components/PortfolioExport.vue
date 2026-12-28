<script setup>
import { ref, watch } from 'vue'
import http from '../api/http'

const props = defineProps({ doc: Object, dirty: Boolean })
const overview = ref(true)
const entryIds = ref([])
const candidateIndices = ref([])
const draft = ref(false)
const paths = ref(false)
const preview = ref('')
const notice = ref('')
const busy = ref(false)
watch([overview, entryIds, candidateIndices, draft, paths, () => props.doc.revision, () => props.dirty], () => {
  preview.value = ''
  notice.value = ''
})

async function render(download = false) {
  if (props.dirty || busy.value || (download && !preview.value)) return
  const revision = props.doc.revision
  const before = preview.value
  busy.value = true
  notice.value = ''
  try {
    const { data } = await http.post(`/portfolios/${props.doc.id}/markdown`, {
      revision, overview: overview.value, entry_ids: entryIds.value, candidate_indices: candidateIndices.value,
      draft: draft.value, paths: paths.value,
    })
    if (props.dirty || props.doc.revision !== revision) return
    if (!download) {
      preview.value = data.markdown
      return
    }
    if (before !== data.markdown) {
      preview.value = data.markdown
      notice.value = '预览内容已更新，请重新核对后再下载。'
      return
    }
    const url = URL.createObjectURL(new Blob([before], { type: 'text/markdown;charset=utf-8' }))
    const link = document.createElement('a')
    link.href = url
    const simulation = candidateIndices.value.some(i=>props.doc.candidates[i]?.answer_origin?.simulation)
    link.download = `心知-${simulation ? "模拟验收-简历草稿-" : "经历-"}${props.doc.id}-v${revision}.md`
    link.click()
    setTimeout(() => URL.revokeObjectURL(url), 1000)
    notice.value = '已交给浏览器下载。'
  } catch (error) {
    preview.value = ''
    notice.value = error.message
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <details class="export">
    <summary>导出这份经历</summary>
    <p>选择内容并核对全文。选中的草稿会带上生成时的依据摘录；正文可能包含姓名或路径。</p>
    <p v-if="dirty">请先保存档案，再预览导出。</p>
    <fieldset :disabled="dirty || busy">
      <legend>导出范围</legend>
      <label><input v-model="overview" type="checkbox">经历概况</label>
      <label v-for="entry in doc.entries" :key="entry.id">
        <input v-model="entryIds" type="checkbox" :value="entry.id">{{ entry.kind === 'note' ? '笔记' : '材料' }} · {{ entry.title }}
      </label>
      <label v-for="(candidate, index) in doc.candidates" :key="index">
        <input v-model="candidateIndices" type="checkbox" :value="index">
        {{ candidate.answer_origin?.simulation ? "模拟验收 · " : "" }}草稿 {{ index + 1 }} · {{ candidate.purpose === 'resume' ? '简历表述' : '经验归纳' }}（含依据）
      </label>
      <label v-if="doc.draft"><input v-model="draft" type="checkbox">手写草稿</label>
      <label><input v-model="paths" type="checkbox">在导出中显示登记路径</label>
      <button type="button" @click="render()">预览 Markdown</button>
      <button v-if="preview" type="button" @click="render(true)">下载这一版</button>
    </fieldset>
    <p role="status">{{ busy ? '正在生成…' : notice }}</p>
    <pre v-if="preview" tabindex="0" aria-label="Markdown 导出预览">{{ preview }}</pre>
  </details>
</template>

<style scoped>
fieldset { border: 0; padding: 0; }
label { display: flex; gap: 6px; align-items: baseline; }
button { margin: 0 8px 0 0; font: inherit; color: var(--ink); padding: 6px 12px; border: 1px solid var(--line); border-radius: var(--radius-md); background: var(--bg-raised); }
p, legend { color: var(--ink-2); font-size: 13px; }
pre { white-space: pre-wrap; overflow-wrap: anywhere; overflow: auto; max-height: 25rem; padding: 12px; background: var(--bg-base); }
</style>

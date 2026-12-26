<script setup>
import { computed, ref } from 'vue'
import { ElMessage } from 'element-plus'
import http from '../api/http'

const props = defineProps({attempt:Object, conversationId:Number, messageId:Number})
const draft = ref(props.attempt.draft)
function editable({claim, finding, status, included}) {
  return {claim, finding, status, included}
}
const rows = ref(draft.value.rows.map(editable))
const dirty = computed(() => JSON.stringify(rows.value) !== JSON.stringify(draft.value.rows.map(editable)))
const busy = ref(false)
const targets = ref([]), target = ref(null), preview = ref(''), confirm = ref(false)
const path = computed(() => '/conversations/' + props.conversationId + '/messages/' + props.messageId +
  '/attempts/' + props.attempt.id + '/review')
function snippet(r) {
  return props.attempt.sources[r.source - 1].content.split('\n').filter(line => {
    const n = Number(line.split('  ',1)[0])
    return n >= r.start && n <= r.end
  }).join('\n')
}
async function save() {
  busy.value = true
  try {
    draft.value = (await http.put(path.value, {revision:draft.value.revision, rows:rows.value})).data
    rows.value = draft.value.rows.map(editable)
    ElMessage.success('修订已保存到会话')
  } catch(e) { ElMessage.error(e.message) } finally { busy.value = false }
}
async function openPreview() {
  try {
    preview.value = (await http.get(path.value + '/preview',{params:{revision:draft.value.revision}})).data.content
    targets.value = (await http.get('/portfolios')).data
    target.value = null
    confirm.value = true
  } catch(e) { ElMessage.error(e.message) }
}
async function archive() {
  busy.value = true
  try {
    await http.post(path.value + '/archive/' + target.value, null, {params:{revision:draft.value.revision}})
    ElMessage.success('复盘笔记已收入档案')
    confirm.value = false
  } catch(e) { ElMessage.error(e.message) } finally { busy.value = false }
}
</script>
<template>
  <section class="review">
    <h3>材料对照复盘</h3>
    <article v-for="(row,i) in rows" :key="i">
      <header><label><input v-model="row.included" type="checkbox"> 收入笔记</label>
        <small>{{ JSON.stringify(row) === JSON.stringify(editable(draft.original[i])) ? 'Agent 原稿' : '人工修订' }}</small></header>
      <label>主材料说法<textarea v-model="row.claim" maxlength="1200" /></label>
      <label>核对结果<textarea v-model="row.finding" maxlength="1200" /></label>
      <select aria-label="初步判断" v-model="row.status"><option>有依据</option><option>有出入</option><option>待确认</option></select>
      <details v-for="(r,j) in draft.original[i].refs" :key="j">
        <summary>[{{ r.source }}] {{ attempt.sources[r.source-1].title }} · 第 {{ r.start }}–{{ r.end }} 行</summary>
        <pre>{{ snippet(r) }}</pre>
      </details>
      <details><summary>查看 Agent 原稿</summary><p>{{ draft.original[i].claim }}</p>
        <p>{{ draft.original[i].status }} · {{ draft.original[i].finding }}</p></details>
    </article>
    <el-button :disabled="!dirty || busy" @click="save">保存修订</el-button>
    <el-button :disabled="dirty || busy || !rows.some(r=>r.included)" @click="openPreview">预览入档</el-button>
    <el-dialog v-model="confirm" title="复盘笔记入档预览">
      <pre>{{ preview }}</pre>
      <template #footer>
        <el-select v-model="target" placeholder="选择目标经历" style="width: 180px">
          <el-option v-for="p in targets" :key="p.id" :label="p.title" :value="p.id"/>
        </el-select><el-button :disabled="!target || busy" @click="archive">确认收入档案</el-button>
      </template>
    </el-dialog>
  </section>
</template>
<style scoped>
.review {margin-block:1rem;color:var(--ink)}
article {border-block-start:1px solid var(--line);padding-block:.75rem}
header {display:flex;align-items:center;justify-content:space-between}
article>label {display:grid;gap:.25rem;margin:.5rem 0}
textarea,select {font:inherit;color:inherit;background:var(--paper);border:1px solid var(--line);border-radius:.4rem;padding:.35rem}
textarea {min-height:3rem;resize:vertical}
summary {cursor:pointer;margin:.4rem 0}
pre {white-space:pre-wrap;max-height:40vh;overflow:auto}
</style>

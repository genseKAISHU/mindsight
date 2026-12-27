<script setup>
import {computed} from 'vue'
const props=defineProps({doc:Object})
const orphan=computed(()=>{
  const known=new Set(props.doc.rows.flatMap(row=>(row.result?.findings||[]).filter(f=>f.matched).map(f=>f.path)))
  return props.doc.notebooks.filter(path=>!known.has(path))
})
function resultLabel(result) {
  if (!result) return '待查'
  const linked = result.findings.filter(f => f.matched)
  if (!linked.length) return 'Notebook 归属未确认，无可归入的结果'
  const outputs = linked.map(f => f.excerpt.split('已保存输出：')[1]?.trim() || '')
  if (outputs.some(s => /(?:acc(?:uracy)?|loss|精度|准确率|损失|预测值)[^\n]{0,32}\d/i.test(s))) return '有可核对的数值输出'
  if (outputs.some(s => /PIL\.|matplotlib\.|Figure at/.test(s))) return '图像输出，未读取图中结果'
  if (outputs.some(s => s && !s.includes('无已保存'))) return '有文本输出，需核对其含义'
  return '未找到可核对的运行结果'
}
</script>
<template>
<section class="inventory">
<p>已查 {{doc.rows.filter(r=>r.result).length}} / {{doc.rows.length}} 项</p>
<details v-for="row in doc.rows" :key="row.number+row.title">
<summary>{{row.number}}　{{row.title}} · {{resultLabel(row.result)}}</summary>
<p v-for="path in row.reports" :key="path">{{path}}</p>
<template v-if="row.result">
<pre>{{row.result.report_note}}</pre>
<p v-if="row.result.screenshot">报告提及截图，图中结果未读取。</p>
<p v-if="!row.result.findings.length">本轮未找到可核对的运行结果。</p>
<div v-for="f in row.result.findings" :key="f.path"><strong>{{f.matched?'对应 Notebook':'待归属候选'}} · {{f.path}}</strong><p>{{f.reason}}</p><pre>{{f.excerpt}}</pre></div>
</template></details>
<details><summary>待归属 Notebook · {{orphan.length}} 份</summary><p v-for="p in orphan" :key="p">{{p}}</p></details>
</section></template>
<style scoped>.inventory{overflow-wrap:anywhere}.inventory details{margin:.65rem 0}.inventory summary{cursor:pointer}.inventory pre{white-space:pre-wrap;font:inherit}</style>

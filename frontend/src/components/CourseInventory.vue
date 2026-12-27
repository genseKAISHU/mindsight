<script setup>
import {computed,ref} from 'vue'
import http from '../api/http'
const props=defineProps({doc:Object,conversationId:Number,messageId:Number})
const revision=ref(props.doc.review_revision || 0)
function blank() { return {reviewed:false,included:false,evidence:[],versions:{},contribution:''} }
const edits=ref(props.doc.rows.map((_,i)=>({...blank(),...JSON.parse(JSON.stringify(props.doc.reviews?.[i] || {}))})))
const baseline=ref(JSON.stringify(edits.value))
const dirty=computed(()=>baseline.value !== JSON.stringify(edits.value))
const preview=ref([]), courses=ref([]), target=ref(''), title=ref('')
const busy=ref(false), notice=ref(''), destination=ref(null)
const extraPaths=ref({})
let previewId
let requestId=crypto.randomUUID()
const base=computed(()=>`/course-inventories/${props.conversationId}/${props.messageId}/review`)
function paths(row,i) {
  return [...new Set([...(row.result?.findings||[]).map(f=>f.path), ...Object.keys(edits.value[i].versions), ...(extraPaths.value[i] || [])])]
}
function version(i,path,value) {
  if(value) edits.value[i].versions[path]=value
  else delete edits.value[i].versions[path]
}
async function action(fn) {
  if(busy.value) return
  busy.value=true; notice.value=''
  try { await fn() } catch(e) { notice.value=e.message } finally { busy.value=false }
}
async function save() {
  if(!dirty.value) return
  const rows=Object.fromEntries(edits.value.map((r,i)=>[i,r]))
  revision.value=(await http.put(base.value,{revision:revision.value,rows})).data.revision
  baseline.value=JSON.stringify(edits.value)
  preview.value=[]
}
function openPreview() { return action(async()=>{
  await save()
  courses.value=(await http.get('/portfolios')).data.filter(p=>p.categories.includes('course'))
  const {data}=await http.get(base.value+'/preview',{params:{revision:revision.value}})
  preview.value=data.entries
  previewId=data.preview_id
  requestId=crypto.randomUUID()
}) }
function archive() { return action(async()=>{
  const {data}=await http.post(base.value+'/archive',{revision:revision.value,portfolio_id:target.value==='new'?null:Number(target.value),
    title:title.value,request_id:requestId,preview_id:previewId})
  destination.value=data.portfolio_id
  target.value=String(data.portfolio_id)
  if(!courses.value.some(c=>c.id===data.portfolio_id)) courses.value.push({id:data.portfolio_id,title:title.value})
  notice.value=data.added ? `已新增 ${data.added} 条实验笔记` : '这些笔记已入档，未重复添加'
}) }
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
<fieldset :disabled="busy" class="editor"><details v-for="(row,i) in doc.rows" :key="row.number+row.title">
<summary>{{row.number}}　{{row.title}} · {{resultLabel(row.result)}}</summary>
<p v-for="path in row.reports" :key="path">{{path}}</p>
<template v-if="row.result">
<pre>{{row.result.report_note}}</pre>
<p v-if="row.result.screenshot">报告提及截图，图中结果未读取。</p>
<p v-if="!row.result.findings.length">本轮未找到可核对的运行结果。</p>
<div v-for="f in row.result.findings" :key="f.path"><strong>{{f.matched?'对应 Notebook':'待归属候选'}} · {{f.path}}</strong><p>{{f.reason}}</p><pre>{{f.excerpt}}</pre></div>
</template>
<label><input type="checkbox" v-model="edits[i].reviewed"> 已核对（可以保留疑问）</label>
<label><input type="checkbox" v-model="edits[i].included"> 选入课程档案</label>
<div v-for="path in paths(row,i)" :key="path" class="file-review"><span>{{path}}</span>
<select aria-label="本人核对版本" :value="edits[i].versions[path] || ''" @change="version(i,path,$event.target.value)">
<option value="">未确认版本</option><option>提交版</option><option>参考版</option><option>记不清</option></select>
<label v-if="row.result?.findings.some(f=>f.path===path)"><input type="checkbox" :value="path" v-model="edits[i].evidence"> 附上这份摘录</label>
<span v-else>当时未读取结果</span></div>
<label>其他已登记文件 <select @change="extraPaths[i]=[...(extraPaths[i]||[]),$event.target.value];$event.target.value=''"><option value="">选择路径</option>
<option v-for="p in doc.notebooks.filter(p=>!paths(row,i).includes(p))" :key="p">{{p}}</option></select></label>
<label>本人分工（选填）<textarea v-model="edits[i].contribution" maxlength="1500"/></label>
</details></fieldset>
<button type="button" :disabled="busy||!dirty" @click="action(async()=>{await save();notice='核对已保存'})">保存核对</button>
<button type="button" :disabled="busy||!edits.some(r=>r.included)" @click="openPreview">预览所选实验</button>
<section v-if="preview.length && !dirty" class="archive-preview">
<h3>入档预览 · {{preview.length}} 条笔记</h3>
<details v-for="p in preview" :key="p.id"><summary>{{p.title}}</summary><pre>{{p.content}}</pre></details>
<label>课程档案 <select v-model="target"><option value="">选择课程</option><option v-for="c in courses" :value="String(c.id)" :key="c.id">{{c.title}}</option><option value="new">新建课程档案</option></select></label>
<input v-if="target==='new'" v-model="title" maxlength="200" placeholder="课程名称">
<button :disabled="busy||!target||(target==='new'&&!title.trim())" @click="archive">确认收入课程档案</button>
</section><p role="status">{{notice}} <router-link v-if="destination" :to="{path:'/',query:{portfolio:destination}}">打开课程档案</router-link></p>

<details><summary>待归属 Notebook · {{orphan.length}} 份</summary><p v-for="p in orphan" :key="p">{{p}}</p></details>
</section></template>
<style scoped>.inventory{overflow-wrap:anywhere}.inventory details{margin:.65rem 0}.inventory summary{cursor:pointer}.inventory pre{white-space:pre-wrap;font:inherit}.editor{border:0;padding:0;margin:0;min-width:0}.editor label,.file-review{display:block;margin:.55rem 0}.editor select,.archive-preview select{max-width:100%}.file-review span{display:block}.inventory button{margin:.4rem .5rem .4rem 0}.editor textarea{display:block;width:100%}</style>

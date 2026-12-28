<script setup>
import {ref,computed} from 'vue'
import http from '../api/http'
const props=defineProps({cid:Number,mid:Number})
const data=ref(null), index=ref(0), original=ref(''), wording=ref(''), checked=ref(false)
const busy=ref(false), status=ref(''), saved=ref(null), quoteBox=ref(null)
const choice=computed(()=>data.value?.choices[index.value])
const endpoint=computed(()=>`/conversations/${props.cid}/messages/${props.mid}/resume-selections`)
function select(text) {
  original.value=text
  wording.value=text
  checked.value=false
  saved.value=null
  status.value=''
}
async function open() {
  busy.value=true
  try {
    const result=(await http.get(endpoint.value)).data
    if(!result.choices.length) throw Error('此回答没有带完整依据的简历句')
    data.value=result
    select(choice.value.quote)
  } catch(e) {status.value=e.message} finally {busy.value=false}
}
function trimSelection() {
  const field=quoteBox.value
  const part=field.value.slice(field.selectionStart,field.selectionEnd)
  if(part.trim()) select(part)
}
async function save() {
  busy.value=true
  try {
    saved.value=(await http.post(endpoint.value,{option:index.value,original:original.value,text:wording.value,reviewed:checked.value})).data
    status.value=saved.value.created?'草稿已保存':'该草稿已保存过'
  } catch(e){status.value=e.message} finally {busy.value=false}
}
</script>
<template>
<section class="answer-draft">
<button v-if="!data" type="button" :disabled="busy" @click="open">选为简历草稿</button>
<fieldset v-else :disabled="busy">
<legend>{{choice.simulation?'模拟验收 · ':''}}简历草稿</legend>
<select v-if="data.choices.length>1" v-model="index" @change="select(choice.quote)"><option v-for="(c,i) in data.choices" :key="i" :value="i">{{c.source_title}}</option></select>
<label>回答原句<textarea ref="quoteBox" :value="choice.quote" readonly /></label>
<button type="button" @click="trimSelection">使用原句中的选区</button>
<p>本次选中　<mark>{{original}}</mark></p>
<p>{{choice.source_title}} · 当轮依据</p>
<dl><template v-for="p in choice.evidence" :key="p.label"><dt>{{p.label}} · 第 {{p.line}} 行</dt><dd>{{p.value}}</dd></template></dl>
<label>我的表述<textarea v-model="wording" maxlength="3000" @input="checked=false;saved=null;status=''" /></label>
<label><input type="checkbox" v-model="checked"> 我已核对改写中的职责、版本和数字</label>
<p>保存到 {{data.title}}</p>
<button type="button" :disabled="!checked || !wording.trim()" @click="save">保存简历草稿</button>
<router-link v-if="saved" :to="{path:'/',query:{portfolio:saved.portfolio_id}}">到来源档案预览和导出</router-link>
</fieldset><p role="status">{{status}}</p></section>
</template>
<style scoped>.answer-draft{margin:1rem 0;overflow-wrap:anywhere}.answer-draft fieldset{min-width:0;border:1px solid var(--line);border-radius:.5rem;padding:1rem}.answer-draft textarea{display:block;width:100%;min-height:4rem;font:inherit}.answer-draft dt{font-weight:600}.answer-draft dd{margin:0 0 .6rem}.answer-draft a{margin-left:.6rem}</style>

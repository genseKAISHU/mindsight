<script setup>
import { computed } from 'vue'
const props = defineProps({run: {type: Object, required: true}})
const steps = computed(() => props.run.steps.filter(s => s.evidence_id && s.evidence_rows?.length))
function jump(eid, key) {
  const row = document.getElementById(props.run.id + '-' + eid + '-' + key)
  if (!row) return
  row.closest('.run-trace').open = true
  row.focus({preventScroll: true})
  row.scrollIntoView({block: 'center'})
}
</script>
<template>
  <div class="tool-sources">
    <template v-for="(ref, index) in run.references" :key="index">
      <details v-if="ref.reason"><summary>出处 {{ index + 1 }} 无法核对 · {{ ref.reason }}</summary>
        <code>{{ ref.marker }}</code>
      </details>
      <button v-else type="button" @click="jump(ref.evidence_id, ref.key)">出处 {{ index + 1 }} · {{ ref.label }}</button>
    </template>
    <small v-if="!run.references?.length">回答未提供可核对的工具出处</small>
    <details v-if="steps.length"><summary>自行核对本轮工具返回</summary>
      <div v-for="s in steps" :key="s.evidence_id">
        <small>{{ s.service || '本机日历' }} / {{ s.tool || s.name }}</small>
        <button v-for="r in s.evidence_rows" :key="r.key" type="button" @click="jump(s.evidence_id, r.key)">{{ r.label }} · {{ r.key }}</button>
      </div>
    </details>
  </div>
</template>
<style scoped>
.tool-sources { color: var(--ink-2); font-size: .82rem; }
small { display: block; }
button { color: var(--primary); background: transparent; border: 1px solid var(--line); border-radius: var(--radius-sm); padding: .2rem .45rem; margin: .15rem; cursor: pointer; }
summary { cursor: pointer; margin: .35rem 0; }
</style>

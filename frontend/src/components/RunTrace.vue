<script setup>
import { computed } from 'vue'

const props = defineProps({ run: { type: Object, required: true }, number: Number })
const calls = computed(() => props.run.steps.filter(s => ['model', 'embedding'].includes(s.kind)))
const models = computed(() => [...new Set(calls.value.map(s => s.name))].join('、'))
const labels = { model: '对话模型', embedding: '向量模型', tool: '工具', event: '流程' }
const status = { ok: '完成', partial: '阶段记录', failed: '失败', blocked: '已拦截', interrupted: '中断', running: '进行中' }
function duration(ms) {
  if (ms == null) return '耗时未采集'
  return ms >= 1000 ? (ms / 1000).toFixed(2) + ' 秒' : ms + ' ms'
}
function total(key) {
  const relevant = calls.value.filter(s => key === 'input_tokens' || s.kind === 'model')
  if (!relevant.length) return '不适用'
  if (relevant.some(s => s[key] == null)) return '未完整返回'
  return relevant.reduce((n, s) => n + s[key], 0)
}
</script>

<template>
  <details class="run-trace">
    <summary>运行明细 {{ number }} · {{ status[run.status] }} · {{ calls.length }} 次模型调用 · {{ duration(run.duration_ms) }}</summary>
    <div class="run-body">
      <p>{{ models || '未调用模型' }} · 输入 {{ total('input_tokens') }} / 输出 {{ total('output_tokens') }} token</p>
      <ol>
        <li v-for="(s, i) in run.steps" :key="i">
          <div><b>{{ labels[s.kind] }}</b> {{ s.service ? s.service + " / " + s.tool : s.name }} · {{ duration(s.duration_ms) }}
            <span v-if="s.status && s.status !== 'ok'"> · {{ status[s.status] }}</span>
          </div>
          <small v-if="s.kind === 'model' || s.kind === 'embedding'">
            输入 {{ s.input_tokens ?? '未返回' }} / 输出 {{ s.kind === 'embedding' ? '不适用' : (s.output_tokens ?? '未返回') }} token
          </small>
          <small v-if="s.requested_model">
            请求 {{ s.requested_model }} · 回报 {{ s.reported_model || '未返回' }} · 思考请求{{ s.think == null ? '随模型默认' : (s.think ? '开启' : '关闭') }}
            <template v-if="typeof s.thinking_output === 'boolean'"> · {{ s.thinking_output ? '回包含思考段' : '回包未见思考段' }}</template>
          </small>
          <small v-if="s.detail">{{ s.detail }}</small>
          <div v-if="s.window_check" class="window-check">
            <b>行范围核对 · {{ {matched:'与要求一致', corrected:'执行前已校正', blocked:'未执行读取'}[s.window_check.decision] }}</b>
            <small>用户要求 · {{ s.window_check.requirement }}</small>
            <small v-if="s.window_check.anchor">搜索命中 · {{ s.window_check.anchor.path }}:{{ s.window_check.anchor.line }}</small>
            <small>模型提议 <code>{{ JSON.stringify(s.window_check.proposed) }}</code></small>
            <small>实际请求 <code>{{ s.window_check.executed ? JSON.stringify(s.window_check.executed) : '未调用' }}</code></small>
            <small v-if="s.result?.lines">实际返回 · {{ s.result.path }} 第 {{ s.result.start }}–{{ s.result.end }} 行</small>
            <small v-if="s.window_check.reason">{{ s.window_check.reason }}</small>
          </div>
          <small v-else-if="s.arguments">{{ s.status === 'blocked' ? '模型提议（未执行）' : 'MCP 参数' }} <code>{{ JSON.stringify(s.arguments) }}</code></small>
          <div v-if="s.evidence_rows?.length" class="snapshot">
            <div v-for="r in s.evidence_rows" :key="r.key" tabindex="-1"
                 :id="s.evidence_id ? run.id + '-' + s.evidence_id + '-' + r.key : undefined">
              <small>{{ r.label }}</small><code>{{ r.text || '（空行）' }}</code>
            </div>
          </div>
          <small v-if="s.result?.skipped">跳过 {{ s.result.skipped }} 个文件</small>
          <details v-if="s.result"><summary>工具原始返回{{ s.truncated ? '（已截断）' : '' }}</summary>
            <code>{{ JSON.stringify(s.result) }}</code></details>

        </li>
      </ol>
    </div>
  </details>
</template>

<style scoped>
.run-trace { align-self: stretch; color: var(--ink-2); font-size: .8rem; margin: .4rem 0; }
summary { cursor: pointer; width: fit-content; line-height: 1.7; }
.run-body { margin: .35rem 0; padding: .25rem .8rem; border-inline-start: 2px solid var(--line); }
p, ol { margin: .35rem 0; }
ol { padding-inline-start: 1.3rem; }
li { padding: .25rem 0; overflow-wrap: anywhere; font-variant-numeric: tabular-nums; }
b { color: var(--primary); }
.snapshot { margin: .45rem 0; }
.snapshot > div { padding: .3rem .5rem; border-inline-start: 2px solid var(--line); }
.snapshot > div:focus { outline: 2px solid var(--primary); }
.snapshot code { white-space: pre-wrap; }
small { display: block; font-size: inherit; }
</style>

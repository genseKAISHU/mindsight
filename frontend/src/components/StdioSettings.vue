<script setup>
import { onMounted, ref } from 'vue'
import http from '../api/http'

const servers = ref([]), reader = ref(null), busy = ref(false), status = ref('')
const blank = () => ({id: '', label: '', command: '', arguments: '', root: '', version: null})
const form = ref(blank())
const local = {headers: {'X-Mindsight-Local': 'stdio'}, timeout: 30000}
async function refresh() {
  const {data} = await http.get('/stdio', local)
  servers.value = data.servers
  reader.value = data.reader
}
function edit(s) {
  form.value = {...s, arguments: s.args.join('\n')}
}
function preset() {
  form.value = {...blank(), label: '课程材料读取器', command: reader.value.command, arguments: reader.value.args.join('\n')}
}
async function run(action) {
  busy.value = true
  status.value = ''
  try { await action() }
  catch (e) { status.value = e.response?.data?.detail || e.message }
  finally { busy.value = false }
}
async function save() {
  const f = form.value
  const body = {label: f.label.trim(), command: f.command.trim(), args: f.arguments ? f.arguments.split(/\r?\n/) : [], root: f.root.trim(), version: f.version}
  const {data} = f.id ? await http.put('/stdio/' + f.id, body, local) : await http.post('/stdio', body, local)
  await refresh()
  edit(servers.value.find(s => s.id === data.id))
  status.value = '已保存。测试连接后可在对话中选用。'
}
async function discover(s) {
  await http.post('/stdio/' + s.id + '/discover', null, {...local, params: {version: s.version}})
  await refresh()
  status.value = '已更新工具清单'
}
onMounted(() => run(refresh))
</script>

<template>
  <section class="stdio-settings">
    <h2>本机 MCP 服务</h2>
    <p>仅登记你信任的程序。测试和调用会以当前账户权限启动程序。课程读取器自行限制目录，其他程序的权限由程序本身决定。</p>
    <fieldset :disabled="busy">
      <button type="button" @click="form = blank()">新增服务</button>
      <button type="button" :disabled="!reader" @click="preset">使用课程读取器</button>
      <form @submit.prevent="run(save)">
        <label>服务名称<input name="stdio-label" v-model="form.label" required></label>
        <label>程序绝对路径<input v-model="form.command" required></label>
        <label>启动参数（每行一个）<textarea v-model="form.arguments" rows="3"></textarea></label>
        <label>课程根目录<input name="stdio-root" v-model="form.root" placeholder="本机目录绝对路径"></label>
        <button>保存服务</button>
      </form>
      <article v-for="s in servers" :key="s.id">
        <strong>{{ s.label }}</strong> · {{ s.root }}
        <button type="button" @click="edit(s)">编辑</button>
        <button type="button" @click="run(() => discover(s))">测试连接</button>
        <details v-for="t in s.tools" :key="t.name"><summary>{{ t.name }} · {{ t.readonly ? '声明只读' : '未声明只读' }}</summary>
          <p>{{ t.description }}</p><code>{{ JSON.stringify(t.schema) }}</code>
        </details>
      </article>
    </fieldset>
    <p role="status">{{ busy ? '处理中…' : status }}</p>
  </section>
</template>

<style scoped>
.stdio-settings { max-width: 52rem; color: var(--ink); }
fieldset { border: 0; padding: 0; }
form { display: grid; gap: .65rem; margin-block: .9rem; }
label { display: grid; gap: .25rem; color: var(--ink-2); }
input, textarea, button { border: 1px solid var(--line); border-radius: var(--radius-sm); background: var(--surface); color: inherit; padding: .4rem .65rem; font: inherit; }
button { cursor: pointer; width: fit-content; margin-right: .35rem; }
article { border-top: 1px solid var(--line); padding: .7rem 0; }
summary { cursor: pointer; margin: .4rem 0; }
code { overflow-wrap: anywhere; }
</style>

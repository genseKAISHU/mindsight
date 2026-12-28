<script setup>
import EmptyState from '../components/EmptyState.vue'
import FolderEvidence from '../components/FolderEvidence.vue'
import SourceRelink from '../components/SourceRelink.vue'
import PortfolioExport from '../components/PortfolioExport.vue'
import AppIcon from '../components/icons/AppIcons.vue'
import { computed, nextTick, onMounted, onBeforeUnmount, ref } from 'vue'
import { onBeforeRouteLeave, useRoute, useRouter } from 'vue-router'
import http from '../api/http'

const labels = { course: '课程', competition: '竞赛', project: '项目', research: '科研', other: '其他' }
const router = useRouter()
const route = useRoute()
const documents = ref([])
const doc = ref(null)
const baseline = ref('')
const category = ref('')
const sourceIds = ref([])
const query = ref('')
const matches = computed(() => {
  const needle = query.value.trim().toLowerCase()
  if (!needle || !doc.value) return []
  return doc.value.entries.flatMap(entry => {
    const fields = [entry.content, entry.title, entry.location, entry.current_location?.path]
    const field = fields.find(value => value?.toLowerCase().includes(needle))
    if (!field) return []
    const start = field.toLowerCase().indexOf(needle)
    return [{ entry, snippet: field.slice(Math.max(0, start - 30), start + needle.length + 60) }]
  })
})
function currentSource(candidate) {
  return doc.value.entries.find(entry => entry.id === candidate.source_id)
}
const busy = ref(false)
const notice = ref('')
const locationNotice = ref('')
const lastRemoved = ref(null)
const visible = computed(() => documents.value.filter(d => !category.value || d.categories.includes(category.value)))
const savedEntryIds = computed(() => new Set(baseline.value ? JSON.parse(baseline.value).entries.map(e => e.id) : []))
const dirty = computed(() => doc.value && JSON.stringify(doc.value) !== baseline.value)
const canLeave = () => !busy.value && (!dirty.value || window.confirm('放弃未保存的修改？'))
onBeforeRouteLeave(canLeave)
function beforeUnload(event) {
  if (dirty.value) event.preventDefault()
}
onMounted(() => {
  window.addEventListener('beforeunload', beforeUnload)
  run(async () => {
    await refresh()
    const id = Number(route.query.portfolio)
    if (id) {
      load((await http.get('/portfolios/' + id)).data)
      if (route.query.source) {
        await nextTick()
        documentScroll(route.query.source)
      }
    } else if (route.query.create === 'course') {
      load({ title: '', categories: ['course'], overview: '', entries: [], draft: '' })
    }
  })
})
onBeforeUnmount(() => window.removeEventListener('beforeunload', beforeUnload))

async function run(action) {
  if (busy.value) return
  busy.value = true
  notice.value = ''
  try { await action() }
  catch (error) { notice.value = error.message }
  finally { busy.value = false }
}
async function refresh() {
  documents.value = (await http.get('/portfolios')).data
}
function load(value) {
  value.candidates ??= []
  value.removed_entries ??= []
  query.value = ''
  doc.value = value
  baseline.value = JSON.stringify(value)
  locationNotice.value = ''
  lastRemoved.value = null
  sourceIds.value = value.entries.slice(0, 1).map(e => e.id)
}
function create() {
  if (canLeave()) {
    load({ title: '', categories: [], overview: '', entries: [], draft: '' })
    notice.value = ''
  }
}
function open(id) {
  if (canLeave()) run(async () => load((await http.get('/portfolios/' + id)).data))
}
function documentScroll(id) {
  const panel = document.getElementById(id)
  if (panel) {
    const parent = panel.parentElement?.closest('details')
    if (parent) parent.open = true
    panel.open = true
    panel.scrollIntoView({ block: 'center' })
  }
}
function revealInvalid(event) {
  const panel = event.target.closest('details')
  if (panel) panel.open = true
}
function selectForDraft(id) {
  sourceIds.value = [id]
  document.getElementById('draft-workspace')?.scrollIntoView({ block: 'start' })
}
function discardNewEntry(id) {
  doc.value.entries = doc.value.entries.filter(entry => entry.id !== id)
  sourceIds.value = sourceIds.value.filter(uid => uid !== id)
}
function add(kind) {
  const id = crypto.randomUUID()
  doc.value.entries.push({ id, kind, title: '', content: '', location: '' })
  sourceIds.value = [id]
}
async function save() {
  const d = doc.value
  const response = d.id ? await http.put('/portfolios/' + d.id, d) : await http.post('/portfolios', d)
  const selected = sourceIds.value
  load(response.data)
  sourceIds.value = selected
  await refresh()
  notice.value = '已保存'
}
async function generate(purpose) {
  if (!doc.value.id || dirty.value) await save()
  const {data} = await http.post('/portfolios/' + doc.value.id + '/draft', {
    revision: doc.value.revision, purpose, source_id: sourceIds.value[0], additional_source_ids: sourceIds.value.slice(1)
  }, { timeout: 240000 })
  doc.value.candidates.push(data)
  notice.value = '候选已生成，核实后保存档案'

}
async function discuss(question) {
  if (busy.value) return
  if (dirty.value) await run(save)
  if (dirty.value) return
  await router.push({ path: '/chat', query: { portfolio: doc.value.id, title: doc.value.title },
    state: { folderQuestion: question } })
}
function keepOrganized({ candidate, sources }) {
  for (const source of sources) {
    if (!doc.value.entries.some(entry => entry.id === source.id)) doc.value.entries.push(source)
  }
  const copy = JSON.parse(JSON.stringify(candidate))
  if (!doc.value.candidates.some(item => JSON.stringify(item) === JSON.stringify(copy))) doc.value.candidates.push(copy)
  notice.value = '草稿和来源已加入编辑区，请核对后保存档案'
}
function saveLocations(payload) {
  if (dirty.value) return
  locationNotice.value = ''
  run(async () => {
    try {
      const { data } = await http.patch(`/portfolios/${doc.value.id}/source-locations`, payload)
      load(data)
      locationNotice.value = `已更新 ${Object.keys(payload.changes).length} 条材料的当前位置`
    } catch (error) {
      locationNotice.value = error.message
    }
  })
}
function refreshLocations() {
  if (dirty.value) return
  run(async () => load((await http.get(`/portfolios/${doc.value.id}`)).data))
}
function updateEntryState(id, action) {
  if (dirty.value) return
  run(async () => {
    const selected = sourceIds.value.filter(uid => uid !== id || action === 'restore')
    const { data } = await http.post(`/portfolios/${doc.value.id}/entries/${id}/${action}`, { revision: doc.value.revision })
    load(data)
    sourceIds.value = selected
    if (action === 'remove') lastRemoved.value = id
    notice.value = action === 'remove' ? '条目已移到最近移除' : '条目已恢复'
    if (action === 'restore') {
      await nextTick()
      documentScroll(id)
    }
  })
}
function inventoryConversation(entry) {
  return entry.kind === 'note' && entry.content.match(/\[查看会话 \d+ 的原始清单\]\(\/chat\?conversation=(\d+)\)/)?.[1]
}
</script>

<template>
  <div class="page archive">
    <header class="page-head">
      <h1 class="page-title">经历档案</h1>
      <button class="primary" :disabled="busy" @click="create"><AppIcon name="today" :size="16" />新建经历</button>
    </header>
    <div class="archive-filters" role="group" aria-label="浏览分类">
      <button v-for="(name,key) in {'': '全部经历', ...labels}" :key="key"
        :aria-pressed="category === key" @click="category = key">{{ name }}</button>
    </div>
    <h2 class="group-title">最近编辑<span class="mono">{{ visible.length }}</span></h2>
    <nav class="directory" aria-label="最近编辑的经历">
      <button v-for="item in visible" :key="item.id" :disabled="busy"
        :aria-pressed="doc?.id === item.id" @click="open(item.id)">
        <strong class="font-display">{{ item.title }}</strong>
        <span>{{ item.categories.map(key => labels[key]).join(' · ') || '未分类' }}</span>
      </button>
    </nav>
    <EmptyState v-if="!visible.length && !busy && !doc && !notice"
      :title="documents.length ? '这个分类下还没有经历' : '还没有经历档案'"
      :hint="documents.length ? '可以切换到其他分类查看。' : '点「新建经历」，从一个项目或一场比赛开始。'" />
    <p role="status" aria-live="polite">{{ busy ? '处理中…' : notice }}</p>
    <form v-if="doc" @submit.prevent="run(save)" @invalid.capture="revealInvalid">
      <fieldset :disabled="busy" class="editor card-enter">
        <label class="title-field">经历名称<input v-model.trim="doc.title" required maxlength="200" placeholder="例如：智能车竞赛"></label>
        <div class="categories"><label v-for="(name,key) in labels" :key="key"><input v-model="doc.categories" type="checkbox" :value="key">{{ name }}</label></div>
        <label>经历概况<textarea v-model="doc.overview" rows="3" maxlength="10000" placeholder="时间、团队、个人分工与成果"></textarea></label>
        <router-link v-if="doc.id" :to="{path:'/chat', query:{portfolio:doc.id, title:doc.title}}">和这份经历对话 →</router-link>
        <PortfolioExport v-if="doc.id" :key="doc.id" :doc="doc" :dirty="dirty" />
        <h2 class="group-title">笔记与材料</h2>
        <p v-if="lastRemoved">条目已移到最近移除。<button type="button" :disabled="dirty" @click="updateEntryState(lastRemoved, 'restore')">撤销移除</button></p>
        <FolderEvidence :key="doc.id ?? baseline" :portfolio-id="doc.id" :revision="doc.revision" :entries="doc.entries"
          @add="doc.entries.push($event); sourceIds = [$event.id]" @discuss="discuss" @organize="keepOrganized" />
        <SourceRelink v-if="doc.id" :key="doc.id" :entries="doc.entries" :revision="doc.revision" :dirty="dirty" :notice="locationNotice"
          @confirm="saveLocations" @reload="refreshLocations" />
        <label v-if="doc.entries.length">档案内查找<input v-model="query" type="search" @keydown.enter.prevent placeholder="输入关键词，例如：网关"></label>
        <div v-if="query.trim()" class="results">
          <button v-for="hit in matches" :key="hit.entry.id" type="button" @click="documentScroll(hit.entry.id)">
            <strong>{{ hit.entry.kind === 'note' ? '笔记' : '材料' }} · {{ hit.entry.title }}</strong>
            <span>{{ hit.snippet }}</span>
          </button>
          <p v-if="!matches.length">这份档案里没有匹配的来源。</p>
        </div>
        <details v-for="entry in doc.entries" :id="entry.id" :key="entry.id" :open="!savedEntryIds.has(entry.id)">
          <summary>{{ entry.kind === 'note' ? '笔记' : '材料' }} · {{ entry.title || '填写标题' }}</summary>
          <button v-if="!savedEntryIds.has(entry.id)" type="button" @click="discardNewEntry(entry.id)">移除未保存条目</button>
          <button v-else type="button" :disabled="dirty" :title="dirty ? '请先保存档案编辑' : undefined"
            @click="updateEntryState(entry.id, 'remove')">移到最近移除</button>
          <router-link v-if="inventoryConversation(entry)" :to="{path:'/chat',query:{conversation:inventoryConversation(entry)}}">查看会话 {{inventoryConversation(entry)}} 的原始清单</router-link>
          <label>标题<input v-model.trim="entry.title" required maxlength="200"></label>
          <label v-if="entry.kind === 'material'">文件路径或网址<input v-model="entry.location" maxlength="2048" placeholder="源码目录、报告路径或仓库地址"></label>
          <p v-if="entry.current_location">当前原件位置 · {{ entry.current_location.root }}/{{ entry.current_location.path }}</p>
          <label>{{ entry.kind === 'note' ? '正文' : '材料说明' }}<textarea v-model.trim="entry.content" required maxlength="100000" :rows="entry.kind === 'note' ? 9 : 3"></textarea></label>
          <button type="button" @click="selectForDraft(entry.id)">用这条记录整理草稿</button>
        </details>
        <details v-if="doc.removed_entries.length" class="removed-entries">
          <summary>最近移除 · {{ doc.removed_entries.length }}</summary>
          <p v-if="dirty">请先保存当前编辑，再恢复条目。</p>
          <details v-for="item in [...doc.removed_entries].reverse()" :id="item.entry.id" :key="item.entry.id">
            <summary>{{ item.entry.kind === 'note' ? '笔记' : '材料' }} · {{ item.entry.title }}</summary>
            <p>移除时间 · {{ new Date(item.removed_at).toLocaleString() }}</p>
            <blockquote>{{ item.entry.content }}</blockquote>
            <button type="button" :disabled="dirty" @click="updateEntryState(item.entry.id, 'restore')">恢复到原档案</button>
          </details>
        </details>
        <div class="actions"><button type="button" @click="add('note')">添加长笔记</button><button type="button" @click="add('material')">添加材料</button></div>
        <section v-if="doc.entries.length || doc.candidates.length || doc.draft" id="draft-workspace"><h2>经验与简历草稿</h2>
          <template v-if="doc.entries.length">
          <label>生成依据（最多四份）
            <el-select v-model="sourceIds" multiple :multiple-limit="4" aria-label="生成依据" placeholder="选择分工笔记、报告或源码片段">
              <el-option v-for="e in doc.entries" :key="e.id" :value="e.id" :label="e.title || '待填写标题'" />
            </el-select>
          </label>
          <div class="actions"><a v-for="(id,n) in sourceIds" :key="id" :href="'#' + id" @click.prevent="documentScroll(id)">[{{ n + 1 }}] {{ doc.entries.find(e => e.id === id)?.title }}</a></div>
          <div class="actions"><button v-for="(name,key) in {resume:'整理简历表述',review:'归纳可复用经验'}" :key="key" type="button" :disabled="!sourceIds.length" @click="$event.target.form.reportValidity() && run(() => generate(key))">{{ name }}</button></div>
          </template>
          <article v-for="(candidate,i) in doc.candidates" :key="i">
            <details v-if="candidate.answer_origin"><summary>{{candidate.answer_origin.simulation ? '模拟验收 · ' : ''}}查看回答原句</summary><blockquote>{{candidate.answer_origin.original}}</blockquote></details>
            <label>{{ candidate.purpose === 'resume' ? '简历表述' : '经验归纳' }} {{ i + 1 }}
              <textarea v-model="candidate.text" rows="4" maxlength="30000"></textarea>
            </label>
            <details v-for="(source,n) in [candidate, ...(candidate.additional_sources || [])]" :key="source.source_id">
              <summary>依据 [{{ n + 1 }}] · {{ source.source_title }} · 版本 {{ candidate.revision }}</summary>
              <blockquote>{{ source.excerpt }}</blockquote>
              <p v-if="!currentSource(source)">原条目已移除，以上为生成时的记录。</p>
              <template v-else>
                <p v-if="currentSource(source).content.slice(0, candidate.additional_sources?.length ? 3000 : 8000) !== source.excerpt">来源正文已更新，可对照生成时片段。</p>
                <button type="button" @click="documentScroll(source.source_id)">查看当前原文 · {{ currentSource(source).title }}</button>
              </template>
            </details>
          </article>
          <details :open="Boolean(doc.draft)"><summary>手写草稿</summary><label>自由文本<textarea v-model="doc.draft" rows="7" maxlength="30000"></textarea></label></details>
        </section>
        <button class="primary" type="submit">保存档案</button>
      </fieldset>
    </form>
  </div>
</template>

<style scoped>
.page-head { justify-content:space-between; align-items:center; flex-wrap:wrap; }
button, input, textarea { font:inherit; color:var(--ink); }
button { cursor:pointer; border:1px solid var(--line); background:var(--bg-raised);
  padding:6px 14px; border-radius:var(--radius-md); transition:background var(--dur-fast), box-shadow var(--dur-fast); }
button:hover { background:var(--bg-hover); }
button:disabled { opacity:.6; cursor:wait; }
button:focus-visible, input:focus-visible, textarea:focus-visible { outline:2px solid var(--primary); outline-offset:2px; }
.primary { display:inline-flex; align-items:center; gap:7px; border:0; background:var(--primary); color:var(--primary-ink); }
.primary:hover { background:var(--primary-hover); }
.archive-filters { display:inline-flex; flex-wrap:wrap; gap:2px; padding:3px; background:var(--bg-sunken); border-radius:var(--radius-lg); }
.archive-filters button { border:0; border-radius:99px; padding:5px 12px; font-size:13px; background:transparent; color:var(--ink-2); }
.archive-filters button[aria-pressed=true] { color:var(--primary); background:var(--bg-raised); box-shadow:var(--shadow-sm); font-weight:600; }
.group-title .mono { font-size:12px; }
.directory { display:grid; gap:10px; }
.directory button { display:flex; align-items:baseline; justify-content:space-between; flex-wrap:wrap;
  gap:8px; padding:14px 18px; text-align:left; box-shadow:var(--shadow-sm); }
.directory button[aria-pressed=true] { border-color:var(--primary); }
.directory span, [role=status] { color:var(--ink-2); font-size:13px; }
[role=status]:not(:empty) { margin:14px 0; }
.editor { margin:18px 0; padding:clamp(16px,3vw,28px); min-width:0; border:1px solid var(--line);
  border-radius:var(--radius-lg); background:var(--bg-raised); box-shadow:var(--shadow-sm); }
.editor label { display:grid; gap:6px; margin:14px 0; font-size:13px; color:var(--ink-2); }
.editor input:not([type=checkbox]), textarea { width:100%; padding:8px 10px; border:1px solid var(--line); border-radius:var(--radius-sm); background:var(--bg-base); font-size:15px; }
.editor .title-field input { border:0; border-bottom:1px solid var(--line); border-radius:0; background:transparent; padding:4px 0 10px; font:600 24px var(--font-display); }
textarea { resize:vertical; line-height:1.8; }
.categories, .actions { display:flex; flex-wrap:wrap; gap:10px; }
.categories label { display:inline-flex; align-items:center; margin:6px 0; }
.categories input { accent-color:var(--primary); }
.editor details { min-width:0; padding:12px 16px; margin:16px 0; border:1px solid var(--line); border-radius:var(--radius-md); }
legend, section h2 { font-family:var(--font-display); color:var(--ink); }
section h2 { font-size:19px; }
.actions { margin:16px 0; }
summary { cursor:pointer; color:var(--ink); font-weight:600; }
.results { display:grid; gap:6px; }
.results button { text-align:left; display:grid; }
.results span, blockquote { overflow-wrap:anywhere; color:var(--ink-2); }
blockquote { white-space:pre-wrap; max-height:14rem; overflow:auto; margin:10px 0; }
</style>

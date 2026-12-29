<script setup>
/**
 * 对话页(/chat): 基于个人卡片的 RAG 问答。
 * 左侧会话列表,主区流式气泡 + 引用溯源。
 */
import { computed, nextTick, onBeforeUnmount, onMounted, ref, shallowRef } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import AppIcon from '../components/icons/AppIcons.vue'
import AnswerDraft from '../components/AnswerDraft.vue'
import CourseInventory from '../components/CourseInventory.vue'
import { inventoryIndex, investigate } from '../utils/courseInventory'
import ReviewDraft from '../components/ReviewDraft.vue'
import ToolAnswerSources from '../components/ToolAnswerSources.vue'
import RunTrace from '../components/RunTrace.vue'
import EmptyState from '../components/EmptyState.vue'
import NoteCard from '../components/NoteCard.vue'
import { askQuestion, listConversations, getConversation, keepPersonalNote, retryQuestion, streamAnswer } from '../api/chat'
import { getCard } from '../api/cards'
import { renderMarkdown } from '../utils/md'
import { relativeTime } from '../utils/time'
import http from '../api/http'
import { catalogDirectory, inspectDirectory } from '../utils/chatDirectory'

const route = useRoute()
const router = useRouter()
const archiveId = computed(() => Number(route.query.portfolio) || null)
const reviewMode = ref('')
const skills = ref({})
const definition = computed(() => skills.value[reviewMode.value])
const primaryId = ref('')
const materials = ref([])
const picker = ref(null)
const folderPicker = ref(null)
const directory = shallowRef(null)
const folderTrace = ref([])
const canPickFolder = computed(() => !activeId.value && !archiveId.value && !materials.value.length && !reviewMode.value)
const scanProgress = ref('')
let scanController
function cancelScan() {
  scanController?.abort()
  scanController = null
  scanProgress.value = ''
}
async function pickFolder(event) {
  const element = event.target
  if (!element.files.length) return
  cancelScan()
  const controller = new AbortController()
  scanController = controller
  scanProgress.value = '正在统计课程目录…'
  try {
    const result = await catalogDirectory(element.files, controller.signal, (done,total) => {
      scanProgress.value = `正在统计目录 · ${done} / ${total}`
    })
    controller.signal.throwIfAborted()
    directory.value = result
    folderTrace.value = []
    if (!result.root.count) ElMessage.warning('这个目录没有支持的文本、源码或办公文档')
  } catch (e) {
    if (!controller.signal.aborted) ElMessage.error(e.message)
  } finally {
    if (scanController === controller) { cancelScan(); element.value = '' }
  }
}
const archiveChoices = ref([])
const archiveSelection = ref([])
const choosing = ref(false)
const preview = ref(null)
const archiveTargets = ref([])
const saveTarget = ref(null)
const saving = ref(false)
const runningTurn = ref(null)
const hasScope = computed(() => materials.value.length || messages.value.some(m => m.materials?.length))
const selected = computed(() => materials.value.filter(f => f.checked && !f.problem))

async function addFiles(files) {
  if (directory.value || scanProgress.value) return
  const target = materials.value
  for (const file of files) {
    const item = { id: crypto.randomUUID(), title: file.name.slice(0, 200), checked: false, content: '', problem: '', loading: true }
    target.push(item)
    try {
      if (!/\.(md|txt|scala|py|java|js|ts|c|cpp|h|sql|json|csv)$/i.test(file.name)) throw Error('暂不支持此格式')
      if (file.size > 2 * 1024 * 1024) throw Error('超过 2 MiB，请选择摘录')
      const raw = new TextDecoder('utf-8', { fatal: true }).decode(await file.arrayBuffer()).replace(/\r\n?/g, '\n')
      if (!raw.trim() || raw.includes('\0')) throw Error('无法读取有效文本')
      item.content = raw.slice(0, 32000)
      item.truncated = raw.length > item.content.length
      item.checked = target.filter(f => f.checked).length < 4
    } catch (e) {
      item.problem = e instanceof TypeError ? '需要 UTF-8 文本' : e.message
    } finally {
      item.loading = false
      const index = target.findIndex(f => f.id === item.id)
      if (index >= 0) target.splice(index, 1, { ...item })
    }
  }
}
async function chooseEntries() {
  const id = activeConv.value?.portfolio_id || (!activeId.value && archiveId.value)
  try {
    archiveChoices.value = (await http.get('/portfolios/' + id)).data.entries
    archiveSelection.value = []
    choosing.value = true
  } catch (e) { ElMessage.error(e.message) }
}
function addEntries() {
  for (const e of archiveChoices.value.filter(e => archiveSelection.value.includes(e.id))) {
    if (materials.value.some(f => f.id === e.id)) continue
    materials.value.push({ id: e.id, title: e.title, content: e.content.slice(0, 32000),
      truncated: e.content.length > 32000, checked: selected.value.length < 4 })
  }
  choosing.value = false
}
async function previewFile(file, messageId = null, folderExcerpt = false) {
  preview.value = { ...file, messageId, folderExcerpt }
  saveTarget.value = null
  if (messageId) {
    try { archiveTargets.value = (await http.get('/portfolios')).data } catch(e) { ElMessage.error(e.message) }
  }
}
async function saveFile() {
  if (!saveTarget.value || saving.value) return
  const file = preview.value
  saving.value = true
  try {
    await http.post('/conversations/' + activeId.value + '/messages/' + file.messageId +
      '/materials/' + file.id + '/archive/' + saveTarget.value)
    ElMessage.success('已收入所选档案')
    preview.value = null
  } catch(e) { ElMessage.error(e.message) } finally { saving.value = false }
}
async function removeMaterialSession() {
  const id = activeId.value
  try {
    await ElMessageBox.confirm('将删除此对话的提问、附件和运行记录。已收入档案的条目会保留。', '删除材料会话', {type:'warning'})
  } catch { return }
  try {
    await http.delete('/conversations/' + id + '/materials-session')
    if (activeId.value === id) newConversation()
    await loadConversations()
  } catch (e) { ElMessage.error(e.message) }
}
async function stopTurn() {
  const run = runningTurn.value || (lastAttempt.value && { conv: activeId.value, msg: lastUser.value.id, id: lastAttempt.value.id })
  if (!run) return
  try {
    await http.post('/conversations/' + run.conv + '/messages/' + run.msg + '/attempts/' + run.id + '/stop')
    if (activeId.value !== run.conv) return
    abortStream()
    await refreshHistory(run.conv, viewToken)
  } catch (e) { ElMessage.error(e.message) }
}
const evidence = ref(null)
const evidenceStatus = ref('')
let evidenceRequest = 0
async function openEvidence(citation, attempt) {
  evidence.value = citation
  evidenceStatus.value = ''
  const request = ++evidenceRequest
  if (!citation.portfolio_id) return
  try {
    const params = {}
    if (attempt && globalThis.crypto?.subtle) {
      const bytes = new TextEncoder().encode(citation.content)
      const digest = await crypto.subtle.digest('SHA-256', bytes)
      params.snapshot_sha256 = Array.from(new Uint8Array(digest), byte => byte.toString(16).padStart(2, '0')).join('')
      params.snapshot_limit = attempt.stage === 'selection' ? 400 : 2400
    }
    const { data } = await http.get(`/portfolios/${citation.portfolio_id}/entries/${citation.source_id}/status`, { params })
    if (request === evidenceRequest) evidenceStatus.value = data.status
  } catch {
    if (request === evidenceRequest) evidenceStatus.value = 'unknown'
  }
}
const conversations = ref([])
const activeId = ref(null)
const messages = ref([])
const input = ref(archiveId.value ? window.history.state?.folderQuestion || '' : '')
const sending = ref(false)
const streaming = ref(false)
const streamText = ref('')
const streamTools = ref([])
const errorMsg = ref('')
const scrollBody = ref(null)
const showCite = ref({}) // message_id -> bool 展开引用卡
const viewingCard = ref(null) // 引用点击 → 只读卡片弹窗
let streamAbort = null
let statusTimer = null
let viewToken = 0

const suggestions = ['关于 RAG 我记过什么?', '帮我回顾这周的学习']

const activeConv = computed(() => conversations.value.find((c) => c.id === activeId.value) || null)
const toolModes = {
  chat: { label: '仅对话', detail: '只使用当前会话上下文。' },
  read: { label: '可查记录', detail: '可检索速记、查看统计。' },
  write: { label: '可写速记', detail: '可查询记录，并按要求新建速记；写入权限仅限这条提问。' },
}
const toolMode = ref('read')
const calendarMcp = ref(false)
const stdioServers = ref([])
const stdioSelection = ref([])
const stdioError = ref('')
async function loadStdio() {
  try {
    stdioServers.value = (await http.get('/stdio', {headers: {'X-Mindsight-Local': 'stdio'}})).data.servers
    stdioError.value = ''
  } catch { stdioError.value = '本机工具清单暂不可用' }
}
function stdioChoices() {
  return stdioServers.value.flatMap(s => s.tools.filter(t => t.readonly && stdioSelection.value.includes(s.id + ':' + t.signature))
    .map(t => ({server: s.id, version: s.version, tool: t.name, signature: t.signature})))
}
const localModels = ref([])
const localModel = ref('')
const thinking = ref(null)
const loadingModels = ref(false)
const modelListError = ref('')
const chosenModel = computed(() => localModels.value.find(m => m.model === localModel.value))
const archiveNeedsTools = computed(() => (activeConv.value?.portfolio_id || (!activeId.value && archiveId.value)) && !hasScope.value && !reviewMode.value)
function chooseModel(name) {
  localModel.value = name
  thinking.value = null
  if (ordinaryTurn.value && chosenModel.value && !chosenModel.value.tools) toolMode.value = 'chat'
}
async function loadLocalModels() {
  if (loadingModels.value) return
  loadingModels.value = true
  try {
    localModels.value = (await http.get('/chat/local-models', { timeout: 30000 })).data
    modelListError.value = ''
  } catch (e) { modelListError.value = e.message }
  finally { loadingModels.value = false }
}
const ordinaryTurn = computed(() => (activeId.value ? activeConv.value && !activeConv.value.portfolio_id : !archiveId.value)
  && !hasScope.value && !reviewMode.value && !directory.value && !scanProgress.value)
const lastUser = computed(() => messages.value.at(-1)?.role === 'user' ? messages.value.at(-1) : null)
const lastAttempt = computed(() => lastUser.value?.attempts?.at(-1))
const canRetry = computed(() => lastUser.value?.id > 0 && !sending.value && !streaming.value &&
  (!lastAttempt.value || ['failed', 'interrupted'].includes(lastAttempt.value.status)))
const attemptLabels = { pending: '等待执行', running: '执行中', succeeded: '已完成', failed: '失败', interrupted: '已中断' }
const stageLabels = { queued: '执行前', selection: '选材', answer: '生成回答' }
const noteStatus = ref({})
async function keepNote(messageId) {
  if (noteStatus.value[messageId]) return
  noteStatus.value[messageId] = '保存中…'
  try {
    await keepPersonalNote(activeId.value, messageId)
    noteStatus.value[messageId] = '已收入经历笔记'
  } catch (error) {
    delete noteStatus.value[messageId]
    ElMessage.error(error.message)
  }
}

async function loadConversations() {
  try {
    const { data } = await listConversations()
    conversations.value = data
  } catch {
    /* 后端未就绪时留空 */
  }
}

/** 打断进行中的流,并清空所有流式状态 */
function stopFolderSelection() {
  streamAbort?.abort()
  input.value = messages.value.findLast(m => m.id < 0)?.content || input.value
  messages.value = messages.value.filter(m => m.id > 0)
  sending.value = false
}

function abortStream() {
  cancelScan()
  directory.value = null
  folderTrace.value = []
  runningTurn.value = null
  viewToken++
  clearTimeout(statusTimer)
  streamAbort?.abort()
  streamAbort = null
  sending.value = false
  streaming.value = false
  streamText.value = ''
  streamTools.value = []
}

function newConversation() {
  stdioSelection.value = []
  calendarMcp.value = false
  chooseModel('')
  toolMode.value = 'read'
  reviewMode.value = ''
  primaryId.value = ''
  materials.value = []
  abortStream()
  activeId.value = null
  messages.value = []
  errorMsg.value = ''
  rememberConversation(null)
}

function rememberConversation(id) {
  const query = { ...route.query }
  if (id) query.conversation = String(id)
  else delete query.conversation
  router.replace({ query }).catch(() => {})
}

async function openConversation(id) {
  if (id === activeId.value) return
  stdioSelection.value = []
  calendarMcp.value = false
  chooseModel('')
  toolMode.value = 'read'
  reviewMode.value = ''
  primaryId.value = ''
  materials.value = []
  abortStream()
  activeId.value = id
  messages.value = []
  errorMsg.value = ''
  rememberConversation(id)
  const token = viewToken
  try {
    await refreshHistory(id, token)
    if (token !== viewToken) return
    watchActiveAttempt()
    await nextTick()
    scrollToBottom()
  } catch (e) {
    ElMessage.error(e.message)
  }
}

async function refreshHistory(id, token) {
  const { data } = await getConversation(id)
  if (token !== viewToken || activeId.value !== id) return
  messages.value = data.messages
  if (lastAttempt.value?.detail) errorMsg.value = ''
}

function watchActiveAttempt() {
  clearTimeout(statusTimer)
  if (sending.value || streaming.value || !['pending', 'running'].includes(lastAttempt.value?.status)) return
  const token = viewToken
  const id = activeId.value
  statusTimer = setTimeout(async () => {
    try {
      await refreshHistory(id, token)
    } catch {
      // 浏览器断开时保留上一次已读状态，等连接恢复再查询历史。
    }
    if (token === viewToken) watchActiveAttempt()
  }, 2500)
}

async function requestRetry(convId, messageId, previousAttemptId, signal) {
  const body = { previous_attempt_id: previousAttemptId || null }
  while (!signal.aborted) {
    const { data } = await retryQuestion(convId, messageId, body)
    if (signal.aborted || data.attempt_id) return data.attempt_id
    const { previous, current } = data.confirmation
    const changes = []
    if (previous.archive_revision !== current.archive_revision) {
      changes.push(`档案由版本 ${previous.archive_revision} 更新到版本 ${current.archive_revision}。`)
    }
    if (previous.provider !== current.provider || previous.model !== current.model) {
      changes.push(`模型由 ${previous.provider} · ${previous.model} 切换为 ${current.provider} · ${current.model}。`)
    }
    if (previous.endpoint_id !== current.endpoint_id) changes.push('模型服务地址已变化。')
    try {
      await ElMessageBox.confirm(`${changes.join('')}本次会使用当前配置重新选材。`, '确认重试', {
        confirmButtonText: '用当前配置重试', cancelButtonText: '取消', type: 'warning'
      })
    } catch {
      return null
    }
    body.confirmed_context = current
  }
  return null
}

async function send(text, resume = false) {
  if (scanProgress.value) return
  const question = (text ?? input.value).trim() || (definition.value?.prompt || '')
  let task
  if (!resume && reviewMode.value) {
    if (selected.value.length < definition.value.minimum || !selected.value.some(f => f.id === primaryId.value)) {
      ElMessage.warning(`请至少勾选 ${definition.value.minimum} 份材料，并指定${definition.value.primary}`)
      return
    }
    task = { skill: reviewMode.value, version: definition.value.version, primary_id: primaryId.value }
  }
  if ((!resume && !question) || sending.value || streaming.value) return
  if (!resume && hasScope.value && (selected.value.length < 1 || selected.value.length > 4)) {
    ElMessage.warning('请勾选 1–4 份本轮材料')
    return
  }
  if (!resume && directory.value && !directory.value.root.count) return
  if (!resume && localModel.value && (!chosenModel.value || chosenModel.value.reason ||
      (archiveNeedsTools.value && !chosenModel.value.tools))) {
    ElMessage.warning('当前任务无法使用所选模型，请重新选择')
    return
  }
  if (!resume) input.value = ''
  const myAbort = new AbortController()
  const token = ++viewToken
  clearTimeout(statusTimer)
  streamAbort = myAbort
  sending.value = true
  errorMsg.value = ''
  const mode = ordinaryTurn.value ? toolMode.value : undefined
  const modelChoice = localModel.value ? { model: localModel.value, think: thinking.value } : undefined
  if (!resume) messages.value.push({ id: -Date.now(), role: 'user', content: question, citations: null, tool_mode: mode })
  scrollToBottom()
  let convId = activeId.value
  let questionId = lastUser.value?.id
  let attemptId = null
  let needsRefresh = false
  try {
    if (!resume) {
      let scope = selected.value.map(({id,title,content,truncated}) => ({id,title,content,truncated: !!truncated}))
      let folder
      if (directory.value) {
        folderTrace.value = []
        const index = /实验/.test(question) ? inventoryIndex(directory.value.root) : null
        if (index?.rows.length) {
          const ctl = {signal:myAbort.signal}
          const rows = index.rows.map(r=>({number:r.number,title:r.title,reports:r.files.map(f=>f.webkitRelativePath)}))
          const {data:session} = await http.post('/course-inventories', {question, rows, local_model: modelChoice, notebooks:index.notebooks.map(f=>f.webkitRelativePath)}, ctl)
          myAbort.signal.throwIfAborted()
          chooseModel('')
          convId = session.conversation_id
          activeId.value = convId
          rememberConversation(convId)
          needsRefresh = true
          await loadConversations()
          await refreshHistory(convId,token)
          for (const [i,row] of index.rows.entries()) {
            myAbort.signal.throwIfAborted()
            folderTrace.value = ['正在核对实验 '+row.number+' · '+row.title]
            const evidence = await investigate(row,index.notebooks,question,
              async payload => (await http.post('/chat-directory/choose',{...payload, local_model: modelChoice},{...ctl,timeout:90000})).data,myAbort.signal)
            myAbort.signal.throwIfAborted()
            await http.put('/course-inventories/'+convId+'/'+session.message_id+'/rows/'+i,evidence,ctl)
            await refreshHistory(convId, token)
          }
          return
        }
        const scan = await inspectDirectory(directory.value, question, myAbort.signal,
          async payload => (await http.post('/chat-directory/choose', {...payload, local_model: modelChoice}, {signal:myAbort.signal, timeout:90000})).data,
          lines => { if (!myAbort.signal.aborted) folderTrace.value = lines })
        myAbort.signal.throwIfAborted()
        scope = scan.materials
        folder = scan.folder
      }
      const { data } = await askQuestion({ question, task, folder, local_model: modelChoice, tool_mode: mode,
        stdio_tools: mode && mode !== 'chat' ? stdioChoices() : [], calendar_mcp: !!mode && mode !== 'chat' && calendarMcp.value, materials: scope.length ? scope : undefined,
        conversation_id: activeId.value, portfolio_id: activeId.value ? null : archiveId.value })
      if (myAbort.signal.aborted) return
      stdioSelection.value = []
      calendarMcp.value = false
      chooseModel('')
      if (toolMode.value === 'write') toolMode.value = 'read'
      directory.value = null
      folderTrace.value = []
      convId = data.conversation_id
      activeId.value = convId
      rememberConversation(convId)
      questionId = data.message_id
      attemptId = data.attempt_id
      messages.value[messages.value.length - 1].id = questionId
      loadConversations()
    } else if (activeConv.value?.portfolio_id || lastAttempt.value) {
      needsRefresh = true
      attemptId = await requestRetry(convId, questionId, lastAttempt.value?.id, myAbort.signal)
      if (myAbort.signal.aborted || !attemptId) return
    }
    if (attemptId) runningTurn.value = { conv: convId, msg: questionId, id: attemptId }
    sending.value = false
    streaming.value = true
    streamText.value = ''
    streamTools.value = []
    needsRefresh = true
    await streamAnswer(convId, {
      signal: myAbort.signal,
      questionId,
      attemptId,
      onDelta(t) {
        if (myAbort.signal.aborted) return
        streamText.value += t
        scrollToBottom()
      },
      onTool(frame) {
        if (myAbort.signal.aborted) return
        if (frame.run) {
          const turn = messages.value.find(m => m.id === questionId)
          if (turn) turn.runs = [...(turn.runs || []).filter(r => r.id !== frame.run.id), frame.run]
        }
        streamTools.value.push({ name: frame.name, summary: frame.summary })
        scrollToBottom()
      },
      onDone(frame) {
        if (myAbort.signal.aborted) return
        // 用户可能已切到别的会话: 只在仍停留本会话时把回答落到界面
        if (activeId.value === convId) {
          const turn = messages.value.find(m => m.id === questionId)
          if (turn && frame.run) turn.runs = [...(turn.runs || []).filter(r => r.id !== frame.run.id), frame.run]
          messages.value.push({
            id: frame.message_id,
            role: 'assistant',
            content: streamText.value,
            citations: frame.citations || [],
            tools: [...streamTools.value]
          })
          streamText.value = ''
          streaming.value = false
          scrollToBottom()
        }
        loadConversations()
      },
      onState(frame) {
        needsRefresh = true
        if (frame.detail) errorMsg.value = frame.detail
      },
      onError(detail) {
        if (myAbort.signal.aborted) return
        errorMsg.value = detail
        needsRefresh = true
      }
    })
  } catch (e) {
    if (myAbort.signal.aborted) return
    if (!resume && messages.value.at(-1)?.id < 0) {
      messages.value.pop()
      input.value = question
    }
    if (!/abort/i.test(e?.message || '')) {
      errorMsg.value = e.message
    }
  } finally {
    if (streamAbort === myAbort) {
      if (convId && directory.value && activeId.value === convId) { directory.value=null; folderTrace.value=[] }
      if (needsRefresh && convId) await refreshHistory(convId, token).catch(() => {})
      if (streamAbort === myAbort) {
        sending.value = false
        streaming.value = false
        runningTurn.value = null
        streamAbort = null
        watchActiveAttempt()
      }
    }
  }
}

/** 引用角标 → 打开只读卡片 */
async function openCiteCard(cardId) {
  try {
    const { data } = await getCard(cardId)
    viewingCard.value = data
  } catch (e) {
    ElMessage.error(e.message)
  }
}

function scrollToBottom() {
  nextTick(() => {
    const el = scrollBody.value
    if (el) el.scrollTop = el.scrollHeight
  })
}

/** 引用角标 → 对应卡片内容 */
function citeOf(msg, n) {
  return (msg.citations || [])[n - 1]
}

function toggleCite(id) {
  showCite.value[id] = !showCite.value[id]
}

function answerRun(index, mid) {
  return messages.value[index - 1]?.runs?.find(r => r.answer_id === mid)
}
function answerText(message, index) {
  let text = message.content
  for (const [i, ref] of (answerRun(index, message.id)?.references || []).entries())
    text = text.replace(ref.marker, () => '〔出处 ' + (i + 1) + '〕')
  return text
}
function attemptSeconds(attempt) {
  if (!attempt.started_at || !attempt.finished_at) return ''
  return `${Math.max(0, (Date.parse(attempt.finished_at) - Date.parse(attempt.started_at)) / 1000).toFixed(1)} 秒`
}

onBeforeUnmount(abortStream)
onMounted(async () => {
  void loadStdio()
  try { skills.value = (await http.get('/chat-skills')).data }
  catch (e) { ElMessage.error('任务列表加载失败，请刷新重试') }
  await loadConversations()
  const requested = Number(route.query.conversation)
  if (conversations.value.some(c => c.id === requested)) await openConversation(requested)
})
</script>

<template>
  <div class="chat-layout">
    <el-dialog :model-value="Boolean(evidence)" :title="evidence?.title" @close="evidence = null">
      <p style="white-space:pre-wrap">{{ evidence?.content }}</p>
      <p v-if="evidenceStatus === 'removed'">原条目已移到最近移除。以上为当时的摘录。</p>
      <p v-else-if="evidenceStatus === 'missing'">当前找不到原条目。以上为当时的摘录。</p>
      <p v-else-if="evidenceStatus === 'updated'">材料正文已更新。以上为当时的摘录。</p>
      <router-link v-if="evidence?.portfolio_id && evidence?.source_id && evidenceStatus !== 'missing'"
        :to="{ path: '/', query: { portfolio: evidence.portfolio_id, source: evidence.source_id } }">{{ evidenceStatus === 'removed' ? '查看最近移除中的来源' : '打开档案中的来源' }}</router-link>
    </el-dialog>
    <el-dialog :model-value="Boolean(preview)" :title="preview?.title" @close="preview = null">
      <p>{{ preview?.folderExcerpt ? '本轮保留的目录摘录' : preview?.truncated ? '仅保存前 32000 个字符' : '本轮可用正文' }}</p>
      <pre class="source-preview">{{ preview?.content.split('\n').map((line, i) => (i+1) + '  ' + line).join('\n') }}</pre>
      <template v-if="preview?.messageId" #footer>
        <el-select v-model="saveTarget" placeholder="选择目标经历" style="width: 180px">
          <el-option v-for="p in archiveTargets" :key="p.id" :label="p.title" :value="p.id"/>
        </el-select>
        <el-button :disabled="!saveTarget || saving" @click="saveFile">确认收入档案</el-button>
      </template>
    </el-dialog>
    <el-dialog v-model="choosing" title="从当前档案选择材料">
      <label v-for="e in archiveChoices" :key="e.id" class="material-line">
        <input type="checkbox" v-model="archiveSelection" :value="e.id">{{ e.title }}
      </label>
      <template #footer><el-button @click="addEntries">加入本轮材料</el-button></template>
    </el-dialog>
    <!-- 会话列表 -->
    <aside class="conv-rail">
      <button class="new-chat" @click="newConversation">
        <AppIcon name="chat" :size="15" />
        新的对话
      </button>
      <div class="conv-list">
        <button
          v-for="c in conversations"
          :key="c.id"
          class="conv-item"
          :class="{ on: c.id === activeId }"
          @click="openConversation(c.id)"
        >
          <span class="conv-title">{{ c.title || '未命名对话' }}</span>
          <span class="conv-time mono">{{ relativeTime(c.created_at) }}</span>
        </button>
        <p v-if="!conversations.length" class="conv-empty text-faint">还没有对话<br />问一个关于自己的问题吧</p>
      </div>
    </aside>

    <!-- 对话主区 -->
    <section class="chat-main">
      <div ref="scrollBody" class="chat-scroll">
        <!-- 空态 -->
        <div v-if="messages.length === 0 && !streaming" class="chat-hero">
          <div class="hero-orb"><AppIcon name="chat" :size="26" /></div>
          <h2 class="font-display">{{ archiveId ? '和这份经历聊聊天' : '和材料聊聊天' }}</h2>
          <p class="hero-sub">{{ archiveId ? route.query.title : "选择课程目录，让 Agent 查找材料；也可以直接添加文件" }}</p>
          <div class="sug-row">
            <button v-for="s in (archiveId ? ['这份资料讲了什么？', '帮我整理需要复习的要点'] : suggestions)" :key="s" class="sug" @click="send(s)">{{ s }}</button>
          </div>
        </div>

        <!-- 消息流 -->
        <template v-for="(m, index) in messages" :key="m.id">
          <div v-if="m.role === 'user'" class="row user">
            <div class="bubble-user">{{ m.content }}</div>
            <small v-if="m.tool_mode" class="attempt-meta">本轮权限 · {{ toolModes[m.tool_mode].label }}</small>
            <small v-if="m.calendar_mcp" class="attempt-meta">已启用本机日历 MCP</small>
            <small v-if="m.local_model" class="attempt-meta">本轮选择 · {{ m.local_model.model }} · 思考{{ m.local_model.think == null ? '随模型默认' : (m.local_model.think ? '开启' : '关闭') }}</small>
            <small v-for="g in m.stdio_grants" :key="g.server + g.tool.name">本轮授权 · {{ g.label }} / {{ g.tool.name }} · {{ g.root }}</small>
            <RunTrace v-for="(run, ri) in m.runs" :key="run.id" :run="run" :number="ri + 1" />
            <small v-if="!m.runs?.length && messages[index + 1]?.role === 'assistant' && !streaming" class="attempt-meta">此条提问没有运行计量记录</small>
            <details v-if="m.folder" open><summary>{{ m.folder.name }} · 已读 {{ m.materials.length }} 份摘录</summary>
              <p>可检索 {{ m.folder.eligible }} 份，尚未读到 {{ m.folder.eligible - m.materials.length }} 份；类型、大小或目录规则排除 {{ m.folder.excluded }} 份。</p>
              <ul><li v-for="line in m.folder.trace" :key="line">{{ line }}</li></ul>
            </details>
            <small v-if="m.task">{{ skills[m.task.skill]?.title }} · v{{ m.task.version }}</small>
            <details v-if="m.materials?.length"><summary>本轮范围 · {{ m.materials.length }} 份</summary>
              <div v-for="f in m.materials" :key="f.id">
                <button class="cite-toggle" @click="previewFile(f,m.id,!!m.folder)">{{ m.task ? ((m.task.primary_id === f.id ? skills[m.task.skill]?.primary : skills[m.task.skill]?.other) + ' · ') : '' }}{{ f.title }} · 预览 / 入档</button>
                <button class="cite-toggle" @click="materials.some(i=>i.id===f.id) || materials.push({...f,checked:selected.length<4})">加入下次提问</button>
              </div>
            </details>
            <div v-if="m.tools?.length" class="tool-chips">
              <span v-for="(t, ti) in m.tools" :key="ti" class="tool-chip">⚙ {{ t.summary }}</span>
            </div>
            <button v-if="activeConv?.portfolio_id && m.id > 0" class="cite-toggle" :disabled="!!noteStatus[m.id]"
              @click="keepNote(m.id)">{{ noteStatus[m.id] || '把这句收入经历笔记' }}</button>
          </div>
          <div v-else class="row ai">
            <div class="ai-head"><span class="ai-mark">心</span><span class="ai-name">心知</span></div>
            <div v-if="m.tools && m.tools.length" class="tool-chips">
              <span v-for="(t, ti) in m.tools" :key="ti" class="tool-chip">
                <i class="tool-gear">⚙</i>{{ t.summary }}
              </span>
            </div>
            <div class="bubble-ai md-body" v-html="renderMarkdown(answerText(m, index))"></div>
            <ToolAnswerSources v-if="answerRun(index, m.id)" :run="answerRun(index, m.id)" />
            <!-- 引用角标条 -->
            <AnswerDraft v-if="activeConv?.portfolio_id && m.content.includes('可用于简历的表述（按本人确认范围）：')" :cid="activeId" :mid="m.id" />
            <CourseInventory v-if="m.citations?.[0]?.course_inventory" :doc="m.citations[0].course_inventory" :conversation-id="activeId" :message-id="m.id" />
            <div v-else-if="m.citations && m.citations.length" class="cite-bar">
              <button class="cite-toggle" @click="toggleCite(m.id)">
                {{ m.citations[0]?.source_id ? "本轮读取" : "检索来源" }} {{ m.citations.length }} 条
                <AppIcon name="tag" :size="11" style="margin-left:4px" />
              </button>
              <transition name="expand">
                <div v-if="showCite[m.id]" class="cite-cards">
                  <button
                    v-for="(c, i) in m.citations"
                    :key="c.source_id || c.card_id"
                    class="cite-card"
                    title="查看来源"
                    @click="c.source_id ? openEvidence(c) : openCiteCard(c.card_id)"
                  >
                    <span class="cite-no mono">[{{ i + 1 }}]</span>
                    <span class="cite-text">{{ c.title || c.content.slice(0, 90) }}{{ c.content.length > 90 ? '…' : '' }}</span>
                  </button>
                </div>
              </transition>
            </div>
          </div>
          <div v-if="m.attempts?.length" class="attempt-history">
            <details v-for="attempt in m.attempts" :key="attempt.id" class="attempt-record">
              <summary>
                <span>第 {{ attempt.number }} 次 · {{ attemptLabels[attempt.status] }}</span>
                <span v-if="attempt.detail" class="attempt-reason">{{ stageLabels[attempt.stage] }} · {{ attempt.detail }}</span>
                <span class="attempt-count">已读 {{ attempt.sources.length }} 份</span>
              </summary>
              <p class="attempt-meta">
                {{ m.materials?.length ? "本轮材料快照" : "档案版本 " + attempt.context.archive_revision }} · {{ attempt.context.provider }} · {{ attempt.context.model }}
                <template v-if="attemptSeconds(attempt)"> · {{ attemptSeconds(attempt) }}</template>
              </p>
              <p v-if="attempt.status === 'running'" class="attempt-meta">正在{{ stageLabels[attempt.stage] }}</p>
              <template v-if="attempt.evidence_check?.requested.length">
                <p class="attempt-meta">定向补查前缺少：{{ attempt.evidence_check.requested.join('、') }}</p>
                <p v-if="attempt.evidence_check.remaining.length" class="attempt-meta">
                  仍缺：{{ attempt.evidence_check.remaining.join('、') }}
                </p>
              </template>
              <ol v-if="attempt.events?.length"><li v-for="(event,i) in attempt.events" :key="i">{{ event }}</li></ol>
              <ul v-if="attempt.sources.length" class="attempt-sources">
                <li v-for="source in attempt.sources" :key="source.source_id">
                  <button type="button" class="cite-toggle" @click="openEvidence(source, attempt)">{{ source.title }}</button>
                  <span v-if="attempt.evidence_check?.added_source_ids.includes(source.source_id)" class="attempt-meta"> · 补查读到</span>
                </li>
              </ul>
            </details>
            <ReviewDraft v-for="a in m.attempts.filter(a=>a.draft)" :key="a.id"
              :attempt="a" :conversation-id="activeId" :message-id="m.id" />
          </div>
          <p v-else-if="activeConv?.portfolio_id && m.role === 'user' && m.id > 0 &&
                        messages[index + 1]?.role !== 'assistant' && (index < messages.length - 1 || !streaming && !sending)"
             class="attempt-meta">当时未记录执行详情。</p>
        </template>

        <!-- 流式中的气泡 -->
        <div v-if="streaming || sending" class="row ai">
          <div class="ai-head"><span class="ai-mark">心</span><span class="ai-name">心知</span></div>
          <transition-group name="tool" tag="div" class="tool-chips" v-if="streamTools.length">
            <span v-for="(t, ti) in streamTools" :key="ti" class="tool-chip">
              <i class="tool-gear">⚙</i>{{ t.summary }}
            </span>
          </transition-group>
          <div class="bubble-ai md-body">
            <template v-if="streamText">
              <span v-html="renderMarkdown(streamText)"></span><span class="stream-caret"></span>
            </template>
            <span v-else class="thinking"><i></i><i></i><i></i></span>
          </div>
        </div>

        <button v-if="activeId && canRetry" type="button" class="sug" @click="send(null, true)">
          {{ activeConv?.portfolio_id || lastAttempt ? '重试这次提问' : '继续回答上一问' }}
        </button>
        <p v-if="errorMsg" class="stream-error">⚠ {{ errorMsg }}</p>
      </div>

      <!-- 引用卡片只读查看弹窗 -->
      <teleport to="body">
        <div v-if="viewingCard" class="modal-mask" @click.self="viewingCard = null">
          <div class="cite-viewer">
            <header class="cv-head">
              <span class="cv-title font-display">引用卡片</span>
              <button class="cv-close" @click="viewingCard = null"><AppIcon name="close" :size="16" /></button>
            </header>
            <NoteCard :card="viewingCard" :compact="false" class="cv-card" />
            <footer class="cv-foot">
              <span class="cv-time mono">
                {{ new Date(viewingCard.created_at).toLocaleString('zh-CN', { hour12: false }) }}
              </span>
              <button
                class="cv-link"
                @click="
                  $router.push({ path: '/timeline', query: viewingCard.tag_names?.length ? { tag: viewingCard.tag_names[0] } : {} });
                  viewingCard = null
                "
              >
                在时间流中查看 →
              </button>
            </footer>
          </div>
        </div>
      </teleport>

      <!-- 输入区 -->
      <footer class="chat-input-wrap" @dragover.prevent @drop.prevent="addFiles($event.dataTransfer.files)">
        <details class="model-picker" @toggle="e => { if (e.target.open && !localModels.length) loadLocalModels() }">
          <summary>本轮模型 · {{ localModel || '沿用全局设置' }}</summary>
          <fieldset :disabled="sending || streaming">
            <legend>生成模型</legend>
            <label><input type="radio" name="local-model" value="" :checked="!localModel" @change="chooseModel('')">沿用全局设置</label>
            <label v-for="m in localModels" :key="m.model">
              <input type="radio" name="local-model" :value="m.model" :checked="localModel === m.model"
                     :disabled="!!m.reason || (archiveNeedsTools && !m.tools)" @change="chooseModel(m.model)">
              {{ m.model }} <small>{{ m.reason || (!m.tools ? '无工具调用' : '') }}</small>
            </label>
            <button type="button" class="cite-toggle" :disabled="loadingModels" @click="loadLocalModels">{{ loadingModels ? '读取中…' : '刷新列表' }}</button>
            <span v-if="modelListError" role="status">{{ modelListError }}</span>
          </fieldset>
          <fieldset v-if="chosenModel" :disabled="sending || streaming">
            <legend>本轮思考</legend>
            <label v-for="opt in [{v:null,label:'模型默认'},{v:true,label:'开启'},{v:false,label:'关闭'}]" :key="opt.label">
              <input type="radio" name="local-think" v-model="thinking" :value="opt.v" :disabled="opt.v !== null && !chosenModel.think_values?.includes(opt.v)"> {{ opt.label }}
            </label>
            <small>{{ chosenModel.think_hint }}</small>
          </fieldset>
        </details>
        <fieldset v-if="ordinaryTurn" class="turn-permissions" :disabled="sending || streaming">
          <legend>本轮权限</legend>
          <label v-for="(option, key) in toolModes" :key="key">
            <input type="radio" name="turn-permission" :value="key" v-model="toolMode" :disabled="key !== 'chat' && chosenModel && !chosenModel.tools" />
            <span>{{ option.label }}</span>
          </label>
          <small aria-live="polite">{{ toolModes[toolMode].detail }}</small>
        </fieldset>
        <details v-if="ordinaryTurn" class="local-tools">
          <summary>本机 MCP 工具 · 本轮已选 {{ toolMode === 'chat' ? 0 : stdioSelection.length }}</summary>
          <router-link to="/settings">管理服务</router-link> · <button type="button" class="sug" @click="loadStdio">刷新工具</button>
          <small v-if="stdioError">{{ stdioError }}</small>
          <fieldset v-for="s in stdioServers" :key="s.id" :disabled="toolMode === 'chat' || sending || streaming">
            <legend>{{ s.label }}</legend><small>{{ s.root }}</small>
            <label v-for="t in s.tools" :key="t.name"><input type="checkbox" :name="t.name" v-model="stdioSelection" :value="s.id + ':' + t.signature" :disabled="!t.readonly">{{ t.name }} · {{ t.description }} {{ t.readonly ? '' : '（未声明只读）' }}</label>
          </fieldset>
        </details>
        <div class="material-toolbar">
          <label v-if="ordinaryTurn" title="只读：根据指定日期返回星期、ISO 周和周年份">
            <input type="checkbox" name="calendar-mcp" :checked="toolMode !== 'chat' && calendarMcp"
                   :disabled="toolMode === 'chat' || sending || streaming" @change="calendarMcp = $event.target.checked">
            本机日历 MCP · 查日期的星期和 ISO 周
          </label>
          <label>任务 <select v-model="reviewMode" :disabled="!!directory || !!scanProgress"><option value="">自由问答</option><option v-for="(d,k) in skills" :key="k" :value="k">{{ d.title }}</option></select></label>
          <input type="file" multiple hidden ref="picker" @change="addFiles(Array.from($event.target.files)); $event.target.value=''">
          <input type="file" webkitdirectory multiple hidden ref="folderPicker" @change="pickFolder">
          <button v-if="canPickFolder && !directory && !scanProgress" type="button" class="sug" @click="folderPicker.click()">选择目录</button>
          <button v-if="!directory && !scanProgress" type="button" class="sug" @click="picker.click()">＋ 添加材料</button>
          <button v-if="activeConv?.portfolio_id || (!activeId && archiveId)" class="sug" @click="chooseEntries">从档案选择</button>
          <button v-if="messages.some(m=>m.materials?.length) && !sending && !streaming" class="cite-toggle" @click="removeMaterialSession">删除此材料会话</button>
          <span v-if="hasScope">仅查勾选 · {{ selected.length }} / 4</span>
          <button v-if="runningTurn || ['pending','running'].includes(lastAttempt?.status)" class="sug" @click="stopTurn">停止本次运行</button>
        </div>
        <p v-if="scanProgress" role="status">{{ scanProgress }} <button class="cite-toggle" @click="cancelScan(); folderPicker.value=''">取消</button></p>
        <section v-if="directory" aria-live="polite">
          <strong>{{ directory.root.name }}</strong> · {{ directory.root.count }} 份可检索文件
          <button v-if="!sending" class="cite-toggle" @click="directory=null;folderTrace=[]">移除目录</button>
          <button v-if="sending" class="sug" @click="stopFolderSelection">停止选材</button>
          <p>发送后由本机模型分层选材，最多读取三份摘录。</p>
          <ul v-if="folderTrace.length"><li v-for="line in folderTrace" :key="line">{{ line }}</li></ul>
        </section>
        <div v-if="reviewMode" class="material-toolbar">
          <label>{{ definition.primary }} <select v-model="primaryId"><option value="">请选择</option>
            <option v-for="(f,index) in selected" :key="f.id" :value="f.id">{{ index+1 }} · {{ f.title }}</option>
          </select></label>
          <span>至少 {{ definition.minimum }} 份材料；其余勾选文件作为{{ definition.other }}。</span>
        </div>
        <div class="scope-list">
          <div v-for="f in materials" :key="f.id" class="material-line">
            <label><input type="checkbox" v-model="f.checked" :disabled="!!f.problem || f.loading || (!f.checked && selected.length>=4)"> {{ f.title }}</label>
            <span v-if="f.problem || f.loading">{{ f.problem || '正在读取' }}</span>
            <button v-else class="cite-toggle" @click="previewFile(f)">{{ f.truncated ? '预览前 32000 字' : '预览' }}</button>
            <button class="cite-toggle" @click="materials=materials.filter(i=>i.id!==f.id)">移除</button>
          </div>
        </div>
        <div class="chat-input">
          <textarea
            v-model="input"
            rows="1"
            :placeholder="reviewMode ? '可选：这次重点核对什么？' : '输入问题…'"
            @keydown.enter.exact.prevent="send()"
            @input="(e) => {
              e.target.style.height = 'auto'
              e.target.style.height = Math.min(e.target.scrollHeight, 140) + 'px'
            }"
          ></textarea>
          <button class="send" aria-label="发送提问" :disabled="!!scanProgress || (!input.trim() && !reviewMode) || sending || streaming" @click="send()">
            <AppIcon name="send" :size="16" />
          </button>
        </div>
        <p class="chat-disclaimer text-faint">回答由当前配置的模型生成，请结合来源核对。</p>
      </footer>
    </section>
  </div>
</template>

<style scoped>
.model-picker { color: var(--ink-2); margin-bottom: .4rem; font-size: .82rem; }
.model-picker summary { width: fit-content; cursor: pointer; color: var(--primary); }
.model-picker fieldset { display: flex; flex-wrap: wrap; align-items: center; gap: .4rem .8rem; border: 0; margin: .45rem 0; padding: 0; }
.model-picker legend { margin-bottom: .25rem; }
.model-picker input { accent-color: var(--primary); }
.local-tools { margin-bottom: .5rem; color: var(--ink-2); font-size: .82rem; }
.local-tools summary { cursor: pointer; }
.local-tools fieldset { border: 1px solid var(--line); }
.local-tools label { display: block; }
.turn-permissions { display: flex; flex-wrap: wrap; align-items: center; gap: .25rem; border: 0; padding: 0; margin: 0 0 .5rem; }
.turn-permissions legend { font-size: .75rem; color: var(--ink-2); margin-bottom: .25rem; }
.turn-permissions label { position: relative; cursor: pointer; }
.turn-permissions input { position: absolute; opacity: 0; }
.turn-permissions span { display: inline-block; padding: .28rem .6rem; border-radius: var(--radius-sm); color: var(--ink-2); font-size: .82rem; }
.turn-permissions input:checked + span { background: var(--primary-soft); color: var(--primary); font-weight: 600; }
.turn-permissions input:focus-visible + span { outline: 2px solid var(--primary); }
.turn-permissions small { margin-inline-start: .35rem; color: var(--ink-2); }
.material-toolbar,.material-line {display:flex;align-items:center;gap:.65rem;flex-wrap:wrap;margin:.35rem 0}
.material-toolbar span,.material-line {font-size:.85rem}
.scope-list {max-height:9rem;overflow:auto}
.source-preview {max-height:50vh;overflow:auto;white-space:pre-wrap;overflow-wrap:anywhere}

.chat-layout {
  display: flex;
  height: 100vh;
  overflow: hidden;
}

/* —— 会话栏 —— */
.conv-rail {
  width: 224px;
  flex-shrink: 0;
  border-right: 1px solid var(--line);
  background: var(--bg-sunken);
  padding: 18px 12px 14px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.new-chat {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 7px;
  border: 1px solid var(--primary);
  background: var(--primary-soft);
  color: var(--primary);
  font-family: var(--font-body);
  font-size: 13.5px;
  font-weight: 600;
  padding: 9px;
  border-radius: var(--radius-md);
  cursor: pointer;
  transition: all var(--dur-fast);
}

.new-chat:hover {
  background: var(--primary);
  color: var(--primary-ink);
  box-shadow: var(--shadow-sm);
}

.conv-list {
  flex: 1;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  gap: 3px;
}

.conv-item {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 2px;
  border: none;
  background: transparent;
  border-radius: var(--radius-sm);
  padding: 8px 10px;
  cursor: pointer;
  text-align: left;
  transition: background var(--dur-fast);
}

.conv-item:hover {
  background: var(--bg-hover);
}

.conv-item.on {
  background: var(--bg-raised);
  box-shadow: var(--shadow-sm);
}

.conv-title {
  font-size: 13px;
  color: var(--ink);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  max-width: 100%;
}

.conv-item.on .conv-title {
  color: var(--primary);
  font-weight: 600;
}

.conv-time {
  font-size: 10.5px;
  color: var(--ink-3);
}

.conv-empty {
  font-size: 12.5px;
  text-align: center;
  padding: 24px 8px;
  line-height: 2;
}

/* —— 主区 —— */
.chat-main {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  background: var(--bg-base);
}

.chat-scroll {
  flex: 1;
  overflow-y: auto;
  padding: 30px 34px 20px;
  scroll-behavior: smooth;
}

/* 空态 */
.chat-hero {
  max-width: 520px;
  margin: 9vh auto 0;
  text-align: center;
}

.hero-orb {
  display: grid;
  place-items: center;
  width: 62px;
  height: 62px;
  margin: 0 auto 18px;
  border-radius: 22px;
  color: var(--primary);
  background: var(--bg-raised);
  border: 1px solid var(--line);
  box-shadow: var(--shadow-md);
  animation: float 5s ease-in-out infinite;
}

.chat-hero h2 {
  font-size: 23px;
  letter-spacing: 0.1em;
  color: var(--ink);
}

.hero-sub {
  margin-top: 8px;
  font-size: 13.5px;
  color: var(--ink-3);
}

.sug-row {
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  gap: 8px;
  margin-top: 24px;
}

.sug {
  border: 1px solid var(--line);
  background: var(--bg-raised);
  color: var(--ink-2);
  font-family: var(--font-body);
  font-size: 13px;
  padding: 7px 14px;
  border-radius: 99px;
  cursor: pointer;
  transition: all var(--dur-fast);
}

.sug:hover {
  color: var(--primary);
  border-color: var(--primary);
  transform: translateY(-1px);
}

/* 消息行 */
.row {
  margin-bottom: 22px;
  display: flex;
  flex-direction: column;
}

.row.user {
  align-items: flex-end;
}

.bubble-user {
  max-width: 78%;
  background: var(--primary);
  color: var(--primary-ink);
  font-size: 14.5px;
  line-height: 1.75;
  padding: 11px 16px;
  border-radius: 18px 18px 4px 18px;
  box-shadow: var(--shadow-sm);
  white-space: pre-wrap;
  word-break: break-word;
}

.ai-head {
  display: flex;
  align-items: center;
  gap: 7px;
  margin-bottom: 8px;
}

.ai-mark {
  display: grid;
  place-items: center;
  width: 26px;
  height: 26px;
  border-radius: 9px;
  background: var(--primary-soft);
  color: var(--primary);
  font-family: var(--font-display);
  font-size: 13px;
  font-weight: 700;
}

.ai-name {
  font-size: 12.5px;
  color: var(--ink-3);
  letter-spacing: 0.1em;
}

/* 工具调用播报小签 */
.tool-chips {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin: 2px 0 8px;
}

.tool-chip {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  color: var(--ink-2);
  background: var(--bg-sunken);
  border: 1px dashed var(--line-strong);
  border-radius: 99px;
  padding: 3px 12px;
  letter-spacing: 0.04em;
}

.attempt-history {
  margin: 0 0 14px;
  display: grid;
  gap: 6px;
}

.attempt-record {
  border: 1px solid var(--line);
  border-radius: 8px;
  padding: 8px 12px;
  font-size: 13px;
  background: var(--bg-sunken);
  overflow-wrap: anywhere;
}

.attempt-record summary { cursor: pointer; }
.attempt-reason, .attempt-count { margin-inline-start: 8px; color: var(--ink-2); }
.attempt-meta { margin: 8px 0; color: var(--ink-2); font-size: 12px; }
.attempt-sources { margin: 6px 0 0; padding-inline-start: 18px; }

.tool-gear {
  font-style: normal;
  color: var(--primary);
  animation: gear-spin 3.2s linear infinite;
}

@keyframes gear-spin {
  to { transform: rotate(360deg); }
}

.tool-enter-active {
  transition: all var(--dur-mid) var(--ease-spring);
}

.tool-enter-from {
  opacity: 0;
  transform: translateY(6px) scale(0.9);
}

.bubble-ai {
  max-width: 92%;
  background: var(--bg-raised);
  border: 1px solid var(--line);
  border-radius: 4px 16px 16px 16px;
  padding: 14px 18px;
  font-size: 14.5px;
  line-height: 1.85;
  box-shadow: var(--shadow-sm);
  word-break: break-word;
}

/* 思考中的墨点 */
.thinking {
  display: inline-flex;
  gap: 5px;
  padding: 4px 0;
}

.thinking i {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--ink-3);
  animation: ink-b 1s ease-in-out infinite;
}

.thinking i:nth-child(2) { animation-delay: 0.15s; }
.thinking i:nth-child(3) { animation-delay: 0.3s; }

@keyframes ink-b {
  0%, 100% { transform: translateY(0); opacity: 0.4; }
  50% { transform: translateY(-5px); opacity: 1; }
}

@keyframes float {
  0%, 100% { transform: translateY(0); }
  50% { transform: translateY(-6px); }
}

/* 引用条 */
.cite-bar {
  margin-top: 8px;
}

.cite-toggle {
  display: inline-flex;
  align-items: center;
  border: 1px solid var(--line);
  background: var(--bg-sunken);
  color: var(--ink-2);
  font-family: var(--font-body);
  font-size: 12px;
  padding: 3px 12px;
  border-radius: 99px;
  cursor: pointer;
  transition: all var(--dur-fast);
}

.cite-toggle:hover {
  color: var(--primary);
  border-color: var(--primary);
}

.cite-cards {
  margin-top: 8px;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.cite-card {
  display: flex;
  gap: 8px;
  align-items: baseline;
  background: var(--bg-sunken);
  border: 1px dashed var(--line);
  border-radius: var(--radius-sm);
  padding: 7px 10px;
  font-size: 12.5px;
  font-family: var(--font-body);
  color: var(--ink-2);
  line-height: 1.65;
  cursor: pointer;
  text-align: left;
  transition: all var(--dur-fast);
}

.cite-card:hover {
  border-color: var(--primary);
  color: var(--ink);
  transform: translateX(2px);
}

/* 引用查看弹窗 */
.modal-mask {
  position: fixed;
  inset: 0;
  z-index: 100;
  background: var(--overlay);
  backdrop-filter: blur(6px);
  display: grid;
  place-items: center;
  padding: 24px;
  animation: mask-in 200ms var(--ease-out);
}

@keyframes mask-in {
  from { opacity: 0; }
}

.cite-viewer {
  width: min(620px, 100%);
  background: var(--bg-raised);
  border: 1px solid var(--line);
  border-radius: var(--radius-lg);
  box-shadow: var(--shadow-lg);
  padding: 16px 18px 14px;
  animation: card-pop 260ms var(--ease-spring);
}

@keyframes card-pop {
  from { opacity: 0; transform: translateY(16px) scale(0.97); }
}

.cv-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 10px;
}

.cv-title {
  font-size: 15px;
  letter-spacing: 0.1em;
  color: var(--ink-2);
}

.cv-close {
  display: grid;
  place-items: center;
  width: 28px;
  height: 28px;
  border: none;
  border-radius: 50%;
  background: transparent;
  color: var(--ink-3);
  cursor: pointer;
}

.cv-close:hover {
  background: var(--bg-hover);
  color: var(--ink);
}

.cv-card {
  box-shadow: none;
}

.cv-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-top: 12px;
}

.cv-time {
  font-size: 11px;
  color: var(--ink-3);
}

.cv-link {
  border: none;
  background: transparent;
  color: var(--primary);
  font-family: var(--font-body);
  font-size: 13px;
  cursor: pointer;
  padding: 4px 8px;
  border-radius: var(--radius-sm);
}

.cv-link:hover {
  background: var(--primary-soft);
}

.cite-no {
  color: var(--primary);
  font-size: 11px;
  flex-shrink: 0;
}

.expand-enter-active {
  transition: all var(--dur-mid) var(--ease-out);
}

.expand-enter-from {
  opacity: 0;
  transform: translateY(-6px);
}

/* 错误 */
.stream-error {
  text-align: center;
  font-size: 13px;
  color: var(--danger);
  background: var(--danger-soft);
  border-radius: var(--radius-md);
  padding: 9px;
  margin: 10px 0;
}

/* 输入区 */
.chat-input-wrap {
  padding: 12px 34px 16px;
  background: linear-gradient(to top, var(--bg-base) 70%, transparent);
}

.chat-input {
  display: flex;
  align-items: flex-end;
  gap: 10px;
  background: var(--bg-raised);
  border: 1px solid var(--line-strong);
  border-radius: var(--radius-lg);
  padding: 10px 10px 10px 16px;
  box-shadow: var(--shadow-md);
  transition: border-color var(--dur-fast), box-shadow var(--dur-fast);
}

.chat-input:focus-within {
  border-color: var(--primary);
  box-shadow: 0 0 0 4px var(--primary-soft), var(--shadow-md);
}

.chat-input textarea {
  flex: 1;
  border: none;
  outline: none;
  resize: none;
  background: transparent;
  font-family: var(--font-body);
  font-size: 14.5px;
  line-height: 1.7;
  color: var(--ink);
  max-height: 140px;
}

.chat-input textarea::placeholder {
  color: var(--ink-3);
}

.send {
  display: grid;
  place-items: center;
  width: 38px;
  height: 38px;
  border: none;
  border-radius: 12px;
  background: var(--primary);
  color: var(--primary-ink);
  cursor: pointer;
  flex-shrink: 0;
  transition: all var(--dur-fast);
}

.send:hover {
  background: var(--primary-hover);
  transform: translateY(-1px);
}

.send:disabled {
  opacity: 0.45;
  cursor: not-allowed;
  transform: none;
}

.chat-disclaimer {
  text-align: center;
  font-size: 11px;
  margin-top: 8px;
  letter-spacing: 0.05em;
}
</style>

<style>
/* Markdown 气泡全局样式(非 scoped,v-html 内容) */
.md-body .md-p {
  margin: 0 0 8px;
}

.md-body .md-p:last-child {
  margin-bottom: 0;
}

.md-body .md-h {
  font-family: var(--font-display);
  font-weight: 700;
  margin: 10px 0 6px;
  font-size: 15px;
}

.md-body .md-ul {
  margin: 4px 0 8px;
  padding-left: 20px;
}

.md-body .md-li {
  margin: 2px 0;
}

.md-body .md-code {
  font-family: var(--font-mono);
  font-size: 0.88em;
  background: var(--code-bg);
  color: var(--code-ink);
  border-radius: 4px;
  padding: 1px 6px;
}

.md-body .md-pre {
  font-family: var(--font-mono);
  font-size: 13px;
  background: var(--code-bg);
  color: var(--code-ink);
  border-radius: var(--radius-md);
  padding: 12px 14px;
  overflow-x: auto;
  margin: 8px 0;
  line-height: 1.6;
}

.md-cite {
  display: inline-grid;
  place-items: center;
  min-width: 16px;
  height: 16px;
  padding: 0 3px;
  margin: 0 1px;
  border-radius: 5px;
  background: var(--primary-soft);
  color: var(--primary);
  font-size: 10px;
  font-weight: 700;
  vertical-align: super;
  line-height: 1;
  cursor: default;
}
</style>

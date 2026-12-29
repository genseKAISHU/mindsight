<script setup>
/**
 * 设置页(/settings): 模型服务面板(CCswitch 式,先测后存)+ 数据导入导出。
 */
import { onMounted, reactive, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import AppIcon from '../components/icons/AppIcons.vue'
import StdioSettings from '../components/StdioSettings.vue'
import BackupPanel from '../components/BackupPanel.vue'
import { getSettings, saveSettings, testSettings, importMarkdown } from '../api/settings'
import { notifyCardChanged } from '../store/appState'

const form = reactive({
  provider: 'ollama',
  ollama_base_url: 'http://localhost:11434',
  ollama_model: '',
  ollama_embed_model: '',
  openai_base_url: '',
  openai_model: '',
  openai_api_key: ''
})
const apiKeySet = ref(false)
const saving = ref(false)
const testing = ref(false)
const testResult = ref(null)
let settingsVersion = 0
watch(form, () => {
  settingsVersion++
  testResult.value = null
}, { deep: true, flush: 'sync' })

const importText = ref('')
const importing = ref(false)

const PROVIDERS = [
  { key: 'ollama', label: 'Ollama', desc: '使用配置的 Ollama 服务地址' },
  { key: 'openai_compat', label: 'OpenAI 兼容', desc: 'DeepSeek / Qwen / GLM 等云端接口' },
  { key: 'mock', label: 'Mock', desc: '无模型环境兜底,回声测试' }
]

async function load() {
  try {
    const { data } = await getSettings()
    Object.assign(form, data)
    apiKeySet.value = data.openai_api_key_set
  } catch (e) {
    ElMessage.error(e.message)
  }
}

function payload() {
  return {
    provider: form.provider,
    ollama_base_url: form.ollama_base_url,
    ollama_model: form.ollama_model,
    ollama_embed_model: form.ollama_embed_model,
    openai_base_url: form.openai_base_url,
    openai_model: form.openai_model,
    openai_api_key: form.openai_api_key || null
  }
}

async function onSave() {
  saving.value = true
  try {
    const { data } = await saveSettings(payload())
    apiKeySet.value = data.openai_api_key_set
    form.openai_api_key = ''
    ElMessage.success({ message: '已保存并即时生效(写入 .env)', duration: 2200 })
  } catch (e) {
    ElMessage.error(e.message)
  } finally {
    saving.value = false
  }
}

async function onTest() {
  testing.value = true
  testResult.value = null
  const version = settingsVersion
  try {
    const { data } = await testSettings(payload())
    if (version === settingsVersion) testResult.value = data
  } catch (e) {
    ElMessage.error(e.message)
  } finally {
    testing.value = false
  }
}

async function onImport() {
  const text = importText.value.trim()
  if (!text) {
    ElMessage.warning('先粘贴导出的 Markdown 内容')
    return
  }
  importing.value = true
  try {
    const { data } = await importMarkdown(text)
    ElMessage.success({ message: `导入 ${data.imported} 张,跳过 ${data.skipped} 张`, duration: 3000 })
    importText.value = ''
    notifyCardChanged()
  } catch (e) {
    ElMessage.error(e.message)
  } finally {
    importing.value = false
  }
}

onMounted(load)
</script>

<template>
  <div class="page">
    <header class="page-head">
      <h1 class="page-title">设置</h1>
      <span class="page-sub">模型服务 · 数据</span>
    </header>

    <!-- 模型服务 -->
    <section class="panel">
      <div class="panel-head">
        <h2 class="panel-title font-display">模型服务</h2>
        <span class="panel-sub mono">LLM PROVIDER</span>
      </div>

      <div class="provider-cards">
        <button
          v-for="p in PROVIDERS"
          :key="p.key"
          class="provider-card"
          :class="{ on: form.provider === p.key }"
          @click="form.provider = p.key"
        >
          <span class="p-name font-display">{{ p.label }}</span>
          <span class="p-desc">{{ p.desc }}</span>
          <i class="p-check" v-if="form.provider === p.key">✓</i>
        </button>
      </div>

      <div v-if="form.provider === 'ollama'" class="form-grid">
        <label class="field">
          <span class="f-label">服务地址</span>
          <input v-model="form.ollama_base_url" class="f-input mono" placeholder="http://localhost:11434" />
        </label>
        <label class="field">
          <span class="f-label">生成模型</span>
          <input v-model="form.ollama_model" class="f-input mono" placeholder="my-qwen-test" />
        </label>
        <label class="field">
          <span class="f-label">向量化模型</span>
          <input v-model="form.ollama_embed_model" class="f-input mono" placeholder="bge-m3" />
          <span class="f-hint">生成与向量化分离配置:qwen35 架构不支持 embedding</span>
        </label>
      </div>

      <div v-else-if="form.provider === 'openai_compat'" class="form-grid">
        <p class="field wide f-hint">测试会向该地址发送多次合成请求，服务商可能计费。启用后，对话内容、检索到的记录及工具结果可能发送到该服务。</p>
        <label class="field wide">
          <span class="f-label">接口地址</span>
          <input v-model="form.openai_base_url" class="f-input mono" placeholder="https://api.deepseek.com/v1" />
        </label>
        <label class="field">
          <span class="f-label">模型名</span>
          <input v-model="form.openai_model" class="f-input mono" placeholder="deepseek-chat" />
        </label>
        <label class="field">
          <span class="f-label">API Key</span>
          <input
            v-model="form.openai_api_key"
            class="f-input mono"
            type="password"
            :placeholder="apiKeySet ? '已设置(留空则不修改)' : 'sk-…'"
          />
          <span class="f-hint">密钥只写入本机 .env,不进 git</span>
        </label>
      </div>

      <div v-else class="mock-note text-faint">Mock 模式:不调用任何外部模型,回答为固定回声,用于无模型环境。</div>

      <div class="action-row">
        <button class="btn ghost" :disabled="testing" @click="onTest">
          {{ testing ? '探测中…' : '测试连通性' }}
        </button>
        <button class="btn solid" :disabled="saving" @click="onSave">
          {{ saving ? '保存中…' : '保存并生效' }}
        </button>
      </div>

      <transition name="expand">
        <div v-if="testResult" class="test-result" :class="{ ok: testResult.ok }">
          <p class="tr-title font-display">
            {{ testResult.ok ? '✓ 连通正常' : '✗ 存在问题' }}
          </p>
          <div v-for="(s, i) in testResult.steps" :key="i" class="tr-row">
            <span class="tr-dot" :class="s.ok ? 'ok' : 'bad'"></span>
            <span class="tr-name">{{ s.name }}</span>
            <span class="tr-ms mono">{{ s.ms }} ms</span>
            <span class="tr-detail" :title="s.detail">{{ s.detail }}</span>
          </div>
        </div>
      </transition>
    </section>

    <!-- 数据 -->
    <section class="panel">
      <div class="panel-head">
        <h2 class="panel-title font-display">数据</h2>
        <span class="panel-sub mono">DATA</span>
      </div>
      <div class="data-row">
        <div class="data-block">
          <AppIcon name="download" :size="20" class="d-icon" />
          <div class="d-text">
            <p class="d-title">导出 Markdown</p>
            <p class="d-sub">全部卡片(类型/情绪/标签)导出为一份 .md 文件</p>
          </div>
          <a class="btn ghost" href="/api/settings/export.md" download>导出</a>
        </div>
        <div class="data-block">
          <AppIcon name="upload" :size="20" class="d-icon" />
          <div class="d-text">
            <p class="d-title">导入 Markdown</p>
            <p class="d-sub">粘贴此前导出的内容,按卡片头重建(时间为导入时刻)</p>
          </div>
        </div>
      </div>
      <textarea
        v-model="importText"
        class="import-area mono"
        rows="6"
        placeholder="### [心情] 2026-10-24 21:32 | 情绪: 平静 | #生活&#10;&#10;内容…"
      ></textarea>
      <div class="action-row">
        <button class="btn solid" :disabled="importing" @click="onImport">
          {{ importing ? '导入中…' : '导入' }}
        </button>
      </div>
    </section>

    <section class="panel"><StdioSettings /></section>

    <section class="panel">
      <div class="panel-head"><h2 class="panel-title font-display">本机备份与恢复</h2></div>
      <BackupPanel />
    </section>

    <!-- 关于 -->
    <section class="panel about">
      <p><span class="font-display about-name">心知 MindSight</span> <span class="mono">v0.3.0</span></p>
      <p class="text-faint">本地优先的个人心情记录与知识管理一体化笔记系统 · FastAPI + Vue3 + MySQL8 + Chroma + Ollama</p>
      <p class="text-faint">规范与交接文档见仓库 <span class="mono">docs/</span> 目录</p>
    </section>
  </div>
</template>

<style scoped>
.provider-cards {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 12px;
  margin: 6px 0 16px;
}

@media (max-width: 860px) {
  .provider-cards {
    grid-template-columns: 1fr;
  }
}

.provider-card {
  position: relative;
  text-align: left;
  border: 1px solid var(--line);
  border-radius: var(--radius-card);
  background: var(--bg-base);
  padding: 13px 15px;
  cursor: pointer;
  font-family: var(--font-body);
  transition: all var(--dur-fast) var(--ease-out);
}

.provider-card:hover {
  border-color: var(--line-strong);
  transform: translateY(-2px);
}

.provider-card.on {
  border-color: var(--primary);
  background: var(--primary-soft);
}

.p-name {
  display: block;
  font-size: 15px;
  font-weight: 700;
  color: var(--ink);
}

.provider-card.on .p-name {
  color: var(--primary);
}

.p-desc {
  display: block;
  margin-top: 3px;
  font-size: 12px;
  color: var(--ink-3);
  line-height: 1.5;
}

.p-check {
  position: absolute;
  right: 12px;
  top: 12px;
  font-style: normal;
  color: var(--primary);
  font-weight: 700;
}

.form-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 14px 16px;
  margin-bottom: 16px;
}

.field.wide {
  grid-column: 1 / -1;
}

.f-label {
  display: block;
  font-size: 12.5px;
  color: var(--ink-2);
  margin-bottom: 6px;
  letter-spacing: 0.04em;
}

.f-input {
  width: 100%;
  border: 1px solid var(--line);
  border-radius: var(--radius-md);
  background: var(--bg-base);
  color: var(--ink);
  font-size: 13.5px;
  padding: 9px 12px;
  outline: none;
  transition: border-color var(--dur-fast), box-shadow var(--dur-fast);
}

.f-input:focus {
  border-color: var(--primary);
  box-shadow: 0 0 0 3px var(--primary-soft);
}

.f-hint {
  display: block;
  margin-top: 5px;
  font-size: 11.5px;
  color: var(--ink-3);
}

.mock-note {
  font-size: 13px;
  padding: 10px 2px 14px;
}

.action-row {
  display: flex;
  gap: 10px;
}

.btn {
  border-radius: 99px;
  font-family: var(--font-body);
  font-size: 13.5px;
  padding: 8px 20px;
  cursor: pointer;
  transition: all var(--dur-fast);
}

.btn.ghost {
  border: 1px solid var(--line-strong);
  background: var(--bg-base);
  color: var(--ink-2);
}

.btn.ghost:hover {
  color: var(--primary);
  border-color: var(--primary);
}

.btn.solid {
  border: none;
  background: var(--primary);
  color: var(--primary-ink);
  font-weight: 600;
}

.btn.solid:hover {
  background: var(--primary-hover);
  transform: translateY(-1px);
}

.btn:disabled {
  opacity: 0.55;
  cursor: wait;
}

.test-result {
  margin-top: 16px;
  border: 1px dashed var(--line-strong);
  border-radius: var(--radius-card);
  background: var(--bg-base);
  padding: 12px 14px;
}

.test-result.ok {
  border-color: var(--success);
}

.tr-title {
  font-size: 14px;
  margin-bottom: 8px;
  color: var(--ink);
}

.tr-row {
  display: flex;
  align-items: baseline;
  gap: 9px;
  font-size: 12.5px;
  padding: 4px 0;
}

.tr-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  flex-shrink: 0;
  align-self: center;
}

.tr-dot.ok { background: var(--success); }
.tr-dot.bad { background: var(--danger); }

.tr-name {
  color: var(--ink-2);
  flex-shrink: 0;
}

.tr-ms {
  color: var(--ink-3);
  font-size: 11px;
  flex-shrink: 0;
}

.tr-detail {
  color: var(--ink-3);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

/* 数据区 */
.data-row {
  display: flex;
  gap: 14px;
  flex-wrap: wrap;
  margin-bottom: 14px;
}

.data-block {
  flex: 1;
  min-width: 260px;
  display: flex;
  align-items: center;
  gap: 12px;
  border: 1px solid var(--line);
  border-radius: var(--radius-card);
  background: var(--bg-base);
  padding: 13px 15px;
}

.d-icon {
  color: var(--primary);
  flex-shrink: 0;
}

.d-title {
  font-size: 14px;
  font-weight: 600;
  color: var(--ink);
}

.d-sub {
  font-size: 11.5px;
  color: var(--ink-3);
  margin-top: 2px;
}

.d-text {
  flex: 1;
}

.import-area {
  width: 100%;
  border: 1px solid var(--line);
  border-radius: var(--radius-md);
  background: var(--bg-base);
  color: var(--ink);
  font-size: 12.5px;
  padding: 10px 12px;
  outline: none;
  resize: vertical;
  min-height: 110px;
  margin-bottom: 12px;
}

.import-area:focus {
  border-color: var(--primary);
}

/* 关于 */
.about p {
  font-size: 13px;
  color: var(--ink-2);
  line-height: 1.9;
}

.about-name {
  font-size: 16px;
  font-weight: 700;
  margin-right: 8px;
  color: var(--ink);
}

.expand-enter-active {
  transition: all var(--dur-mid) var(--ease-out);
}

.expand-enter-from {
  opacity: 0;
  transform: translateY(-6px);
}
</style>

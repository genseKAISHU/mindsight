<script setup>
import { computed, ref, shallowRef } from 'vue'

const file = shallowRef(null)
const summary = ref(null)
const database = ref('')
const confirmed = ref(false)
const busy = ref('')
const notice = ref('')
const restored = ref(null)
const local = ['localhost', '127.0.0.1', '[::1]'].includes(window.location.hostname)
const canRestore = computed(() => summary.value && confirmed.value && !restored.value
  && /^mindsight_restore_[a-z0-9_]{1,46}$/.test(database.value))
const kinds = { absolute: '绝对路径', relative: '相对路径', link: '链接', missing: '未登记位置' }
const tables = { portfolio: '经历', card: '卡片', conversation: '会话', message: '消息' }
const counts = computed(() => Object.entries(tables).map(([name, label]) => ({
  label, count: summary.value?.counts[name] ?? 0,
})))

async function request(path, body) {
  const headers = { 'X-MindSight-Local': 'backup' }
  if (body) headers['Content-Type'] = 'application/octet-stream'
  const response = await fetch('/api/settings/backup/' + path, { method: 'POST', headers, body })
  if (!response.ok) {
    const data = await response.json().catch(() => null)
    throw new Error(typeof data?.detail === 'string' ? data.detail : '本机服务未能完成请求')
  }
  return response
}

function saveFile(blob, name) {
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = name
  link.click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

async function run(label, action) {
  if (busy.value) return
  busy.value = label
  notice.value = ''
  try {
    await action()
  } catch (error) {
    notice.value = error.message
  } finally {
    busy.value = ''
  }
}

function download() {
  run('正在生成备份…', async () => {
    const response = await request('download')
    const name = response.headers.get('Content-Disposition')?.match(/filename="([\w.-]+)"/)?.[1]
    saveFile(await response.blob(), name || 'mindsight-backup.json')
    notice.value = '备份已交给浏览器下载，请确认文件保存位置。'
  })
}

function pick(event) {
  file.value = event.target.files[0] || null
  summary.value = null
  restored.value = null
  confirmed.value = false
  notice.value = ''
}

function check() {
  summary.value = null
  confirmed.value = false
  restored.value = null
  run('正在检查备份…', async () => {
    summary.value = await (await request('check', file.value)).json()
    notice.value = '文件结构已通过检查。恢复时会再验证数据库约束。'
  })
}

function saveManifest() {
  const lines = ['心知 · 原件迁移清单', '这里只列登记信息。请自行复制原件。', '']
  for (const material of summary.value.materials) {
    lines.push(`${material.portfolio} · ${material.titles.join('、')}`,
      `${kinds[material.kind]}  ${material.location || '请根据档案补找原件'}`, '')
  }
  saveFile(new Blob([lines.join('\n')], { type: 'text/plain;charset=utf-8' }), 'mindsight-source-migration.txt')
}

function restore() {
  if (!canRestore.value || busy.value) return
  const params = new URLSearchParams({ database: database.value, fingerprint: summary.value.fingerprint })
  confirmed.value = false
  run('正在恢复到独立库…', async () => {
    try {
      restored.value = await (await request(`restore?${params}`, file.value)).json()
      notice.value = `已恢复到 ${restored.value.database}。`
    } catch (error) {
      if (error instanceof TypeError) {
        throw new Error('连接中断，结果未确认。请先检查目标库，避免重复恢复。')
      }
      throw error
    }
  })
}
</script>

<template>
  <div class="backup-body">
    <p>备份保存档案、已存摘录、草稿、卡片和对话记录。原始文件、模型和设置需要另行迁移。备份包含明文内容，请保存在可信位置。</p>
    <p v-if="!local">请在运行心知的电脑上使用本机地址打开设置。</p>
    <template v-else>
      <button type="button" class="primary" :disabled="!!busy" @click="download">下载备份</button>
      <h3>检查与恢复</h3>
      <label class="field">选择 JSON 备份<input type="file" accept=".json,application/json" :disabled="!!busy" @change="pick"></label>
      <button type="button" :disabled="!file || !!busy" @click="check">检查文件</button>
      <p role="status">{{ busy || notice }}</p>
      <div v-if="summary" class="review">
        <p>格式 v{{ summary.version }} · {{ summary.created_at ? new Date(summary.created_at).toLocaleString() : '生成时间未知' }}</p>
        <ul class="counts"><li v-for="item in counts" :key="item.label">{{ item.count }} {{ item.label }}</li></ul>
        <details>
          <summary>原件迁移清单（{{ summary.materials.length }} 项登记）</summary>
          <p>请另行复制本地原件。网页链接和未登记位置供核对。</p>
          <ul v-if="summary.materials.length" class="materials">
            <li v-for="(item, index) in summary.materials" :key="index">
              <strong>{{ item.portfolio }} · {{ item.titles.join('、') }}</strong>
              <span>{{ kinds[item.kind] }} · {{ item.location || '请根据档案补找原件' }}</span>
            </li>
          </ul>
          <button type="button" :disabled="!summary.materials.length" @click="saveManifest">下载迁移清单</button>
        </details>
        <template v-if="!restored">
          <label class="field">目标空库<input v-model.trim="database" type="text" maxlength="64" :disabled="!!busy"
            placeholder="mindsight_restore_20261222" @input="confirmed = false"></label>
          <p>请先在本机 MySQL 中创建独立空库。恢复后，当前应用仍使用原数据库。</p>
          <label class="confirm"><input v-model="confirmed" type="checkbox" :disabled="!!busy">确认恢复到上面指定的空库</label>
          <button type="button" :disabled="!canRestore || !!busy" @click="restore">恢复到独立库</button>
        </template>
        <p v-else>可以使用独立配置打开恢复库，核对内容后再切换。切换前请保留原配置，并为恢复库配置独立的向量目录。</p>
      </div>
    </template>
  </div>
</template>

<style scoped>
.backup-body { display: grid; justify-items: start; gap: 12px; }
p, .materials span { color: var(--ink-2); font-size: 13px; }
.field { display: grid; gap: 5px; }
input, button { font: inherit; color: var(--ink); }
input:not([type=checkbox]), button { padding: 6px 12px; border: 1px solid var(--line); border-radius: var(--radius-md); background: var(--bg-base); }
button:enabled, summary { cursor: pointer; }
button:disabled { opacity: .55; }
.primary { background: var(--primary); color: var(--primary-ink); }
.review { width: 100%; display: grid; justify-items: start; gap: 12px; border-top: 1px solid var(--line); padding-top: 12px; }
.counts { display: flex; flex-wrap: wrap; gap: 12px; list-style: none; padding: 0; }
.materials { max-height: 15rem; overflow: auto; padding: 0; list-style: none; }
.materials li { display: grid; padding: 6px 0; overflow-wrap: anywhere; }
.confirm { display: flex; gap: 7px; align-items: baseline; }
[role=status]:empty { display: none; }
</style>

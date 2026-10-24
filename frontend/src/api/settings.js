import http from './http'

/** 读当前 LLM/模型配置 */
export function getSettings() {
  return http.get('/settings')
}

/** 保存配置(写 .env 并热生效) */
export function saveSettings(data) {
  return http.put('/settings', data)
}

/** 连通性测试(传表单值,不落盘先测) */
export function testSettings(data) {
  return http.post('/settings/test', data, { timeout: 90000 })
}

/** Markdown 导入(粘贴内容) */
export function importMarkdown(content) {
  return http.post('/settings/import', { content }, { timeout: 120000 })
}

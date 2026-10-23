import http from './http'

/** 六视角定义 */
export function listPerspectives() {
  return http.get('/insights/perspectives')
}

/** 生成一次视角分析(本地模型,可能 30-90 秒) */
export function runInsight(perspective) {
  return http.post('/insights/run', { perspective }, { timeout: 180000 })
}

/** 报告历史 */
export function listInsightReports(limit = 20) {
  return http.get('/insights/reports', { params: { limit } })
}

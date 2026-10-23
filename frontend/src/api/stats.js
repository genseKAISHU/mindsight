import http from './http'

/** 日历热力图: {start, end} 日期串, 返回每日卡片数与均分情绪 */
export function getHeatmap(params) {
  return http.get('/stats/heatmap', { params })
}

/** 情绪曲线: days 天内每日均分与主导情绪 */
export function getMoodCurve(days = 30) {
  return http.get('/stats/mood', { params: { days } })
}

/** 总览: 卡片数/标签数/连续记录天数/今日张数 */
export function getSummary() {
  return http.get('/stats/summary')
}

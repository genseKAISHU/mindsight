import http from './http'

/** 每日回顾: 今天的卡片 + 一张被时间浪冲回来的旧卡 */
export function getDailyReview() {
  return http.get('/review/daily')
}

/** 随机漫步: MMR 多样化的线索流卡片 */
export function getStroll(count = 9) {
  return http.get('/stroll', { params: { count } })
}

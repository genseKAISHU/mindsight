/**
 * 时间展示工具: 手帐风格的中文日期描述。
 */

/** 「10月24日 · 星期五」 */
export function friendlyDate(value) {
  const d = new Date(value)
  const week = ['日', '一', '二', '三', '四', '五', '六'][d.getDay()]
  return `${d.getMonth() + 1}月${d.getDate()}日 · 星期${week}`
}

/** 「21:32」 */
export function clockTime(value) {
  const d = new Date(value)
  const hh = String(d.getHours()).padStart(2, '0')
  const mm = String(d.getMinutes()).padStart(2, '0')
  return `${hh}:${mm}`
}

/** 相对时间: 刚刚 / n 分钟前 / n 小时前 / 昨天 / n 天前 / 日期 */
export function relativeTime(value) {
  const then = new Date(value).getTime()
  const diff = Date.now() - then
  const min = Math.floor(diff / 60000)
  if (min < 1) return '刚刚'
  if (min < 60) return `${min} 分钟前`
  const hour = Math.floor(min / 60)
  if (hour < 24) return `${hour} 小时前`
  const day = Math.floor(hour / 24)
  if (day === 1) return '昨天'
  if (day < 7) return `${day} 天前`
  const d = new Date(value)
  return `${d.getMonth() + 1}月${d.getDate()}日`
}

/** 日期分组键 yyyy-mm-dd(本地时区) */
export function dayKey(value) {
  const d = new Date(value)
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}

/** 是否今天 */
export function isToday(value) {
  return dayKey(value) === dayKey(new Date())
}

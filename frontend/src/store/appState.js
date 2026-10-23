/**
 * 轻量全局状态: 标签树与今日计数。
 * 视图在卡片增删改后调用 notifyCardChanged(),侧边栏监听版本号自动刷新。
 */
import { reactive } from 'vue'
import { listTags } from '../api/cards'
import { listCards } from '../api/cards'

export const appState = reactive({
  /** @type {Array<{id:number,name:string,count:number}>} */
  tags: [],
  todayCount: 0,
  totalCards: 0,
  /** 每次卡片变动 +1,供 watch */
  version: 0,
  loaded: false
})

export async function refreshAppState() {
  try {
    const [tagsResp, cardsResp] = await Promise.all([listTags(), listCards({ page: 1, page_size: 1 })])
    appState.tags = tagsResp.data
    appState.totalCards = cardsResp.data.total
    // 今日张数单独算: 不阻塞,由需要的地方调用 refreshTodayCount
    appState.loaded = true
  } catch {
    /* 后端未就绪时静默,侧边栏显示占位 */
  }
}

export async function refreshTodayCount() {
  try {
    const { data } = await listCards({ page: 1, page_size: 100 })
    const today = new Date().toDateString()
    appState.todayCount = data.items.filter((c) => new Date(c.created_at).toDateString() === today).length
  } catch {
    /* ignore */
  }
}

export function notifyCardChanged() {
  appState.version += 1
  refreshAppState()
  refreshTodayCount()
}

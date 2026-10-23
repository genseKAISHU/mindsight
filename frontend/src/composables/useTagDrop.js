/**
 * 拖标签到卡片: 更新卡片标签并刷新全局状态。
 */
import { ElMessage } from 'element-plus'
import { updateCard } from '../api/cards'
import { notifyCardChanged } from '../store/appState'

export async function applyDroppedTag(card, tag, onUpdated) {
  const nextTags = [...(card.tag_names || []), tag]
  try {
    const { data } = await updateCard(card.id, { tag_names: nextTags })
    ElMessage.success({ message: `已打上 #${tag}`, duration: 1500 })
    onUpdated?.(data)
    notifyCardChanged()
  } catch (e) {
    ElMessage.error(e.message)
  }
}

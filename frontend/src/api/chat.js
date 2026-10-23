import http from './http'

/** 发起提问: 返回 {conversation_id, message_id} */
export function askQuestion(data) {
  return http.post('/chat', data)
}

/** 会话列表 */
export function listConversations() {
  return http.get('/conversations')
}

/** 会话详情(含全部消息) */
export function getConversation(id) {
  return http.get(`/conversations/${id}`)
}

/** 重建向量索引(种子数据/迁移后调用) */
export function reindex() {
  return http.post('/chat/reindex')
}

/**
 * SSE 流式读取回答。
 * @param {number} conversationId 会话 id
 * @param {{onDelta, onTool, onDone, onError, signal}} handlers 逐帧回调与中断信号
 */
export async function streamAnswer(conversationId, { onDelta, onDone, onError, signal }) {
  try {
    const resp = await fetch(`/api/chat/${conversationId}/stream`, {
      headers: { Accept: 'text/event-stream' },
      signal
    })
    if (!resp.ok || !resp.body) {
      throw new Error(`连接失败(${resp.status})`)
    }
    const reader = resp.body.getReader()
    const decoder = new TextDecoder()
    let buffer = ''
    for (;;) {
      const { done, value } = await reader.read()
      if (done) break
      buffer += decoder.decode(value, { stream: true })
      // SSE 帧以空行分隔;每帧是 JSON 文本(后端逐帧 yield,非标准 data: 前缀)
      let idx
      while ((idx = buffer.indexOf('\n')) >= 0) {
        const line = buffer.slice(0, idx).trim()
        buffer = buffer.slice(idx + 1)
        if (!line) continue
        let frame
        try {
          frame = JSON.parse(line)
        } catch {
          continue
        }
        if (frame.type === 'delta' && onDelta) onDelta(frame.text || '')
        else if (frame.type === 'tool' && onTool) onTool(frame)
        else if (frame.type === 'done' && onDone) onDone(frame)
        else if (frame.type === 'error' && onError) onError(frame.detail || '未知错误')
      }
    }
  } catch (e) {
    if (onError) onError(e.message || '连接中断')
  }
}

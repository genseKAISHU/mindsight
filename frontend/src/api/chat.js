import http from './http'

/** 发起提问: 返回 {conversation_id, message_id} */
export function askQuestion(data) {
  return http.post('/chat', data, { headers: { 'X-Mindsight-Local': 'stdio' } })
}

/** 会话列表 */
export function listConversations() {
  return http.get('/conversations')
}

/** 会话详情(含全部消息) */
export function getConversation(id) {
  return http.get(`/conversations/${id}`)
}

export function retryQuestion(conversationId, messageId, data) {
  return http.post(`/conversations/${conversationId}/messages/${messageId}/retry`, data)
}

export function keepPersonalNote(conversationId, messageId) {
  return http.post(`/conversations/${conversationId}/messages/${messageId}/note`)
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
export async function streamAnswer(conversationId, { onDelta, onTool, onDone, onState, onError, signal, questionId, attemptId }) {
  let reader
  try {
    const params = new URLSearchParams()
    if (questionId) params.set('question_id', questionId)
    if (attemptId) params.set('attempt_id', attemptId)
    const suffix = params.size ? `?${params}` : ''
    const resp = await fetch(`/api/chat/${conversationId}/stream${suffix}`, {
      headers: { Accept: 'text/event-stream', 'X-Mindsight-Local': 'stdio' },
      signal
    })
    if (!resp.ok || !resp.body) {
      throw new Error(`连接失败(${resp.status})`)
    }
    reader = resp.body.getReader()
    const decoder = new TextDecoder()
    let buffer = ''
    for (;;) {
      const { done, value } = await reader.read()
      if (done) throw new Error('回答连接提前结束，请重新打开会话核对保存结果')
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
          throw new Error('回答数据格式错误，请重新打开会话核对保存结果')
        }
        if (frame.type === 'delta' && onDelta) onDelta(frame.text || '')
        else if (frame.type === 'tool' && onTool) onTool(frame)
        else if (frame.type === 'done') {
          if (!Number.isSafeInteger(frame.message_id) || frame.message_id < 1) throw new Error('回答缺少保存编号')
          onDone?.(frame)
          return
        }
        else if (frame.type === 'state') {
          onState?.(frame)
          return
        }
        else if (frame.type === 'error') throw new Error(frame.detail || '未知错误')
      }
    }
  } catch (e) {
    if (!signal?.aborted) onError?.(e.message || '连接中断')
  } finally {
    if (reader) {
      await reader.cancel().catch(() => {})
      reader.releaseLock()
    }
  }
}

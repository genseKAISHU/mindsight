/**
 * 轻量 Markdown 渲染(用于 AI 回答气泡):
 * 先全文 HTML 转义,再识别 **粗体**、`行内代码`、```代码块```、
 * 无序列表、标题行,以及 [1] [2] 引用角标(转为 <sup>)。
 * 不引第三方库,输出安全性由「先转义后替换」保证。
 */

function escapeHtml(text) {
  return text
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
}

/** 行内格式: 粗体 / 行内代码 / 引用角标 */
function inline(text) {
  return text
    .replace(/\*\*([^*\n]+)\*\*/g, '<strong>$1</strong>')
    .replace(/`([^`\n]+)`/g, '<code class="md-code">$1</code>')
    .replace(/\[(\d{1,2})\]/g, '<sup class="md-cite" data-cite="$1">$1</sup>')
}

export function renderMarkdown(raw) {
  const escaped = escapeHtml(raw || '')
  const lines = escaped.split('\n')
  const out = []
  let inCode = false
  let listOpen = false

  const closeList = () => {
    if (listOpen) {
      out.push('</ul>')
      listOpen = false
    }
  }

  for (const line of lines) {
    if (line.trim().startsWith('```')) {
      closeList()
      out.push(inCode ? '</code></pre>' : '<pre class="md-pre"><code>')
      inCode = !inCode
      continue
    }
    if (inCode) {
      out.push(line)
      continue
    }
    const heading = line.match(/^(#{1,4})\s+(.*)$/)
    if (heading) {
      closeList()
      out.push(`<div class="md-h">${inline(heading[2])}</div>`)
      continue
    }
    const bullet = line.match(/^\s*[-*·•]\s+(.*)$/)
    if (bullet) {
      if (!listOpen) {
        out.push('<ul class="md-ul">')
        listOpen = true
      }
      out.push(`<li>${inline(bullet[1])}</li>`)
      continue
    }
    closeList()
    if (line.trim() === '') continue
    out.push(`<p class="md-p">${inline(line)}</p>`)
  }
  closeList()
  if (inCode) out.push('</code></pre>')
  return out.join('\n')
}

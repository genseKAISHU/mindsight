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

/** 行内格式: 粗体 / 斜体 / 行内代码 / 链接 / 引用角标 */
function inline(text) {
  return text
    .replace(/\*\*([^*\n]+)\*\*/g, '<strong>$1</strong>')
    .replace(/(?<!\*)\*([^*\n]+)\*(?!\*)/g, '<em>$1</em>')
    .replace(/`([^`\n]+)`/g, '<code class="md-code">$1</code>')
    .replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g, '<a class="md-link" href="$2" target="_blank" rel="noreferrer">$1</a>')
    .replace(/\[(\d{1,2})\]/g, '<sup class="md-cite" data-cite="$1">$1</sup>')
}

export function renderMarkdown(raw) {
  const escaped = escapeHtml(raw || '')
  const lines = escaped.split('\n')
  const out = []
  let inCode = false
  let listType = ''
  let blockquoteOpen = false

  const closeList = () => {
    if (listType) {
      out.push(`</${listType}>`)
      listType = ''
    }
  }

  const closeBlockquote = () => {
    if (blockquoteOpen) {
      out.push('</blockquote>')
      blockquoteOpen = false
    }
  }

  const closeBlocks = () => {
    closeList()
    closeBlockquote()
  }

  for (const line of lines) {
    if (line.trim().startsWith('```')) {
      closeBlocks()
      out.push(inCode ? '</code></pre>' : '<pre class="md-pre"><code>')
      inCode = !inCode
      continue
    }
    if (inCode) {
      out.push(line)
      continue
    }

    if (line.trim() === '') {
      closeBlocks()
      continue
    }

    const heading = line.match(/^(#{1,4})\s+(.*)$/)
    if (heading) {
      closeBlocks()
      out.push(`<div class="md-h md-h-${heading[1].length}">${inline(heading[2])}</div>`)
      continue
    }

    if (/^\s*(\*{3,}|-{3,}|_{3,})\s*$/.test(line)) {
      closeBlocks()
      out.push('<hr class="md-hr">')
      continue
    }

    const quote = line.match(/^\s*(?:>|&gt;)\s?(.*)$/)
    if (quote) {
      closeList()
      if (!blockquoteOpen) {
        out.push('<blockquote class="md-blockquote">')
        blockquoteOpen = true
      }
      out.push(`<p class="md-p">${inline(quote[1])}</p>`)
      continue
    }

    closeBlockquote()

    const bullet = line.match(/^\s*[-*·•]\s+(.*)$/)
    const ordered = line.match(/^\s*\d+[.)]\s+(.*)$/)
    if (bullet) {
      if (listType !== 'ul') {
        closeList()
        out.push('<ul class="md-ul">')
        listType = 'ul'
      }
      out.push(`<li class="md-li">${inline(bullet[1])}</li>`)
      continue
    }

    if (ordered) {
      if (listType !== 'ol') {
        closeList()
        out.push('<ol class="md-ol">')
        listType = 'ol'
      }
      out.push(`<li class="md-li">${inline(ordered[1])}</li>`)
      continue
    }

    closeList()
    out.push(`<p class="md-p">${inline(line)}</p>`)
  }
  closeBlocks()
  if (inCode) out.push('</code></pre>')
  return out.join('\n')
}

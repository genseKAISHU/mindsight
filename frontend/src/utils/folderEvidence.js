// 在浏览器中查找文件，只把用户挑选的片段交给档案编辑器。
const formats = /\.(?:md|txt|rst|c|h|cpp|hpp|py|js|ts|ets|java|kt|vue|ino)$/i
const ignoredDirs = new Set(['node_modules', 'build', 'dist', 'drivers', 'middlewares', 'vendor', 'venv', 'oh_modules', 'target', '__pycache__'])
const maxFileBytes = 1024 * 1024
const scanBudget = 32 * maxFileBytes

export function folderCandidates(files) {
  return Array.from(files).filter(file => {
    const parts = file.webkitRelativePath.split('/')
    return file.size > 0 && file.size <= maxFileBytes && formats.test(file.name)
      && parts.every(part => !part.startsWith('.'))
      && parts.slice(1, -1).every(part => !ignoredDirs.has(part.toLowerCase()))
  })
}

export async function searchFolder(files, query, signal, { bodyOnly = false, previewStart = false } = {}) {
  const terms = [...new Set(query.trim().toLowerCase().split(/\s+/).filter(Boolean))]
  const pathScore = file => bodyOnly ? 0 : terms.filter(term => file.webkitRelativePath.toLowerCase().includes(term)).length
  const ordered = files.map(file => ({ file, score: pathScore(file) }))
    .sort((a, b) => b.score - a.score || a.file.webkitRelativePath.localeCompare(b.file.webkitRelativePath))
  const hits = []
  let bytes = 0, scanned = 0, unreadable = 0
  for (const { file, score } of ordered) {
    signal.throwIfAborted()
    if (bytes + file.size > scanBudget) break
    bytes += file.size
    let lines
    try {
      const buffer = await file.arrayBuffer()
      signal.throwIfAborted()
      let text
      try {
        text = new TextDecoder('utf-8', { fatal: true }).decode(buffer)
      } catch {
        text = new TextDecoder('gb18030', { fatal: true }).decode(buffer)
      }
      if (text.includes('\u0000')) throw new Error('二进制文件')
      lines = text.split(/\r\n|\r|\n/)
    } catch {
      signal.throwIfAborted()
      unreadable++
      continue
    }
    scanned++
    let best = -1, lineScore = 0
    for (let i = 0; !previewStart && i < lines.length; i++) {
      const line = lines[i].toLowerCase()
      const count = terms.filter(term => line.includes(term)).length
      if (count > lineScore) {
        best = i
        lineScore = count
        if (count === terms.length) break
      }
    }
    if (!score && !lineScore && !previewStart) continue
    let start = Math.max(0, best - 2)
    const end = Math.min(lines.length, Math.max(0, best) + 10)
    let excerpt = lines.slice(start, end).join('\n')
    if (!excerpt.trim()) continue
    const location = file.webkitRelativePath
    let rangeEnd = end
    if (best >= 0 && excerpt.length + location.length > 2350) {
      start = best
      rangeEnd = best + 1
      const line = lines[best].toLowerCase()
      const firstMatch = Math.min(...terms.map(term => line.indexOf(term)).filter(i => i >= 0))
      const offset = Math.max(0, firstMatch - 80)
      excerpt = (offset ? '…' : '') + lines[best].slice(offset)
    }
    const prefix = location + ' · L' + (start + 1) + '–' + rangeEnd + '\n'
    if (prefix.length >= 2200 || location.length > 2048) continue
    hits.push({ location, title: file.name.slice(0, 200), score: score + lineScore * 2,
      content: prefix + (excerpt.length + prefix.length > 2400 ? excerpt.slice(0, 2398 - prefix.length) + '…' : excerpt) })
  }
  hits.sort((a, b) => b.score - a.score)
  return { hits: hits.slice(0, 20), total: hits.length, scanned, unreadable, pending: files.length - scanned - unreadable }
}

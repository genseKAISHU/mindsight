// 在浏览器中查找文件，只把用户挑选的片段交给档案编辑器。
const formats = /\.(?:md|txt|rst|c|h|cpp|hpp|py|js|ts|ets|java|kt|vue|ino|scala|sql|ipynb)$/i
const ignoredDirs = new Set(['node_modules', 'build', 'dist', 'drivers', 'middlewares', 'vendor', 'venv', 'oh_modules', 'target', '__pycache__'])
const maxFileBytes = 1024 * 1024
const scanBudget = 32 * maxFileBytes
export const documentFormat = name => name.match(/\.(pdf|docx|doc|pptx)$/i)?.[1].toLowerCase()

export const sourcePath = file => file.webkitRelativePath || file.name
export const evidenceKey = entry => entry.location.trim() + '\n' + entry.content.trim()

export function folderCandidates(files) {
  return Array.from(files).filter(file => {
    const parts = sourcePath(file).split('/')
    const office = documentFormat(file.name)
    return file.size > 0 && file.size <= (office ? scanBudget : /\.ipynb$/i.test(file.name) ? 12 * maxFileBytes : maxFileBytes)
      && (office || formats.test(file.name)) && !file.name.startsWith('~$')
      && parts.every(part => !part.startsWith('.'))
      && parts.slice(1, -1).every(part => !ignoredDirs.has(part.toLowerCase()))
  })
}

export async function readDocument(file, signal) {
  if (!['localhost', '127.0.0.1', '[::1]'].includes(window.location.hostname)) {
    throw new Error('请从本机地址打开网页以读取办公文档')
  }
  const res = await fetch('/api/materials/text?fmt=' + documentFormat(file.name), {
    method: 'POST', headers: { 'Content-Type': 'application/octet-stream' }, body: file, signal
  })
  if (!res.ok) throw new Error((await res.json()).detail || '文档读取失败')
  return (await res.json()).units
}

export async function searchFolder(files, query, signal, { bodyOnly = false, previewStart = false, previewDocumentOnMiss = false, loadDocument = readDocument } = {}) {
  const terms = [...new Set(query.trim().toLowerCase().split(/\s+/).filter(Boolean))]
  const pathScore = file => bodyOnly ? 0 : terms.filter(term => sourcePath(file).toLowerCase().includes(term)).length
  const ordered = files.map(file => ({ file, score: pathScore(file) }))
    .sort((a, b) => b.score - a.score || sourcePath(a.file).localeCompare(sourcePath(b.file)))
  const hits = []
  const errors = []
  let bytes = 0, scanned = 0, unreadable = 0
  for (const { file, score } of ordered) {
    signal.throwIfAborted()
    if (bytes + file.size > scanBudget) continue
    bytes += file.size
    let lines
    try {
      if (documentFormat(file.name) || /\.ipynb$/i.test(file.name)) {
        let units
        if (/\.ipynb$/i.test(file.name)) {
          const notebook = JSON.parse(new TextDecoder('utf-8', { fatal: true }).decode(await file.arrayBuffer()))
          if (!Array.isArray(notebook.cells)) throw new Error('Notebook 缺少单元格')
          units = notebook.cells.flatMap((cell, index) => {
            if (!['code', 'markdown'].includes(cell.cell_type)) return []
            const source = Array.isArray(cell.source) ? cell.source.join('') : cell.source
            return typeof source === 'string' && source.trim()
              ? [{ label: '第 ' + (index + 1) + ' 个单元格（' + (cell.cell_type === 'code' ? '代码' : '笔记') + '）', text: source }]
              : []
          })
          if (!units.length) throw new Error('Notebook 没有可读取的代码或笔记')
        } else {
          units = await loadDocument(file, signal)
        }
        signal.throwIfAborted()
        const ranked = units.map(unit => {
          const text = unit.text.toLowerCase()
          const matches = terms.map(term => text.indexOf(term)).filter(i => i >= 0)
          return { unit, count: matches.length, offset: matches.length ? Math.min(...matches) : 0 }
        }).sort((a, b) => b.count - a.count)
        const best = ranked[0]
        if (best && (score || best.count || previewStart || previewDocumentOnMiss)) {
          const location = sourcePath(file)
          const prefix = location + ' · ' + best.unit.label + '\n'
          const start = Math.max(0, best.offset - 120)
          const end = start + Math.min(1600, 2396 - prefix.length)
          if (location.length <= 2048) hits.push({ location, title: file.name.slice(0, 200),
            previewedOnMiss: previewDocumentOnMiss && terms.length > 0 && !best.count,
            score: score + best.count * 2, content: prefix + (start ? '…' : '') + best.unit.text.slice(start, end)
              + (end < best.unit.text.length ? '…' : '') })
        }
        scanned++
        continue
      }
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
    } catch (error) {
      signal.throwIfAborted()
      unreadable++
      errors.push(sourcePath(file) + ' · ' + (error.message || '读取失败'))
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
    const location = sourcePath(file)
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
  return { hits: hits.slice(0, 20), total: hits.length, scanned, unreadable, errors, pending: files.length - scanned - unreadable }
}

import { documentFormat, readDocument } from './folderEvidence.js'

const maxFiles = 20000
const mib = 1024 * 1024
const comparisonKey = value => value.trim().replaceAll('\\', '/').toLowerCase()
const basename = path => path.split('/').at(-1)
const isAbsolute = path => /^(\/|[a-z]:)/i.test(path)
const validSegment = part => part.trim() && !['.', '..'].includes(part.trim()) && !/[:\\\u0000-\u001f]/.test(part)

export function indexRelinkFolder(files, limit = maxFiles) {
  const names = new Map()
  let skipped = 0
  for (let index = 0; index < Math.min(files.length, limit); index++) {
    const file = files[index]
    const [root, ...segments] = (file.webkitRelativePath || '').split('/')
    const path = segments.join('/')
    if (!segments.length || ![root, ...segments].every(validSegment) || root.length > 255 || path.length > 2048) {
      skipped++
      continue
    }
    const key = basename(comparisonKey(path))
    if (!names.has(key)) names.set(key, [])
    names.get(key).push({ file, root, path, key: file.webkitRelativePath })
  }
  return { names, scanned: Math.min(files.length, limit) - skipped, omitted: Math.max(0, files.length - limit) + skipped }
}

export function relinkRows(entries, index) {
  const groups = new Map()
  for (const entry of entries) {
    const location = entry.location?.trim() || ''
    if (entry.kind !== 'material' || !location || /^[a-z][a-z0-9+.-]*:\/\//i.test(location)) continue
    const previous = entry.current_location
    const groupKey = JSON.stringify([comparisonKey(location), previous?.root, previous?.path])
    if (!groups.has(groupKey)) groups.set(groupKey, { key: entry.id, location, previous, entries: [] })
    groups.get(groupKey).entries.push(entry)
  }
  return Array.from(groups.values(), row => {
    const old = comparisonKey(row.location)
    const current = row.previous && comparisonKey(row.previous.path)
    const keys = new Set([basename(old), ...(current ? [basename(current)] : [])])
    const candidates = Array.from(keys).flatMap(key => index.names.get(key) || []).map(candidate => {
      const path = comparisonKey(candidate.path)
      const full = comparisonKey(candidate.key)
      const exact = (current === path || (!isAbsolute(old) && (old === full || old === path)))
        && (current === path ? current.includes('/') : old.includes('/'))
      const suffix = path.includes('/') && old.endsWith('/' + path) || old.includes('/') && path.endsWith('/' + old)
      const rank = exact ? 2 : suffix ? 1 : 0
      return { ...candidate, rank }
    }).sort((a, b) => b.rank - a.rank || a.key.localeCompare(b.key))
    const exact = candidates.filter(candidate => candidate.rank === 2)
    return { ...row, candidates, suggested: !index.omitted && exact.length === 1 ? exact[0].key : '' }
  })
}

export async function compareExcerpt(entry, file, signal) {
  const [heading, ...body] = entry.content.split(/\r?\n/)
  const label = heading.match(/ · (L\d+[–-]\d+|第 \d+ (?:页|张幻灯片|个单元格（[^）]+）)|正文第 \d+ 段)$/)?.[1]
  const old = body.join('\n').trim()
  const format = documentFormat(file.name)
  if (!label || !old || file.size > (format ? 32 : 1) * mib) return { status: '无法核验保存时的位置' }
  let current
  if (format) {
    current = (await readDocument(file, signal)).find(unit => unit.label === label)?.text
  } else {
    const bytes = await file.arrayBuffer()
    signal.throwIfAborted()
    let text
    try { text = new TextDecoder('utf-8', { fatal: true }).decode(bytes) }
    catch { text = new TextDecoder('gb18030', { fatal: true }).decode(bytes) }
    if (file.name.toLowerCase().endsWith('.ipynb')) {
      const cell = JSON.parse(text).cells?.[Number(label.match(/第 (\d+)/)?.[1]) - 1]
      current = Array.isArray(cell?.source) ? cell.source.join('') : cell?.source
    } else {
      const lineNumbers = label.match(/^L(\d+)[–-](\d+)$/)
      if (lineNumbers && !text.includes('\u0000')) {
        const lines = text.split(/\r\n|\r|\n/)
        if (Number(lineNumbers[2]) <= lines.length) current = lines.slice(Number(lineNumbers[1]) - 1, Number(lineNumbers[2])).join('\n')
      }
    }
  }
  if (typeof current !== 'string') return { status: '新文件未找到保存时的位置' }
  const normalized = value => value.replace(/\r\n?/g, '\n').trim()
  const fragment = normalized(old).replace(/^…|…$/g, '').trim()
  if (!fragment) return { status: '保存时的片段不足以核验' }
  return { status: normalized(current).includes(fragment) ? '对应位置包含已存摘录' : '对应位置与已存摘录有差异',
    current: current.slice(0, 2400) }
}

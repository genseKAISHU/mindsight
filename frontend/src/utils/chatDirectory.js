import { experimentFiles, experimentExcerpt } from './experimentEvidence.js'
import { folderCandidates, searchFolder, sourcePath } from './folderEvidence.js'

// 文件句柄只存在当前页。分支按层展开，模型返回的编号只对这一页有效。
export async function catalogDirectory(selection, signal, progress = () => {}) {
  const root = { name: selection[0]?.webkitRelativePath.split('/')[0] || '目录', children: new Map(), count: 0 }
  const total = selection.length
  for (let start = 0; start < total; start += 384) {
    signal?.throwIfAborted()
    const end = Math.min(start + 384, total)
    const batch = []
    for (let i = start; i < end; i++) batch.push(selection[i])
    for (const file of folderCandidates(batch)) {
      let node = root
      const parts = sourcePath(file).split('/').slice(1)
      for (const name of parts.slice(0,-1)) {
        node.count++
        if (!node.children.has(name)) node.children.set(name, { name, children: new Map(), count: 0 })
        node = node.children.get(name)
      }
      node.count++
      node.children.set(file.name, { name:file.name, file })
    }
    progress(end, total)
    if (end < total) await new Promise(resolve => setTimeout(resolve, 0))
  }
  return { root, excluded: total - root.count }
}

export async function inspectDirectory(catalog, question, signal, choose, report) {
  const { root, excluded } = catalog
  const trace = [], materials = []
  const record = message => { trace.push(message.slice(0, 2490)); report([...trace]) }
  const readPaths = new Set()
  const queue = [{ node: root, path: root.name }]
  const experimental = /实验|评估|训练结果/.test(question)
  if (experimental) {
    const {reports, notebooks} = experimentFiles(root)
    for (const [kind, files] of [['报告', reports], ['Notebook', notebooks]]) {
      if (!files.length) { record('未发现匹配的' + kind + '文件名'); continue }
      const names = files.map(f=>sourcePath(f).slice(-280))
      const {choices, shown} = await choose({question, branch:kind, names})
      signal.throwIfAborted()
      record(kind + '候选 · 本轮展示 ' + shown + ' 项')
      for (const id of choices) {
        if (materials.length >= 3) break
        const file = files[id-1]
        let hit
        try { hit = await experimentExcerpt(file, signal) }
        catch (e) { signal.throwIfAborted(); record('读取失败 · ' + sourcePath(file)); continue }
        if (!hit) { record('无可用实验片段 · ' + sourcePath(file)); continue }
        materials.push({id:crypto.randomUUID(), ...hit, truncated:true})
        readPaths.add(sourcePath(file))
        record('已读摘录 · ' + hit.content.split('\n')[0])
        if (kind === '报告' && notebooks.length) break
      }
    }
    if (materials.length) queue.length = 0
  }
  let pages = 0
  while (queue.length && materials.length < 3) {
    signal.throwIfAborted()
    let { node, path } = queue.shift()
    // 单一路径不需要模型逐层点选。
    while (!node.file && node.children.size === 1) {
      node = node.children.values().next().value
      path += '/' + node.name
    }
    if (node.file) {
      const found = await searchFolder([node.file], question, signal, { previewDocumentOnMiss: true, previewStart: true })
      const hit = found.hits[0]
      if (!hit) { record('未读到正文 · ' + (found.errors[0] || path)); continue }
      // 附件是可追溯的摘录，与后续问答、重试共用同一份快照。
      const bytes = new TextEncoder().encode(hit.content)
      const content = bytes.length <= 1250 ? hit.content : new TextDecoder('utf-8', {ignoreBOM:true}).decode(bytes.slice(0,1247)).replace(/�$/, '') + '…'
      if (!content.includes('\n')) { record('未保留正文 · 定位信息过长：' + path); continue }
      materials.push({ id: crypto.randomUUID(), title: hit.title, content, truncated: true })
      readPaths.add(path)
      record('已读摘录 · ' + hit.content.split('\n')[0])
      continue
    }
    if (pages >= 12) continue
    const priority = item => /报告|论文|作业|实验|总结|readme|notebook/i.test(item.name) ? 0 : 1
    const options = [...node.children.values()].sort((a,b) => priority(a)-priority(b) || a.name.localeCompare(b.name))
    const names = options.slice(0,24).map(item => item.file ? item.name : item.name + '/（' + item.count + ' 份）')
    pages++
    const { choices, shown } = await choose({ question, branch: path.slice(-2048), names })
    signal.throwIfAborted()
    const picked = choices.map(id => options[id-1])
    record('查看 ' + path + ' · 展示 ' + shown + '/' + options.length + ' 项，选中 ' + picked.map(n=>n.name).join('、'))
    const next = picked.map(child => ({node: child, path: path + '/' + child.name}))
    // 先沿首选分支读到一份，再轮到同层其他主题；备选留到队尾。
    if (pages > 1 && next.length) queue.unshift(next.shift())
    queue.push(...next)
  }
  if (!materials.length) throw Error('本轮没有读到可用片段，请查看目录记录。')
  const remaining = [...root.children.values()].map(child => {
    const prefix = root.name + '/' + child.name
    const seen = [...readPaths].filter(path => path === prefix || path.startsWith(prefix + '/')).length
    return { name:child.name, count:(child.file ? 1 : child.count) - seen }
  }).filter(item => item.count).sort((a,b) => b.count-a.count)
  if (remaining.length) record('未读范围 · ' + remaining.slice(0,6).map(item => item.name + '（' + item.count + ' 份）').join('、')
    + (remaining.length > 6 ? '，另有 ' + (remaining.length-6) + ' 项' : ''))
  return { materials, folder: { name: root.name, eligible: root.count, excluded, trace } }
}

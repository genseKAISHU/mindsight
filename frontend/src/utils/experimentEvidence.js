import { documentFormat, readDocument, sourcePath } from './folderEvidence.js'

const metric = /accuracy|acc(?:uracy)?[: =]|loss|score|f1|precision|recall|mse|mae|准确率|损失|精确率|召回率|误差/i
const measured = line => metric.test(line) && /\d/.test(line)
const textOf = value => Array.isArray(value) ? value.join('') : typeof value === 'string' ? value : ''

// 仅检查文件名与目录。各类按主题交错取候选，避免某一周的副本占满名额。
export function experimentFiles(root) {
  const reports = [], notebooks = []
  const walk = node => {
    for (const child of node.children.values()) {
      if (!child.file) { walk(child); continue }
      const f = child.file
      if (/\.ipynb$/i.test(f.name)) notebooks.push(f)
      else if (/报告|总结|实验|report|results/i.test(f.name) && (documentFormat(f.name) || /\.(md|txt)$/i.test(f.name))) reports.push(f)
    }
  }
  walk(root)
  function shortlist(files) {
    const buckets = new Map()
    for (const f of files) {
      const key = sourcePath(f).split('/')[1]
      if (!buckets.has(key)) buckets.set(key, [])
      buckets.get(key).push(f)
    }
    const ordered = []
    while (ordered.length < 16 && [...buckets.values()].some(group => group.length)) {
      for (const group of buckets.values()) if (group.length && ordered.length < 16) ordered.push(group.shift())
    }
    return ordered
  }
  return {reports:shortlist(reports), notebooks:shortlist(notebooks)}
}

export async function experimentExcerpt(file, signal) {
  let label, body
  if (/\.ipynb$/i.test(file.name)) {
    const notebook = JSON.parse(await file.text())
    const candidates = []
    for (const [index,cell] of notebook.cells.entries()) {
      if (cell.cell_type !== 'code') continue
      const code = textOf(cell.source).trim()
      if (!code) continue
      const output = (cell.outputs || []).flatMap(o => textOf(o.text || o.data?.['text/plain']).split(/[\r\n]+/)).filter(Boolean)
      const results = output.filter(measured)
      const score = (results.length ? 12 : 0) + (/evaluat|test_acc|accuracy_score|classification_report/i.test(code) ? 7 : 0)
        + (/\.fit\(|train\(|backward\(/.test(code) ? 4 : 0) + (output.length ? 1 : 0)
      if (score) candidates.push({score,index,code,results,output})
    }
    const best = candidates.sort((a,b)=>b.score-a.score || b.index-a.index)[0]
    if (!best) return null
    label = '第 ' + (best.index+1) + ' 个代码单元格'
    body = '代码节选：\n' + best.code.slice(-380) + '\n已保存输出：\n' +
      ((best.results.length ? best.results : best.output).slice(-2).map(line=>line.slice(-260)).join('\n') || '此单元格无已保存的文本输出')
  } else {
    const units = documentFormat(file.name) ? await readDocument(file,signal) : [{label:'正文', text:await file.text()}]
    const ranked = units.flatMap(unit=>unit.text.split('\n').map(line=>({label:unit.label,line,
      score:(measured(line)?8:0)+(/结果|结论|评估|测试集/.test(line)?3:0)}))).filter(i=>i.line.trim()).sort((a,b)=>b.score-a.score)
    if (!ranked.length) return null
    label = ranked[0].label
    const offset = ranked[0].line.search(metric)
    body = ranked[0].line.slice(Math.max(0,offset-120),Math.max(0,offset-120)+640)
  }
  signal.throwIfAborted()
  return {title:file.name.slice(0,200),content:sourcePath(file)+' · '+label+'\n'+body}
}

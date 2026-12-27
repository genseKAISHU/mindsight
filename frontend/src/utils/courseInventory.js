import {documentFormat, readDocument, sourcePath} from './folderEvidence.js'
import {experimentExcerpt} from './experimentEvidence.js'

export function inventoryIndex(root) {
  const entries = new Map(), notebooks = []
  function walk(node) {
    for (const child of node.children.values()) {
      if (!child.file) { walk(child); continue }
      const file = child.file
      if (/\.ipynb$/i.test(file.name)) notebooks.push(file)
      const match = file.name.match(/实验\s*(\d+(?:\.\d+)*)(?:\s*[-_：:]?\s*)(.*?)\.(?:docx?|pdf|md|txt)$/i)
      if (!match) continue
      const [,number,rawTitle] = match
      const title = rawTitle.replace(/[-_ ]*(?:副本|拷贝|\(\d+\))$/,'').trim() || '实验 '+number
      const key = number+' '+title
      if (!entries.has(key)) entries.set(key,{number,title,files:[]})
      entries.get(key).files.push(file)
    }
  }
  walk(root)
  return {rows:[...entries.values()].sort((a,b)=>a.number.localeCompare(b.number,'en',{numeric:true})), notebooks}
}

function region(file) { return sourcePath(file).split('/').slice(0,-1).join('/') }

export async function investigate(row, notebooks, question, choose, signal) {
  const units = []
  for (const file of row.files) {
    try {
      const body = documentFormat(file.name) ? await readDocument(file,signal) : [{label:'正文',text:await file.text()}]
      for (const u of body) units.push({...u, label:file.name+' · '+u.label})
    } catch (e) { signal.throwIfAborted() }
  }
  const result = {report_note:'', screenshot:false, findings:[]}
  if (!units.length) { result.report_note='报告正文未能读取，无法配对'; return result }
  const refs = file => units.find(u => {
    const name = file.name.toLowerCase()
    const pos = u.text.toLowerCase().indexOf(name)
    return pos >= 0 && (pos === 0 || !/[a-z0-9_.-]/i.test(u.text[pos-1]))
  })
  const local = notebooks.filter(f=>row.files.some(r=>sourcePath(f).startsWith(region(r)+'/')))
  const explicit = notebooks.filter(f=>refs(f))
  const candidates = [...new Set([...explicit,...local])].slice(0,16)
  const pictured = units.find(u=>/截图|结果图/.test(u.text))
  result.screenshot = !!pictured
  const quote = u => u.label+'：'+u.text.trim().slice(0,340)
  const source = units.find(u=>/\.ipynb|运行结果|实验结果/i.test(u.text)) || units.find(u=>u.text.includes(row.title)) || units[0]
  result.report_note = quote(source)+(pictured && pictured!==source ? '\n'+quote(pictured):'')
  if (!candidates.length) {result.report_note+='\n没有可定位的 Notebook 候选';return result}
  const {choices} = await choose({question:question+'。查实验 '+row.number+' '+row.title+' 的代码及已保存结果。',branch:row.title,names:candidates.map(f=>sourcePath(f).slice(-280))})
  const selected = [...new Set([...explicit.filter(f=>candidates.includes(f)),...choices.map(i=>candidates[i-1])])].slice(0,3)
  for (const file of selected) {
    signal.throwIfAborted()
    const ref = refs(file)
    const matched = !!ref && notebooks.filter(f=>f.name.toLowerCase()===file.name.toLowerCase()).length===1
    let excerpt
    try {excerpt = (await experimentExcerpt(file,signal))?.content} catch {signal.throwIfAborted()}
    result.findings.push({path:sourcePath(file),matched,
      reason:matched ? '报告明确点名此文件。'+quote(ref) : ref ? '存在同名文件，版本待确认' : '目录或主题相近，报告未明确指向此文件，归属待确认',
      excerpt:excerpt || '未找到可核对的代码与文本输出'})
  }
  return result
}

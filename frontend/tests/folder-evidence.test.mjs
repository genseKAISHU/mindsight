import test from 'node:test'
import assert from 'node:assert/strict'
import { evidenceKey, folderCandidates, searchFolder } from '../src/utils/folderEvidence.js'

function file(path, bytes) {
  const data = Buffer.from(bytes)
  return { name: path.split('/').at(-1), webkitRelativePath: path, size: data.length, arrayBuffer: async () => data }
}
const signal = () => new AbortController().signal

test('同名文件保留相对路径，中文旧编码材料可按正文找到并定位', async () => {
  const fw = file('竞赛/设备/main.c', Buffer.concat([Buffer.from('1\n2\n3\n'), Buffer.from([0xb4, 0xae, 0xbf, 0xda])]))
  const app = file('竞赛/网关/main.c', 'serial')
  const r = await searchFolder([app, fw], '串口', signal())
  assert.equal(r.scanned, 2)
  assert.equal(r.total, 1)
  assert.equal(r.hits[0].content, '竞赛/设备/main.c · L2–4\n2\n3\n串口')
})

test('隐藏目录、依赖与不支持格式不进入检索，读取失败可继续', async () => {
  const paths = ['竞赛/.git/a.c', '竞赛/Drivers/main.c', '竞赛/a.zip', '竞赛/main.c', '竞赛/log.txt']
  const files = folderCandidates(paths.map(path => file(path, '串口')))
  assert.equal(files.length, 2)
  files[0].arrayBuffer = async () => { throw new Error('文件已移动') }
  const r = await searchFolder(files, '串口', signal())
  assert.equal(r.unreadable, 1)
  assert.equal(r.total, 1)
})

test('文档命中后保存真实页码，单独选择的文件也能定位', async () => {
  const doc = { name: '比赛.pdf', size: 3000000 }
  const files = folderCandidates([doc])
  const loadDocument = async () => [{ label: '第 1 页', text: '封面' }, { label: '第 7 页', text: '共同负责设备调试' }]
  const found = await searchFolder(files, '调试', signal(), { loadDocument })
  assert.equal(found.hits[0].content, '比赛.pdf · 第 7 页\n共同负责设备调试')
})

test('Notebook 搜索单元格源码并保留单元格编号', async () => {
  const notebook = file('课程/练习.ipynb', JSON.stringify({ cells: [
    { cell_type: 'markdown', source: ['# 梯度下降\n', '步长控制更新幅度'] },
    { cell_type: 'code', source: ['learning_rate = 0.1\n', 'weights -= learning_rate * gradient'] },
    { cell_type: 'code', source: ['pass'], outputs: [{ text: '不应收录的输出' }] }
  ] }))
  const result = await searchFolder(folderCandidates([notebook]), 'learning_rate', signal())
  assert.match(result.hits[0].content, /第 2 个单元格（代码）/)
  assert.match(result.hits[0].content, /weights -= learning_rate/)
  assert.doesNotMatch(result.hits[0].content, /不应收录的输出/)
})

test('保存后的正文首尾空白变化不会让同一片段变成新材料', () => {
  const found = { location: '课程/练习.ipynb', content: '第 2 个单元格\nprint(1)\n' }
  const saved = { ...found, content: found.content.trim() }
  assert.equal(evidenceKey(found), evidenceKey(saved))
  assert.notEqual(evidenceKey(found), evidenceKey({ ...saved, content: '另一段原文' }))
})

test('停止后不再返回旧查询，较长片段适合档案对话的实际引用长度', async () => {
  const source = file('竞赛/a.c', 'hello'.repeat(1000))
  await assert.rejects(searchFolder([source], 'hello', AbortSignal.abort()), { name: 'AbortError' })
  const r = await searchFolder([source], 'hello', signal())
  assert.ok(r.hits[0].content.length <= 2400)
  assert.ok(r.hits[0].content.endsWith('…'))
  const tail = await searchFolder([file('项目/a.c', 'x'.repeat(6000) + 'UART')], 'uart', signal())
  assert.ok(tail.hits[0].content.endsWith('UART'))
})

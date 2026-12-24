import assert from 'node:assert/strict'
import test from 'node:test'
import { compareExcerpt, indexRelinkFolder, relinkRows } from '../src/utils/sourceRelink.js'

const file = (path, text = '') => Object.assign(new Blob([text]), { name: path.split('/').at(-1), webkitRelativePath: path })
const material = (id, location) => ({ id, location, kind: 'material' })

test('完整路径识别交付版，旧路径后缀或同名文件保留人工核对', () => {
  const final = '迁移目录/Intelligent_agriculture_final/设备/Core/Src/main.c'
  const former = '迁移目录/former_src/设备/Core/Src/main.c'
  const index = indexRelinkFolder([file(former), file(final)])
  const rows = relinkRows([
    material('1', '旧目录/Intelligent_agriculture_final/设备/Core/Src/main.c'),
    material('2', 'D:\\旧目录\\Intelligent_agriculture_final\\设备\\Core\\Src\\MAIN.C'),
    material('3', 'Core/Src/main.c'), material('4', 'core\\src\\MAIN.C'),
    material('5', '报告.pdf'), material('6', 'https://example.org/file.pdf'),
    material('7', 'Intelligent_agriculture_final/设备/Core/Src/main.c'),
  ], index)
  assert.equal(rows.length, 5)
  assert.equal(rows[0].suggested, '')
  assert.equal(rows[1].suggested, '')
  assert.equal(rows[2].entries.length, 2)
  assert.equal(rows[2].candidates.length, 2)
  assert.equal(rows[2].suggested, '')
  assert.equal(rows[3].candidates.length, 0)
  assert.equal(rows[4].suggested, final)
  assert.equal(relinkRows([rows[4].entries[0]], indexRelinkFolder([file(final), file(former)], 1))[0].suggested, '')
  assert.equal(indexRelinkFolder([file('迁移目录/../main.c')]).omitted, 1)
})

test('同一位置比较区分当前差异和行号缺失', async () => {
  const entry = { content: '旧目录/Core/Src/main.c · L2–2\n发送串口数据' }
  const signal = new AbortController().signal
  assert.match((await compareExcerpt(entry, file('迁移目录/main.c', '注释\r\n发送串口数据\r\n'), signal)).status, /包含/)
  assert.match((await compareExcerpt(entry, file('迁移目录/main.c', '注释\n新实现'), signal)).status, /差异/)
  assert.match((await compareExcerpt(entry, file('迁移目录/main.c', '注释'), signal)).status, /未找到/)
})

import test from 'node:test'
import assert from 'node:assert/strict'
import { loadMaterials } from '../src/utils/materials.js'

test('一份经历读取失败时，其他资料仍可检索并标识失败经历', async () => {
  const archives = [{ id: 1, title: '课程' }, { id: 2, title: '项目' }]
  const result = await loadMaterials(archives, async id => {
    if (id === 2) throw new Error('连接中断')
    return { data: { id, title: '课程', entries: [{ id: 'note', title: '学习笔记' }] } }
  })
  assert.deepEqual(result.failed, ['项目'])
  assert.equal(result.entries[0].title, '学习笔记')
  assert.equal(result.entries[0].portfolioId, 1)
})

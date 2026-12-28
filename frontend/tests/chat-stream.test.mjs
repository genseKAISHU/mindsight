import assert from 'node:assert/strict'
import { after, before, test } from 'node:test'
import { createServer } from 'vite'

let server, streamAnswer
before(async () => {
  server = await createServer({ server: { middlewareMode: true, hmr: false }, appType: 'custom' })
  ;({ streamAnswer } = await server.ssrLoadModule('/src/api/chat.js'))
})
after(() => server.close())

async function observe(t, body) {
  t.mock.method(globalThis, 'fetch', async () => new Response(body))
  const events = []
  await streamAnswer(1, {
    onDelta: text => events.push(['delta', text]),
    onTool: frame => events.push(['tool', frame.name]),
    onDone: frame => events.push(['done', frame.message_id]),
    onError: reason => events.push(['error', reason])
  })
  return events
}

test('工具轨迹到达后仍可接收回答和完成事件', async t => {
  const body = '{"type":"tool","name":"read_sources"}\n\n'
    + '{"type":"delta","text":"有依据的回答"}\n\n{"type":"done","message_id":3}\n\n'
  assert.deepEqual(await observe(t, body), [['tool', 'read_sources'], ['delta', '有依据的回答'], ['done', 3]])
})

test('提前断流必须报告失败', async t => {
  const events = await observe(t, '{"type":"delta","text":"部分内容"}\n\n')
  assert.deepEqual(events.map(e => e[0]), ['delta', 'error'])
})
test('坏帧不能被随后的完成帧掩盖', async t => {
  const events = await observe(t, 'broken\n\n{"type":"done","message_id":2}\n\n')
  assert.deepEqual(events.map(e => e[0]), ['error'])
})
test('成功和失败均只结算一次', async t => {
  const events = await observe(t, '{"type":"error","detail":"模型离线"}\n\n{"type":"done","message_id":2}\n\n')
  assert.deepEqual(events, [['error','模型离线']])
})
test('完成帧包含持久化消息编号', async t => {
  assert.deepEqual(await observe(t, '{"type":"done","message_id":2}\n\n'), [['done',2]])
})

test('缺少保存编号的完成帧被拒绝', async t => {
  const events = await observe(t, '{"type":"done"}\n\n')
  assert.deepEqual(events.map(e => e[0]), ['error'])
})

test('普通对话的流绑定原提问，重连不重新发送权限', async t => {
  let url
  t.mock.method(globalThis, 'fetch', async input => {
    url = input
    return new Response('{"type":"state"}\n\n')
  })
  await streamAnswer(9, { questionId: 12 })
  assert.equal(url, '/api/chat/9/stream?question_id=12')
})

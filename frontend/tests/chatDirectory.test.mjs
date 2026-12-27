import { test } from 'node:test'
import assert from 'node:assert/strict'
import { catalogDirectory, inspectDirectory } from '../src/utils/chatDirectory.js'

function file(path, text='课程实验记录') {
  const bytes = new TextEncoder().encode(text)
  return {name:path.split('/').at(-1), webkitRelativePath:path, size:bytes.length, arrayBuffer:async()=>bytes.buffer}
}
test('大课程目录从多个子目录读到片段，只传当前层名称', async () => {
  const files = Array.from({length:400}, (_,i)=>file(`课程/实验${i%20}/项目${Math.floor(i/20)}/笔记.txt`))
  const catalog = await catalogDirectory([...files,file('课程/.git/config'),file('课程/归档.zip')])
  const calls=[]
  const result = await inspectDirectory(catalog,'整理课程',new AbortController().signal,async page=>{
    calls.push(page)
    assert.ok(page.names.length<=24 && page.names.every(name=>!name.includes('课程/')))
    return {choices:[1,2,3],shown:page.names.length}
  },()=>{})
  assert.equal(result.folder.eligible,400)
  assert.equal(result.folder.excluded,2)
  assert.equal(result.materials.length,3)
  assert.equal(new Set(result.materials.map(m=>m.content.split('/')[1])).size,3)
  assert.ok(calls.length<=12)
})
test('停止后不再读取目录文件',async()=>{
  const control=new AbortController()
  const catalog=await catalogDirectory([file('课程/a.md'),file('课程/b.md')])
  await assert.rejects(inspectDirectory(catalog,'整理',control.signal,async()=>{
    control.abort()
    return {choices:[1],shown:2}
  },()=>{}),{name:'AbortError'})
})

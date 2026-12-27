import {test} from 'node:test'
import assert from 'node:assert/strict'
import {inventoryIndex,investigate} from '../src/utils/courseInventory.js'
import {catalogDirectory} from '../src/utils/chatDirectory.js'

const file=(path,body)=>({name:path.split('/').at(-1),webkitRelativePath:path,text:async()=>body,size:80})
const nb=JSON.stringify({cells:[{cell_type:'code',source:'model.evaluate(test)',outputs:[{text:'test accuracy: 0.91'}]}]})
test('同名主题不同编号分行，归属按报告引用，近邻文件只作候选',async()=>{
  const files=[file('课/第一周/实验5.1-MNIST.md','运行 single.ipynb'),file('课/第二周/实验5.2-MNIST.md','结果截图，要求准确率达到90%'),
    file('课/第一周/single.ipynb',nb),file('课/第二周/another.ipynb',nb)]
  const {rows,notebooks}=inventoryIndex((await catalogDirectory(files)).root)
  assert.deepEqual(rows.map(r=>r.number),['5.1','5.2'])
  const check=r=>investigate(r,notebooks,'实验',async()=>({choices:[1]}),new AbortController().signal)
  assert.equal((await check(rows[0])).findings[0].matched,true)
  const second=await check(rows[1])
  assert.equal(second.screenshot,true)
  assert.equal(second.findings[0].matched,false)
  assert.match(second.findings[0].path,/another.ipynb/)
})

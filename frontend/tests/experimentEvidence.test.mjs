import { test } from 'node:test'
import assert from 'node:assert/strict'
import { experimentExcerpt, experimentFiles } from '../src/utils/experimentEvidence.js'
import { catalogDirectory } from '../src/utils/chatDirectory.js'

const signal = new AbortController().signal
function fake(path, content) {
  return { name:path.split('/').at(-1), webkitRelativePath:path, size:20, text:async()=>content }
}
test('保留评估代码和同格已存结果，不读取图片或执行代码',async()=>{
  const nb = fake('课程/实验.ipynb',JSON.stringify({cells:[
    {cell_type:'markdown',source:'实验目标：准确率达到 99%'},
    {cell_type:'code',source:'import model'},
    {cell_type:'code',source:'model.evaluate(x_test,y_test)',outputs:[{text:['accuracy: 0.82\n']},{data:{'image/png':'omit'}}]}
  ]}))
  const hit=await experimentExcerpt(nb,signal)
  assert.match(hit.content,/第 3 个代码单元格/)
  assert.match(hit.content,/model.evaluate/)
  assert.match(hit.content,/accuracy: 0.82/)
  assert.doesNotMatch(hit.content,/99%|omit/)
})
test('未保存结果时保留缺口',async()=>{
  const nb=fake('课程/训练.ipynb',JSON.stringify({cells:[{cell_type:'code',source:'model.fit(X,y)',outputs:[]}]}))
  assert.match((await experimentExcerpt(nb,signal)).content,/无已保存的文本输出/)
})
test('旧 Word 实验报告与 Notebook 分栏，训练集文本不入候选',async()=>{
  const files=['第七次实验.doc','实验.ipynb','data/positive/102.txt'].map(n=>fake('课程/'+n,''))
  const {root}=await catalogDirectory(files)
  const groups=experimentFiles(root)
  assert.deepEqual(groups.reports,[files[0]])
  assert.deepEqual(groups.notebooks,[files[1]])
})

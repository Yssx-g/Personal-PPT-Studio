'use strict';
const {test}=require('node:test');
const assert=require('node:assert/strict');
const {createCanvas}=require('@napi-rs/canvas');
const {wrap}=require('../engine/compile.cjs');
const ctx=createCanvas(1,1).getContext('2d');
const measure=s=>ctx.measureText(s).width;
function fit(text,sample){
  const limit=measure(sample)+.1;
  const lines=wrap(text,limit);
  assert.equal(lines.join('').replaceAll(' ',''),text.replaceAll(' ',''));
  for(const line of lines) assert.ok(line && measure(line)<=limit,line);
  return lines;
}
test('keep closing punctuation with preceding text',()=>{
  for(const mark of '，。：；？！）》”】、'){
    const lines=fit('甲乙丙丁'+mark+'戊己','甲乙丙丁');
    assert.ok(lines.every(line=>!line.startsWith(mark)));
  }
});
test('keep opening punctuation with following text',()=>{
  for(const mark of '（《“【'){
    const lines=fit('甲乙丙'+mark+'丁戊己','甲乙丙'+mark);
    assert.ok(lines.every(line=>!line.endsWith(mark)));
  }
});
test('avoid a single trailing character or character plus stop',()=>{
  for(const end of ['戊','戊。']){
    const lines=fit('甲乙丙丁'+end,'甲乙丙丁');
    assert.equal(lines.length,2);
    assert.ok(lines.at(-1).replace('。','').length>=2);
  }
});
test('prefer Chinese word boundaries',()=>{
  assert.deepEqual(fit('项目预算表','项目预'),['项目','预算表']);
});
test('keep mixed quantities and Latin words together',()=>{
  for(const token of ['3.25万元','12.5%','40 kg','1,200人','OpenAI']){
    const lines=fit('甲乙丙丁'+token+'完成',token+'甲');
    assert.ok(lines.some(line=>line.includes(token)),lines.join('|'));
  }
});
test('preserve hard breaks and split oversized words by grapheme',()=>{
  assert.deepEqual(wrap('   甲乙',1),['甲','乙']);
  assert.deepEqual(wrap('甲\n\n乙\n',100),['甲','','乙','']);
  assert.deepEqual(wrap('áb́',1),['á','b́']);
});

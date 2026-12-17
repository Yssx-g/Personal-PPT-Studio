'use strict';
const {test}=require('node:test');
const assert=require('node:assert/strict');
const {compile}=require('../engine/compile.cjs');
const svg=require('../engine/svg.cjs');
const theme=require('../themes/academic.json');
const text={type:'text',style:'body',text:'中国 & <AI>'};
function make(b={},box=[50,20,420,80],extra=false){
  const blocks=[{id:'a',...text,...b}],regions=[{id:'a',box}];
  if(extra){blocks.push({id:'b',...text});regions.push({id:'b',box});}
  return compile({title:'示例',slides:[{id:'s',title:'示例',notes:'',blocks}]},{slides:[{id:'s',regions}]},theme,__dirname);
}
test('XML escaping',()=>assert.match(svg(make().slides[0],theme.font),/&amp; &lt;AI&gt;/));
test('wrap Chinese',()=>assert.match(make({text:'四个汉字'},[0,0,60,100]).slides[0].elements[0].text,/^四个\n汉字$/));
test('clipping',()=>assert.throws(()=>make({},[0,0,80,20]),/溢出/));
test('bounds',()=>assert.throws(()=>make({},[1200,0,400,70]),/越界/));
test('overlap',()=>assert.throws(()=>make({},undefined,true),/重叠/));
test('asset missing',()=>assert.throws(()=>make({type:'image',src:'missing.png'}),/缺少素材/));
test('invalid graph',()=>assert.throws(()=>make({type:'chart',values:[20],labels:['A'],max:10,unit:''}),/上限/));
test('bad table',()=>assert.throws(()=>make({type:'table',rows:[['a','b'],['c']]}),/列数/));

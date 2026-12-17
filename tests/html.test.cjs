'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const vm = require('node:vm');
const html = require('../engine/html.cjs');

function generate(t, preview) {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'html-test-'));
  t.after(() => fs.rmSync(root, {recursive:true, force:true}));
  fs.mkdirSync(path.join(root, 'svg'));
  if (preview) {
    fs.mkdirSync(path.join(root, 'previews'));
    fs.writeFileSync(path.join(root, 'previews', '01.png'), 'png');
  }
  const slides = ['cover','last'].map(id => {
    fs.writeFileSync(path.join(root, 'svg', id+'.svg'), '<svg/>');
    return {id, title:'</script><script>alert(1)</script>', notes:'SECRET', elements:[
      {id:'t',type:'text',text:'文字 <b>',x:128,y:72,w:512,h:144},
      {id:'img',type:'image',src:'/private/photo.jpg'},
      {id:'tbl',type:'table',rows:[['A','B']]},
      {id:'c',type:'chart',labels:['甲','乙'],values:[1,1.5],unit:'元',highlight:[1],reference:2}
    ]};
  });
  html({slides}, root);
  return fs.readFileSync(path.join(root, 'deck.html'),'utf8');
}

test('HTML includes only public copy, escapes script boundaries and works without PNG', t => {
  const output = generate(t, false);
  assert.doesNotMatch(output, /SECRET|private\/photo|data:image\/png|<b>/);
  assert.equal(output.match(/<\/script>/g).length,1);
  assert.match(output,/A  ·  B/);
  assert.match(output,/甲  1.0元/);
  assert.match(output,/参考线  2元/);
  assert.match(output,/data:image\/svg\+xml;base64,PHN2Zy8\+/);
});

test('inline viewer handles comparison, element location and navigation to missing preview', t => {
  const output = generate(t, true);
  const node = tag => ({
    tag, children:[], style:{}, classList:{toggle(){}},
    append(...children){this.children.push(...children);},
    replaceChildren(){this.children=[];},
    setAttribute(name, value){this[name]=value;},
    getAttribute(name){return this[name];},
    querySelectorAll(name){return this.children.flatMap(c => c.children.filter(n => n.tag===name));}
  });
  const ui = Object.fromEntries(Array.from(output.matchAll(/id="(\w+)"/g), m => [m[1],node(m[1])]));
  ui.panel.hidden = true;
  const document = {createElement:node, getElementById:id=>ui[id],
    addEventListener(name, fn){this[name]=fn;}};
  vm.runInNewContext(output.match(/<script>([\s\S]*)<\/script>/)[1], {document});
  ui.both.onclick();
  assert.equal(ui.stage.children.length,2);
  assert.equal(ui.stage.children[1].children[0].src,'data:image/png;base64,cG5n');
  ui.inspect.onclick();
  ui.list.children[0].onclick();
  for (const mark of ui.stage.querySelectorAll('i')) {
    assert.equal(mark.hidden,false);
    assert.equal(mark.style.width,'40%');
  }
  document.keydown({key:'ArrowRight',preventDefault(){}});
  assert.equal(ui.png.disabled,true);
  assert.equal(ui.stage.children.length,1);
  assert.equal(ui.save.download,'last.svg');
  ui.index.selectedIndex = 0;
  ui.index.onchange();
  assert.equal(ui.save.download,'cover.svg');
});

'use strict';

const $ = id => document.getElementById(id);
const coords = [...document.querySelectorAll('.coords input')];
const checks = [...document.querySelectorAll('.locks input')];
const labels = {text:'文字', image:'图片', rect:'色块', line:'线条', chart:'图表', table:'表格'};
const num = n => String(n).padStart(2, '0');
const same = (a,b) => JSON.stringify(a) === JSON.stringify(b);
const byId = (list,id) => list.find(item => item.id === id);
const page = () => byId(draft.slides, sid);
const element = () => byId(page().elements, selected[0]);
const locks = (state,id) => Object.hasOwn(state.locks,id) ? state.locks[id] : [];
const locked = key => locks(base,sid).includes(key) || locks(draft,sid).includes(key);
const original = item => byId(byId(base.slides,sid).elements,item.id);
let base, draft, sid, selected = [], comparing = false, oldState, dirty = false, dragged;
let compareRequest = 0;

function message(text, error = false) {
  $('status').textContent = text;
  $('status').classList.toggle('error', error);
}

async function request(url, body) {
  const response = await fetch(url, body ? {
    method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body)
  } : {cache:'no-store'});
  const result = await response.json();
  if (!response.ok || result.error) throw new Error(result.error || '请求失败 ' + response.status);
  return result;
}

function changes() {
  const patch = {order:draft.slides.map(s => s.id), locks:{}, edits:[]};
  for (const slide of draft.slides) {
    const prev = byId(base.slides,slide.id);
    const active = locks(draft,slide.id);
    if (!same([...active].sort(), [...locks(base,slide.id)].sort())) patch.locks[slide.id] = active;
    for (const item of slide.elements) {
      const before = byId(prev.elements,item.id);
      const target = {slide:slide.id, id:item.id};
      if (item.text !== before.text) patch.edits.push({...target, content:{text:item.text}});
      if (!same(item.box,before.box)) patch.edits.push({...target, layout:{box:item.box}});
    }
  }
  return patch;
}

function update() {
  const patch = changes();
  dirty = Boolean(patch.edits.length || Object.keys(patch.locks).length ||
    !same(patch.order,base.slides.map(s => s.id)));
  const invalid = draft.slides.some(s => s.elements.some(e => e.box.some(x => !Number.isFinite(x))));
  $('dirty').textContent = invalid ? '请补全坐标' : dirty ? '有未保存修改' : '已保存';
  $('save').disabled = !dirty || invalid;
  $('reset').disabled = !dirty;
  $('restore').disabled = dirty || !$('history').value;
  const item = element();
  $('undoElement').disabled = !item || same(item,original(item));
}

function initialize(state) {
  base = state;
  draft = structuredClone(base);
  sid = byId(draft.slides,sid)?.id || draft.slides[0].id;
  $('version').textContent = state.version;
  $('total').textContent = ' / ' + state.slides.length;
  $('downloadLabel').textContent = '下载已保存的 ' + state.version;
  for (const [id,file] of Object.entries({pptx:'deck.pptx',html:'deck.html',archive:'archive.zip'})) {
    $(id).href = '/download/' + encodeURIComponent(state.version) + '/' + file;
    $(id).download = file;
  }
  const history = state.versions.filter(v => v !== state.version).reverse();
  $('history').replaceChildren(...history.map(v => new Option(v,v)));
  $('history').disabled = $('compare').disabled = !history.length;
  if (!history.length) $('history').add(new Option('暂无旧版',''));
  stopCompare();
  storyboard();
  selectPage(sid);
}

function reorder(id,to) {
  const slides = draft.slides;
  const from = slides.findIndex(s => s.id === id);
  if (from < 0 || to < 0 || to >= slides.length || from === to) return;
  slides.splice(to,0,...slides.splice(from,1));
  storyboard();
  selectPage(id);
  message('页序已调整，保存新版本后生效。');
}

function storyboard() {
  $('pages').replaceChildren();
  draft.slides.forEach((slide,i) => {
    const button = document.createElement('button');
    button.className = 'page';
    button.draggable = true;
    button.title = slide.title;
    const number = document.createElement('small'), title = document.createElement('span');
    const img = new Image();
    img.src = slide.preview;
    img.alt = '';
    img.draggable = false;
    number.textContent = num(i+1);
    title.textContent = slide.title;
    button.append(number,img,title);
    button.onclick = () => selectPage(slide.id);
    button.ondragstart = event => {
      dragged = slide.id;
      event.dataTransfer.effectAllowed = 'move';
      event.dataTransfer.setData('text/plain',slide.id);
    };
    button.ondragover = event => {
      if (!dragged) return;
      event.preventDefault();
      button.classList.add('target');
    };
    button.ondragleave = () => button.classList.remove('target');
    button.ondragend = () => {
      dragged = null;
      for (const node of $('pages').children) node.classList.remove('target');
    };
    button.ondrop = event => {
      event.preventDefault();
      button.classList.remove('target');
      reorder(dragged,i);
      dragged = null;
    };
    $('pages').append(button);
  });
}

function selectPage(id) {
  sid = id;
  const slide = page(), i = draft.slides.indexOf(slide);
  Array.from($('pages').children).forEach((node,n) => node.setAttribute('aria-current',String(n === i)));
  $('pages').children[i].scrollIntoView({block:'nearest',inline:'nearest'});
  $('title').textContent = num(i+1) + '  /  ' + slide.title;
  $('up').disabled = !i;
  $('down').disabled = i === draft.slides.length-1;
  $('image').src = slide.preview;
  $('caption').textContent = '当前版本 · ' + base.version;
  $('elements').replaceChildren(new Option('选择元素',''), ...slide.elements.map(e =>
    new Option((labels[e.type] || e.type) + ' · ' + e.id + (e.text ? '  ' + e.text.slice(0,15) : ''),e.id)));
  for (const box of checks) box.checked = locks(draft,sid).includes(box.value);
  select([]);
  if (comparing) displayOld();
}

function select(ids) {
  selected = ids;
  const item = element();
  $('count').textContent = '已选 ' + ids.length;
  $('elements').value = item?.id || '';
  $('copyLabel').hidden = typeof item?.text !== 'string';
  $('copy').value = item?.text ?? '';
  $('copy').disabled = locked('content');
  $('geometry').disabled = !item || locked('layout');
  coords.forEach((input,i) => { input.value = item?.box[i] ?? ''; });
  mark();
  update();
  if (ids.length > 1) message('已框选 ' + ids.length + ' 个元素，实线为当前编辑项。可在元素列表切换。');
}

function position(node,[x,y,w,h]) {
  Object.assign(node.style,{left:Math.min(x,x+w)/12.8+'%', top:Math.min(y,y+h)/7.2+'%',
    width:Math.abs(w)/12.8+'%', height:Math.abs(h)/7.2+'%'});
}

function mark() {
  $('marks').replaceChildren();
  selected.forEach((id,i) => {
    const box = byId(page().elements,id).box;
    if (!box.every(Number.isFinite)) return;
    const node = document.createElement('i');
    if (i) node.className = 'other';
    position(node,box);
    $('marks').append(node);
  });
}

let origin;
function point(event) {
  const r = $('canvas').getBoundingClientRect();
  const clamp = x => Math.max(0,Math.min(1,x));
  return [1280*clamp((event.clientX-r.left)/r.width),720*clamp((event.clientY-r.top)/r.height)];
}
$('canvas').onpointerdown = event => {
  if (!draft || event.button !== 0 || !event.isPrimary) return;
  $('canvas').setPointerCapture(event.pointerId);
  origin = point(event);
};
$('canvas').onpointermove = event => {
  if (!origin || !event.isPrimary) return;
  const [x,y] = point(event);
  $('marquee').hidden = false;
  position($('marquee'),[...origin,x-origin[0],y-origin[1]]);
};
$('canvas').onpointercancel = () => { origin = null; $('marquee').hidden = true; };
$('canvas').onpointerup = event => {
  if (!origin || !event.isPrimary) return;
  const [x,y] = point(event), [ax,ay] = origin;
  origin = null;
  $('marquee').hidden = true;
  const click = Math.hypot(x-ax,y-ay)<6;
  const hits = [...page().elements].reverse().filter(({box:[l,t,w,h]}) =>
    click ? x >= Math.min(l,l+w)-3 && x <= Math.max(l,l+w)+3 &&
            y >= Math.min(t,t+h)-3 && y <= Math.max(t,t+h)+3 :
      Math.min(x,ax) <= l+w/2 && l+w/2 <= Math.max(x,ax) &&
      Math.min(y,ay) <= t+h/2 && t+h/2 <= Math.max(y,ay));
  select((click ? hits.slice(0,1) : hits).map(e => e.id));
};

$('elements').onchange = event => select(event.target.value ? [event.target.value] : []);
$('copy').oninput = event => { element().text = event.target.value; update(); };
coords.forEach((input,i) => {
  input.oninput = () => {
    element().box[i] = input.valueAsNumber;
    mark();
    update();
  };
});
$('undoElement').onclick = () => {
  Object.assign(element(),structuredClone(original(element())));
  select(selected);
};
for (const box of checks) box.onchange = () => {
  draft.locks[sid] = checks.filter(c => c.checked).map(c => c.value);
  select(selected);
  message(!box.checked && locks(base,sid).includes(box.value) ?
    '请先保存解锁后的版本，再编辑原先锁定的内容。' : '锁定设置将在保存后生效。');
};
$('up').onclick = () => reorder(sid,draft.slides.indexOf(page())-1);
$('down').onclick = () => reorder(sid,draft.slides.indexOf(page())+1);
$('reset').onclick = () => {
  if (confirm('放弃所有未保存的修改？')) { initialize(base); message('已撤销未保存的修改。'); }
};

function stopCompare() {
  compareRequest++;
  comparing = false;
  $('stage').classList.remove('pair');
  $('old').hidden = true;
  $('compare').setAttribute('aria-pressed','false');
  $('compare').textContent = '对照';
}

function displayOld() {
  const old = byId(oldState.slides,sid);
  $('oldCaption').textContent = '历史版本 · ' + oldState.version;
  $('before').hidden = !old;
  $('missing').hidden = Boolean(old);
  if (old) $('before').src = old.preview;
}

async function compare() {
  const version = $('history').value;
  if (!version) return;
  stopCompare();
  const token = compareRequest;
  try {
    const result = await request('/api/state?v=' + encodeURIComponent(version));
    if (token !== compareRequest) return;
    oldState = result;
    comparing = true;
    displayOld();
    $('stage').classList.add('pair');
    $('old').hidden = false;
    $('compare').setAttribute('aria-pressed','true');
    $('compare').textContent = '退出对照';
    message('按页面 ID 对照两个已保存版本，未保存的编辑不改变底图。');
  } catch (error) { if (token === compareRequest) message(error.message,true); }
}
$('compare').onclick = () => comparing ? stopCompare() : compare();
$('history').onchange = compare;

async function publish(action, data) {
  document.querySelector('main').inert = document.querySelector('header').inert = true;
  message('正在构建并检查新版本，请稍候…');
  try {
    const state = await request('/api/'+action,{expected:base.version,...data});
    initialize(state);
    message('已生成 ' + state.version + '，请检查画面并完成独立终审。');
  } catch (error) { message(error.message,true); }
  finally { document.querySelector('main').inert = document.querySelector('header').inert = false; }
}
$('save').onclick = () => publish('apply',{patch:changes()});
$('restore').onclick = () => {
  const version = $('history').value;
  if (confirm('将 ' + version + ' 恢复为新版本？已有版本会保留。')) publish('restore',{version});
};
window.addEventListener('beforeunload', event => {
  if (dirty) { event.preventDefault(); event.returnValue = true; }
});
document.querySelector('main').inert = true;
request('/api/state').then(state => {
  initialize(state);
  document.querySelector('main').inert = false;
  message('拖动缩略图调整页序，或在画布上选择元素。');
}).catch(error => message(error.message,true));

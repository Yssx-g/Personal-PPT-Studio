'use strict';
const fs = require('node:fs');
const path = require('node:path');
const {chartNumbers} = require('./numbers.cjs');

// Whitelist only the visible content and geometry. Never serialize speaker notes or asset paths.
function inspect({type, id, x, y, w, h, ...e}) {
  let copy = '';
  if (type === 'text') copy = e.text;
  if (type === 'table') copy = e.rows.map(row => row.join('  ·  ')).join('\n');
  if (type === 'chart') {
    const {label} = chartNumbers(e);
    const lines = e.labels.map((name, i) => name + '  ' + label(e.values[i]) + (e.unit || ''));
    if (e.reference !== undefined) lines.push('参考线  ' + e.reference + (e.unit || ''));
    copy = lines.join('\n');
  }
  return {type, id, x, y, w, h, copy};
}

function viewer(pages) {
  const byId = id => document.getElementById(id);
  const create = tag => document.createElement(tag);
  const index = byId('index'), list = byId('list'), stage = byId('stage');
  const modes = ['svg', 'png', 'both'];
  const names = {rect:'色块', line:'线条', text:'文字', image:'图片', chart:'图表', table:'表格'};
  const number = n => String(n).padStart(2, '0');
  let current = 0, mode = 'svg';
  pages.forEach((page, i) => {
    const item = create('option');
    item.textContent = number(i + 1) + '   ' + page.title;
    index.append(item);
  });

  function locate(element) {
    for (const mark of stage.querySelectorAll('i')) {
      mark.hidden = !element;
      if (!element) continue;
      const {x,y,w,h} = element;
      Object.assign(mark.style, {
        left: Math.min(x,x+w)/12.8+'%', top: Math.min(y,y+h)/7.2+'%',
        width: Math.abs(w)/12.8+'%', height: Math.abs(h)/7.2+'%'
      });
    }
  }

  function show(i, nextMode = mode) {
    current = Math.min(pages.length - 1, Math.max(0, i));
    const page = pages[current];
    index.selectedIndex = current;
    mode = page.png ? nextMode : 'svg';
    for (const key of modes) {
      byId(key).disabled = key !== 'svg' && !page.png;
      byId(key).setAttribute('aria-pressed', String(mode === key));
    }
    byId('status').textContent = page.png ? '←  →   翻页' : '此页仅有 SVG';
    byId('save').href = page.svg;
    byId('save').download = page.id + '.svg';
    byId('previous').disabled = current === 0;
    byId('next').disabled = current === pages.length - 1;
    byId('count').textContent = number(current+1) + ' / ' + number(pages.length);
    stage.replaceChildren();
    stage.classList.toggle('pair', mode === 'both');
    for (const key of mode === 'both' ? ['svg','png'] : [mode]) {
      const frame = create('figure'), img = create('img'), mark = create('i');
      img.src = page[key];
      img.alt = page.title + ' · ' + key.toUpperCase();
      mark.hidden = true;
      frame.append(img, mark);
      if (mode === 'both') {
        const caption = create('figcaption');
        caption.textContent = key === 'svg' ? 'SVG' : 'PPTX 实渲染';
        frame.append(caption);
      }
      stage.append(frame);
    }
    list.replaceChildren();
    list.scrollTop = 0;
    for (const element of page.elements) {
      const {type, id, copy, x, y, w, h} = element;
      const row = create('button'), label = create('strong'), position = create('small');
      label.textContent = names[type] + '  /  ' + id;
      position.textContent = 'x ' + x + '   y ' + y + '    ·    ' + w + ' × ' + h + ' px';
      row.append(label, copy, position);
      row.onclick = () => {
        const active = row.getAttribute('aria-pressed') !== 'true';
        for (const item of list.children) item.setAttribute('aria-pressed', String(active && item === row));
        locate(active ? element : null);
      };
      list.append(row);
    }
  }
  index.onchange = () => show(index.selectedIndex);
  for (const key of modes) byId(key).onclick = () => show(current, key);
  byId('previous').onclick = () => show(current-1);
  byId('next').onclick = () => show(current+1);
  byId('inspect').onclick = () => {
    const panel = byId('panel');
    panel.hidden = !panel.hidden;
    byId('inspect').setAttribute('aria-expanded', String(!panel.hidden));
    if (panel.hidden) show(current);
  };
  const full = byId('full');
  full.hidden = !document.fullscreenEnabled;
  full.onclick = () => document.fullscreenElement ? document.exitFullscreen() : document.documentElement.requestFullscreen();
  document.onfullscreenchange = () => {
    full.textContent = document.fullscreenElement ? '退出全屏' : '全屏';
  };
  document.addEventListener('keydown', event => {
    if (event.altKey || event.ctrlKey || event.metaKey || event.target === index) return;
    const targets = {ArrowLeft:current-1, ArrowRight:current+1, PageUp:current-1,
      PageDown:current+1, Home:0, End:pages.length-1};
    if (Object.hasOwn(targets, event.key)) {
      event.preventDefault();
      show(targets[event.key]);
    }
  });
  show(0);
}

const style = `
*{box-sizing:border-box} [hidden]{display:none!important}
body{margin:0;height:100vh;height:100dvh;display:flex;flex-direction:column;background:#e8ebe8;color:#1b302b;font:14px/1.5 system-ui,sans-serif}
header,footer,nav,main{display:flex;align-items:center;gap:8px}
header,footer{padding:12px 2vw;background:#fafbf8;flex-wrap:wrap;justify-content:space-between}
header{border-bottom:1px solid #ccd6cf}footer{border-top:1px solid #ccd6cf}
button,a,select{font:inherit;cursor:pointer;color:inherit;border:0;background:none;padding:8px 13px;border-radius:6px;text-decoration:none}
select{width:min(30vw,400px);text-overflow:ellipsis;font-weight:600}
button:enabled:hover,a:hover,select:hover{background:#dbe7e1}
button:disabled{opacity:.4;cursor:default}
#mode{background:#e9eeeb;border-radius:8px;padding:3px;gap:1px}
#mode button[aria-pressed=true],#inspect[aria-expanded=true]{background:#185643;color:white}
main{flex:1;min-height:0;gap:0;align-items:stretch}
#stage{flex:1;min-width:0;display:flex;justify-content:center;align-items:center;gap:20px;container-type:size;margin:30px}
figure{margin:0;position:relative;width:min(100cqw,177.7778cqh);box-shadow:0 7px 26px #23382c1c}
.pair figure{width:min(calc(50cqw - 14px),177.7778cqh)}
@container (aspect-ratio < 16/9){.pair figure{width:min(100cqw,calc(88.8889cqh - 30px))}}
#stage.pair{gap:28px;flex-wrap:wrap;align-content:center}
figure img{display:block;width:100%;aspect-ratio:16/9}
figcaption{position:absolute;top:100%;width:100%;text-align:center;font-size:12px;padding-top:3px}
i{position:absolute;min-width:2px;min-height:2px;outline:2px solid #fb582e;background:#fb582e17;box-shadow:0 0 0 3px white}
aside{display:flex;flex-direction:column;background:#fafbf8;width:min(320px,34vw);border-left:1px solid #ccd6cf}
h2{font-size:15px;margin:16px}
#list{overflow:auto}
#list button{border-radius:0;width:100%;display:block;padding:14px 16px;text-align:left;white-space:pre-wrap;overflow-wrap:anywhere;border-top:1px solid #dde3df;user-select:text}
#list button[aria-pressed=true]{background:#ffede3;box-shadow:inset 3px 0 #fb582e}
strong,small{display:block;font-size:12px;color:#50685d}strong{margin-bottom:5px}small{margin-top:5px}
#count{font-variant-numeric:tabular-nums;letter-spacing:.08em}
@media(max-width:740px){header,footer{padding:6px;gap:4px}select{width:100%}button,a{padding:7px 8px}nav{gap:2px}main{flex-direction:column}aside{width:100%;height:40%}#stage{margin:24px 10px}#status{font-size:11px}body{font-size:12px}}
`;

module.exports = (scene, dist) => {
  const pages = scene.slides.map((slide, i) => {
    if (!/^[a-zA-Z][a-zA-Z0-9_-]*$/.test(slide.id)) throw new Error('Invalid slide id');
    const svg = path.join(dist, 'svg', slide.id + '.svg');
    const png = path.join(dist, 'previews', String(i+1).padStart(2,'0') + '.png');
    return {id:slide.id, title:slide.title, elements:slide.elements.map(inspect),
      svg:'data:image/svg+xml;base64,' + fs.readFileSync(svg,'base64'),
      png:fs.existsSync(png) ? 'data:image/png;base64,' + fs.readFileSync(png,'base64') : null};
  });
  const json = JSON.stringify(pages).replaceAll('<', '\\u003c');
  fs.writeFileSync(path.join(dist, 'deck.html'), `<!doctype html>
<html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>演示与核验 · Personal PPT Studio</title><style>${style}</style>
<body><header><select id="index" aria-label="跳转页面"></select>
<nav id="mode" aria-label="显示模式"><button id="svg">SVG</button><button id="png">实渲染</button><button id="both">对照</button></nav>
<nav><button id="inspect" aria-controls="panel" aria-expanded="false">检查元素</button><a id="save">下载 SVG ↓</a></nav></header>
<main><section id="stage" aria-label="幻灯片"></section><aside id="panel" hidden><h2>点击元素定位 · 1280 × 720</h2><div id="list"></div></aside></main>
<footer><small id="status"></small><nav><button id="previous">← 上一页</button><span id="count" aria-live="polite"></span><button id="next">下一页 →</button></nav><button id="full">全屏</button></footer>
<script>(${viewer})(${json});</script></body></html>`);
};

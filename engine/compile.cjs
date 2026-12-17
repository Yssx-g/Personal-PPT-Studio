'use strict';
const {chartNumbers} = require('./numbers.cjs');
const fs = require('node:fs');
const path = require('node:path');
const {createCanvas,GlobalFonts}=require('@napi-rs/canvas');
const ctx=createCanvas(1,1).getContext('2d');
const seg=new Intl.Segmenter('zh',{granularity:'grapheme'});
const width=s=>ctx.measureText(s).width;
const words=new Intl.Segmenter('zh',{granularity:'word'});
const opening=/[（《〈「『【〔〖“‘([{]$/u;
const closing=/^[，。！？；：、）》〉」』】〕〗”’…％,.!?;:%)\]}]/u;
const quantity=/[+−-]?\d+(?:[,.]\d+)*(?:[ \t]*(?:个百分点|亿元|万元|万人|小时|分钟|公里|千克|公斤|厘米|毫米|平方米|[元万亿年月日天周岁时分秒人次件个台套本张家项倍吨米克度％%℃‰]|[a-zA-Z]+[²³]?))?/gu;

function wrapParagraph(text,limit){
  text=text.trimEnd();
  if(!text || width(text)<=limit) return [text];
  const chars=Array.from(seg.segment(text),g=>g.segment);
  const offsets=[0];
  for(const c of chars) offsets.push(offsets.at(-1)+c.length);
  const penalties=new Map();
  function protect(start,token,cost){
    if(width(token)>limit) return;
    for(let i=start+1;i<start+token.length;i++)
      penalties.set(i,Math.max(cost,penalties.get(i)||0));
  }
  for(const w of words.segment(text))
    if(w.isWordLike && w.segment.length>1) protect(w.index,w.segment,65);
  for(const m of text.matchAll(quantity)) protect(m.index,m[0],300);
  for(const m of text.matchAll(/[A-Za-z0-9_]+(?:[.'’-][A-Za-z0-9_]+)*/gu))
    protect(m.index,m[0],300);

  // Score complete line sequences so a bad last line can move an earlier break.
  const n=chars.length,score=Array(n+1).fill(Infinity),next=[];
  score[n]=0;
  for(let i=n-1;i>=0;i--){
    if(!chars[i].trim()){score[i]=score[i+1];next[i]=i+1;continue;}
    for(let j=i+1;j<=n;j++){
      const line=text.slice(offsets[i],offsets[j]);
      const used=width(line);
      if(used>limit && j>i+1) break;
      if(!chars[j-1].trim() && j<n) continue;
      let cost=100+score[j]+(penalties.get(offsets[j])||0);
      if(closing.test(line)||opening.test(line)) cost+=1000;
      if(j<n) cost+=10*(1-used/Math.max(1,limit))**2;
      else if(i && (j-i===1 || (j-i===2 && closing.test(chars[j-1])))) cost+=80;
      if(cost<=score[i]){score[i]=cost;next[i]=j;}
    }
  }
  const lines=[];
  for(let i=0;i<n;i=next[i]){
    const line=text.slice(offsets[i],offsets[next[i]]).trimEnd();
    if(line) lines.push(line);
  }
  return lines;
}
function wrap(value,limit){
  return value.split('\n').flatMap(text=>wrapParagraph(text,limit));
}
function compile(doc,layout,t,base){
  if(typeof t?.font!=='string'||!t.font.trim()||/[\x00-\x1f"<>]/.test(t.font)||
    !['bg','ink','accent','muted'].every(k=>/^#[a-f0-9]{6}$/i.test(t[k]))||
    !['caption','body','heading','title','subtitle','metric','hero'].every(k=>
      Number.isFinite(t.sizes?.[k])&&t.sizes[k]>0&&t.sizes[k]<=720)) throw Error('主题字体、颜色或字号无效');
  const errors=[];
  const fail=(where,msg)=>errors.push(where+' '+msg);
  if(!GlobalFonts.families.some(f=>f.family===t.font) && !require("node:child_process").execFileSync("fc-match",["-f","%{family}",t.font],{encoding:"utf8"}).split(",").includes(t.font)) throw Error('缺少字体 '+t.font+'，请安装 Noto Sans CJK SC');
  const index=(xs,at)=>{
    const m=new Map();
    for(const x of xs){
      if(m.has(x.id)) fail(at,'重复 ID '+x.id);
      m.set(x.id,x);
    }
    return m;
  };
  const pages=index(layout.slides,'layout');
  const source=index(doc.slides,'semantic');
  for(const id of pages.keys()) if(!source.has(id)) fail(id,'孤立布局页');
  const slides=doc.slides.map(s=>{
    const elements=[],occupied=[];
    const regions=index(pages.get(s.id)?.regions||[],s.id);
    const content=index(s.blocks,s.id);
    for(const id of regions.keys()) if(!content.has(id)) fail(s.id,'孤立区域 '+id);
    for(const b of s.blocks){
      const at=s.id+'/'+b.id,r=regions.get(b.id);
      if(!r){fail(at,'缺少布局');continue;}
      const [x,y,w,h]=r.box;
      const bad=msg=>fail(at,msg);
      if(x<0||y<0||x+w>1280||y+h>720) bad('越界');
      if(b.type==='line' ? (w===0)===(h===0) : !w||!h) bad('尺寸无效');
      if(r.background && b.type!=='rect') bad('仅矩形可作为背景');
      if(!r.background){
        for(const a of occupied) if(x<a.x+a.w&&x+w>a.x&&y<a.y+a.h&&y+h>a.y) bad('重叠 '+a.id);
        occupied.push({id:b.id,x,y,w,h});
      }
      const e={id:b.id,type:b.type,x,y,w,h};
      const size=t.sizes.caption;
      ctx.font=size+'px "'+t.font+'"';
      switch(b.type){
        case 'text': {
          const bold=['hero','title','heading','metric'].includes(b.style);
          const px=t.sizes[b.style];
          ctx.font=(bold?'bold ':'')+px+'px "'+t.font+'"';
          const lines=wrap(b.text,w*.98);
          if(lines.some(l=>width(l)>w)||lines.length*px*1.4>h+.01) bad('文字溢出，需高 '+Math.ceil(lines.length*px*1.4)+'px');
          if(b.style==='title'&&lines.length>1) bad('标题换行');
          Object.assign(e,{text:lines.join('\n'),bold,size:px,color:t[b.tone||'ink'],align:b.align||'left',
            role:({hero:'Title',title:'Title',subtitle:'Subtitle',heading:'Panel heading'})[b.style]||'Body'});
          break;
        }
        case 'image': {
          try {
            const file=fs.realpathSync(path.resolve(base,b.src));
            if(!file.startsWith(fs.realpathSync(base)+path.sep)||!fs.statSync(file).isFile()||!/[.](png|jpe?g)$/i.test(file)) bad('图片须为项目内 PNG/JPEG');
            e.src=file;
          }catch{bad('缺少素材 '+b.src);}
          break;
        }
        case 'chart': {
          if(b.values.length!==b.labels.length||Math.max(...b.values)>b.max) bad('图表数据或上限错误');
          if(b.highlight!==undefined){
            if(!Array.isArray(b.highlight)||!b.highlight.length||
              new Set(b.highlight).size!==b.highlight.length||
              b.highlight.some(i=>!Number.isInteger(i)||i<0||i>=b.values.length)) bad('图表高亮索引无效');
            Object.assign(e,{highlight:b.highlight,muted:t.muted});
          }
          if(b.reference!==undefined){
            if(!Number.isFinite(b.reference)||b.reference<=0||b.reference>b.max) bad('参考线数值无效');
            ctx.font='bold '+size+'px "'+t.font+'"';
            Object.assign(e,{reference:b.reference,referenceWidth:Math.ceil(width(String(b.reference)+b.unit)+size)});
          }
          const plotWidth=w-(e.referenceWidth||0);
          if(h<5*size||[...b.labels,...b.values.map(v=>chartNumbers(b).label(v)+b.unit)].some(l=>width(l)>plotWidth/b.labels.length-6)) bad('图表标签空间不足');
          Object.assign(e,{labels:b.labels,values:b.values,max:b.max,unit:b.unit,size,color:t.ink,accent:t.accent});
          break;
        }
        case 'table': {
          const n=b.rows[0].length;
          if(b.rows.some(row=>row.length!==n)) bad('表格列数不一致');
          if(h/b.rows.length<size*1.5||b.rows.flat().some(v=>width(v)>w/n-24)) bad('表格空间不足');
          Object.assign(e,{rows:b.rows,size,color:t.ink,fill:t.bg,accent:t.accent,headerColor:t.bg});
          break;
        }
        case 'rect': e.fill=t[b.tone];break;
        case 'line': e.color=t[b.tone];e.stroke=b.stroke;break;
        default:bad('未知类型');
      }
      elements.push(e);
    }
    elements.sort((a,b)=>Number(!!regions.get(b.id).background)-Number(!!regions.get(a.id).background));
    return {id:s.id,title:s.title,bg:t.bg,notes:s.notes,elements};
  });
  if(errors.length) throw Error(errors.join('\n'));
  return {title:doc.title,font:t.font,slides};
}
module.exports={compile,wrap};

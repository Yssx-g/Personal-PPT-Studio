#!/usr/bin/env node
'use strict';
const fs=require('node:fs'),p=require('node:path');
const {execFileSync}=require('node:child_process');
const {parseArgs}=require('node:util');
const {compile}=require('./engine/compile.cjs');
const svg=require('./engine/svg.cjs'),pptx=require('./engine/pptx.cjs');
const read=f=>JSON.parse(fs.readFileSync(f,'utf8'));
const python=(tool,...args)=>execFileSync(process.env.PYTHON||'python3',[p.join(__dirname,'tools',tool+'.py'),...args],{stdio:'inherit'});
async function main(){
  const {values:v}=parseArgs({options:{project:{type:'string'},out:{type:'string',default:'build/demo'},theme:{type:'string'},'theme-file':{type:'string'},render:{type:'boolean'},help:{type:'boolean'}}});
  if(v.help) return console.log('node studio.cjs --project projects/my-deck [--theme academic|technology|business|minimal | --theme-file theme.json] [--out build/demo] [--render]');
  if(!v.project) throw Error('请用 --project 指定原生项目目录');
  if(v.theme && v['theme-file']) throw Error('请选择主题名称或主题文件其中一种');
  v.theme ??= 'academic';
  if(!/^[a-z][a-z0-9_-]*$/.test(v.theme)) throw Error('主题名称无效');
  const base=p.resolve(v.project),out=p.resolve(v.out),theme=read(v['theme-file'] || p.join(__dirname,'themes',v.theme+'.json'));
  const input=kind=>{
    const file=p.join(base,kind+'.json');
    python('schema_check',kind,file);
    return read(file);
  };
  const scene=compile(input('semantic'),input('layout'),theme,base);
  if(fs.existsSync(out)&&(!fs.existsSync(p.join(out,'.pps-build'))||fs.lstatSync(out).isSymbolicLink())) throw Error('输出目录已存在且不属于 PPS，请改用新的 --out');
  fs.mkdirSync(p.dirname(out),{recursive:true});
  const tmp=fs.mkdtempSync(out+'.tmp-');
  try{
    fs.writeFileSync(p.join(tmp,'.pps-build'),'0.1.0\n');
    fs.mkdirSync(p.join(tmp,'svg'));
    const target=p.join(tmp,'scene.json');
    fs.writeFileSync(target,JSON.stringify(scene,(k,val)=>k==='src'?p.relative(base,val):val,2));
    python('schema_check','scene',target);
    for(const page of scene.slides)fs.writeFileSync(p.join(tmp,'svg',page.id+'.svg'),svg(page,scene.font));
    await pptx(scene,p.join(tmp,'deck.pptx'));
    python('verify',tmp,...(v.render?['--render']:[]));
    require('./engine/html.cjs')(scene,tmp);
    const old=tmp+'.previous';
    if(fs.existsSync(out))fs.renameSync(out,old);
    try{fs.renameSync(tmp,out);}catch(e){if(fs.existsSync(old))fs.renameSync(old,out);throw e;}
    if(fs.existsSync(old))fs.rmSync(old,{recursive:true});
    console.log('Built '+p.join(out,'deck.pptx'));
  }catch(e){console.error('构建未发布，诊断目录 '+tmp);throw e;}
}
main().catch(err=>{console.error(err.message);process.exitCode=1;});

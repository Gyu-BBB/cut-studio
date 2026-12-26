'use strict';
// Actual native export and report request callbacks; pure mocked DOM.
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const {TextEncoder}=require('node:util'),{Blob}=require('node:buffer');
const elements=new Map(),calls=[],downloads=[],messages=[];
class Element{
  constructor(tag){this.tag=tag;this.disabled=false;this.listeners={};}
  set id(value){this._id=value;elements.set(value,this);} get id(){return this._id;}
  after(){} append(){} addEventListener(name,fn){this.listeners[name]=fn;}
  async click(){if(this.tag==='a'){downloads.push(this.download);return;}return this.listeners.click?.();}
}
const anchor=new Element('button');anchor.id='psd-export-button';const viewer=new Element('div');
const doc={documentElement:{lang:'en'},querySelector(sel){return sel==='#psd-export-button'?anchor:sel==='.viewer-panel .panel-head'?viewer:null;},
  getElementById:id=>elements.get(id),createElement:tag=>new Element(tag)};
const env={document:doc,window:{},MutationObserver:class{observe(){}},
  fetch:async(route,options)=>{calls.push([route,JSON.parse(options.body)]);return {ok:true,blob:async()=>new Blob([])};},
  URL:{createObjectURL:()=> 'blob:test',revokeObjectURL:()=>{}},setTimeout:fn=>fn(),TextEncoder,Blob,Uint8Array,Uint8ClampedArray,ArrayBuffer,DataView};
vm.createContext(env);vm.runInContext(fs.readFileSync(path.join(__dirname,'../static/psd_export_layers.js'),'utf8'),env);
const request={project:{id:'synthetic'},frame:1};
  let allowHidden=false;env.window.confirm=()=>allowHidden;
env.window.CutStudioPSDExportLayers.mount({notify:(...m)=>messages.push(m),getFrameLayers:async()=>null,getMatteRequest:()=>request});
(async()=>{
  const normal=elements.get('psd-nested-folders-export'),standard=elements.get('psd-standard-nested-export'),psb=elements.get('psb-nested-folders-export');
  assert.ok(normal&&standard&&psb);
  assert.equal(normal.textContent,'Nested folder PSD');assert.equal(standard.textContent,'Standard-order nested PSD');
  await normal.click();assert.equal(calls[0][0],'/api/psd/export-nested-folders');assert.equal('standardLayerOrder' in calls[0][1],false);
  await standard.click();assert.equal(calls[1][0],'/api/psd/export-nested-folders');assert.equal(calls[1][1].standardLayerOrder,true);
  assert.equal(downloads[1],'cut-studio-nested-folders-top-down.psd');assert.equal('standardLayerOrder' in request,false);
  await psb.click();assert.equal(calls[2][0],'/api/psb/export-nested-folders');assert.equal('standardLayerOrder' in calls[2][1],false);

  request.project.tracks=[{id:'hidden',muted:true,psdRaster:{folderPath:[{id:'f'}]}}];
  request.project.clips=[{trackId:'hidden'}];
  await standard.click();assert.equal(calls.length,3);
  allowHidden=true;await standard.click();assert.equal(calls[3][1].includeHidden,true);
  assert.equal(downloads[3],'cut-studio-nested-folders-includes-hidden.psd');
  assert.equal('includeHidden' in request,false);
  // Extract the actual import request callback only; dialog and fetch are
  // controllable test doubles, no live DOM, network or renderer.
  const source=fs.readFileSync(path.join(__dirname,'../static/psd-report.js'),'utf8');
  const start=source.indexOf('  async function request('),end=source.indexOf('  async function psbHeaderBlocked(',start);
  assert.ok(start>=0&&end>start);
  const reqCalls=[],prompts=[],sha='a'.repeat(64);
  let choice='nested-folders',ready='nested_standard_order_ready';
  const mock={blocked:report=>report.issues.some(i=>i.level==='block'),dialog:async(report,mode)=>{prompts.push([report,mode]);return choice;},
    tr:()=>({raster_data:'bad'}),fetch:async(route,opts)=>{
      reqCalls.push([route,opts.headers]);const confirmed=opts.headers['X-PSD-Confirm-Loss']==='1';
      return {ok:confirmed,json:async()=>confirmed?{layers:[]}:({digest:sha,report:{issues:[{code:ready,level:'notice'}]}})};
    }};
  vm.createContext(mock);vm.runInContext(source.slice(start,end)+'\nthis.request=request;',mock);
  const file={name:'synthetic.psd'},ctx={width:1280,height:720};
  let result=await mock.request(file,'nested-folders',4,()=>true,ctx,false,true);
  assert.equal(result.mode,'nested-folders');assert.equal(reqCalls.length,2);
  for(const [,h] of reqCalls)assert.equal(h['X-PSD-Standard-Layer-Order'],'1');
  assert.equal(reqCalls[1][1]['X-PSD-Nested-Folder-Digest'],sha);
  reqCalls.length=0;ready='nested_folder_ready';
  await assert.rejects(()=>mock.request(file,'nested-folders',4,()=>true,ctx,false,true));assert.equal(reqCalls.length,1);
  reqCalls.length=0;ready='nested_standard_order_ready';choice='cancel';
  assert.equal(await mock.request(file,'nested-folders',4,()=>true,ctx,false,true),null);assert.equal(reqCalls.length,1);
  reqCalls.length=0;ready='nested_folder_ready';choice='nested-folders';
  await mock.request(file,'nested-folders',4,()=>true,ctx);
  assert.equal(reqCalls.length,2);assert.ok(reqCalls.every(([,h])=>!('X-PSD-Standard-Layer-Order' in h)));
  reqCalls.length=0;ready='nested_hidden_exact_ready';
  await mock.request(file,'nested-folders',4,()=>true,ctx,true,true);
  assert.equal(reqCalls.length,2);assert.ok(reqCalls.every(([,h])=>h['X-PSD-Include-Hidden']==='1'&&h['X-PSD-Standard-Layer-Order']==='1'));
  reqCalls.length=0;ready='nested_standard_order_ready';
  await assert.rejects(()=>mock.request(file,'nested-folders',4,()=>true,ctx,true,true));assert.equal(reqCalls.length,1);
  console.log('Nested PSD standard order: explicit header in preview + digest confirmation, cancellation and default legacy/PSB unchanged; top-down output named separately.');
})().catch(e=>{console.error(e);process.exitCode=1;});

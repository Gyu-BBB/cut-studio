'use strict';
// Pure DOM contract mock; no actual browser/network or rendering.
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const {TextEncoder}=require('node:util');
const {Blob}=require('node:buffer');
const path=require('node:path');
const elements=new Map(),observers=[],calls=[],downloads=[],messages=[],confirmTexts=[];
let confirmResult=false,snapshots=0;
class Element {
  constructor(tag){this.tag=tag;this.disabled=false;this.listeners={};}
  set id(value){this._id=value;elements.set(value,this);}
  get id(){return this._id;}
  after(){}
  append(){}
  addEventListener(name,fn){this.listeners[name]=fn;}
  async click(){if(this.tag==='a'){downloads.push(this.download);return;}return this.listeners.click?.();}
}
const anchor=new Element('button');anchor.id='psd-export-button';
const viewer=new Element('div');
const doc={documentElement:{lang:'ko'},querySelector(selector){
  if(selector==='#psd-export-button')return anchor;
  if(selector==='.viewer-panel .panel-head')return viewer;
  return null;
},getElementById:id=>elements.get(id),createElement:tag=>new Element(tag)};
const env={document:doc,window:{confirm:text=>{confirmTexts.push(text);return confirmResult;}},
  MutationObserver:class {constructor(fn){observers.push(fn);}observe(){}},
  fetch:async (route,options)=>{calls.push([route,options]);return {ok:true,blob:async()=>new Blob([])}},
  URL:{createObjectURL:()=> 'blob:synthetic',revokeObjectURL:()=>{}},setTimeout:fn=>{fn();},
  TextEncoder,Blob,Uint8Array,Uint8ClampedArray,ArrayBuffer,DataView};
vm.createContext(env);
vm.runInContext(fs.readFileSync(path.join(__dirname,'../static/psd_export_layers.js'),'utf8'),env);
env.window.CutStudioPSDExportLayers.mount({
  notify:(...args)=>messages.push(args),
  getFrameLayers:async(options)=>options?.visibleCompositeOnly?
    {width:1280,height:720,frame:7,isCurrent:()=>true,composite:new Uint8Array(1280*720*4)}:
    {width:1,height:1,composite:new Uint8Array([255,0,0,255]),
    layers:[{name:'visible',canvas:new Uint8Array([255,0,0,255])}]},

  getMatteRequest:()=>{snapshots++;return {project:{id:'synthetic'},frame:7}}
});
(async()=>{
  const h=elements.get('psd-hidden-export'),normal=elements.get('psd-layered-export');
  assert.ok(h&&normal);
  assert.equal(h.textContent,'숨긴 레이어 포함 PSD');
  await h.click();
  assert.match(confirmTexts[0],/복구/);
  assert.equal(calls.length,0);assert.equal(downloads.length,0);assert.equal(snapshots,0);
  await normal.click();
  assert.equal(calls[0][0],'/api/psd/export-layers');
  assert.equal(confirmTexts.length,1);
  const defaultBytes=Buffer.from(await calls[0][1].body.arrayBuffer());
  const info=JSON.parse(defaultBytes.subarray(4,4+defaultBytes.readUInt32BE(0)));
  assert.equal('includeHidden' in info,false);assert.equal('visibilities' in info,false);
  assert.equal(downloads[0],'cut-studio-layers.psd');
  doc.documentElement.lang='en';observers.forEach(fn=>fn());
  assert.equal(h.textContent,'PSD including hidden layer');
  confirmResult=true;await h.click();
  assert.match(confirmTexts[1],/recoverable/);assert.match(confirmTexts[1],/redacted/);
  assert.equal(snapshots,2);
  assert.equal(calls[1][0],'/api/psd/export-hidden-layers');
  assert.equal(calls[1][1].headers['X-Cut-Studio'],'local');
  assert.equal(calls[1][1].headers['Content-Type'],'application/octet-stream');
  const hiddenBytes=Buffer.from(await calls[1][1].body.arrayBuffer()),manifestBytes=hiddenBytes.readUInt32BE(0);
  assert.deepEqual(JSON.parse(hiddenBytes.subarray(4,4+manifestBytes)),{project:{id:'synthetic'},frame:7,includeHidden:true});
  assert.equal(hiddenBytes.length-4-manifestBytes,1280*720*4);
  assert.equal(downloads[1],'cut-studio-includes-hidden-layers.psd');
  assert.match(messages.at(-1)[0],/pixels remain/);
  assert.equal(h.disabled,false);
  console.log('Native hidden control: cancel=no calls, default=visible-only, confirm=explicit hidden endpoint; KO/EN warnings verified.');
})().catch(e=>{console.error(e);process.exitCode=1;});

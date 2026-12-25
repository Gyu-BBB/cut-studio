'use strict';
// Mock native export UI button: hidden opt-in explicit, warning and filename.
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const {TextEncoder}=require('node:util'),{Blob}=require('node:buffer');
const elements=new Map(),calls=[],downloads=[],alerts=[],messages=[];
let allow=false,mode='visible';
class Element{
  constructor(tag){this.tag=tag;this.disabled=false;this.listeners={};}
  set id(value){this._id=value;elements.set(value,this);} get id(){return this._id;}
  after(){} append(){} addEventListener(name,fn){this.listeners[name]=fn;}
  async click(){if(this.tag==='a'){downloads.push(this.download);return;}return this.listeners.click?.();}
}
const anchor=new Element('button');anchor.id='psd-export-button';const viewer=new Element('div');
const doc={documentElement:{lang:'en'},querySelector(sel){return sel==='#psd-export-button'?anchor:sel==='.viewer-panel .panel-head'?viewer:null;},
  getElementById:id=>elements.get(id),createElement:tag=>new Element(tag)};
const env={document:doc,window:{confirm:text=>{alerts.push(text);return allow;}},
  MutationObserver:class{observe(){}},
  fetch:async(route,options)=>{calls.push([route,JSON.parse(options.body)]);return {ok:true,blob:async()=>new Blob([])};},
  URL:{createObjectURL:()=> 'blob:test',revokeObjectURL:()=>{}},setTimeout:fn=>fn(),TextEncoder,Blob,Uint8Array,Uint8ClampedArray,ArrayBuffer,DataView};
vm.createContext(env);vm.runInContext(fs.readFileSync(path.join(__dirname,'../static/psd_export_layers.js'),'utf8'),env);
env.window.CutStudioPSDExportLayers.mount({notify:(...m)=>messages.push(m),getFrameLayers:async()=>null,
  getMatteRequest:()=>({project:{tracks:[{id:'base',muted:false,psdRaster:{ordinaryExact:true}},
    {id:'top',muted:mode!=='visible',psdRaster:{ordinaryExact:mode!=='other'}}],clips:[{trackId:'base'},{trackId:'top'}]},frame:1})});
(async()=>{
  const button=elements.get('psd-ordinary-exact-export');assert.ok(button);
  await button.click();assert.equal(alerts.length,0);assert.equal(calls.length,1);
  assert.equal('includeHidden' in calls[0][1],false);assert.equal(downloads[0],'cut-studio-ordinary-exact.psd');
  mode='hidden';await button.click();assert.equal(calls.length,1);assert.equal(downloads.length,1);
  assert.match(alerts[0],/recoverable/);assert.match(alerts[0],/redacted/);assert.equal(button.disabled,false);
  allow=true;await button.click();assert.equal(calls.length,2);assert.equal(calls[1][0],'/api/psd/export-ordinary-exact');
  assert.equal(calls[1][1].includeHidden,true);assert.equal(downloads[1],'cut-studio-ordinary-exact-includes-hidden.psd');
  mode='other';await button.click();assert.equal(calls.length,2);assert.equal(alerts.length,2);
  console.log('Ordinary PSD visibility: default=no opt-in, cancel=no export, confirm=explicit hidden payload and warning filename; other hidden profiles refused.');
})().catch(e=>{console.error(e);process.exitCode=1;});

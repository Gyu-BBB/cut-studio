'use strict';
// Exercise the real editor snapshot function and PSD export click handler
// together against in-memory DOM/Canvas/network mocks. No browser or media.
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const {TextEncoder}=require('node:util'),{Blob}=require('node:buffer');
const editor=fs.readFileSync(path.join(__dirname,'../static/editor.js'),'utf8');
const start=editor.indexOf('  async function getFrameLayers(');
const end=editor.indexOf('  const positionAt=',start);
assert.ok(start>=0&&end>start);
const elements=new Map(),calls=[],messages=[];
let imageLoads=0;
class Element{
  constructor(tag){this.tag=tag;this.listeners={};}
  set id(value){this._id=value;elements.set(value,this);}
  get id(){return this._id;}
  after(){} append(){}
  addEventListener(name,fn){this.listeners[name]=fn;}
  async click(){return this.listeners.click?.();}
}
class Video{}
const anchor=new Element('button');anchor.id='psd-export-button';
const viewer=new Element('div');
const defaults={kind:'image',x:.5,y:.5,scale:1,opacity:1,rotation:0,brightness:0,contrast:1,saturation:1,
  start:0,duration:4,sourceIn:0,endX:null,endY:null,maskShape:'none',maskFeather:0,maskInvert:false,
  cropLeft:0,cropRight:0,cropTop:0,cropBottom:0,fadeIn:0,fadeOut:0,
  effects:[],motionKeys:[],transformKeys:{},maskKeys:[],maskSimilarity:[],maskFrameEdits:[],
  maskCompound:null,stabilization:null,frei0rStillInvert:false};
function project(width=1280,height=720,lower={},upper={},extra={}){
  return {id:'synthetic',width,height,fps:30,tracks:[{id:'v0',name:'Base'},{id:'v1',name:'Upper'}],
    assets:['a','b'].map(id=>({id,width,height,url:'/media/'+id})),
    clips:[{...defaults,id:'base',trackId:'v0',assetId:'a',...lower},
           {...defaults,id:'upper',trackId:'v1',assetId:'b',blendMode:'overlay',...upper}],...extra};
}
const doc={documentElement:{lang:'en'},fonts:{ready:Promise.resolve()},querySelector(selector){
  if(selector==='#psd-export-button')return anchor;
  if(selector==='.viewer-panel .panel-head')return viewer;
  return null;
},getElementById:id=>elements.get(id),createElement(tag){
  if(tag==='img'){
    imageLoads++;
    return {complete:true,naturalWidth:env.project.width,naturalHeight:env.project.height,removeAttribute(){}};
  }
  if(tag==='canvas')return {getContext:()=>({getImageData:(x,y,w,h)=>({data:new Uint8ClampedArray(w*h*4)})})};
  return new Element(tag);
}};
const env={document:doc,window:{CutStudioTrackMatte:{sourceRefs:()=>new Set()}},project:project(),revision:1,playhead:0,
  stop(){},locale:()=> 'en-US',tr:x=>x,anim:()=>4,frameCount:n=>Math.round(n*30),
  sourceOf:c=>env.project.assets.find(a=>a.id===c.assetId),frei0rPreview:()=>null,availableTitleFonts:[],
  syncAndDraw(){},HTMLVideoElement:Video,
  MutationObserver:class{observe(){}},
  fetch:async(route,options)=>{calls.push([route,options]);return {ok:true,blob:async()=>new Blob([])};},
  URL:{createObjectURL:()=> 'blob:synthetic',revokeObjectURL:()=>{}},setTimeout:fn=>{fn();},
  TextEncoder,Blob,Uint8Array,Uint8ClampedArray,ArrayBuffer,DataView};
vm.createContext(env);
vm.runInContext(editor.slice(start,end)+'\nthis.snapshot=getFrameLayers;',env);
vm.runInContext(fs.readFileSync(path.join(__dirname,'../static/psd_export_layers.js'),'utf8'),env);
env.window.CutStudioPSDExportLayers.mount({notify:(...args)=>messages.push(args),getFrameLayers:env.snapshot});
const button=elements.get('psd-layered-export');assert.ok(button);
async function refuse(doc){
  env.project=doc;
  const before=[calls.length,imageLoads];
  await button.click();
  assert.deepEqual([calls.length,imageLoads],before);
  assert.match(messages.at(-1)[0],/Exact Overlay PSD requires two unmodified/);
  assert.equal(messages.at(-1)[1],true);
  assert.equal(button.disabled,false);
}
(async()=>{
  // Invert0r's native still maximum dimensions are smaller than any
  // saved project canvas today. A synthetic matching 512px metadata case
  // specifically exercises the flag guard rather than the size guard.
  await refuse(project(512,512,{frei0rStillInvert:true}));
  const changes=[{maskCompound:{operation:'union',shapes:[{}]}},{maskSimilarity:[{}]},
    {maskKeys:[{}]},{maskFrameEdits:[{}]},{maskSourceSpan:{length:4}},{stabilization:{poses:[{}]}},
    {speedCurve:[{}]},{effects:[{type:'brightness'}]},{transformKeys:{opacity:[{}]}},
    {maskInvert:true},{maskFeather:2},{sourceIn:0,brightness:.1},{cropLeft:.1}];
  for(const patch of changes){await refuse(project(1280,720,patch));await refuse(project(1280,720,{},patch));}
  for(const extra of [{trackAdjustment:{enabled:true}},{trackColorAdjustment:{enabled:true}},{stillWorkingColor:'srgb-linear-16'}])
    await refuse(project(1280,720,{},{},extra));
  // Real supported canvas metadata with unmodified native defaults reaches
  // the real export click handler and emits an Overlay packet.
  env.project=project();await button.click();
  assert.equal(calls.length,1);assert.equal(imageLoads,2);
  const [route,options]=calls[0];assert.equal(route,'/api/psd/export-layers');
  assert.equal(options.headers['X-Cut-Studio'],'local');
  const prefix=Buffer.from(await options.body.slice(0,512).arrayBuffer());
  const n=prefix.readUInt32BE(0);
  assert.deepEqual(JSON.parse(prefix.subarray(4,4+n)),{width:1280,height:720,names:['Base','Upper'],upperBlend:'overlay'});
  assert.equal(options.body.size,4+n+1280*720*4*3);
  assert.equal(button.disabled,false);
  console.log('Exact Overlay source gate: 30 authored edit refusals before image/network, ordinary native defaults emit one Overlay packet.');
})().catch(e=>{console.error(e);process.exitCode=1;});

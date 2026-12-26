'use strict';
const assert=require('node:assert/strict'),test=require('node:test'),fs=require('node:fs'),vm=require('node:vm'),path=require('node:path'),{webcrypto,createHash}=require('node:crypto');
const source=fs.readFileSync(path.join(__dirname,'../static/vst3-preset-envelope.js'),'utf8'),api=require('../static/vst3-preset-envelope.js');
const cid='A'.repeat(32),sha=x=>createHash('sha256').update(x).digest('hex'),raw=Buffer.alloc(77,42),profile='vst3-preset-envelope-v1';
const file=(name,buf=raw)=>({name,size:buf.length,arrayBuffer:async()=>buf.buffer.slice(buf.byteOffset,buf.byteOffset+buf.byteLength)});
function row(buf,expected){return {processorClassId:cid,expectedProcessorMatches:expected===null?null:expected===cid,fileBytes:buf.length,sha256:sha(buf),containerVersion:1,chunks:[{kind:'Comp',bytes:1,sha256:sha(buf.subarray(48,49))}]};}
function report(buf,b=null,expected=null){return {profile,a:row(buf,expected),b:b?row(b,expected):null,comparison:b?{sameProcessorClassDeclaration:true,sameFileBytes:buf.equals(b),chunks:[{kind:'Comp',status:buf[48]===b[48]?'identical':'different'}],opaqueStateBytesMatch:buf[48]===b[48]}:null,stateDecoded:false,pluginLoaded:false,hostCompatibilityVerified:false,processorIdentityVerified:false,grantsApproval:false,projectWritten:false};}
function setup(){
 const nodes={},calls=[];let changed=null,lang;
 class E{constructor(){this.children=[];this.handlers={};this.style={};this.value='';}set id(v){nodes[v]=this;this._id=v;}get id(){return this._id;}append(...a){this.children.push(...a);}after(...a){this.append(...a);}setAttribute(){}addEventListener(k,f){this.handlers[k]=f;}fire(k){return this.handlers[k]?.();}}
 const toolbar=new E(),document={documentElement:{lang:'ko'},querySelector:()=>toolbar,getElementById:k=>nodes[k],createElement:()=>new E(),addEventListener:(k,f)=>f()};
 const window={};
 vm.runInNewContext(source,{window,document,crypto:webcrypto,Blob,Uint8Array,DataView,MutationObserver:class{constructor(f){lang=f;}observe(){}},fetch:async(route,opts)=>{const packed=Buffer.from(await opts.body.arrayBuffer());calls.push({route,opts,packed});const a=packed.readUInt32LE(4),b=packed.readUInt32LE(8);assert.equal(packed.length,12+a+b);let r={status:200,json:async()=>report(packed.subarray(12,12+a),b?packed.subarray(12+a):null,opts.headers['X-VST3-Expected-Processor']||null)};return changed?changed(r):r;}});
 return {nodes,calls,change:f=>changed=f,language:l=>{document.documentElement.lang=l;lang();}};
}
test('explicit local file inspect and compare, no paths or raw data displayed',async()=>{
 const f=setup(),n=f.nodes;n['vst3-envelope-a'].files=[file('chosen.vstpreset')];n['vst3-envelope-b'].files=[];
 assert.equal(f.calls.length,0);await n['vst3-envelope-run'].fire('click');assert.equal(f.calls.length,1);assert.equal(f.calls[0].route,'/api/exchange/vst3-preset-envelope');assert.equal(f.calls[0].packed.subarray(0,4).toString(),'V3P1');
 assert.match(n['vst3-envelope-result'].textContent,/Comp/);assert.doesNotMatch(n['vst3-envelope-result'].textContent,/chosen.vstpreset/);
 f.language('en');assert.match(n['vst3-envelope-run'].textContent,/Inspect/);
 const b=Buffer.from(raw);b[48]=2;n['vst3-envelope-b'].files=[file('other.vstpreset',b)];n['vst3-envelope-expected'].value=cid.toLowerCase();
 await n['vst3-envelope-run'].fire('click');assert.equal(f.calls.length,2);assert.equal(f.calls[1].opts.headers['X-VST3-Expected-Processor'],cid);assert.match(n['vst3-envelope-result'].textContent,/Opaque state bytes differ/);
});
test('stale selection, malformed result, invalid file and bad declared ID fail closed',async()=>{
 for(const kind of ['stale','malformed','array-sha','object-sha','bad-file','bad-id']){
  const f=setup(),n=f.nodes;n['vst3-envelope-a'].files=[file(kind==='bad-file'?'a.txt':'a.vstpreset')];n['vst3-envelope-b'].files=[];
  if(kind==='bad-id')n['vst3-envelope-expected'].value='not-class';
  if(kind==='stale')f.change(r=>{n['vst3-envelope-a'].files=[file('different.vstpreset')];return r;});
  if(kind==='malformed')f.change(r=>({...r,json:async()=>({...report(raw),pluginLoaded:true})}));
  if(['array-sha','object-sha'].includes(kind))f.change(r=>({...r,json:async()=>{const q=report(raw),d=q.a.chunks[0].sha256;q.a.chunks[0].sha256=kind==='array-sha'?[d]:{sha256:d};return q;}}));
  await n['vst3-envelope-run'].fire('click');assert.doesNotMatch(n['vst3-envelope-result'].textContent,/Comp|AAAA/);
  if(['bad-file','bad-id'].includes(kind))assert.equal(f.calls.length,0);
 }
});
test('response identity and flags closed',()=>{
 const a={size:raw.length,sha:sha(raw)},r=report(raw);assert.equal(api.resultOK(r,a,null,''),true);
 for(const digest of [[r.a.chunks[0].sha256],{sha256:r.a.chunks[0].sha256}]){
  assert.equal(api.resultOK({...r,a:{...r.a,chunks:[{...r.a.chunks[0],sha256:digest}]}},a,null,''),false);
  assert.equal(api.resultOK({...r,a:{...r.a,sha256:digest}},a,null,''),false);
 }
 for(const bad of [{...r,grantsApproval:true},{...r,a:{...r.a,processorClassId:'0'.repeat(32)}},{...r,a:{...r.a,sha256:'a'.repeat(64)}}])assert.equal(api.resultOK(bad,a,null,''),false);
});

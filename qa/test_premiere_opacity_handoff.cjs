'use strict';
const assert=require('node:assert/strict');const crypto=require('node:crypto');const fs=require('node:fs');const path=require('node:path');const vm=require('node:vm');
const {parse,create,FILE}=require('../static/premiere-opacity-handoff.js');
const native={schema:'cut-studio.visual-preset',version:1,name:'Native opacity',settings:{x:.5,y:.5,endX:null,endY:null,rotation:0,scale:1,opacity:.37,brightness:0,contrast:1,saturation:1,cropLeft:0,cropRight:0,cropTop:0,cropBottom:0,effects:[],motionKeys:[],transformKeys:{}},release:2};
const text=v=>JSON.stringify(v,null,2)+'\n';const hash=async b=>crypto.createHash('sha256').update(b).digest('hex');
(async()=>{
  for(const opacity of [0,.01,.37,.99,1]){const n=structuredClone(native);n.settings.opacity=opacity;const bytes=text(n);const r=await create(bytes,hash);assert.equal(r.operatorOpacityPercent,Math.round(opacity*100));assert.deepEqual(r.nativePreset,n);assert.equal(r.nativePresetSha256,await hash(Buffer.from(bytes)));assert.equal(text(r.nativePreset),bytes);for(const k of ['standalonePremierePreset','nativeToPremiereMappingVerified','hostCompatibilityVerified','projectMutated'])assert.equal(r[k],false);}
  const raw=text(native);assert.equal(parse(raw).percent,37);
  for(const b of [raw.replace('"name": "Native opacity",','"name": "Other",\n  "name": "Native opacity",'),raw.trim(), '\ufeff'+raw, raw.replace('0.37','0.370'), '{}','x'.repeat(32769)])assert.throws(()=>parse(b));
  for(const alter of [n=>n.settings.opacity=.371,n=>n.settings.opacity=true,n=>n.settings.scale=1.1,n=>n.settings.endX=.5,n=>n.settings.effects=[{id:'effect'}],n=>n.settings.motionKeys=[{}],n=>n.settings.transformKeys={opacity:[{}]},n=>n.settings.transformKeys={'':[]},n=>{delete n.settings.endX;delete n.settings.endY;n.settings['endX|endY']=null;},n=>n.lut=null,n=>delete n.settings.x,n=>n.settings.extra=1,n=>n.release=0,n=>n.name='bad\u202e',n=>n.schema='PremiereData']){const n=structuredClone(native);alter(n);assert.throws(()=>parse(text(n)));}
  await assert.rejects(()=>create(raw,async()=> 'invalid'));assert.equal(FILE,'cut-studio-premiere-opacity-handoff.json');assert.ok(!FILE.endsWith('.prfpset'));
  const root=path.join(__dirname,'..');assert.match(fs.readFileSync(path.join(root,'static/index.html'),'utf8'),/premiere-opacity-handoff\.js/);assert.match(fs.readFileSync(path.join(root,'server.py'),'utf8'),/'premiere-opacity-handoff\.js'/);assert.match(fs.readFileSync(path.join(root,'static/editor.js'),'utf8'),/CutStudioPremiereOpacityHandoff\?\.mount\(\)/);
  const nodes={},downloaded=[],prompts=[];let localize,accept=true,blob;
  class Node {constructor(tag){this.tag=tag;this.handlers={};this.children=[];this.files=[];this.open=false;this.textContent='';}
    set id(v){this._id=v;nodes[v]=this;}get id(){return this._id;}
    append(...v){this.children.push(...v);}setAttribute(){}addEventListener(k,f){this.handlers[k]=f;}fire(k){return this.handlers[k]?.();}
    showModal(){this.open=true;}close(){this.open=false;this.fire('close');}click(){downloaded.push(this.download);}}
  const opener=new Node('button');opener.id='premiere-opacity-handoff-open';
  const document={documentElement:{lang:'ko'},body:new Node('body'),getElementById:k=>nodes[k],createElement:t=>new Node(t)};
  const ctx={window:{confirm:q=>{prompts.push(q);return accept;}},document,TextEncoder,TextDecoder,Uint8Array,Blob,crypto:crypto.webcrypto,MutationObserver:class{constructor(fn){localize=fn;}observe(){}},URL:{createObjectURL:b=>{blob=b;return 'blob:mock';},revokeObjectURL(){}},setTimeout:f=>f()};
  vm.runInNewContext(fs.readFileSync(path.join(root,'static/premiere-opacity-handoff.js'),'utf8'),ctx);
  ctx.window.CutStudioPremiereOpacityHandoff.mount();assert.equal(opener.textContent,'Premiere 불투명도 전달');opener.fire('click');
  const dialog=nodes['prfpset-opacity-handoff'],picker=nodes['prfpset-opacity-handoff-file'],save=nodes['prfpset-opacity-handoff-save'];
  const file=(value=raw,name='native.cutpreset.json')=>{const b=Buffer.from(value);return {name,size:b.length,arrayBuffer:async()=>b.buffer.slice(b.byteOffset,b.byteOffset+b.byteLength)};};
  picker.files=[file()];await picker.fire('change');assert.equal(save.disabled,false);accept=false;save.fire('click');assert.equal(downloaded.length,0);
  document.documentElement.lang='en';localize();assert.equal(opener.textContent,'Premiere opacity handoff');accept=true;save.fire('click');assert.deepEqual(downloaded,[FILE]);const saved=JSON.parse(await blob.text());assert.equal(saved.nativePresetSha256,await hash(Buffer.from(raw)));assert.equal(saved.operatorOpacityPercent,37);assert.match(prompts.at(-1),/not a Premiere/);
  picker.files=[file(raw,'bad.prfpset')];await picker.fire('change');assert.equal(save.disabled,true);save.fire('click');assert.equal(downloaded.length,1);
  let release;const deferred=file();deferred.arrayBuffer=()=>new Promise(r=>{release=r;});picker.files=[deferred];const pending=picker.fire('change');dialog.close();release(await file().arrayBuffer());await pending;assert.equal(save.disabled,true);save.fire('click');assert.equal(downloaded.length,1);
  console.log('Native exact opacity manual handoff: canonical bytes, SHA, percent, strict loss refusal, KR/EN, cancel/stale local UI, no Premiere mapping claim');
})().catch(e=>{console.error(e);process.exitCode=1;});

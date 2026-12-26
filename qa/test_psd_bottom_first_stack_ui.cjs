'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const api=require('../static/psd_bottom_first_stack.js'),profile='bottom-first-raster-stack-v1',mime='image/vnd.adobe.photoshop',digest='a'.repeat(64),ids=Array.from({length:8},(_,i)=>String(i+1).repeat(32));
const assets=ids.map((id,i)=>({id,type:'image',name:`Layer ${i}.png`,width:9,height:7,hasAudio:false,url:'/media/'+id}));
const context={id:'project',assets},rows=ids.map((assetId,i)=>({assetId,name:'Layer '+i}));
for(let n=2;n<=8;n++)assert.deepEqual(api.selected(context,rows.slice(0,n)).req,{profile,layers:rows.slice(0,n)});
for(const r of ([rows[0],rows[0]], [rows[0],{...rows[1],name:rows[0].name}], [rows[0],{...rows[1],assetId:'../x'}], rows.slice(0,1),[...rows,{assetId:'a'.repeat(32),name:'Extra'}]))assert.throws(()=>api.selected(context,r));
assert.throws(()=>api.selected({id:'project',assets:assets.map(a=>({...a,width:512,height:512}))},rows.slice(0,5)));
const report=n=>({digest,report:{profile,width:9,height:7,layerCount:n,wireOrder:'bottom-to-top',visible:true,opacity:255,normalBlend:true,binaryAlphaOnly:true}});
assert.ok(api.previewOK(report(4),9,7,4));for(const key of ['wireOrder','visible','opacity','normalBlend','binaryAlphaOnly'])assert.equal(api.previewOK({digest,report:{...report(4).report,[key]:null}},9,7,4),false);
(async()=>{
 const nodes={},calls=[],downloads=[],prompts=[],notes=[];let lang,approve=true,contextNow=context,reply=async()=>{throw Error('unexpected');};
 class E{constructor(){this.children=[];this.handlers={};this.value='';this.disabled=false;this.textContent='';}set id(v){this._id=v;nodes[v]=this;}get id(){return this._id;}append(...v){this.children.push(...v);}after(...v){this.append(...v);}replaceChildren(){this.children=[];}remove(){this.removed=true;}addEventListener(k,f){this.handlers[k]=f;}fire(k){return this.handlers[k]?.();}click(){downloads.push(this.download);}}
 const toolbar=new E(),document={documentElement:{lang:'ko'},querySelector:()=>toolbar,getElementById:k=>nodes[k],createElement:()=>new E()},window={confirm:v=>{prompts.push(v);return approve;}};
 vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../static/psd_bottom_first_stack.js'),'utf8'),{window,document,Blob,Uint8Array,MutationObserver:class{constructor(f){lang=f;}observe(){}},URL:{createObjectURL:()=> 'blob:test',revokeObjectURL(){}},setTimeout:f=>f(),fetch:async(route,options)=>{calls.push([route,options]);return reply(route,options);}});
 window.CutStudioPSDBottomFirstStack.mount({notify:(...a)=>notes.push(a),getContext:()=>contextNow});assert.equal(nodes['psd-bottom-first-stack'].children[0].textContent,'호환 PSD 래스터 스택 (2–8장)');
 nodes['psd-stack-add'].fire('click');nodes['psd-stack-add'].fire('click');assert.ok(nodes['psd-stack-asset-3']);
 for(let i=0;i<4;i++){nodes['psd-stack-asset-'+i].value=ids[i];nodes['psd-stack-name-'+i].value=rows[i].name;}
 const response=(status,p)=>({status,json:async()=>p,headers:{get:()=>mime},blob:async()=>new Blob([new Uint8Array([56,66,80,83,0,1,...Array(40).fill(0)])],{type:mime})});
 reply=async()=>response(409,report(4));approve=false;await nodes['psd-stack-save'].fire('click');assert.equal(calls.length,1);assert.equal(downloads.length,0);
 approve=true;document.documentElement.lang='en';lang();assert.equal(nodes['psd-bottom-first-stack'].children[0].textContent,'Compatible PSD raster stack (2–8 layers)');reply=async()=>calls.length===2?response(409,report(4)):response(200);await nodes['psd-stack-save'].fire('click');assert.deepEqual(downloads,['cut-studio-bottom-first-raster-stack.psd']);assert.equal(JSON.parse(calls.at(-1)[1].body).confirmationDigest,digest);assert.deepEqual(JSON.parse(calls.at(-1)[1].body).layers,rows.slice(0,4));assert.match(prompts.at(-1),/1\. Layer 0[\s\S]*4\. Layer 3/);
 reply=async()=>{contextNow={id:'other',assets};return response(409,report(4));};await nodes['psd-stack-save'].fire('click');assert.equal(downloads.length,1);assert.match(notes.at(-1)[0],/changed/);
 contextNow=context;nodes['psd-stack-remove'].fire('click');assert.ok(nodes['psd-stack-asset-3']);for(let i=3;i<8;i++)nodes['psd-stack-add'].fire('click');assert.equal(nodes['psd-stack-add'].disabled,true);
 const root=path.join(__dirname,'..');assert.match(fs.readFileSync(path.join(root,'static/index.html'),'utf8'),/psd_bottom_first_stack\.js/);assert.match(fs.readFileSync(path.join(root,'static/editor.js'),'utf8'),/CutStudioPSDBottomFirstStack\?\.mount/);assert.match(fs.readFileSync(path.join(root,'server.py'),'utf8'),/export-bottom-first-raster-stack/);
 console.log('PSD stack UI: ordered distinct asset scope, bounds, explicit digest confirmation, KR/EN and stale/cancel refusal');
})().catch(e=>{console.error(e);process.exitCode=1;});

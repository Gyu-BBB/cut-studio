'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),path=require('node:path'),test=require('node:test');
const code=fs.readFileSync(path.join(__dirname,'../static/psd-report.js'),'utf8');
const sha='a'.repeat(64),layer=()=>({visible:true,psdRaster:{ordinaryExact:true}});
function fixture({action='approve',stale=false,lang='en',preview={},final={},status=409}={}){
 const calls=[],buttons=[];class N{constructor(tag){this.tag=tag;this.children=[];this.style={};this.events={};}append(...n){this.children.push(...n);}setAttribute(){}addEventListener(k,f){this.events[k]=f;}remove(){}close(v){this.returnValue=v;this.events.close?.();}showModal(){const choices=this.children.find(x=>x.className==='psd-report-actions');buttons.push(choices.children.map(x=>x.textContent));(action==='approve'?choices.children.at(-1):choices.children[0]).events.click();}}
 let context={window:{},document:{documentElement:{lang},createElement:t=>new N(t),body:new N('body')},fetch:async(url,{headers})=>{calls.push({url,headers});if(calls.length===1)return{ok:status===201,status,json:async()=>({digest:sha,report:{format:'PSB',mode:'RGB',depth:8,width:1280,height:720,layerCount:3,iccProfile:{state:'srgb'},issues:[{code:'psb_ordinary_bottom_first_ready',level:'notice'}],...preview}})};return{ok:true,status:201,json:async()=>({mode:'psb-ordinary-bottom-first',layers:[layer(),layer(),layer()],...final})};}};
 vm.runInNewContext(code,context,{timeout:1000});return {calls,buttons,request:()=>context.window.CutStudioPSDReport.request({name:'known.psb'},'psb-ordinary-bottom-first',3,()=>!stale,{width:1280,height:720})};
}
test('explicit bottom-first PSB digest consent, KR/EN, no hidden or PSD route',async()=>{
 for(const lang of ['ko','en']){const f=fixture({lang});assert.equal((await f.request()).mode,'psb-ordinary-bottom-first');assert.equal(f.calls.length,2);assert.match(f.buttons[0][1],lang==='ko'?/정밀 픽셀/:/exact raster/);for(const call of f.calls){assert.equal(call.url,'/api/psb/ordinary-bottom-first');assert.equal(call.headers['X-PSD-Project-Width'],'1280');assert.equal(call.headers['X-PSD-Include-Hidden'],undefined);assert.equal(call.headers['X-PSD-Ordinary-Exact-Digest'],undefined);}assert.equal(f.calls[0].headers['X-PSD-Confirm-Loss'],undefined);assert.equal(f.calls[1].headers['X-PSB-Ordinary-Bottom-First-Digest'],sha);assert.equal(f.calls[1].headers['X-PSD-Confirm-Loss'],'1');}
});
test('cancel, stale, wrong report or conversion refuse',async()=>{
 let f=fixture({action:'cancel'});assert.equal(await f.request(),null);assert.equal(f.calls.length,1);f=fixture({stale:true});assert.equal((await f.request()).mode,'changed');assert.equal(f.calls.length,1);
 for(const preview of [{format:'PSD'},{width:2000},{layerCount:4},{iccProfile:{state:'unknown'}},{issues:[{code:'wrong',level:'notice'}]}]){f=fixture({preview});await assert.rejects(f.request(),/Invalid ordinary PSB report/);assert.equal(f.calls.length,1);}
 f=fixture({status:201});await assert.rejects(f.request(),/Invalid ordinary PSB conversion/);assert.equal(f.calls.length,1);
 for(const final of [{mode:'ordinary-exact'},{layers:[layer(),layer()]},{layers:[layer(),layer(),{visible:false,psdRaster:{ordinaryExact:true}}]}]){f=fixture({final});await assert.rejects(f.request(),/Invalid ordinary PSB conversion/);assert.equal(f.calls.length,2);}
});
test('mounted bottom-first PSB export uses distinct RAW filename and refuses hidden layers',async()=>{
 const elements=new Map(),calls=[],downloads=[];let hidden=false;
 class E{constructor(tag){this.tag=tag;this.disabled=false;this.events={};}set id(v){this._id=v;elements.set(v,this);}get id(){return this._id;}after(){}append(){}addEventListener(k,f){this.events[k]=f;}click(){if(this.tag==='a'){downloads.push(this.download);return;}return this.events.click?.();}}
 const anchor=new E('button'),viewer=new E('div'),document={documentElement:{lang:'ko'},querySelector:s=>s==='#psd-export-button'?anchor:s==='.viewer-panel .panel-head'?viewer:null,getElementById:id=>elements.get(id),createElement:t=>new E(t)};
 const env={document,window:{},MutationObserver:class{observe(){}},fetch:async(route,options)=>{calls.push([route,JSON.parse(options.body)]);return{ok:true,blob:async()=>new Blob([])};},URL:{createObjectURL:()=> 'blob:test',revokeObjectURL:()=>{}},setTimeout:f=>f(),TextEncoder,Blob,Uint8Array,Uint8ClampedArray,ArrayBuffer,DataView};
 vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../static/psd_export_layers.js'),'utf8'),env);
 env.window.CutStudioPSDExportLayers.mount({notify:()=>{},getFrameLayers:async()=>null,getMatteRequest:()=>({project:{tracks:[{id:'a',muted:false},{id:'b',muted:hidden}],clips:[{trackId:'a',assetId:'a'},{trackId:'b',assetId:'b'}],assets:[{id:'a'},{id:'b'},{id:'unused'}]},frame:1})});
 const button=elements.get('psb-ordinary-bottom-first-export');assert.match(button.textContent,/일반 PSB.*아래→위/);await button.click();assert.equal(calls[0][0],'/api/psb/export-ordinary-bottom-first');assert.equal(downloads[0],'cut-studio-ordinary-bottom-first.psb');assert.equal('includeHidden' in calls[0][1],false);assert.deepEqual(calls[0][1].project.assets,[{id:'a'},{id:'b'}]);
 hidden=true;await button.click();assert.equal(calls.length,1);assert.equal(downloads.length,1);assert.equal(button.disabled,false);
});

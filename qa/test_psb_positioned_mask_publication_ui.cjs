'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),path=require('node:path'),test=require('node:test');
const report=fs.readFileSync(path.join(__dirname,'../static/psd-report.js'),'utf8');
const sha='a'.repeat(64);
function fixture(final,{stale=false,action='approve',lang='en'}={}){
 const calls=[];class N{constructor(tag){this.tag=tag;this.children=[];this.style={};this.events={};}append(...n){this.children.push(...n);}setAttribute(){}addEventListener(k,f){this.events[k]=f;}remove(){}close(v){this.returnValue=v;this.events.close?.();}showModal(){const c=this.children.find(x=>x.className==='psd-report-actions');(action==='approve'?c.children.at(-1):c.children[0]).events.click();}}
 const context={window:{},document:{documentElement:{lang},createElement:t=>new N(t),body:new N('body')},fetch:async(url,{headers})=>{calls.push({url,headers});if(calls.length===1)return{ok:false,status:409,json:async()=>({digest:sha,report:{format:'PSB',mode:'RGB',depth:8,width:720,height:720,layerCount:1,iccProfile:{state:'srgb'},issues:[{code:'psb_positioned_mask_ready',level:'notice'}]}})};return final();}};
 vm.runInNewContext(report,context,{timeout:1000});return {calls,request:()=>context.window.CutStudioPSDReport.request({name:'fixture.psb'},'psb-positioned-mask',2,()=>!stale,{width:720,height:720})};
}
const result=(status,body)=>({ok:status===201,status,json:async()=>body});
test('confirmed failures uncertainty is typed, no replay and exact no-publication refusal distinguished',async()=>{
 for(const final of [()=>{throw Error('lost');},()=>result(500,{publicationUncertain:true}),()=>result(500,{}),()=>result(201,null),()=>result(201,{mode:'wrong'}),()=>({ok:true,status:201,json:async()=>{throw Error('broken');}})]){
   const f=fixture(final);await assert.rejects(f.request(),e=>e.positionedPublication==='uncertain');assert.equal(f.calls.length,2);assert.equal(f.calls[1].headers['X-PSB-Positioned-Mask-Digest'],sha);
 }
 const f=fixture(()=>result(422,{publicationUncertain:false,error:'refused'}));await assert.rejects(f.request(),e=>e.positionedPublication===undefined);assert.equal(f.calls.length,2);
});
test('preapproval stale/cancel never enters confirmed transport, valid receipt distinct',async()=>{
 for(const opts of [{stale:true},{action:'cancel'}]){const f=fixture(()=>{throw Error('unexpected');},opts);await f.request();assert.equal(f.calls.length,1);}
 const f=fixture(()=>result(201,{mode:'psb-positioned-mask',layers:[{matteAsset:{}}]}));assert.equal((await f.request()).mode,'psb-positioned-mask');assert.equal(f.calls.length,2);
});
test('localized session inspection gate and registered-unapplied paths remain explicit in mounted source',()=>{
 const source=fs.readFileSync(path.join(__dirname,'../static/psd_layers.js'),'utf8');
 assert.match(source,/markPublicationInspection\(\);notify\(positionedWarning\(kind\),true\)/);
 assert.match(source,/confirmPublicationInspection\(\)/);
 const report=fs.readFileSync(path.join(__dirname,'../static/psd-report.js'),'utf8');
 assert.match(report,/if\(!inspectionRequired\)return true;\s*if\(!window\.confirm/);
 assert.match(source,/if\(positionedRegistered\)warnPositioned\('registered'\);else notify\(label\(\)\.switched/);
 assert.match(source,/if\(positionedRegistered\)warnPositioned\('registered'\);else notify\(label\(\)\.room/);
 assert.match(source,/positionedPublication==='uncertain'/);
 assert.match(source,/재시도 전에 등록 미디어와 프로젝트를 확인하세요/);
 assert.match(source,/Inspect registered media and the project before retrying/);
});

'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),path=require('node:path'),test=require('node:test');
const source=fs.readFileSync(path.join(__dirname,'../static/psd_bottom_first_stack.js'),'utf8'),api=require('../static/psd_bottom_first_stack.js');
const profile='bottom-first-raster-stack-import-v1',partial='bottom-first-raster-stack-opacity-v1',dig='a'.repeat(64);
const names=['Base','한글 layer','Top'],ops=[255,0,128],ids=['1','2','3'].map(x=>x.repeat(32));
const preview={digest:dig,report:{profile,width:9,height:7,layerCount:3,wireOrder:'bottom-to-top',sourceProfile:partial,names,opacityBytes:ops,normalBlend:true,binaryAlphaOnly:true}};
const result={mode:profile,digest:dig,report:preview.report,layers:ids.map((id,i)=>({originalLayerIndex:i,name:names[i],opacityByte:ops[i],visible:true,sourceSha256:'b'.repeat(64),asset:{id,type:'image',name:'PSD layer '+String(i+1).padStart(2,'0')+'.png',duration:5,width:9,height:7,hasAudio:false,url:'/media/'+id}}))};
function setup(){
 let context={id:'old',assets:[]},approve=true,change=null,language;
 const nodes={},calls=[],notes=[],mutations=[],prompts=[];
 class E{constructor(){this.children=[];this.handlers={};this.value='';this.disabled=false;}
 set id(v){nodes[v]=this;this._id=v;}get id(){return this._id;}
 append(...v){this.children.push(...v);}after(...v){this.append(...v);}replaceChildren(){this.children=[];}remove(){}addEventListener(k,f){this.handlers[k]=f;}fire(k){return this.handlers[k]?.();}}
 const toolbar=new E(),document={documentElement:{lang:'ko'},querySelector:()=>toolbar,getElementById:k=>nodes[k],createElement:()=>new E()};
 const original={name:'known.psd',size:100},window={confirm:q=>{prompts.push(q);return approve;}};
 vm.runInNewContext(source,{window,document,Blob,Uint8Array,MutationObserver:class{constructor(f){language=f;}observe(){}},fetch:async(route,options)=>{calls.push([route,options]);const final=!!options.headers['X-PSD-Confirm-Loss'];let response={status:final?201:409,json:async()=>final?result:preview};return change?change(response,final):response;}});
 window.CutStudioPSDBottomFirstStack.mount({notify:(...a)=>notes.push(a),getContext:()=>context,addAssets:(assets,pid,previousIds)=>{
   mutations.push({assets,pid,previousIds});context={...context,assets:[...context.assets,...assets]};return true;}});
 nodes['psd-stack-import-file'].files=[original];
 return {nodes,calls,notes,mutations,prompts,original,setConsent:v=>approve=v,setChange:f=>change=f,setContext:v=>context=v,get context(){return context;},setLanguage:l=>{document.documentElement.lang=l;language();}};
}
test('imports only selected canonical profile, restores exact rows and unchanged timeline',async()=>{
 const f=setup();assert.match(f.nodes['psd-stack-import'].textContent,/가져오기/);f.setLanguage('en');assert.match(f.nodes['psd-stack-import'].textContent,/import stack/);
 await f.nodes['psd-stack-import'].fire('click');assert.equal(f.calls.length,2);assert.equal(f.calls[0][0],'/api/psd/import-bottom-first-raster-stack');assert.equal(f.calls[0][1].body,f.original);assert.equal(f.calls[1][1].headers['X-PSD-Stack-Import-Digest'],dig);
 assert.equal(f.mutations.length,1);assert.equal(f.mutations[0].pid,'old');assert.deepEqual(Array.from(f.mutations[0].assets,a=>a.id),ids);
 for(let i=0;i<3;i++){assert.equal(f.nodes['psd-stack-asset-'+i].value,ids[i]);assert.equal(f.nodes['psd-stack-name-'+i].value,names[i]);assert.equal(f.nodes['psd-stack-opacity-'+i].value,String(ops[i]));}
 assert.deepEqual(api.selected(f.context,ids.map((assetId,i)=>({assetId,name:names[i],opacityByte:ops[i]}))).req,{profile:partial,layers:ids.map((assetId,i)=>({assetId,name:names[i],opacityByte:ops[i]}))});
 assert.match(f.prompts[0],/not timeline clips[\s\S]*0\/255/);assert.match(f.notes.at(-1)[0],/Timeline unchanged/);
});
test('cancel, stale, malformed and publication uncertainty never add project assets',async()=>{
 for(const kind of ['cancel','stale-before','stale-after','bad-preview','bad-result','uncertain']){
  const f=setup();
  if(kind==='cancel')f.setConsent(false);
  if(kind==='stale-before')f.setChange((r,final)=>{if(!final)f.setContext({id:'other',assets:[]});return r;});
  if(kind==='stale-after')f.setChange((r,final)=>{if(final)f.setContext({id:'other',assets:[]});return r;});
  if(kind==='bad-preview')f.setChange((r,final)=>final?r:{...r,json:async()=>({...preview,report:{...preview.report,opacityBytes:[255,0,999]}})});
  if(kind==='bad-result')f.setChange((r,final)=>final?{...r,json:async()=>({...result,layers:result.layers.slice(1)})}:r);
  if(kind==='uncertain')f.setChange((r,final)=>final?{status:500,json:async()=>({publicationUncertain:true})}:r);
  await f.nodes['psd-stack-import'].fire('click');assert.equal(f.mutations.length,0,kind);assert.equal(f.context.assets.length,0,kind);
  if(['stale-after','bad-result','uncertain'].includes(kind))assert.match(f.notes.at(-1)[0],/일부 등록/);
 }
});

test('explicit hidden import restores visibility; malformed or stale profile refuses project mutation',async()=>{
 const hiddenProfile='bottom-first-raster-stack-visibility-import-v1',sourceProfile='bottom-first-raster-stack-visibility-v1',visibilities=[true,false,true];
 const hiddenPreview={digest:dig,report:{...preview.report,profile:hiddenProfile,sourceProfile,visibilities,previewRounding:'exact-rational-nearest-byte'}};
 const hiddenResult={...result,mode:hiddenProfile,report:hiddenPreview.report,layers:result.layers.map((r,i)=>({...r,visible:visibilities[i]}))};
 assert.equal(api.importPreviewOK(hiddenPreview,8,true),true);assert.equal(api.importPreviewOK(hiddenPreview,8),false);
 assert.equal(api.importResultOK(hiddenResult,hiddenPreview,true),true);
 for(const kind of ['success','malformed','stale','bad-result']){
   const f=setup();f.nodes['psd-stack-hidden-import'].checked=true;f.setLanguage('en');
   f.setChange((r,final)=>{
     if(kind==='stale'&&!final)f.nodes['psd-stack-hidden-import'].checked=false;
     const value=final?hiddenResult:hiddenPreview;
     return {...r,json:async()=>kind==='malformed'&&!final?{...hiddenPreview,report:{...hiddenPreview.report,visibilities:[true,0,true]}}:kind==='bad-result'&&final?{...hiddenResult,layers:hiddenResult.layers.map(r=>({...r,visible:true}))}:value};
   });
   await f.nodes['psd-stack-import'].fire('click');
   assert.equal(f.calls[0][0],'/api/psd/import-bottom-first-raster-stack-visibility');
   assert.equal(f.calls[0][1].headers['X-PSD-Stack-Import-Profile'],hiddenProfile);
   assert.equal(f.mutations.length,kind==='success'?1:0,kind);
   if(kind==='success'){
     assert.equal(f.nodes['psd-stack-visible-1'].checked,false);
     assert.match(f.prompts[0],/0\/255, hidden/);
     const selected=api.selected(f.context,ids.map((assetId,i)=>({assetId,name:names[i],opacityByte:ops[i],visible:visibilities[i]})));
     assert.equal(selected.req.profile,sourceProfile);
   }
 }
});

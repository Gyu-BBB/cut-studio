'use strict';
// Real standalone DOM callback wiring, pure mock transport; no app or network.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const code=fs.readFileSync(path.join(__dirname,'../static/psd_bottom_first_pair.js'),'utf8');
const pid='P',a='a'.repeat(32),b='b'.repeat(32),c='c'.repeat(32),d='d'.repeat(32),e='e'.repeat(32),fId='f'.repeat(32),digest='d'.repeat(64),profile='bottom-first-pair-v1',mime='image/vnd.adobe.photoshop';
const asset=(id,name,w=8,h=6)=>({id,name,type:'image',duration:5,hasAudio:false,width:w,height:h,url:'/media/'+id});
const report=(smart=true,w=8,h=6)=>({profile,width:w,height:h,layerCount:2,wireOrder:['base','top'],smartTop:smart});
const preview=(smart=true)=>({digest,report:report(smart)});
const imported=()=>({mode:profile,report:report(true),layers:[{name:'Base',asset:asset(e,'Base.png'),visible:true,opacity:1,originalLayerIndex:0,smartSource:false},{name:'Top',asset:asset(fId,'Top.png'),visible:true,opacity:1,originalLayerIndex:1,smartSource:true}]});
const blob=()=>new Blob([new Uint8Array([56,66,80,83,0,1,...Array(40).fill(0)])],{type:mime});
const response=(status,obj)=>({status,headers:{get:()=>mime},json:async()=>obj,blob:async()=>blob()});
function setup(lang='ko'){
  const nodes={},calls=[],downloads=[],notices=[],prompts=[],attachments=[];
  let onFetch=async()=>{throw Error('unexpected fetch');},onConfirm=()=>true,ctx={id:pid,assets:[asset(a,'Base.png'),asset(b,'Top.png'),asset(c,'Wrong.jpg'),asset(d,'Too big.png',513)]},observer;
  class Node {constructor(tag){this.tag=tag;this.children=[];this.value='';this.files=[];this.handlers={};this.textContent='';this.checked=false;this.disabled=false;}
    set id(v){this._id=v;nodes[v]=this;}get id(){return this._id;}
    append(...items){this.children.push(...items);}after(...items){this.children.push(...items);}replaceChildren(){this.children=[];this.value='';}
    addEventListener(name,fn){this.handlers[name]=fn;}async fire(name='click'){return this.handlers[name]?.();}click(){downloads.push(this.download);}}
  const toolbar=new Node('div'),document={documentElement:{lang},querySelector:s=>s==='.media-toolbar'?toolbar:null,getElementById:id=>nodes[id],createElement:t=>new Node(t)};
  const window={confirm:text=>{prompts.push(text);return onConfirm();}};
  vm.runInNewContext(code,{window,document,MutationObserver:class{constructor(fn){observer=fn;}observe(){}},URL:{createObjectURL:()=> 'blob:mock',revokeObjectURL(){}},setTimeout:fn=>fn(),Uint8Array,fetch:async(route,opts)=>{calls.push([route,opts]);return onFetch(route,opts);}});
  window.CutStudioPSDBottomFirstPair.mount({notify:(...args)=>notices.push(args),getContext:()=>ctx,addAssets:(assets,id,prior)=>{attachments.push({assets:Array.from(assets),id,prior:Array.from(prior)});if(id!==ctx.id||JSON.stringify(prior)!==JSON.stringify(ctx.assets.map(a=>a.id))||assets.some(a=>ctx.assets.some(b=>b.id===a.id)))return false;ctx.assets.push(...assets);return true;}});
  const n=name=>nodes['psd-bottom-first-'+name];
  function select(){n('base').value=a;n('top').value=b;n('base-name').value='Base';n('top-name').value='Top';n('smart').checked=true;}
  function file(){const f={name:'pair.psd',size:100};n('file').files=[f];return f;}
  return {nodes:n,calls,downloads,notices,prompts,attachments,select,file,get ctx(){return ctx;},set ctx(v){ctx=v;},fetch:fn=>onFetch=fn,confirm:fn=>onConfirm=fn,locale:lang=>{document.documentElement.lang=lang;observer();}};
}
(async()=>{
  let t=setup();assert.equal(t.nodes('summary').textContent,'호환 PSD 자산 쌍');assert.match(t.nodes('help').textContent,/기존 PSD/);assert.deepEqual(t.nodes('base').children.map(o=>o.value),['',a,b]);t.locale('en');assert.equal(t.nodes('summary').textContent,'Compatible PSD asset pair');assert.match(t.nodes('scope').textContent,/512/);t.select();
  t.fetch(async()=>response(409,preview()));t.confirm(()=>false);await t.nodes('export').fire();assert.equal(t.calls.length,1);assert.equal(t.downloads.length,0);assert.equal(t.notices.at(-1)[0],'Cancelled.');
  t=setup('en');t.select();t.fetch(async()=>{t.nodes('top-name').value='Changed';return response(409,preview());});await t.nodes('export').fire();assert.equal(t.calls.length,1);assert.equal(t.prompts.length,0);assert.equal(t.downloads.length,0);
  for(const p of [{digest:'invalid',report:report()},{digest,report:{...report(),wireOrder:['top','base']}},{digest,report:report(false)},{digest,report:{...report(),width:9}},{digest,report:report(),extra:1}]){
    t=setup();t.select();t.fetch(async()=>response(409,p));await t.nodes('export').fire();assert.equal(t.prompts.length,0);assert.equal(t.downloads.length,0);assert.equal(t.notices.at(-1)[1],true);
  }
  t=setup();t.select();t.nodes('base-name').value='bad/name';await t.nodes('export').fire();assert.equal(t.calls.length,0);t.nodes('base-name').value='Top';await t.nodes('export').fire();assert.equal(t.calls.length,0);
  t=setup();t.select();t.fetch(async()=>t.calls.length===1?response(409,preview()):response(200));await t.nodes('export').fire();assert.equal(t.calls.length,2);assert.equal(t.calls[0][0],'/api/psd/export-bottom-first-pair');assert.deepEqual(JSON.parse(t.calls[1][1].body),{profile,base:{assetId:a,name:'Base'},top:{assetId:b,name:'Top'},smartTop:true,confirmationDigest:digest});assert.deepEqual(t.downloads,['cut-studio-bottom-first-pair.psd']);assert.equal(t.attachments.length,0);
  t=setup();t.select();t.fetch(async()=>t.calls.length===1?response(409,preview()):{...response(200),blob:async()=>{t.ctx={id:'Other',assets:[]};return blob();}});await t.nodes('export').fire();assert.equal(t.downloads.length,0);
  t=setup();t.select();t.fetch(async()=>t.calls.length===1?response(409,preview()):{...response(200),blob:async()=>new Blob([new Uint8Array(40)],{type:mime})});await t.nodes('export').fire();assert.equal(t.downloads.length,0);
  t=setup();const f=t.file();t.fetch(async()=>response(409,preview()));t.confirm(()=>false);await t.nodes('import').fire();assert.equal(t.calls.length,1);assert.equal(t.calls[0][1].body,f);assert.equal(t.calls[0][1].headers['X-PSD-Wire-Order'],profile);assert.equal(t.attachments.length,0);assert.match(t.prompts[0],/위→아래/);
  t=setup();t.file();t.fetch(async()=>{t.ctx={id:'Different',assets:[]};return response(409,preview());});await t.nodes('import').fire();assert.equal(t.calls.length,1);assert.equal(t.prompts.length,0);assert.equal(t.attachments.length,0);
  t=setup('en');t.file();t.fetch(async()=>t.calls.length===1?response(409,preview()):response(201,imported()));await t.nodes('import').fire();assert.equal(t.calls.length,2);assert.equal(t.calls[1][1].headers['X-PSD-Confirm-Loss'],'1');assert.equal(t.calls[1][1].headers['X-PSD-Bottom-First-Digest'],digest);assert.equal(t.attachments.length,1);assert.deepEqual(t.attachments[0].assets.map(a=>a.id),[e,fId]);assert.equal(t.nodes('base').children.some(o=>o.value===e),true);assert.equal(t.nodes('base').value,e);assert.equal(t.nodes('top').value,fId);assert.match(t.notices.at(-1)[0],/timeline unchanged/);
  for(const change of [r=>r.layers.reverse(),r=>r.layers[0].smartSource=true,r=>r.layers[1].asset.id=r.layers[0].asset.id,r=>r.report.width=9,r=>r.layers[1].asset.name='evil.png',r=>r.layers[1].asset.duration=9]){
    t=setup('en');t.file();const r=imported();change(r);t.fetch(async()=>t.calls.length===1?response(409,preview()):response(201,r));await t.nodes('import').fire();assert.equal(t.attachments.length,0);assert.match(t.notices.at(-1)[0],/may have registered/);
  }
  t=setup();t.file();t.fetch(async()=>{if(t.calls.length===1)return response(409,preview());t.ctx={id:'Different',assets:[]};return response(201,imported());});await t.nodes('import').fire();assert.equal(t.attachments.length,0);assert.equal(t.notices.at(-1)[1],true);
  t=setup();t.file();t.fetch(async()=>{throw Error('offline');});await t.nodes('import').fire();assert.equal(t.attachments.length,0);assert.equal(t.notices.at(-1)[1],true);
  const editor=fs.readFileSync(path.join(__dirname,'../static/editor.js'),'utf8');const html=fs.readFileSync(path.join(__dirname,'../static/index.html'),'utf8');const server=fs.readFileSync(path.join(__dirname,'../server.py'),'utf8');assert.ok(editor.includes('window.CutStudioPSDBottomFirstPair?.mount'));assert.ok(editor.includes('mutate(()=>project.assets.push(...assets));return true;'));assert.ok(html.includes('/psd_bottom_first_pair.js'));assert.ok(server.includes("'psd_bottom_first_pair.js'"));
  console.log('PSD pair UI: KR/EN, explicit selection/digest, cancel/stale/malformed/error refusal, exact export and media-only ordered import.');
})().catch(e=>{console.error(e);process.exitCode=1;});

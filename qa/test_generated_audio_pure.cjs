'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const gen=require('../static/generated-audio.js');
const read=n=>fs.readFileSync(path.join(__dirname,'..',n),'utf8');
function reference(seconds,seed){
 const n=seconds*48000,pcm=Buffer.alloc(n*2);
 let s=BigInt(seed);for(let i=0;i<n;i++){s=(s*1664525n+1013904223n)%4294967296n;pcm.writeInt16LE(Number(s/1048576n)-2048,i*2);}
 return pcm;
}
function inspect(g){
 const {seconds,seed,sampleCount,sampleRate,channels,name}=g.plan,b=Buffer.from(g.bytes);
 assert.equal(sampleCount,seconds*48000);assert.equal(sampleRate,48000);assert.equal(channels,1);
 assert.equal(name,'white-noise-'+seconds+'s-seed'+seed+'.wav');
 assert.equal(b.length,44+sampleCount*2);assert.equal(b.toString('ascii',0,4),'RIFF');assert.equal(b.readUInt32LE(4),b.length-8);
 assert.equal(b.toString('ascii',8,16),'WAVEfmt ');assert.equal(b.readUInt32LE(16),16);assert.equal(b.readUInt16LE(20),1);
 assert.equal(b.readUInt16LE(22),1);assert.equal(b.readUInt32LE(24),48000);assert.equal(b.readUInt32LE(28),96000);
 assert.equal(b.readUInt16LE(32),2);assert.equal(b.readUInt16LE(34),16);assert.equal(b.toString('ascii',36,40),'data');assert.equal(b.readUInt32LE(40),sampleCount*2);
 const pcm=b.subarray(44),expected=reference(seconds,seed);assert.deepEqual(pcm,expected);
 let min=2047,max=-2048;for(let i=0;i<pcm.length;i+=2){const sample=pcm.readInt16LE(i);min=Math.min(min,sample);max=Math.max(max,sample);}
 assert.ok(min>=-2048&&max<=2047&&min< -1800&&max>1800);
}
for(const seconds of [1,2,5])for(const seed of [0,1,4294967295])inspect(gen.generate({seconds,seed}));
const req={seconds:2,seed:1234},g=gen.generate(req);assert.deepEqual(gen.generate(req).bytes,g.bytes);
assert.notDeepEqual(gen.generate({...req,seed:1235}).bytes,g.bytes);
assert.deepEqual(Buffer.from(gen.generate({seconds:1,seed:req.seed}).bytes).subarray(44),Buffer.from(g.bytes).subarray(44,44+96000));
for(const value of [null,{},[],{seconds:0,seed:1},{seconds:10,seed:1},{seconds:'1',seed:1},{seconds:1,seed:-1},{seconds:1,seed:4294967296},{seconds:1,seed:1.5},{seconds:1,seed:NaN},{seconds:1,seed:'1'},{...req,amplitude:1},{...req,name:'arbitrary.wav'}])assert.throws(()=>gen.generate(value));
for(const [v,n] of [['0',0],['1',1],['4294967295',4294967295]])assert.equal(gen.seedText(v),n);
for(const v of ['',' 1','01','-1','+1','1.5','1e2','4294967296','99999999999','١',null,1])assert.throws(()=>gen.seedText(v));
const tampered=gen.generate(req);tampered.bytes[44]^=1;assert.equal(gen.claim(tampered),null);assert.equal(gen.claim(tampered),null);
assert.equal(gen.claim({...g}),null);const once=gen.generate(req),claimed=gen.claim(once);assert.deepEqual(claimed.bytes,once.bytes);
once.bytes[44]^=1;assert.notDeepEqual(claimed.bytes,once.bytes);assert.equal(gen.claim(once),null);
async function testDialog(){
 // Minimal DOM event doubles for the actual module's mount and handlers.
 // This is not browser focus/layout/keyboard behavior.
 const ids=new Map(),listeners=new Map();
 class Element{
  constructor(tag){this.tag=tag;this.children=[];this.events=new Map();this.value='';this.textContent='';this.disabled=false;this.open=false;this.opens=0;this.closes=0;}
  set id(v){this._id=v;ids.set(v,this);}get id(){return this._id;}
  append(n){assert.ok(n instanceof Element);this.children.push(n);}
  setAttribute(k,v){(this.attrs??={})[k]=v;}
  get options(){return this.children.filter(n=>n.tag==='option');}
  addEventListener(name,fn){assert.ok(!this.events.has(name));this.events.set(name,fn);}
  fire(name,event={}){const fn=this.events.get(name);assert.equal(typeof fn,'function');return fn(event);}
  showModal(){assert.equal(this.open,false);this.open=true;this.opens++;}
  close(){assert.equal(this.open,true);this.open=false;this.closes++;}
 }
 const doc={body:new Element('body'),documentElement:{lang:'ko'},getElementById:id=>ids.get(id)||null,createElement:tag=>new Element(tag)};
 const opener=new Element('button');opener.id='generated-audio-open';
 const confirmations=[],created=[],pending=[];let consent=false,validContext=true;
 const context=Object.freeze({synthetic:true});
 const win={addEventListener:(name,fn)=>{assert.ok(!listeners.has(name));listeners.set(name,fn);},
  confirm:message=>{confirmations.push(message);return consent;}};
 const oldDoc=global.document,oldWin=global.window;global.document=doc;global.window=win;
 try{
  gen.mount({getContext:()=>validContext?context:null,create:(ctx,generated)=>{
   assert.equal(ctx,context);created.push(generated);return new Promise(resolve=>pending.push(resolve));
  }});
  gen.mount({getContext:()=>assert.fail('duplicate mount'),create:()=>assert.fail('duplicate mount')});
  const dialog=ids.get('generated-audio-dialog'),go=ids.get('generated-audio-create'),seed=ids.get('generated-audio-seed'),
   duration=ids.get('generated-audio-duration'),status=ids.get('generated-audio-status'),title=ids.get('generated-audio-heading');
  const close=dialog.children[0].children[1];
  assert.equal(doc.body.children.length,1);assert.equal(listeners.size,1);
  assert.equal(opener.textContent,'화이트노이즈 생성');assert.equal(title.textContent,'진단용 화이트노이즈 WAV');
  assert.equal(dialog.attrs['aria-labelledby'],title.id);assert.equal(status.attrs.role,'status');assert.equal(status.attrs['aria-live'],'polite');
  assert.deepEqual(duration.options.map(o=>o.value),['1','2','5']);
  opener.fire('click');opener.fire('click');assert.equal(dialog.opens,1);
  seed.value='01';seed.fire('input');await go.fire('click');assert.equal(confirmations.length,0);assert.equal(created.length,0);
  assert.equal(status.textContent,'길이·시드 또는 현재 프로젝트 상태를 확인하세요.');
  seed.value='4294967295';seed.fire('input');assert.equal(status.textContent,'');
  duration.value='10';duration.fire('input');await go.fire('click');assert.equal(confirmations.length,0);assert.equal(created.length,0);
  duration.value='5';duration.fire('input');validContext=false;await go.fire('click');validContext=true;
  assert.equal(confirmations.length,0);assert.equal(created.length,0);
  // Explicit cancellation: no generated object is submitted.
  await go.fire('click');assert.equal(confirmations.length,1);assert.equal(created.length,0);
  assert.equal(confirmations[0],'다음 진단용 WAV를 현재 미디어 목록에 등록할까요? white-noise-5s-seed4294967295.wav');
  consent=true;const task=go.fire('click');
  assert.equal(confirmations.length,2);assert.equal(created.length,1);assert.deepEqual(created[0].plan,gen.request({seconds:5,seed:4294967295}));
  assert.equal(status.textContent,'등록 중…');assert.ok([go,seed,duration,close].every(x=>x.disabled));
  opener.fire('click');close.fire('click');await go.fire('click');let prevented=false;
  dialog.fire('cancel',{preventDefault:()=>{prevented=true;}});assert.equal(prevented,true);
  assert.equal(dialog.open,true);assert.equal(dialog.opens,1);assert.equal(dialog.closes,0);assert.equal(confirmations.length,2);assert.equal(created.length,1);
  doc.documentElement.lang='en';listeners.get('cutstudio:language')();
  assert.equal(opener.textContent,'Generate white noise');assert.equal(title.textContent,'Diagnostic white-noise WAV');assert.equal(status.textContent,'Registering…');
  assert.equal(close.textContent,'Close');assert.equal(go.textContent,'Confirm and add to media');assert.ok([go,seed,duration,close].every(x=>x.disabled));
  pending.shift()('stale');await task;
  assert.equal(status.textContent,'Project changed; not attached. Registration may have completed. No automatic retry.');
  assert.equal(created.length,1);assert.ok([go,seed,duration,close].every(x=>!x.disabled));
  assert.equal(confirmations.length,2);assert.equal(pending.length,0);
  // New explicit consent only after failure; no retry through opening, closing or locale refresh.
  close.fire('click');assert.equal(dialog.closes,1);opener.fire('click');assert.equal(dialog.opens,2);assert.equal(status.textContent,'');
  assert.equal(created.length,1);assert.equal(confirmations.length,2);
  duration.value='1';duration.fire('input');seed.value='0';seed.fire('input');
  const next=go.fire('click');assert.equal(confirmations[2],'Register this diagnostic WAV in the current media bin? white-noise-1s-seed0.wav');
  assert.deepEqual(created[1].plan,gen.request({seconds:1,seed:0}));pending.shift()('uncertain');await next;
  assert.equal(status.textContent,'Could not confirm registration. No automatic retry.');assert.equal(created.length,2);assert.equal(confirmations.length,3);
  doc.documentElement.lang='ko';listeners.get('cutstudio:language')();
  assert.equal(status.textContent,'등록 결과를 확인하지 못했어요. 같은 등록을 자동으로 재시도하지 않아요.');assert.equal(created.length,2);
  let idlePrevented=false;dialog.fire('cancel',{preventDefault:()=>{idlePrevented=true;}});assert.equal(idlePrevented,false);
  close.fire('click');assert.equal(dialog.open,false);assert.equal(pending.length,0);
 }finally{
  if(oldDoc===undefined)delete global.document;else global.document=oldDoc;
  if(oldWin===undefined)delete global.window;else global.window=oldWin;
 }
}
(async()=>{
 await testDialog();
 const editor=read('static/editor.js'),start=editor.indexOf('  function generatedStillContext('),end=editor.indexOf('  async function upload(',start);
 assert.ok(start>=0&&end>start);assert.ok(read('static/index.html').includes('id="generated-audio-open"'));assert.ok(read('static/index.html').includes('src="/generated-audio.js"'));
 assert.ok(read('server.py').includes("UI_ASSETS = {'generated-audio.js','generated-still.js'"));
 let hook,imports=0,mutations=0,assignments=0,mode='success',folder='folder';
 const project={id:'p',version:1,assets:[],clips:[]},asset={id:'a'.repeat(32),name:g.plan.name,type:'audio',width:0,height:0,duration:2,hasAudio:true,nativeWavSamples:96000,url:'/media/'+'a'.repeat(32)};
 const env={project,projectGeneration:1,revision:1,playing:false,drag:null,timelineScrubbing:false,saving:false,exporting:false,sourceSession:null,importing:false,Blob,
  mediaBin:{currentFolder:()=>folder,assignImported:(p,f,a)=>{assert.equal(p,project);assert.equal(f,'folder');assert.equal(a.length,1);assert.equal(a[0],asset);assignments++;}},
  mutate:f=>{mutations++;f();},window:{CutStudioGeneratedAudio:{mount:h=>{hook=h;},claim:gen.claim}},
  api:async(route,body,headers)=>{
   imports++;assert.equal(route,'/api/assets');assert.equal(headers['X-Filename'],g.plan.name);assert.equal(headers['Content-Type'],'application/octet-stream');assert.equal(body.type,'audio/wav');assert.deepEqual(Buffer.from(await body.arrayBuffer()),Buffer.from(g.bytes));
   if(mode==='revision')env.revision++;if(mode==='generation')env.projectGeneration++;if(mode==='folder')folder='other';
   if(mode==='project')env.project={...project,assets:[]};if(mode==='lost')throw Error('lost');
   if(mode==='sample')return {asset:{...asset,nativeWavSamples:95999}};
   if(mode==='length')return {asset:{...asset,duration:2.01}};
   if(mode==='type')return {asset:{...asset,type:'image'}};
   if(mode==='bad-id')return {asset:{...asset,id:'spoof'}};
   return {asset};
  }};
 vm.runInNewContext(editor.slice(start,end),env,{timeout:1500});assert.ok(hook);
 for(const flag of ['playing','drag','timelineScrubbing','saving','exporting','sourceSession','importing']){const old=env[flag];env[flag]=true;assert.equal(hook.getContext(),null);env[flag]=old;}
 for(const flag of ['clipGroups','nestedTimeline','subclips']){project[flag]=[];assert.equal(hook.getContext(),null);delete project[flag];}
 project.version=2;assert.equal(hook.getContext(),null);project.version=1;
 project.assets=Array.from({length:500},()=>({}));assert.equal(hook.getContext(),null);project.assets=[];
 let context=hook.getContext();env.revision++;assert.equal(await hook.create(context,g),'refused');assert.equal(imports,0);
 assert.equal(await hook.create(null,g),'refused');assert.equal(await hook.create(hook.getContext(),{...g}),'refused');assert.equal(imports,0);
 for(const failure of ['revision','generation','folder','project','lost','sample','length','type','bad-id']){
  mode=failure;const generated=gen.generate(req),before=imports;
  assert.equal(await hook.create(hook.getContext(),generated),['revision','generation','folder','project'].includes(mode)?'stale':'uncertain');
  assert.equal(await hook.create(hook.getContext(),generated),'refused');assert.equal(imports,before+1);
  assert.equal(project.assets.length,0);assert.equal(env.project.assets.length,0);assert.equal(env.importing,false);
  env.project=project;folder='folder';
 }
 mode='success';const generated=gen.generate(req);assert.equal(await hook.create(hook.getContext(),generated),'attached');
 assert.equal(await hook.create(hook.getContext(),generated),'refused');assert.deepEqual(project.assets,[asset]);assert.deepEqual(project.clips,[]);
 assert.equal(mutations,1);assert.equal(assignments,1);assert.equal(imports,10);
 console.log('KDL_GENERATED_AUDIO_PURE_PASS');
})().catch(()=>{process.exitCode=1;});

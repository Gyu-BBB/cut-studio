const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const crypto=require('node:crypto');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',W=720;
const b=Buffer.from,cat=Buffer.concat,u=(n,...v)=>{const buf=Buffer.alloc(n*v.length);v.forEach((x,i)=>buf.writeUIntBE(x,i*n,n));return buf;};
const ascii=s=>cat([u(4,s.length),b(s)]);
const id=s=>cat([u(4,s.length===4?0:s.length),b(s)]);
const text=s=>cat([u(4,s.length+1),b(s+'\0','utf16le').swap16()]);
function f64(x){const a=Buffer.alloc(8);a.writeDoubleBE(x);return a;}
const desc=(fields)=>cat([text(''),id('null'),u(4,fields.length),...fields.map(([key,type,value])=>cat([id(key),b(type),value]))]);
const step=(event,label,params=null,overrides={})=>cat([b([0,overrides.enabled??1,overrides.dialog??0,overrides.options??0]),
 event.length===4?cat([b('long'),b(event)]):cat([b('TEXT'),ascii(event)]),ascii(label),u(4,params?0xffffffff:0),params??b('')]);
const set=steps=>cat([u(4,16),text('Bounded image effect samples'),b([1]),u(4,1),u(2,0),b([0,0]),u(2,0),
 text('Native RGB filters'),b([0]),u(4,steps.length),...steps]);
const gray=step('Dstt','Desaturate');
const blur=(r,unit='#Pxl')=>step('GsnB','Gaussian Blur',desc([['Rds ','UntF',cat([b(unit),f64(r)])]]));
const poster=step('Pstr','Posterize',desc([['Lvls','long',u(4,4)]]));
const expected=[{type:'photoGray',enabled:true},{type:'gaussianBlur',enabled:true,x:5,y:5},{type:'posterize',enabled:true,levels:4}];
(async()=>{
 const c=await launch(),p=c.page;
 try{
  async function post(route,d,filename){
   const r=await fetch(c.info+route,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':filename?'application/octet-stream':'application/json',
    ...(filename?{'X-Filename':filename}:{})},body:filename?d:JSON.stringify(d)});
   assert.ok(r.ok,await r.clone().text());return r.json();
  }
  const plate=path.join(c.store,'native-plan.png');
  execFileSync(ff,['-v','error','-f','lavfi','-i','color=c=red:s=720x720,drawbox=x=360:y=0:w=360:h=720:color=blue:t=fill',
    '-frames:v','1','-threads','1',plate]);
  const {asset}=await post('api/assets',fs.readFileSync(plate),'native-plan.png');
  const docId='atn-plan',doc={version:1,id:docId,name:docId,width:W,height:W,fps:24,
    tracks:[{id:'v',name:'Visual',type:'visual'}],assets:[asset],clips:[{id:'still',assetId:asset.id,
      trackId:'v',kind:'image',start:0,duration:1}]};
  await post('api/save',doc);
  const local=path.join(c.store,'projects',docId+'.cutstudio.json'),start=fs.readFileSync(local);
  const filepath=(name,bytes)=>{const f=path.join(c.store,name+'.atn');fs.writeFileSync(f,bytes);return f;};
  const valid=filepath('valid',set([gray,blur(5),poster]));
  const alias=desc([['In  ','alis',cat([u(4,4),b('path')])]]);
  const unsafe=[
    set([gray,step('Opn ','Open file',alias),poster]),
    set([gray,blur(25),poster]),
    set([gray,blur(5,'#Prc'),poster]),
    set([gray,step('GsnB','Gaussian Blur',desc([['Rds ','doub',f64(1)],['trgt','alis',cat([u(4,4),b('path')])]])),poster]),
    set([gray,step('Dstt','Dialog',null,{dialog:1}),poster]),
    set([gray,step('Dstt','Disabled',null,{enabled:0}),poster]),
    set([gray,step('Dstt','Options',null,{options:1}),poster]),
    set([gray,step('Pstr','Parameter absent'),poster]),
    set([gray,blur(5),poster,gray]),
    set([gray,blur(Number.NaN),poster])
  ].map((data,i)=>filepath('invalid-'+i,data));
  let external=null,hybrid=null;
  if(process.env.CUT_STUDIO_ATN_GHOSTY){
   external=process.env.CUT_STUDIO_ATN_GHOSTY;
   const whole=fs.readFileSync(external);
   assert.equal(crypto.createHash('sha256').update(whole).digest('hex'),'6421c4001e6fc0f3593f55a523c5ec973eff56521cfeb2943c45a2e79ec584bf');
   hybrid=filepath('hybrid',set([gray,whole.subarray(70,157),poster]));
  }
  await p.goto(c.info,{waitUntil:'networkidle0'});await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),docId);
  async function load(){
   await p.reload({waitUntil:'networkidle0'});
   await p.waitForFunction(id=>document.querySelector('#project-name').value===id&&document.querySelector('.tl-clip'),{},docId);
   await p.$eval('.tl-clip',n=>n.focus());await p.keyboard.press('Enter');
  }
  await load();
  async function upload(filename){
   await (await p.$('#atn-file')).uploadFile(filename);
   await p.waitForSelector('#atn-report details');
  }
  await p.click('#atn-open');
  for(const filename of [...unsafe,...(external?[external]:[])]){
   await upload(filename);
   assert.equal(await p.$('[data-atn-apply]'),null,filename);
  }
  assert.deepEqual(fs.readFileSync(local),start);
  if(hybrid){
   await upload(hybrid);await p.waitForSelector('[data-atn-apply]');
   const native=await p.evaluate(bytes=>window.CutStudioATN.parse(Uint8Array.from(bytes)).actions[0].plan,
     Array.from(fs.readFileSync(hybrid)));
   assert.deepEqual(native,expected);
  }
  await upload(valid);await p.click('#atn-report summary');
  await p.click('[data-atn-preview]');await p.waitForSelector('canvas.atn-after');
  const rgb=sel=>p.$eval(sel,n=>[...n.getContext('2d').getImageData(2,2,1,1).data]);
  assert.ok((await rgb('canvas.atn-before'))[0]>230);
  const after=await rgb('canvas.atn-after');
  assert.ok(after[0]<230&&after[0]===after[1]&&after[1]===after[2]);
  let cancel=true,dialogs=0;
  p.removeAllListeners('dialog');p.on('dialog',d=>{dialogs++;void(cancel?d.dismiss():d.accept());});
  await p.click('[data-atn-apply]');
  assert.equal(dialogs,1);assert.equal(await p.$eval('#atn-dialog',n=>n.open),true);
  assert.deepEqual(fs.readFileSync(local),start);
  cancel=false;await p.click('[data-atn-apply]');
  await p.waitForFunction(()=>!document.querySelector('#atn-dialog').open);
  await p.click('#project-save');
  await p.waitForFunction(()=>document.querySelector('#project-status').textContent.includes('저장했어요'));
  assert.deepEqual(JSON.parse(fs.readFileSync(local)).clips[0].effects,expected);
  assert.equal(JSON.parse(fs.readFileSync(local)).clips[0].assetId,asset.id);
  await load();
  assert.deepEqual(await p.$$eval('#fx-stack [data-fx-type]',nodes=>nodes.slice(0,3).map(n=>n.dataset.fxType)),expected.map(x=>x.type));
  const downloads=path.join(c.store,'downloads');fs.mkdirSync(downloads);
  await (await p.createCDPSession()).send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:downloads});
  await p.click('#export-frame-png');
  let name;for(let i=0;i<100&&!name;i++){name=fs.readdirSync(downloads).find(n=>n.endsWith('.png'));if(!name)await new Promise(r=>setTimeout(r,80));}
  const output=execFileSync(ff,['-v','error','-i',path.join(downloads,name),'-pix_fmt','rgba','-frames:v','1','-f','rawvideo','-'],{maxBuffer:W*W*4+65536});
  assert.deepEqual([...output.subarray(4*(40*W+40),4*(40*W+40)+4)],after);
  assert.deepEqual(c.errors,[]);
  console.log('ATN documented three-effect plan: full unsupported rejection, nonmutating visual preview, cancel, append, reopen, and decoded PNG'+(hybrid?'; independent real Gaussian step retained':''));
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});

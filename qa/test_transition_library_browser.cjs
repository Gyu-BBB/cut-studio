const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'), cp=require('node:child_process'), fs=require('node:fs'), path=require('node:path');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',W=1280,H=720,FPS=30;
const pos=[[256,360],[1024,360]];
const tags={red:([r,g,b])=>r>215&&g<45&&b<45,blue:([r,g,b])=>b>215&&r<45&&g<45,black:([r,g,b])=>Math.max(r,g,b)<25};
const assertColors=(pixels,...names)=>names.forEach((n,i)=>assert.ok(tags[n](pixels[i]),JSON.stringify({pixels,n,i})));
(async()=>{
 const c=await launch(),p=c.page;
 try{
  async function post(route,d,name){
   const r=await fetch(c.info+route,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':name?'application/octet-stream':'application/json',...(name?{'X-Filename':name}:{})},body:name?d:JSON.stringify(d)});
   assert.ok(r.ok,await r.clone().text());return r.json();
  }
  const assets=[];
  for(const color of ['red','blue']){
   const f=path.join(c.store,color+'.png');
   cp.execFileSync(ff,['-v','error','-f','lavfi','-i','color='+color+':s=320x180','-frames:v','1','-threads','1',f]);
   assets.push((await post('api/assets',fs.readFileSync(f),color+'.png')).asset);
  }
  const id='transition-library',name='Transitions catalog';
  await post('api/save',{version:1,id,name,width:W,height:H,fps:FPS,tracks:[{id:'v1',name:'visual',type:'visual'}],
   assets,clips:[{id:'old',assetId:assets[0].id,kind:'image',trackId:'v1',start:0,duration:1.5},{id:'new',assetId:assets[1].id,kind:'image',trackId:'v1',start:.5,duration:1.5}]});
  await p.goto(c.info,{waitUntil:'networkidle0'});await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
  await p.reload({waitUntil:'networkidle0'});
  const focus=async()=>{await p.focus('.tl-clip[data-clip-id=new]');await p.keyboard.press('Enter');};
  await p.waitForSelector('.tl-clip[data-clip-id=new]');await focus();
  assert.equal(await p.$eval('#cut-transition-frames',x=>x.max),'30');
  assert.equal(await p.$$eval('#cut-transition-kind optgroup',a=>a.length),5);
  const setFrames=v=>p.$eval('#cut-transition-frames',(n,v)=>{n.value=String(v);},v);
  const apply=()=>p.$eval('#cut-transition-apply',e=>e.click());
  await setFrames(31);await apply();
  assert.match(await p.$eval('#cut-transitions [role=status]',n=>n.textContent),/1~30/);
  assert.equal(await p.$('#cut-transition-remove'),null);
  async function render(){
   const old=await p.$eval('#export-link',e=>e.getAttribute('href'));
   await p.click('#project-export');
   await p.waitForFunction(old=>{const a=document.querySelector('#export-link');return (!a.hidden&&a.getAttribute('href')!==old)||document.querySelector('#project-status').dataset.state==='error';},{timeout:40000},old);
   if(await p.$eval('#export-link',e=>e.hidden))throw Error(await p.$eval('#project-status',e=>e.textContent));
   return path.join(c.store,'exports',await p.$eval('#export-link',e=>e.download));
  }
  const decode=(file,frame)=>{
   const raw=cp.execFileSync(ff,['-v','error','-ss',(frame/FPS).toFixed(9),'-i',file,'-frames:v','1','-pix_fmt','rgb24','-f','rawvideo','-'],{maxBuffer:4e6});
   assert.equal(raw.length,W*H*3);
   return pos.map(([x,y])=>[...raw.subarray((y*W+x)*3,(y*W+x)*3+3)]);
  };
  const before=14,start=15;
  for(const [kind,frames,center] of [['wipeLeft',12,['blue','red']],['pushLeft',18,['blue','red']],['dipBlack',24,['black','black']]]){
   await focus();await p.select('#cut-transition-kind',kind);await setFrames(frames);await apply();
   await p.click('#project-save');
   await p.waitForFunction(()=>/저장했어요|saved/i.test(document.querySelector('#project-status').textContent));
   const saved=JSON.parse(fs.readFileSync(path.join(c.store,'projects',id+'.cutstudio.json')));
   assert.deepEqual(saved.clips.map(c=>[c.start,c.duration]),[[0,1.5],[.5,1.5]]);
   assert.deepEqual(saved.clips[1].transition,{kind,fromId:'old',duration:frames/FPS,overlapDuration:1});
   const file=await render();
   assertColors(decode(file,before),'red','red');
   assertColors(decode(file,start),'red','red');
   assertColors(decode(file,start+frames/2),...center);
   assertColors(decode(file,start+frames),'blue','blue');
   assertColors(decode(file,start+frames+1),'blue','blue');
  }
  await p.reload({waitUntil:'networkidle0'});await p.waitForSelector('.tl-clip[data-clip-id=new]');await focus();
  assert.equal(await p.$eval('#cut-transition-kind',n=>n.value),'dipBlack');
  assert.equal(await p.$eval('#cut-transition-frames',n=>n.value),'24');
  await p.select('#ui-language','en');
  assert.deepEqual(await p.$$eval('#cut-transition-kind optgroup',a=>a.map(n=>n.label)),['Wipe','Push','Slide','Dip to color','Motion']);
  assert.deepEqual(c.errors,[]);
  console.log('FX-03 verified: 12-frame wipe, 18-frame push, 24-frame dip; MP4 before/start/midpoint/end/after pixels, no clip movement, save/reopen, blocked duration, English groups.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});

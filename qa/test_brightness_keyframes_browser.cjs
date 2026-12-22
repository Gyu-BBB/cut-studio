// Mac: CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_brightness_keyframes_browser.cjs
const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
(async()=>{
 const c=await launch(),p=c.page;
 try{
  const img=path.join(c.store,'gray.png');
  execFileSync(ff,['-v','error','-f','lavfi','-i','color=c=0x646464:s=32x32','-frames:v','1','-threads','1',img]);
  const post=async(route,body,file)=>{
   const r=await fetch(c.info+route,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':file?'application/octet-stream':'application/json',...(file?{'X-Filename':file}:{})},body:file?body:JSON.stringify(body)});
   assert.ok(r.ok,await r.clone().text());return r.json();
  };
  const {asset}=await post('api/assets',fs.readFileSync(img),'gray.png');
  const id='brightness-keys';
  const clip={id:'clip',kind:'image',trackId:'v',assetId:asset.id,start:.1,duration:.5,scale:.15};
  await post('api/save',{version:1,id,name:id,width:1280,height:720,fps:30,tracks:[{id:'v',name:'Visual',type:'visual'}],assets:[asset],clips:[clip]});
  await p.goto(c.info,{waitUntil:'networkidle0'});await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
  const open=async()=>{await p.reload({waitUntil:'networkidle0'});await p.waitForSelector('.tl-clip');await p.$eval('.tl-clip',n=>n.focus());await p.keyboard.press('Enter');await p.select('#transform-key-property','brightness');};
  await open();
  async function seek(frame){
   const xy=await p.$eval('.tl-ruler .tl-line',(e,t)=>{const r=e.getBoundingClientRect();return [r.left+t*Number(document.querySelector('#timeline-zoom').value),r.top+r.height/2];},frame/30);
   await p.mouse.click(...xy);
  }
  await seek(3);await p.click('#transform-key-add');
  await seek(9);await p.click('#transform-key-add');
  await p.waitForSelector('[data-transform-index="2"][data-transform-field="v"]');
  const set=async(index,field,value)=>p.$eval('[data-transform-index="'+index+'"][data-transform-field="'+field+'"]',(n,v)=>{n.value=String(v);n.dispatchEvent(new Event('change',{bubbles:true}));},value);
  await set(1,'v',50);
  await set(2,'t',80);
  await p.select('[data-transform-ease="0"]','easeIn');
  await p.select('[data-transform-ease="1"]','hold');
  const frames=[3,6,9,12,15], expected=[100,113,150,150,100];
  async function preview(){
   const out=[];
   for(const [i,frame] of frames.entries()){
    await seek(frame);
    await p.waitForFunction(v=>Math.abs(document.querySelector('#viewer-canvas').getContext('2d').getImageData(640,360,1,1).data[0]-v)<=3,{timeout:8000},expected[i]);
    out.push(await p.evaluate(()=>document.querySelector('#viewer-canvas').getContext('2d').getImageData(640,360,1,1).data[0]));
   }
   return out;
  }
  const first=await preview();
  const saved=p.waitForResponse(r=>r.ok()&&r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/save');
  await p.click('#project-save');await saved;
  const store=JSON.parse(fs.readFileSync(path.join(c.store,'projects',id+'.cutstudio.json')));
  assert.deepEqual(store.clips[0].transformKeys.brightness,[{t:0,v:0,ease:'easeIn'},{t:.4,v:.5,ease:'hold'},{t:.8,v:0,ease:'linear'}]);
  await open();assert.deepEqual(await preview(),first);
  const old=await p.$eval('#export-link',e=>e.getAttribute('href'));await p.click('#project-export');
  await p.waitForFunction(old=>{const e=document.querySelector('#export-link');return !e.hidden&&e.getAttribute('href')!==old;},{timeout:40000},old);
  const file=path.join(c.store,'exports',await p.$eval('#export-link',e=>e.download));
  const decoded=execFileSync(ff,['-v','error','-i',file,'-vf','format=rgb24,crop=1:1:640:360','-threads','1','-f','rawvideo','-']);
  assert.equal(decoded.length,18*3);
  const actual=frames.map(frame=>decoded[frame*3]);
  actual.forEach((v,i)=>assert.ok(Math.abs(v-first[i])<=4,JSON.stringify({first,actual,expected})));
  assert.ok(decoded[0]<20,'clip starts after a blank section');
  assert.deepEqual(c.errors,[]);
  console.log('MOT-08 brightness keys; preview and decoded pixels:',JSON.stringify({first,actual}));
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});

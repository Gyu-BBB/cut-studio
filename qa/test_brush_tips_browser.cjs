const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const {launch}=require('./test_audio_meter_browser.cjs');
(async()=>{
 const c=await launch(),ff='/opt/homebrew/bin/ffmpeg';
 try{
  const p=c.page;await p.goto(c.info,{waitUntil:'networkidle0'});
  await p.click('#project-new');await p.type('#new-project-form [name=name]','Pressure fixture');
  await p.select('#new-project-form [name=profile]','1280x720');await p.click('#new-project-form button[type=submit]');await p.click('#paint-layer');
  const box=await (await p.$('#paint-ink')).boundingBox(),cdp=await p.createCDPSession();
  const set=(selector,value)=>p.$eval(selector,(e,v)=>{e.value=String(v);},value);
  await set('#paint-color','#cc3311');await set('#paint-size',160);
  await p.select('#paint-pressure','firm');
  const dots=[[.21,.42],[.48,.42],[.74,.42]];
  for(const [i,pressure] of [.25,.85].entries()){
   const [x,y]=[box.x+dots[i][0]*box.width,box.y+dots[i][1]*box.height];
   await cdp.send('Input.dispatchMouseEvent',{type:'mousePressed',pointerType:'pen',x,y,button:'left',buttons:1,clickCount:1,force:pressure});
   await cdp.send('Input.dispatchMouseEvent',{type:'mouseReleased',pointerType:'pen',x,y,button:'left',buttons:0,clickCount:1,force:0});
  }
  await p.select('#paint-pressure','soft');await p.select('#paint-texture','grain');
  await set('#paint-hardness',20);await set('#paint-spacing',100);
  await p.mouse.click(box.x+dots[2][0]*box.width,box.y+dots[2][1]*box.height);
  await p.mouse.move(box.x+.24*box.width,box.y+.74*box.height);
  await p.mouse.down();await p.mouse.move(box.x+.76*box.width,box.y+.74*box.height,{steps:8});await p.mouse.up();
  assert.equal(await p.$$eval('#paint-strokes li',xs=>xs.length),4);
  const inspect=()=>p.$eval('#paint-ink',(cn,dots)=>{
   const ctx=cn.getContext('2d');
   const alpha=(x,y)=>ctx.getImageData(Math.round(x),Math.round(y),1,1).data[3];
   const radii=dots.map(([x,y])=>{let r=0; while(r<120&&alpha(x*cn.width+r,y*cn.height)>10)r++;return r;});
   const grain=dots[2], [x,y]=grain.map((v,i)=>Math.round(v*(i?cn.height:cn.width)));
   return {radii,texture:new Set(Array.from({length:15},(_,i)=>alpha(x-10+i,y+4))).size,
           gap:alpha(.24*cn.width+80,.74*cn.height),stroke:alpha(.24*cn.width,.74*cn.height)};
  },dots);
  const prior=await inspect();assert.ok(prior.radii[0]<25&&prior.radii[1]>40&&prior.radii[2]>35&&prior.texture>3&&prior.gap<45&&prior.stroke>40,JSON.stringify(prior));
  await p.click('#paint-add');await p.waitForFunction(()=>!document.querySelector('#paint-dialog').open&&document.querySelector('.tl-clip[data-kind=image]'));
  await p.click('#project-save');await p.waitForFunction(()=>document.querySelector('#project-status').textContent.includes('저장했어요'));
  const saved=fs.readdirSync(path.join(c.store,'projects')).map(n=>JSON.parse(fs.readFileSync(path.join(c.store,'projects',n)))).find(p=>p.name==='Pressure fixture');
  const clip=saved.clips[0],s=clip.brushDocument.strokes;
  assert.deepEqual(s.map(st=>st.points[0][2]),[.25,.85,1,1]);
  assert.deepEqual(s[0].tip,{curve:'firm',hardness:1,texture:'smooth',spacing:.15});
  assert.deepEqual(s[2].tip,{curve:'soft',hardness:.2,texture:'grain',spacing:1});
  await p.reload({waitUntil:'networkidle0'});const which='.tl-clip[data-clip-id="'+clip.id+'"]';
  await p.waitForSelector(which);await p.click(which);await p.click('#paint-edit');
  assert.deepEqual(await inspect(),prior);
  await p.click('#paint-close');
  const downloads=path.join(c.store,'downloads');fs.mkdirSync(downloads);
  await cdp.send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:downloads});
  await p.click('#export-frame-png');
  let png;
  for(let i=0;i<100&&!png;i++){png=fs.readdirSync(downloads).find(n=>n.endsWith('.png'));if(!png)await new Promise(r=>setTimeout(r,100));}
  assert.ok(png);
  const frame=execFileSync(ff,['-v','error','-i',path.join(downloads,png),'-pix_fmt','rgba','-frames:v','1','-f','rawvideo','-'],{maxBuffer:1280*720*4+65536});
  const alpha=(x,y)=>frame[(Math.round(y)*1280+Math.round(x))*4+3];
  assert.ok(alpha(.21*1280,.42*720)>230&&alpha(.21*1280+30,.42*720)===0&&alpha(.48*1280+35,.42*720)>200);
  assert.deepEqual(c.errors,[]);
  console.log('GFX-16 actual Mac Chrome pointer pen force + mouse, distinct pressure radii, alpha grain/spacing, stable reopen and PNG',prior);
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1});

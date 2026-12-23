'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),cp=require('node:child_process');
const {launch}=require('./test_audio_meter_browser.cjs');
(async()=>{
 const c=await launch(),p=c.page,py=process.env.CUT_STUDIO_MCP_PYTHON;
 try{
  await p.goto(c.info,{waitUntil:'networkidle0'});await p.click('#project-new');
  await p.type('#new-project-form [name=name]','Synthetic pressure geometry');
  await p.select('#new-project-form [name=profile]','1280x720');await p.click('#new-project-form button[type=submit]');await p.click('#paint-layer');
  const box=await (await p.$('#paint-ink')).boundingBox(),cdp=await p.createCDPSession();
  const set=(sel,v)=>p.$eval(sel,(n,v)=>{n.value=String(v)},v);
  const point=(x,y)=>[box.x+x*box.width,box.y+y*box.height];
  await set('#paint-size',120);await p.select('#paint-pressure','firm');
  for(const [color,f,x] of [['#ff0000',.25,.22],['#00ff00',.85,.75]]){
   await set('#paint-color',color);const [a,b]=point(x,.25);
   await cdp.send('Input.dispatchMouseEvent',{type:'mousePressed',pointerType:'pen',x:a,y:b,button:'left',buttons:1,clickCount:1,force:f});
   await cdp.send('Input.dispatchMouseEvent',{type:'mouseReleased',pointerType:'pen',x:a,y:b,button:'left',buttons:0,clickCount:1,force:0});
  }
  await set('#paint-color','#0000ff');await p.select('#paint-pressure','soft');await p.select('#paint-texture','grain');
  await set('#paint-spacing',100);await p.mouse.move(...point(.2,.73));await p.mouse.down();await p.mouse.move(...point(.8,.73),{steps:8});await p.mouse.up();
  await p.click('#paint-add');await p.waitForFunction(()=>!document.querySelector('#paint-dialog').open&&document.querySelector('.tl-clip[data-kind=image]'));
  const saved=p.waitForResponse(r=>r.ok()&&r.request().method()==='POST'&&r.url().endsWith('/api/save'));await p.click('#project-save');await saved;
  const dir=path.join(c.store,'projects'),doc=fs.readdirSync(dir).filter(n=>n.endsWith('.cutstudio.json')).map(n=>JSON.parse(fs.readFileSync(path.join(dir,n)))).find(o=>o.clips?.some(x=>x.brushDocument));
  assert.ok(doc);const f=path.join(dir,doc.id+'.cutstudio.json'),before=fs.readFileSync(f),clip=doc.clips[0];
  const pngFile=path.join(c.store,'media',clip.assetId+'.png'),pngBytes=fs.readFileSync(pngFile);
  fs.chmodSync(dir,0o700);
  const r=JSON.parse(cp.execFileSync(py,['-B',path.join(__dirname,'test_mcp_brush_pressure.py'),'--browser',c.store,doc.id],
    {encoding:'utf8',env:{...process.env,PYTHONPATH:'.:qa'},timeout:40000})).map(x=>x.geometry);
  assert.deepEqual(r.map(x=>x.minPressure),[.25,.85,1]);assert.equal(r[0].dabCount,1);assert.equal(r[1].dabCount,1);
  assert.ok(r[2].dabCount>4);assert.equal(r[2].texture,'grain');assert.ok(r[1].maxRadiusPx>r[0].maxRadiusPx*3);
  const downloads=fs.mkdtempSync(path.join(c.store,'pressure-output-'));
  await cdp.send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:downloads});await p.click('#export-frame-png');
  let out;for(let i=0;i<120&&!out;i++){out=fs.readdirSync(downloads).find(n=>n.endsWith('.png'));if(!out)await new Promise(r=>setTimeout(r,75));}
  assert.ok(out);
  const frame=cp.execFileSync('/opt/homebrew/bin/ffmpeg',['-v','error','-i',path.join(downloads,out),'-pix_fmt','rgba','-frames:v','1','-f','rawvideo','-'],{maxBuffer:1280*720*4+65536});
  assert.equal(frame.length,1280*720*4);
  for(let color=0;color<3;color++){
   let minX=Infinity,minY=Infinity,maxX=-1,maxY=-1;
   for(let y=0;y<720;y++)for(let x=0;x<1280;x++){const off=(y*1280+x)*4;if(frame[off+3]>5&&frame[off+color]>200){minX=Math.min(minX,x);minY=Math.min(minY,y);maxX=Math.max(maxX,x);maxY=Math.max(maxY,y);}}
   const b=r[color].boundsPx,actual=[minX,minY,maxX+1,maxY+1];
   actual.forEach((v,i)=>assert.ok(Math.abs(v-b[i])<=5,JSON.stringify({color,actual,b})));
  }
  assert.ok(fs.readFileSync(f).equals(before));assert.ok(fs.readFileSync(pngFile).equals(pngBytes));assert.deepEqual(c.errors,[]);
  console.log('PASS SDK native pressure geometry vs actual simulated pen/mouse and transparent PNG bounds within five pixels; original immutable');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1});

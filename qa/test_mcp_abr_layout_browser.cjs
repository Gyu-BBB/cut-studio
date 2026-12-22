'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),cp=require('node:child_process');
const {launch}=require('./test_audio_meter_browser.cjs');
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const python=process.env.CUT_STUDIO_MCP_TEST_PYTHON;assert.ok(python);
 const c=await launch(),p=c.page,ff='/opt/homebrew/bin/ffmpeg',W=720,H=720;
 try{
  const before=['projects','media'].map(d=>fs.readdirSync(path.join(c.store,d)).sort());
  const report=JSON.parse(cp.execFileSync(python,['-B','-m','qa.test_mcp_abr_layout','--browser-fixture',c.store],
   {encoding:'utf8',env:{...process.env,PYTHONPATH:'.:qa'},timeout:35000}));
  assert.equal(report.installedInEditor,false);
  assert.deepEqual(['projects','media'].map(d=>fs.readdirSync(path.join(c.store,d)).sort()),before);
  const input=path.join(c.store,'mcp-media-import','a'.repeat(32)+'.abr'),raw=fs.readFileSync(input);
  const source={id:'abr-layout-fixture',version:1,name:'Blank ABR layout fixture',width:W,height:H,fps:24,
   tracks:[{id:'v1',name:'Art',type:'visual'}],clips:[],assets:[]};
  const r=await fetch(c.info+'api/save',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},body:JSON.stringify(source)});
  assert.ok(r.ok,await r.clone().text());
  await p.goto(c.info,{waitUntil:'networkidle0'});await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),source.id);
  await p.reload({waitUntil:'networkidle0'});
  await p.click('#paint-layer');await (await p.$('#paint-abr-file')).uploadFile(input);
  await p.waitForFunction(()=>!document.querySelector('#paint-abr-apply').disabled);
  await p.click('#paint-abr-apply');
  const ui=await p.evaluate(()=>['paint-size','paint-spacing'].map(id=>document.getElementById(id).valueAsNumber));
  assert.deepEqual(ui,[report.diameterPx,report.spacingPercent]);
  await p.$eval('#paint-color',n=>{n.value='#ffffff';});
  // Native GUI receives a real mouse click at exact device-independent pixels.
  await p.$eval('#paint-ink',n=>Object.assign(n.style,{position:'fixed',inset:'auto',left:'0px',top:'0px',width:'720px',height:'720px',zIndex:9999}));
  assert.deepEqual(await (await p.$('#paint-ink')).boundingBox(),{x:0,y:0,width:720,height:720});
  await p.mouse.click(300,280);
  const geometry=await p.$eval('#paint-ink',n=>{
   const pixels=n.getContext('2d').getImageData(280,260,40,40).data;
   let x0=40,x1=0,y0=40,y1=0,count=0;
   for(let y=0;y<40;y++)for(let x=0;x<40;x++)if(pixels[(y*40+x)*4+3]){
    x0=Math.min(x0,x);x1=Math.max(x1,x+1);y0=Math.min(y0,y);y1=Math.max(y1,y+1);count++;
   }
   return {width:x1-x0,height:y1-y0,count};
  });
  assert.deepEqual(geometry,{width:report.visibleWidth,height:report.visibleHeight,count:40});
  await p.$eval('#paint-ink',n=>n.removeAttribute('style'));
  await p.click('#paint-add');await p.waitForFunction(()=>!document.querySelector('#paint-dialog').open);
  const sent=p.waitForResponse(r=>r.ok()&&r.request().method()==='POST'&&r.url().endsWith('/api/save'));await p.click('#project-save');await sent;
  const read=JSON.parse(fs.readFileSync(path.join(c.store,'projects',source.id+'.cutstudio.json')));
  const stamp=read.clips[0].brushDocument.strokes[0];assert.deepEqual(stamp.points,[[300,280,1]]);
  assert.deepEqual([stamp.tip.bitmap.width,stamp.tip.bitmap.height],[report.tipWidth,report.tipHeight]);
  await p.reload({waitUntil:'networkidle0'});await p.waitForSelector('.tl-clip[data-kind=image]');
  const downloads=fs.mkdtempSync(path.join(c.store,'abr-layout-export-'));
  await (await p.createCDPSession()).send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:downloads});await p.click('#export-frame-png');
  let file;
  for(let i=0;i<150&&!file;i++){
   file=fs.readdirSync(downloads).find(n=>n.endsWith('.png'));if(!file)await new Promise(r=>setTimeout(r,50));
  }
  assert.ok(file);
  const rgba=cp.execFileSync(ff,['-v','error','-threads','1','-i',path.join(downloads,file),'-frames:v','1','-pix_fmt','rgba','-threads','1','-f','rawvideo','-'],{maxBuffer:W*H*4+65536});
  for(let y=0;y<H;y++)for(let x=0;x<W;x++){
   const ax=x-(300-report.dabWidth/2),ay=y-(280-report.dabHeight/2);
   const expected=ay<2||ay>5?0:ax>=5&&ax<=10?255:ax>=3&&ax<=12?128:0;
   assert.equal(rgba[(y*W+x)*4+3],expected);
  }
  assert.deepEqual(fs.readFileSync(input),raw);assert.deepEqual(c.errors,[]);
  console.log('PST-06 exact staged ABR native preflight: Mac picker and blank artwork verify reported mask bounds, diameter, spacing, saved dimensions and all decoded alpha pixels; no MCP install or mutation.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});

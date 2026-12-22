'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),cp=require('node:child_process');
const {launch}=require('./test_audio_meter_browser.cjs');
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const python=process.env.CUT_STUDIO_MCP_TEST_PYTHON;assert.ok(python);
 const c=await launch(),p=c.page,ff='/opt/homebrew/bin/ffmpeg',W=1280,H=720;
 try{
  await p.goto(c.info,{waitUntil:'networkidle0'});
  const data=await p.evaluate(()=>{
   const cv=document.createElement('canvas');cv.width=320;cv.height=180;const g=cv.getContext('2d');
   g.fillStyle='rgb(93, 155, 219)';g.fillRect(0,0,160,180);
   g.fillStyle='rgb(21, 113, 181)';g.fillRect(160,0,160,180);
   return cv.toDataURL().split(',')[1];
  });
  const res=await fetch(c.info+'api/assets',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/octet-stream','X-Filename':'synthetic-color-patches.png'},body:Buffer.from(data,'base64')});
  assert.equal(res.status,201);const {asset}=await res.json();
  const source={id:'atn-preflight-fixture',version:1,name:'Native ATN synthetic preflight',width:W,height:H,fps:24,
   tracks:[{id:'v1',name:'Art',type:'visual'}],clips:[{id:'still',assetId:asset.id,trackId:'v1',kind:'image',start:0,duration:.5}],assets:[asset]};
  const r=await fetch(c.info+'api/save',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},body:JSON.stringify(source)});
  assert.ok(r.ok,await r.clone().text());
  const project=path.join(c.store,'projects',source.id+'.cutstudio.json');
  const sourcePng=path.join(c.store,'media',asset.id+'.png');
  const paths=[project,sourcePng,path.join(c.store,'media',asset.id+'.json')],orig=paths.map(f=>fs.readFileSync(f));
  const report=JSON.parse(cp.execFileSync(python,['-B','-m','qa.test_mcp_atn_posterize','--browser-fixture',c.store],
   {encoding:'utf8',env:{...process.env,PYTHONPATH:'.:qa'},timeout:35000}));
  assert.deepEqual(report,{kind:'approved_atn_posterize_preflight',version:16,nativeEffect:'posterize',levels:4,applied:false});
  paths.forEach((f,i)=>assert.deepEqual(fs.readFileSync(f),orig[i]));
  const input=path.join(c.store,'mcp-media-import','a'.repeat(32)+'.atn'),raw=fs.readFileSync(input);
  async function open(){
   await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),source.id);await p.reload({waitUntil:'networkidle0'});
   await p.waitForSelector('.tl-clip[data-clip-id=still]');await p.click('.tl-clip[data-clip-id=still]');
  }
  await open();await p.click('#atn-open');await (await p.$('#atn-file')).uploadFile(input);
  await p.waitForSelector('#atn-report summary');await p.click('#atn-report summary');
  await p.waitForSelector('[data-atn-preview]');
  const label=await p.$eval('#atn-report',n=>n.textContent);assert.match(label,new RegExp('포스터화 '+report.levels+'단계'));
  await p.click('[data-atn-preview]');await p.waitForSelector('canvas.atn-after');
  const rgb=(sel,x)=>p.$eval(sel,(canvas,x)=>[...canvas.getContext('2d').getImageData(Math.floor(canvas.width*x),10,1,1).data],x);
  assert.deepEqual(await rgb('.atn-before',.2),[93,155,219,255]);assert.deepEqual(await rgb('.atn-after',.2),[85,170,255,255]);
  assert.deepEqual(await rgb('.atn-before',.8),[21,113,181,255]);assert.deepEqual(await rgb('.atn-after',.8),[0,85,170,255]);
  assert.deepEqual(fs.readFileSync(project),orig[0]);
  let confirmed=false;
  p.removeAllListeners('dialog');p.on('dialog',d=>{confirmed=true;void d.accept();});
  await p.click('[data-atn-apply]');await p.waitForFunction(()=>!document.querySelector('#atn-dialog').open);assert.ok(confirmed);
  const saved=p.waitForResponse(r=>r.ok()&&r.request().method()==='POST'&&r.url().endsWith('/api/save'));await p.click('#project-save');await saved;
  const clip=JSON.parse(fs.readFileSync(project)).clips[0];
  assert.deepEqual(clip.effects,[{type:report.nativeEffect,enabled:true,levels:report.levels}]);assert.equal(clip.assetId,asset.id);
  await open();
  const downloads=fs.mkdtempSync(path.join(c.store,'atn-output-'));
  await (await p.createCDPSession()).send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:downloads});await p.click('#export-frame-png');
  let file;
  for(let i=0;i<150&&!file;i++){
   file=fs.readdirSync(downloads).find(n=>n.endsWith('.png'));if(!file)await new Promise(r=>setTimeout(r,50));
  }
  assert.ok(file);
  const rgba=cp.execFileSync(ff,['-v','error','-threads','1','-i',path.join(downloads,file),'-frames:v','1','-pix_fmt','rgba','-threads','1','-f','rawvideo','-'],{maxBuffer:W*H*4+65536});
  const px=(x,y)=>{const i=4*(y*W+x);return [...rgba.subarray(i,i+4)]};
  assert.deepEqual(px(200,200),[85,170,255,255]);assert.deepEqual(px(1000,200),[0,85,170,255]);
  paths.slice(1).forEach((f,i)=>assert.deepEqual(fs.readFileSync(f),orig[i+1]));
  assert.deepEqual(fs.readFileSync(input),raw);assert.deepEqual(c.errors,[]);
  console.log('PST-07 exact ATN preflight matches the native Mac preview and explicitly accepted native effect, saved/reopened and decoded RGB patches verified; no MCP apply.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});

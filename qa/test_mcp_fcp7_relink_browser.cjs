'use strict';
const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),{execFileSync}=require('node:child_process');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
const py=process.env.CUT_STUDIO_MCP_QA_PYTHON||'python3';
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const c=await launch(),p=c.page;
 try{
  for(const d of ['projects','media'])fs.chmodSync(path.join(c.store,d),0o700);
  fs.mkdirSync(path.join(c.store,'mcp-render-output'),{mode:0o700});
  const media=path.join(c.store,'ordinary.mp4');
  execFileSync(ff,['-v','error','-nostdin','-f','lavfi','-i','color=red:s=1280x720:r=30:d=0.2','-f','lavfi','-i',
   'sine=frequency=431:sample_rate=48000:duration=0.2','-c:v','libx264','-threads','1','-preset','ultrafast',
   '-pix_fmt','yuv420p','-c:a','aac','-ac','2',media],{timeout:18000});
  async function post(endpoint,body,file){
   const r=await fetch(c.info+'api/'+endpoint,{method:'POST',headers:{'X-Cut-Studio':'local',
    'Content-Type':file?'application/octet-stream':'application/json',...(file?{'X-Filename':file}:{})},
    body:file?body:JSON.stringify(body)});
   assert.ok(r.ok,await r.clone().text());return r.json();
  }
  const asset=(await post('assets',fs.readFileSync(media),'privately-owned-fixture.mp4')).asset;
  const pid='fcp7-relink-test';
  await post('save',{id:pid,version:1,name:'privately named project',width:1280,height:720,fps:30,assets:[asset],
   tracks:[{id:'v1',name:'privately named track',type:'visual'}],
   clips:[[0,1,'one'],[2,4,'two']].map(([start,source,id])=>({id:'original-id-'+id,kind:'video',trackId:'v1',
    assetId:asset.id,start:start/30,duration:2/30,sourceIn:source/30}))});
  await p.goto(c.info,{waitUntil:'networkidle0'});
  await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),pid);
  await p.reload({waitUntil:'networkidle0'});await p.waitForSelector('.tl-clip[data-clip-id=original-id-one]');
  const downloads=fs.mkdtempSync(path.join(c.store,'xml-download-'));
  const session=await p.createCDPSession();
  await session.send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:downloads});
  const response=p.waitForResponse(r=>new URL(r.url()).pathname==='/api/exchange/export',{timeout:9000});
  await p.click('#exchange-menu summary');
  await p.$$eval('#exchange-menu button',buttons=>buttons.find(b=>b.textContent==='컷·제목·마커 XML 내보내기').click());
  const actual=await response;
  assert.ok(actual.ok(),await actual.text());
  let native;
  for(let i=0;i<120&&!native;i++){
   const file=fs.readdirSync(downloads).find(name=>name.endsWith('.xml'));
   if(file)native=path.join(downloads,file);
   else await new Promise(r=>setTimeout(r,50));
  }
  assert.ok(native,'native Chrome XML download missing');
  const output=execFileSync(py,['-B','qa/test_mcp_fcp7_relink.py',c.store,pid,asset.id,native],{
   env:{...process.env,PYTHONPATH:'.:qa'},encoding:'utf8',timeout:70000}).trim();
  assert.match(output,/^[a-f0-9]{32}$/);
  const relink=(await post('assets',fs.readFileSync(media),'source.mp4')).asset;
  assert.notEqual(asset.id,relink.id);
  const receiver='relink-destination';
  await post('save',{id:receiver,version:1,name:receiver,width:1280,height:720,fps:30,assets:[relink],
   tracks:[{id:'v1',name:'Video',type:'visual'}],clips:[]});
  await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),receiver);
  await p.reload({waitUntil:'networkidle0'});
  await p.waitForFunction(id=>document.querySelector('#project-name').value===id,{},receiver);
  const imported=p.waitForResponse(r=>new URL(r.url()).pathname==='/api/exchange/import',{timeout:10000});
  await (await p.$('#exchange-menu > input[accept=".xml,text/xml,application/xml"]')).uploadFile(path.join(c.store,'mcp-render-output',output+'.xml'));
  const response2=await imported;
  assert.ok(response2.ok(),await response2.text());
  const importedJSON=await response2.json();
  const clips=importedJSON.project.clips;
  assert.deepEqual(clips.map(c=>[c.assetId,...[c.start,c.duration,c.sourceIn].map(t=>Math.round(t*30))]),
    [[relink.id,0,2,1],[relink.id,2,2,4]]);
  await p.waitForFunction(()=>document.querySelectorAll('.tl-clip').length===2,{timeout:10000});
  console.log('XCH-01: Mac Chrome XML download and official MCP equivalent cut graph, private receipt, then native UI relink to freshly registered original.');
  assert.deepEqual(c.errors,[]);
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});

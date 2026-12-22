'use strict';
const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const py=process.env.CUT_STUDIO_MCP_QA_PYTHON||'python3',ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const c=await launch(),p=c.page;
 try{
  const id='owned-batch-mcp-fixture',name='Synthetic preset diagnostics';
  const img=path.join(c.store,'owned-rgb.png');
  execFileSync(ff,['-v','error','-f','lavfi','-i','color=c=red:s=96x96','-frames:v','1','-threads','1',img],{timeout:8000});
  async function post(route,data,filename){
   const r=await fetch(c.info+'api/'+route,{method:'POST',headers:{'X-Cut-Studio':'local',
    'Content-Type':filename?'application/octet-stream':'application/json',...(filename?{'X-Filename':filename}:{})},
    body:filename?data:JSON.stringify(data)});
   assert.ok(r.ok,await r.clone().text());return r.json();
  }
  const asset=(await post('assets',fs.readFileSync(img),'owned-rgb.png')).asset;
  await post('save',{version:1,id,name,width:720,height:720,fps:24,tracks:[{id:'v',type:'visual'}],assets:[asset],
    clips:[{id:'test',kind:'image',assetId:asset.id,trackId:'v',start:0,duration:.5,sourceIn:0}]});
  const project=path.join(c.store,'projects',id+'.cutstudio.json'),prior=fs.readFileSync(project);
  const reply=execFileSync(py,['-B','qa/test_mcp_visual_preset_batch.py','--browser-bridge',c.store],
    {env:{...process.env,PYTHONPATH:'.:qa'},encoding:'utf8',timeout:15000});
  assert.ok(!reply.includes('Private')&&!reply.includes('LUT_3D_SIZE')&&!reply.includes(c.store));
  const mcp=JSON.parse(reply),staged=path.join(c.store,'mcp-media-import','f'.repeat(32)+'.cutpreset-batch.json');
  const before=fs.readFileSync(staged);
  const files=JSON.parse(before).entries.map((s,i)=>{
   const f=path.join(c.store,'viewer-'+i+'.cutpreset.json');fs.writeFileSync(f,s);return f;
  });
  await p.goto(c.info,{waitUntil:'networkidle0'});
  await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);await p.reload({waitUntil:'networkidle0'});
  await p.waitForFunction(name=>document.querySelector('#project-name').value===name&&document.querySelector('.tl-clip'),{},name);
  await p.$eval('.tl-clip',n=>n.focus());await p.keyboard.press('Enter');
  const requests=[];p.on('request',r=>{if(new URL(r.url()).pathname.startsWith('/api/preset/'))requests.push(new URL(r.url()).pathname);});
  const nativeReports=[];p.on('response',async r=>{
   if(r.ok()&&r.url().endsWith('/api/preset/check'))nativeReports.push((await r.json()).summary);
  });
  await (await p.$('#preset-inspect-files')).uploadFile(...files);
  await p.waitForFunction(()=>document.querySelector('#preset-inspect-report [role=status]')?.textContent.includes('2개 사용 가능 / 4개 검사 실패'));
  const rows=await p.$$eval('#preset-inspect-report li',es=>es.map(e=>[e.dataset.result,!!e.querySelector('input[type=checkbox]')]));
  assert.deepEqual(rows,mcp.rows.map(x=>[x.status,x.selectableByNativePicker??false]));
  assert.deepEqual(nativeReports.map(s=>[s.effects,s.motion,s.transform,s.release,s.lut]),
     mcp.rows.filter(x=>x.status==='valid').map(x=>[x.effectCount,x.motionCount,x.transformCount,x.release,x.hasEmbeddedLut]));
  assert.match(await p.$eval('#preset-inspect-report li:nth-child(4)',e=>e.textContent),/LUT/);
  assert.match(await p.$eval('#preset-inspect-report li:nth-child(5)',e=>e.textContent),/LUT/);
  assert.equal(await p.evaluate(()=>localStorage.getItem('cut-studio-visual-preset-library-v1')),null);
  assert.deepEqual(fs.readFileSync(project),prior);assert.deepEqual(fs.readFileSync(staged),before);
  const luts=path.join(c.store,'luts');assert.deepEqual(fs.existsSync(luts)?fs.readdirSync(luts):[],[]);
  assert.ok(requests.length===4&&requests.every(x=>x==='/api/preset/check'));assert.deepEqual(c.errors,[]);
  console.log('Mac Chrome actual native preset multi-file picker: same ordered 2 valid/4 rejected, LUT detection and counts as official MCP, no changes.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});

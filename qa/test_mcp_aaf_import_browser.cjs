'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),{execFileSync}=require('node:child_process');
const {launch}=require('./test_audio_meter_browser.cjs');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
const py=process.env.CUT_STUDIO_MCP_QA_PYTHON||'python3';
const run=args=>execFileSync(ff,['-v','error','-nostdin','-threads','1',...args],{timeout:22000,maxBuffer:4*1024**2});
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 assert.ok(process.env.CUT_STUDIO_AAF_PYTHON);
 const c=await launch(),p=c.page;
 try{
  await p.setViewport({width:1480,height:1200});
  for(const d of ['projects','media'])fs.chmodSync(path.join(c.store,d),0o700);
  const staged=path.join(c.store,'mcp-media-import');fs.mkdirSync(staged,{mode:0o700});
  const vid=path.join(c.store,'picture.mp4'),wav=path.join(c.store,'audio.wav');
  run(['-f','lavfi','-i','testsrc2=size=320x180:rate=25','-an','-vf','setsar=1','-t','1.00','-pix_fmt','yuv420p',
     '-field_order','progressive','-color_range','tv','-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709',
     '-c:v','libx264','-bsf:v','h264_metadata=colour_primaries=1:transfer_characteristics=1:matrix_coefficients=1:video_full_range_flag=0','-threads','1',vid]);
  run(['-f','lavfi','-i','sine=f=823:sample_rate=48000','-t','1.00','-c:a','pcm_s16le','-fflags','+bitexact',wav]);
  async function post(endpoint,body,name){
   const binary=Buffer.isBuffer(body);
   const r=await fetch(c.info+'api/'+endpoint,{method:'POST',headers:{'X-Cut-Studio':'local',
    'Content-Type':binary?'application/octet-stream':'application/json',...(name?{'X-Filename':name}:{})},
    body:binary?body:JSON.stringify(body)});
   assert.ok(r.ok,await r.clone().text());return r;
  }
  const assets=[];
  for(const f of [vid,wav])assets.push((await (await post('assets',fs.readFileSync(f),path.basename(f))).json()).asset);
  const pid='mcp-aaf-offline-source';
  const project={id:pid,name:pid,version:1,width:1280,height:720,fps:25,assets,
    tracks:[{id:'v1',type:'visual'},{id:'a1',type:'audio'}],clips:[
    {id:'vcut',trackId:'v1',kind:'video',assetId:assets[0].id,start:2/25,sourceIn:4/25,duration:11/25},
    {id:'acut',trackId:'a1',kind:'audio',assetId:assets[1].id,start:3/25,sourceIn:5/25,duration:9/25}]};
  await post('save',project);
  const fixture=path.join(staged,'e'.repeat(32)+'.aaf');
  const response=await post('exchange/aaf/export-offline',{project,acknowledgeOffline:true});
  fs.writeFileSync(fixture,Buffer.from(await response.arrayBuffer()),{mode:0o600});
  const mcp=JSON.parse(execFileSync(py,['-B','qa/test_mcp_aaf_import.py',c.store,pid,...assets.map(a=>a.id)],{
   env:{...process.env,PYTHONPATH:'.:qa'},encoding:'utf8',timeout:80000}));
  const read=id=>JSON.parse(fs.readFileSync(path.join(c.store,'projects',id+'.cutstudio.json')));
  await p.goto(c.info,{waitUntil:'networkidle0'});
  async function open(id){
   await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
   await p.reload({waitUntil:'networkidle0'});
   await p.waitForFunction(id=>localStorage.getItem('cutStudioLast')===id&&document.querySelectorAll('.tl-clip').length===2,{},id);
  }
  await open(pid);
  await p.click('#aaf-relink-open');
  await (await p.$('#aaf-relink-file')).uploadFile(fixture);
  await p.waitForSelector('#aaf-relink-choices:not([hidden])');
  await p.select('#aaf-relink-video',assets[0].id);await p.select('#aaf-relink-audio',assets[1].id);
  await p.click('#aaf-relink-confirm');await p.click('#aaf-relink-apply');
  await p.waitForFunction(id=>localStorage.getItem('cutStudioLast')!==id,{},pid);
  const native=await p.evaluate(()=>localStorage.getItem('cutStudioLast'));
  assert.notEqual(native,mcp.projectId);
  const frameMap=p=>p.clips.map(c=>[c.kind,c.assetId,...[c.start,c.sourceIn,c.duration].map(t=>Math.round(t*25)),c.volume]);
  assert.deepEqual(frameMap(read(mcp.projectId)),frameMap(read(native)));
  assert.deepEqual(frameMap(read(native)).map(c=>c.slice(2,5)),[[2,4,11],[3,5,9]]);
  assert.deepEqual(read(native).aafReferenceBinding,read(mcp.projectId).aafReferenceBinding);
  async function decoded(id){
   await open(id);
   await p.click('#project-export');
   await p.waitForFunction(()=>!document.querySelector('#export-link').hidden,{timeout:35000});
   const name=await p.$eval('#export-link',e=>e.download),f=path.join(c.store,'exports',name);
   return [run(['-i',f,'-map','0:v:0','-vf','scale=16:8,format=rgb24','-threads','1','-f','rawvideo','-']),
           run(['-i',f,'-map','0:a:0','-ac','1','-ar','8000','-f','s16le','-'])];
  }
  const ordinary=await decoded(native),approved=await decoded(mcp.projectId);
  assert.equal(ordinary[0].length,13*16*8*3);
  assert.ok(ordinary[1].some(b=>b!==0));
  assert.deepEqual(approved,ordinary);
  assert.deepEqual(c.errors,[]);
  console.log('XCH-11: Native Mac browser relink and official MCP preserve two independent source cuts and metadata; all 13 decoded RGB frames and audible PCM exact.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});

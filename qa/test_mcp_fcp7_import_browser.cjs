'use strict';
const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),{execFileSync}=require('node:child_process');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
const py=process.env.CUT_STUDIO_MCP_QA_PYTHON||'python3';
const run=args=>execFileSync(ff,['-v','error','-nostdin','-threads','1',...args],{timeout:18000});
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const c=await launch(),p=c.page;
 try{
  for(const d of ['projects','media'])fs.chmodSync(path.join(c.store,d),0o700);
  const inDir=path.join(c.store,'mcp-media-import');fs.mkdirSync(inDir,{mode:0o700});
  const media=path.join(c.store,'ordinary.mp4');
  run(['-f','lavfi','-i','testsrc2=s=1280x720:r=30:d=0.4','-f','lavfi','-i',
    'sine=frequency=431:sample_rate=48000:duration=0.4','-c:v','libx264','-threads','1','-preset','ultrafast',
    '-pix_fmt','yuv420p','-c:a','aac','-ac','2',media]);
  async function post(endpoint,body,file){
   const r=await fetch(c.info+'api/'+endpoint,{method:'POST',headers:{'X-Cut-Studio':'local',
    'Content-Type':file?'application/octet-stream':'application/json',...(file?{'X-Filename':file}:{})},
    body:file?body:JSON.stringify(body)});
   assert.ok(r.ok,await r.clone().text());return r.json();
  }
  const asset=(await post('assets',fs.readFileSync(media),'source.mp4')).asset;
  const token='a'.repeat(32), staged=path.join(inDir,token+'.xml');
  const raw=execFileSync(py,['-B','-c',`from mcp_approved_fcp7 import render_relink_xml
import sys
p=dict(width=1280,height=720,fps=30,name='Cut Studio relink',
    tracks=[dict(id='v1',type='visual',name='Video')],
    clips=[dict(id=f'clip-{i}',kind='video',trackId='v1',assetId='source',start=s/30,
                sourceIn=src/30,duration=d/30) for i,(s,src,d) in enumerate(((0,2,4),(4,7,4)),1)])
sys.stdout.buffer.write(render_relink_xml(p,dict(type='video',hasAudio=True,width=1280,height=720),12))
`],{env:{...process.env,PYTHONPATH:'.'}});
  fs.writeFileSync(staged,raw,{mode:0o600});
  const setup='fcp7-native-setup';
  await post('save',{id:setup,version:1,name:setup,width:1280,height:720,fps:30,assets:[asset],
   tracks:[{id:'v1',name:'Video',type:'visual'}],clips:[]});
  await p.goto(c.info,{waitUntil:'networkidle0'});
  async function open(id){
   await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
   await p.reload({waitUntil:'networkidle0'});
   await p.waitForFunction(id=>localStorage.getItem('cutStudioLast')===id,{},id);
  }
  await open(setup);
  await p.waitForFunction(id=>document.querySelector('#project-name').value===id,{},setup);
  const saved=p.waitForResponse(r=>new URL(r.url()).pathname==='/api/save'&&r.ok());
  await (await p.$('#xml-editable-audio-file')).uploadFile(staged);
  const native=(await (await saved).json()).project;
  assert.notEqual(native.id,setup);
  const mcp=JSON.parse(execFileSync(py,['-B','qa/test_mcp_fcp7_import.py',c.store,asset.id],{
   env:{...process.env,PYTHONPATH:'.:qa'},encoding:'utf8',timeout:75000}));
  const snap=JSON.parse(fs.readFileSync(path.join(c.store,'projects',mcp.projectId+'.cutstudio.json')));
  const graph=project=>project.clips.map(c=>{
   const peer=project.clips.find(v=>v.id===c.avPeerId);
   assert.equal(peer.avPeerId,c.id);
   assert.equal(c.kind==='video'?c.audioDetached:c.audioFromVideo,true);
   return [c.kind,c.assetId,...[c.start,c.duration,c.sourceIn].map(t=>Math.round(t*30)),c.volume,peer.kind];
  }).sort();
  assert.deepEqual(graph(snap),graph(native));
  assert.deepEqual(graph(snap).map(c=>c.slice(2,5)),[[0,4,2],[4,4,7],[0,4,2],[4,4,7]]);
  async function decoded(id){
   await open(id);
   await p.waitForFunction(()=>document.querySelectorAll('.tl-clip[data-av-linked=true]').length===4,{});
   await p.click('#project-export');
   await p.waitForFunction(()=>!document.querySelector('#export-link').hidden,{timeout:35000});
   const file=path.join(c.store,'exports',await p.$eval('#export-link',e=>e.download));
   return [run(['-i',file,'-map','0:v:0','-vf','scale=16:8,format=rgb24','-threads','1','-f','rawvideo','-']),
           run(['-i',file,'-map','0:a:0','-ac','1','-ar','8000','-f','s16le','-'])];
  }
  const a=await decoded(native.id), b=await decoded(snap.id);
  assert.equal(a[0].length,8*16*8*3);assert.ok(a[1].length>=4000);
  assert.ok(a[1].some(byte=>byte!==0));assert.deepEqual(a,b);
  assert.deepEqual(c.errors,[]);
  console.log('XCH-02: Mac Chrome standalone native and official MCP projects reopen with four reciprocal A/V clips; eight decoded RGB frames and audible PCM identical.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});

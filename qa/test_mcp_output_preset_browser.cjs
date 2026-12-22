'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),{execFileSync}=require('node:child_process');
const {launch}=require('./test_audio_meter_browser.cjs');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',fp=process.env.FFPROBE||'/opt/homebrew/bin/ffprobe';
const py=process.env.CUT_STUDIO_MCP_QA_PYTHON||'python3';
const run=args=>execFileSync(ff,['-v','error','-nostdin','-threads','1',...args],{timeout:18000});
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const c=await launch(),p=c.page;
 try{
  for(const d of ['projects','media'])fs.chmodSync(path.join(c.store,d),0o700);
  const input=path.join(c.store,'mcp-media-import'),out=path.join(c.store,'mcp-render-output');
  for(const d of [input,out])fs.mkdirSync(d,{mode:0o700});
  const fixture=path.join(c.store,'native-original.mp4');
  run(['-f','lavfi','-i','testsrc2=s=1280x720:r=30:d=0.3','-f','lavfi','-i','sine=f=427:sample_rate=48000:duration=0.3',
   '-c:v','libx264','-preset','ultrafast','-threads','1','-pix_fmt','yuv420p','-c:a','aac','-ac','2',fixture]);
  async function post(endpoint,body,name){
   const r=await fetch(c.info+'api/'+endpoint,{method:'POST',headers:{'X-Cut-Studio':'local',
    'Content-Type':name?'application/octet-stream':'application/json',...(name?{'X-Filename':name}:{})},
    body:name?body:JSON.stringify(body)});
   assert.ok(r.ok,await r.clone().text());return r.json();
  }
  const asset=(await post('assets',fs.readFileSync(fixture),path.basename(fixture))).asset;
  const pid='native-preset-fixture';
  await post('save',{id:pid,name:pid,version:1,width:1280,height:720,fps:30,assets:[asset],
   tracks:[{id:'v1',type:'visual',name:'Video'}],
   clips:[{id:'one',kind:'video',trackId:'v1',assetId:asset.id,start:0,duration:.2,sourceIn:1/30}],exportRange:{in:0,out:.2}});
  const preset={kind:'cut-studio-export-preset',version:4,name:'private preset label',settings:{
   format:'mp4',encodeAcceleration:'off',outputFps:30,outputSize:'1280x720',videoBitrateKbps:720,audioBitrateKbps:96,
   loudnessTarget:null,loudnessPeak:null}};
  const file=path.join(input,'9'.repeat(32)+'.json');fs.writeFileSync(file,JSON.stringify(preset),{mode:0o600});
  await p.goto(c.info,{waitUntil:'networkidle0'});
  await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),pid);
  await p.reload({waitUntil:'networkidle0'});
  await p.waitForSelector('.tl-clip[data-clip-id=one]');
  async function videoExport(){
   const prior=await p.$eval('#export-link',e=>e.getAttribute('href'));
   const requested=p.waitForRequest(r=>r.method()==='POST'&&new URL(r.url()).pathname==='/api/render-range');
   await p.click('#sequence-marks');await p.waitForSelector('#marks-dialog[open]');
   await p.click('#range-export');
   const body=JSON.parse((await requested).postData());
   await p.waitForFunction(old=>{const e=document.querySelector('#export-link');return !e.hidden&&e.getAttribute('href')!==old;},{timeout:35000},prior);
   return [path.join(c.store,'exports',await p.$eval('#export-link',e=>e.download)),body];
  }
  const [base]=await videoExport();
  await p.click('#export-format-open');
  if(!await p.$eval('#export-presets',e=>e.open))await p.click('#export-presets summary');
  await (await p.$('#export-preset-file')).uploadFile(file);
  await p.waitForFunction(()=>document.querySelector('#export-preset-status').textContent.includes('적용 버튼'));
  await p.click('#export-format-form button[type=submit]');
  await p.waitForSelector('#export-format-dialog[open]',{hidden:true});
  const [ordinary,body]=await videoExport();
  const expect=preset.settings;
  for(const k of ['encodeAcceleration','outputFps','outputSize','videoBitrateKbps','audioBitrateKbps',
                  'loudnessTarget','loudnessPeak'])assert.equal(body[k],expect[k]);
  assert.equal(body.exportFormat,'mp4');
  const receipt=JSON.parse(execFileSync(py,['-B','qa/test_mcp_output_preset.py',c.store,pid,asset.id],{
   env:{...process.env,PYTHONPATH:'.:qa'},encoding:'utf8',timeout:70000}));
  const approved=path.join(out,receipt.outputId+'.mp4');
  function decoded(f){
   return [run(['-i',f,'-map','0:v:0','-f','framemd5','-']),run(['-i',f,'-vn','-f','s16le','-'])];
  }
  const n=decoded(ordinary),m=decoded(approved);
  assert.notDeepEqual(decoded(base)[0],n[0],'fixture must distinguish imported bitrate from default');
  assert.ok(m[0].equals(n[0]),'decoded video differs');
  assert.ok(m[1].equals(n[1]),'decoded audio differs');
  const streams=f=>JSON.parse(execFileSync(fp,['-v','error','-show_streams','-of','json',f],{encoding:'utf8'})).streams;
  for(const f of [ordinary,approved]){
   const [v,a]=streams(f);
   assert.deepEqual([v.codec_name,v.width,v.height,v.avg_frame_rate,v.nb_frames,a.codec_name],
                    ['h264',1280,720,'30/1','6','aac']);
  }
  assert.deepEqual(c.errors,[]);
  console.log('OUT-09: actual Mac native v4 picker received both approved bitrate values; six 720p30 H.264 frames and AAC PCM identical to MCP, distinct from default.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});

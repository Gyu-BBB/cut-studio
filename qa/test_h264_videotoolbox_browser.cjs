'use strict';
// Explicit later Mac acceptance; do not run alongside other heavy QA.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),os=require('node:os');
const {execFileSync}=require('node:child_process'),{launch}=require('./test_audio_meter_browser.cjs');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',fp=process.env.FFPROBE||'/opt/homebrew/bin/ffprobe';
const delay=ms=>new Promise(r=>setTimeout(r,ms));
async function project(c){
  const p=c.page,image=path.join(c.store,'sdr.png');
  execFileSync(ff,['-v','error','-f','lavfi','-i','color=0x674ab4:size=320x180','-frames:v','1',image]);
  await p.goto(c.info,{waitUntil:'networkidle0'});
  await p.click('#project-new');await p.select('#new-project-form [name=profile]','1280x720');
  await p.click('#new-project-form button[type=submit]');
  await (await p.$('#media-input')).uploadFile(image);await p.waitForSelector('.asset-add');await p.click('.asset-add');
  await p.$eval('[data-clip-field=duration]',e=>{e.value='.6';e.dispatchEvent(new Event('change',{bubbles:true}));});
  await p.click('#project-save');
  await p.waitForFunction(()=>!document.querySelector('#project-save').disabled&&!document.title.startsWith('●'));
  return p.evaluate(async()=> (await fetch('/api/project/'+localStorage.getItem('cutStudioLast')).then(r=>r.json())).project);
}
async function request(c,p,fields,route='/api/render'){
  return c.page.evaluate(async ({p,fields,route})=>{
    const r=await fetch(route,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},
      body:JSON.stringify({...p,exportFormat:'mp4',encodeAcceleration:'h264Hardware',...fields})});return {status:r.status,body:await r.json()};
  },{p,fields,route});
}
async function done(c,id,expected='complete'){
  for(let i=0;i<150;i++){
    const d=await fetch(c.info+'api/render/'+id).then(r=>r.json());
    if(!['queued','rendering'].includes(d.state)){assert.equal(d.state,expected,JSON.stringify(d));return d;}
    await delay(200);
  }
  throw Error('render timeout');
}
function proof(filename,w,h,frames){
  const value=JSON.parse(execFileSync(fp,['-v','error','-show_streams','-show_packets','-of','json',filename],{encoding:'utf8'}));
  const v=value.streams.find(s=>s.codec_type==='video'),a=value.streams.find(s=>s.codec_type==='audio');
  assert.deepEqual([v.codec_name,v.codec_tag_string,v.pix_fmt,v.width,v.height,v.avg_frame_rate,Number(v.nb_frames)],
    ['h264','avc1','yuv420p',w,h,'30/1',frames]);
  assert.deepEqual([a.codec_name,a.sample_rate,a.channels],['aac','48000',2]);
  const pts=value.packets.filter(s=>s.codec_type==='video').map(p=>Number(p.pts_time)).sort((a,b)=>a-b);
  assert.equal(pts.length,frames);assert.ok(pts.every((p,i)=>Math.abs(p-i/30)<.00001));
  const center=[...execFileSync(ff,['-v','error','-i',filename,'-frames:v','1','-vf',
    `crop=2:2:${w/2}:${h/2},format=rgb24`,'-f','rawvideo','-']).subarray(0,3)];
  return {center,frames,pcm:execFileSync(ff,['-v','error','-i',filename,'-vn','-f','s16le','-'])};
}
(async()=>{
  assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
  let c=null,fixture=null,fake=null;
  const original=process.env.PATH;
  try{
    c=await launch();const p=await project(c),page=c.page;
    await page.click('#export-format-open');
    await page.click('input[name=format][value=mp4]');
    await page.select('#export-encode-acceleration','h264Hardware');
    await page.waitForFunction(()=>document.querySelector('#export-encode-route').textContent.includes('H.264 VideoToolbox 전용'));
    await page.click('#export-format-form button[type=submit]');
    const pending=page.waitForResponse(r=>new URL(r.url()).pathname==='/api/render'&&r.request().method()==='POST');
    await page.click('#project-export');
    const full=await(await pending).json();assert.equal(full.encodingRoute.encoder,'h264_videotoolbox');
    assert.equal(full.encodingRoute.path,'videotoolbox-nosw');
    const completed=await done(c,full.id);
    const hardware=proof(path.join(c.store,'exports',completed.filename),1280,720,18);
    await page.waitForFunction(()=>!document.querySelector('#export-link').hidden);
    const software=await request(c,p,{encodeAcceleration:'auto'});
    assert.equal(software.status,202);assert.equal(software.body.encodingRoute.encoder,'libx264');
    const baseline=proof(path.join(c.store,'exports',(await done(c,software.body.id)).filename),1280,720,18);
    assert.ok(hardware.center.every((x,i)=>Math.abs(x-baseline.center[i])<=6),JSON.stringify([hardware.center,baseline.center]));
    assert.deepEqual(hardware.pcm,baseline.pcm);
    const range=await request(c,p,{exportRange:{in:.1,out:.4},videoBitrateKbps:4000,audioBitrateKbps:128},'/api/render-range');
    assert.equal(range.status,202);assert.equal(range.body.encodingRoute.encoder,'h264_videotoolbox');
    const ranged=proof(path.join(c.store,'exports',(await done(c,range.body.id)).filename),1280,720,9);
    const hd=await request(c,{...p,width:1920,height:1080},{videoBitrateKbps:6000});
    assert.equal(hd.status,202);const fullHD=proof(path.join(c.store,'exports',(await done(c,hd.body.id)).filename),1920,1080,18);
    assert.ok(fullHD.center.every((x,i)=>Math.abs(x-baseline.center[i])<=6));
    const before=fs.readdirSync(path.join(c.store,'exports')).length;
    for(const bad of [{exportFormat:'hevc'},{outputFps:24},{outputSize:'720x1280'},{width:3840,height:2160},{loudnessTarget:-16}]){
      const r=await request(c,p,bad);assert.equal(r.status,400);assert.ok(!r.body.id);
    }
    assert.equal(fs.readdirSync(path.join(c.store,'exports')).length,before);
    const diag=await fetch(c.info+'api/hardware-diagnostics').then(r=>r.json());
    assert.equal(diag.profiles.mp4Hardware.completed,true);assert.equal(diag.profiles.mp4.completed,true);
    assert.deepEqual(c.errors,[]);
    await c.cleanup();c=null;
    // Explicit failure in the hardware command must never retry x264.
    fixture=fs.mkdtempSync(path.join(os.tmpdir(),'cut-h264-vt-deny-'));
    const hardwareAttempt=path.join(fixture,'hardware-attempt'),fallback=path.join(fixture,'software-fallback');
    fs.writeFileSync(path.join(fixture,'ffmpeg'),`#!/bin/sh
if [ "$1" = "-hide_banner" ] && [ "$2" = "-encoders" ]; then
 printf 'Encoders:\\n V....D libx264 software h264\\n V....D h264_videotoolbox hardware h264\\n'
 exit 0
fi
for arg in "$@"; do
 case "$arg" in
 h264_videotoolbox) : > '${hardwareAttempt}'; printf 'deliberate hardware fixture failure\\n' >&2; exit 97 ;;
 libx264) if [ -f '${hardwareAttempt}' ]; then : > '${fallback}'; fi ;;
 esac
done
exec '${ff}' "$@"
`,{mode:0o755});
    process.env.PATH=fixture+':'+original;try{fake=await launch();}finally{process.env.PATH=original;}
    const d=await project(fake);const fail=await request(fake,d,{});
    assert.equal(fail.status,202);assert.equal(fail.body.encodingRoute.path,'videotoolbox-nosw');
    const failed=await done(fake,fail.body.id,'failed');
    assert.match(failed.error,/deliberate hardware fixture failure/);
    assert.ok(fs.existsSync(hardwareAttempt));assert.ok(!fs.existsSync(fallback));
    assert.equal(fs.readdirSync(path.join(fake.store,'exports')).length,0);
    const negative=await fetch(fake.info+'api/hardware-diagnostics').then(r=>r.json());
    assert.equal(negative.profiles.mp4Hardware.lastState,'failed');assert.equal(negative.profiles.mp4.lastState,'none');
    console.log(JSON.stringify({h264VideoToolbox:'actual native',fullFrames:hardware.frames,rangeFrames:ranged.frames,
      fullHDFrames:fullHD.frames,defaultSoftwareUnchanged:true,decodedAudioEqual:true,noFallback:true}));
  }finally{process.env.PATH=original;if(fake)await fake.cleanup();if(c)await c.cleanup();if(fixture)fs.rmSync(fixture,{recursive:true,force:true});}
})().catch(e=>{console.error(e);process.exitCode=1;});

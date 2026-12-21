'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),os=require('node:os');
const {execFileSync}=require('node:child_process'),{launch}=require('./test_audio_meter_browser.cjs');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',probe='/opt/homebrew/bin/ffprobe';
const waitText=(p,s,m)=>p.waitForFunction((s,m)=>document.querySelector(s)?.textContent.includes(m),{timeout:10000},s,m);
async function project(c){
 const p=c.page,asset=path.join(c.store,'color.png');
 execFileSync(ff,['-v','error','-f','lavfi','-i','color=0x674ab4:size=320x180','-frames:v','1',asset]);
 await p.goto(c.info,{waitUntil:'networkidle0'});
 await p.click('#project-new');await p.select('#new-project-form [name=profile]','1280x720');await p.click('#new-project-form button[type=submit]');
 await (await p.$('#media-input')).uploadFile(asset);await p.waitForSelector('.asset-add');await p.click('.asset-add');
 await p.$eval('[data-clip-field=duration]',e=>{e.value='.6';e.dispatchEvent(new Event('change',{bubbles:true}));});
 await p.click('#project-save');
 await p.waitForFunction(()=>!document.querySelector('#project-save').disabled&&!document.title.startsWith('●'));
 return await p.evaluate(async()=> (await fetch('/api/project/'+localStorage.getItem('cutStudioLast')).then(r=>r.json())).project);
}
async function setting(p,format,policy,phrase,apply=true){
 await p.click('#export-format-open');
 await p.click('input[name=format][value="'+format+'"]');
 await p.select('#export-encode-acceleration',policy);
 await waitText(p,'#export-encode-route',phrase);
 if(apply)await p.click('#export-format-form button[type=submit]');
}
async function encode(c,encoder){
 const p=c.page, prev=await p.$eval('#export-link',e=>e.getAttribute('href'));
 await p.click('#project-export');
 await p.waitForFunction(x=>{
    const e=document.querySelector('#export-link');return !e.hidden&&e.getAttribute('href')!==x||document.querySelector('#project-status').dataset.state==='error';
 },{timeout:30000},prev);
 if(await p.$eval('#export-link',e=>e.hidden))throw Error(await p.$eval('#project-status',e=>e.textContent));
 await waitText(p,'#export-status',encoder);
 const output=path.join(c.store,'exports',await p.$eval('#export-link',e=>e.download));
 const info=JSON.parse(execFileSync(probe,['-v','error','-show_streams','-show_format','-of','json',output],{encoding:'utf8'}));
 const v=info.streams.find(s=>s.codec_type==='video'),a=info.streams.find(s=>s.codec_type==='audio');
 const center=[...execFileSync(ff,['-v','error','-i',output,'-frames:v','1','-vf','crop=2:2:640:360,format=rgb24','-f','rawvideo','-']).subarray(0,3)];
 return {video:[v.codec_name,v.codec_tag_string,v.profile,v.pix_fmt,v.width,v.height,v.avg_frame_rate,v.nb_frames],audio:[a.codec_name,a.sample_rate,a.channels],duration:Number(info.format.duration),center};
}
function sameFormat(h,s){
 assert.deepEqual(h.video,['hevc','hvc1','Main','yuv420p',1280,720,'30/1','18']);
 assert.deepEqual(h.video,s.video);
 assert.deepEqual(h.audio,['aac','48000',2]);
 assert.deepEqual(h.audio,s.audio);
 assert.ok(Math.abs(h.duration-s.duration)<.05);
 assert.ok(h.center.every((x,i)=>Math.abs(x-s.center[i])<=4),JSON.stringify([h.center,s.center]));
}
(async()=>{
 let c=null,fake=null,temp=null;
 const original=process.env.PATH;
 try{
   c=await launch();
   await project(c);const p=c.page;
   await setting(p,'hevc','preferHardware','VideoToolbox HEVC로 인코딩');
   const hardware=await encode(c,'hevc_videotoolbox');
   await p.select('#ui-language','en');
   await setting(p,'hevc','off','The same HEVC MP4 format uses software encoding');
   const software=await encode(c,'libx265');
   sameFormat(hardware,software);
   const diag=await p.evaluate(async()=>fetch('/api/hardware-diagnostics').then(r=>r.json()));
   assert.equal(diag.profiles.hevc.completed,true);assert.equal(diag.profiles.hevcSoftware.completed,true);
   await p.reload({waitUntil:'networkidle0'});
   await p.click('#export-format-open');
   assert.equal(await p.$eval('#export-encode-acceleration',e=>e.value),'off');
   await p.click('#export-format-close');
   await setting(p,'mp4','preferHardware','has no hardware path for this format');
   const h264=await encode(c,'libx264');assert.equal(h264.video[0],'h264');
   await setting(p,'prores422','preferHardware','has no hardware path for this format');
   assert.deepEqual(c.errors,[]);
   await c.cleanup();c=null;
   temp=fs.mkdtempSync(path.join(os.tmpdir(),'cut-policy-no-vt-'));
   fs.writeFileSync(path.join(temp,'ffmpeg'),`#!/bin/sh
if [ "$1" = "-hide_banner" ] && [ "$2" = "-encoders" ]; then
 printf 'Encoders:\\n V....D libx265 software hevc\\n V....D libx264 software h264\\n V....D prores_ks software prores\\n'
 exit 0
fi
exec '${ff}' "$@"
`,{mode:0o755});
   process.env.PATH=temp+':'+original;
   try{fake=await launch();}finally{process.env.PATH=original;}
   const d=await project(fake);const q=fake.page;
   await q.select('#ui-language','en');
   await setting(q,'hevc','preferHardware','no HEVC hardware encoder',false);
   assert.equal(await q.$eval('#export-format-form button[type=submit]',b=>b.disabled),true);
   const denied=await q.evaluate(async d=>{
     const r=await fetch('/api/render',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},
                                      body:JSON.stringify({...d,exportFormat:'hevc',encodeAcceleration:'preferHardware'})});
     return {status:r.status,json:await r.json()};
   },d);
   assert.equal(denied.status,400);assert.ok(!denied.json.id);
   assert.equal(fs.readdirSync(path.join(fake.store,'exports')).length,0);
   await q.click('#export-format-close');
   await setting(q,'hevc','auto','VideoToolbox HEVC is absent from this FFmpeg build');
   sameFormat(hardware,await encode(fake,'libx265'));
   assert.deepEqual(fake.errors,[]);
   await fake.cleanup();fake=null;
   const attempted=path.join(temp,'software-attempt');
   fs.writeFileSync(path.join(temp,'ffmpeg'),`#!/bin/sh
if [ "$1" = "-hide_banner" ] && [ "$2" = "-encoders" ]; then
 printf 'Encoders:\\n V....D hevc_videotoolbox hardware hevc\\n V....D libx265 software hevc\\n'
 exit 0
fi
for arg in "$@"; do
 case "$arg" in
  hevc_videotoolbox) printf 'deliberate VideoToolbox fixture failure\\n' >&2; exit 97 ;;
  libx265) printf 'software attempted\\n' > '${attempted}' ;;
 esac
done
exec '${ff}' "$@"
`,{mode:0o755});
   process.env.PATH=temp+':'+original;
   try{fake=await launch();}finally{process.env.PATH=original;}
   await project(fake);const fail=fake.page;
   await fail.select('#ui-language','en');
   await setting(fail,'hevc','auto','HEVC uses VideoToolbox');
   await fail.click('#project-export');
   await fail.waitForFunction(()=>document.querySelector('#project-status').dataset.state==='error',{timeout:12000});
   assert.match(await fail.$eval('#project-status',e=>e.textContent),/deliberate VideoToolbox fixture failure/);
   const states=await fail.evaluate(async()=>fetch('/api/hardware-diagnostics').then(r=>r.json()));
   assert.equal(states.profiles.hevc.lastState,'failed');assert.equal(states.profiles.hevcSoftware.lastState,'none');
   assert.ok(!fs.existsSync(attempted));
   assert.equal(fs.readdirSync(path.join(fake.store,'exports')).length,0);
   assert.deepEqual(fake.errors,[]);

   console.log('PASS Mac Chrome HEVC VideoToolbox and libx265 same stream format/timing and independently decoded RGB, H.264 stays software, unsupported hardware blocks without files, deliberate build-missing auto same-codec preflight, runtime failure never retries',JSON.stringify({hardware,software}));
 }finally{if(fake)await fake.cleanup();if(c)await c.cleanup();if(temp)fs.rmSync(temp,{recursive:true,force:true});}
})().catch(e=>{console.error(e);process.exitCode=1;});

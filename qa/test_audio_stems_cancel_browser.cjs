'use strict';
// Isolated test only: slow a single staged WAV probe in the test server's environment.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),os=require('node:os');
const {execFileSync}=require('node:child_process'),{launch}=require('./test_audio_meter_browser.cjs');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',realProbe=process.env.FFPROBE||'/opt/homebrew/bin/ffprobe';
const wait=ms=>new Promise(r=>setTimeout(r,ms));
async function until(fn,limit=3000){
 const start=process.hrtime.bigint();
 while(Number(process.hrtime.bigint()-start)/1e6<limit){
  if(await fn())return;await wait(30);
 }
 throw Error('Timed out waiting for staged PCM probe or cleanup.');
}
(async()=>{
 const fixture=fs.mkdtempSync(path.join(os.tmpdir(),'cut-stems-slow-probe-'));
 const block=path.join(fixture,'block'),notice=path.join(fixture,'probe-pid'),wrapper=path.join(fixture,'ffprobe');
 const oldPath=process.env.PATH;
 let c;
 try{
  fs.writeFileSync(block,'hold');
  fs.writeFileSync(wrapper,`#!/usr/bin/perl
use strict;
use warnings;
my $file=$ARGV[-1]//'';
if ($file =~ m{/cut-export-[^/]+/track-01\\.wav$} && -f $ENV{CUT_QA_STEMS_BLOCK}) {
    open my $notice, '>', $ENV{CUT_QA_STEMS_PROBE_PID} or die;
    print $notice $$, "\\n";
    close $notice;
    sleep(30);
}
my $probe=$ENV{CUT_QA_STEMS_REAL_PROBE};
exec {$probe} $probe, @ARGV or die;
`,{mode:0o700});
  Object.assign(process.env,{PATH:fixture+':'+oldPath,CUT_QA_STEMS_BLOCK:block,
    CUT_QA_STEMS_PROBE_PID:notice,CUT_QA_STEMS_REAL_PROBE:realProbe});
  c=await launch();const p=c.page;
  process.env.PATH=oldPath;
  const file=path.join(c.store,'tone.wav');
  execFileSync(ff,['-v','error','-nostdin','-f','lavfi','-i','sine=frequency=613:sample_rate=48000',
    '-t','2','-c:a','pcm_s16le','-threads','1',file]);
  const bytes=fs.readFileSync(file);
  const post=(route,body,name)=>fetch(c.info+'api/'+route,{method:'POST',headers:{'X-Cut-Studio':'local',
   'Content-Type':name?'application/octet-stream':'application/json',...(name?{'X-Filename':name}:{})},
   body:name?body:JSON.stringify(body)});
  const r=await post('assets',bytes,'tone.wav');assert.equal(r.status,201,await r.clone().text());
  const {asset}=await r.json();
  const id='stems-cancel-test',project={version:1,id,name:id,fps:25,width:1280,height:720,assets:[asset],
   tracks:[{id:'audio',type:'audio'}],clips:[{id:'tone',trackId:'audio',assetId:asset.id,kind:'audio',start:0,duration:1.6,sourceIn:0}]};
  const saved=await post('save',project);assert.equal(saved.status,200,await saved.clone().text());
  const savedFile=path.join(c.store,'projects',id+'.cutstudio.json'),before=fs.readFileSync(savedFile);
  const exports=path.join(c.store,'exports'),prior=fs.readdirSync(exports);
  await p.goto(c.info,{waitUntil:'networkidle0'});await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
  await p.reload({waitUntil:'networkidle0'});await p.waitForSelector('.tl-clip');
  const response=p.waitForResponse(r=>r.url()===c.info+'api/render'&&r.status()===202&&r.request().method()==='POST');
  await p.click('#export-format-open');await p.click('#export-stems');
  const task=(await (await response).json()).id;
  await until(()=>fs.existsSync(notice)&&fs.readFileSync(notice,'utf8').trim());
  const pid=Number(fs.readFileSync(notice,'utf8'));assert.ok(Number.isInteger(pid)&&pid>1);
  process.kill(pid,0);
  const running=await (await fetch(c.info+'api/render/'+task)).json();
  assert.equal(running.phase,'audioPackaging');assert.equal(running.state,'rendering');
  assert.ok(fs.readdirSync(exports).some(x=>x.startsWith('cut-export-')));
  const done=p.waitForResponse(r=>r.url()===c.info+'api/render-cancel'&&r.ok());
  await p.click('#export-cancel');
  assert.equal((await (await done).json()).state,'cancelled');
  await until(()=>{
   try{process.kill(pid,0);return false;}
   catch(err){assert.equal(err.code,'ESRCH');return true;}
  },1500);
  await until(()=>JSON.stringify(fs.readdirSync(exports))===JSON.stringify(prior),1500);
  const canceled=await (await fetch(c.info+'api/render/'+task)).json();
  assert.equal(canceled.state,'cancelled');assert.equal(canceled.url,undefined);
  assert.equal(await p.$eval('#export-link',n=>n.hidden),true);
  await p.waitForFunction(()=>document.querySelector('#export-cancel').hidden);
  if(await p.evaluate(()=>document.querySelector('#export-overlay')?.open))await p.keyboard.press('Escape');
  fs.rmSync(block);
  await p.click('#export-format-open');await p.click('#export-stems');
  await p.waitForFunction(()=>!document.querySelector('#export-link').hidden);
  const retry=await p.$eval('#export-link',n=>n.download);assert.ok(retry.endsWith('.zip'));
  const waveform=execFileSync('/usr/bin/unzip',['-p',path.join(exports,retry),'track-01.wav']);
  const decoded=execFileSync(ff,['-v','error','-f','wav','-i','pipe:0','-f','f32le','-'],{input:waveform});
  assert.equal(decoded.length,76800*8);assert.ok(decoded.some(x=>x!==0));
  assert.deepEqual(fs.readFileSync(savedFile),before);assert.deepEqual(fs.readFileSync(file),bytes);
  assert.deepEqual(c.errors,[]);
  console.log('Actual Chrome: Cancel in audioPackaging kills the active staged WAV ffprobe, removes private partial ZIP, never publishes URL; clean retry decodes exact length.');
 }finally{
  process.env.PATH=oldPath;
  if(c)await c.cleanup();
  fs.rmSync(fixture,{recursive:true,force:true});
 }
})().catch(e=>{console.error(e);process.exitCode=1;});

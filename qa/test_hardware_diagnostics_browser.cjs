'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),os=require('node:os');
const {execFileSync}=require('node:child_process'),{launch}=require('./test_audio_meter_browser.cjs');
const chrome=process.env.CHROME_PATH||'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
const pp=require(process.env.CUT_STUDIO_PUPPETEER||path.join(os.homedir(),'workspace/projects/local-ai-tools/hyperframes/node_modules/puppeteer-core'));
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
const getter=p=>p.evaluate(async()=>await fetch('/api/hardware-diagnostics').then(r=>r.json()));
const diag='#processing-diagnostics';
async function addProject(p,url,fixture){
  await p.setViewport({width:1480,height:920});
  await p.goto(url,{waitUntil:'networkidle0'});
  await p.click('#project-new');
  await p.select('#new-project-form [name=profile]','1280x720');
  await p.click('#new-project-form button[type=submit]');
  await (await p.$('#media-input')).uploadFile(fixture);
  await p.waitForSelector('.asset-add');
  await p.click('.asset-add');
  await p.waitForSelector('#fx-add');
  await p.$eval('[data-clip-field=duration]',e=>{e.value='.4';e.dispatchEvent(new Event('change',{bubbles:true}));});
  await p.select('#fx-type','posterize');
  await p.click('#fx-add');
}
async function openStatus(p){await p.click('#export-format-open');if(!await p.$eval(diag,e=>e.open))await p.click(diag+' summary');}
async function waitForText(p,selector,phrase){
 await p.waitForFunction((s,m)=>document.querySelector(s)?.textContent.includes(m),{timeout:10000},selector,phrase);
}
(async()=>{
 const c=await launch();let other;
 try{
   const fixture=path.join(c.store,'observed-path.png'),p=c.page, requests=[];
   execFileSync(ff,['-v','error','-f','lavfi','-i','color=0x673b7f:size=320x180','-frames:v','1',fixture]);
   p.on('request',r=>requests.push(r.url()));
   await addProject(p,c.info,fixture);
   assert.equal(requests.some(s=>s.endsWith('/api/hardware-diagnostics')),false,'no probe until opened');
   await openStatus(p);
   await waitForText(p,'#processing-canvas-path','Canvas 2D');
   await waitForText(p,'#processing-effects-path','이 프레임에 사용된 WebGL2 출력');
   await waitForText(p,'[data-diagnostic-profile=hevc]','FFmpeg 빌드 목록에 있음');
   await waitForText(p,'[data-diagnostic-profile=hevc]','현재 실행에서 완료 기록 없음');
   const build=(await getter(p)).profiles;
   assert.equal(build.hevc.build,'listed');assert.equal(build.hevc.completed,false);
   assert.equal(build.mp4.path,build.prores422.path);assert.equal(build.mp4.path,'software');
   await p.click('#export-format-close');
   await p.select('#ui-language','en');
   await openStatus(p);
   await waitForText(p,diag+' summary','Processing path diagnostics');
   await waitForText(p,'#processing-effects-path','WebGL2 output used');
   await p.click('input[name=format][value=hevc]');await p.click('#export-format-form button[type=submit]');
   await p.click('#project-export');
   await p.waitForFunction(()=>!document.querySelector('#export-link').hidden||document.querySelector('#project-status').dataset.state==='error',{timeout:30000});
   if(await p.$eval('#export-link',a=>a.hidden))throw Error(await p.$eval('#project-status',x=>x.textContent));
   const output=path.join(c.store,'exports',await p.$eval('#export-link',x=>x.download));
   const codec=JSON.parse(execFileSync(ff.replace(/ffmpeg$/,'ffprobe'),['-v','error','-select_streams','v:0','-show_entries','stream=codec_name','-of','json',output],{encoding:'utf8'})).streams[0].codec_name;
   assert.equal(codec,'hevc');
   await openStatus(p);
   await waitForText(p,'[data-diagnostic-profile=hevc]','An actual export completed');
   const finished=(await getter(p)).profiles.hevc;
   assert.deepEqual(finished,{encoder:'hevc_videotoolbox',path:'videotoolbox-nosw',build:'listed',lastState:'complete',completed:true});
   await p.click('#export-format-close');
   assert.deepEqual(c.errors,[]);
   other=await pp.launch({executablePath:chrome,headless:true,userDataDir:path.join(c.store,'no-webgl'),
                         args:['--disable-background-networking','--disable-webgl']});
   const q=await other.newPage(),negative=[];q.on('pageerror',e=>negative.push(e.message));
   await addProject(q,c.info,fixture);
   assert.equal(await q.evaluate(()=>document.createElement('canvas').getContext('webgl2')===null),true);
   await openStatus(q);await waitForText(q,'#processing-canvas-path','Canvas 2D');
   await waitForText(q,'#processing-effects-path','이 프레임에 적용한 결과를 확인하지 못한 효과');
   assert.ok(!(await q.$eval('#processing-effects-path',x=>x.textContent)).includes('사용된 WebGL2'));
   assert.deepEqual(negative,[]);
   console.log('PASS actual Chrome Canvas2D + WebGL output, WebGL-disabled path, Korean/English, FFmpeg build separate from real completed VideoToolbox HEVC',finished);
 }finally{if(other)await other.close();await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});

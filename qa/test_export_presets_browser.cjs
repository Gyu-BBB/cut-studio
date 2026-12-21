'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process'),{launch}=require('./test_audio_meter_browser.cjs');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg', ffprobe='/opt/homebrew/bin/ffprobe';
const waitText=(p,s,m)=>p.waitForFunction((s,m)=>document.querySelector(s)?.textContent.includes(m),{timeout:10000},s,m);
const formats=['mp4','hevc','prores422','prores4444Alpha'], policies=['auto','off','preferHardware'];
const fixture=(name,format,encodeAcceleration)=>({kind:'cut-studio-export-preset',version:1,name,settings:{format,encodeAcceleration}});
const $=key=>'#export-preset-'+key;
const state=p=>p.evaluate(()=>[document.forms['export-format-form'].elements.format.value, document.querySelector('#export-encode-acceleration').value]);
async function open(p){await p.click('#export-format-open');if(!await p.$eval('#export-presets',e=>e.open))await p.click('#export-presets summary');}
async function importFile(p,root,name,contents){
 const filename=path.join(root,name);fs.writeFileSync(filename,contents);
 await (await p.$($('file'))).uploadFile(filename);
}
(async()=>{
 const c=await launch();
 try{
   const p=c.page;
   await p.goto(c.info,{waitUntil:'networkidle0'});
   await open(p);
   const pairs=formats.flatMap(f=>policies.map(a=>[f,a])).slice(0,10);
   for(const [i,[format,policy]] of pairs.entries()){
     await p.click('input[name=format][value="'+format+'"]');
     await p.select('#export-encode-acceleration',policy);
     await p.$eval($('name'),(e,i)=>e.value='내 프리셋 '+i,i);
     await p.click($('save'));
     await waitText(p,$('status'),'저장했어요');
   }
   await p.click($('save'));await waitText(p,$('status'),'같은 이름');
   await p.reload({waitUntil:'networkidle0'});
   await open(p);
   assert.equal(await p.$eval($('list'),e=>e.options.length),11);
   for(const [i,pair] of pairs.entries()){
     await p.select($('list'),String(i));await p.click($('load'));
     assert.deepEqual(await state(p),pair);
     assert.equal(await p.$eval($('name'),e=>e.value),'내 프리셋 '+i);
   }
   await p.click($('remove'));
   assert.equal(await p.$eval($('list'),e=>e.options.length),10);
   const cd=await p.createCDPSession();
   await cd.send('Page.setDownloadBehavior',{behavior:'allow',downloadPath:c.store});
   await p.click($('download'));
   const file=path.join(c.store,'cut-studio-export-preset.json');
   for(let i=0;i<50&&!fs.existsSync(file);i++)await new Promise(r=>setTimeout(r,100));
   assert.deepEqual(JSON.parse(fs.readFileSync(file)),fixture('내 프리셋 9',...pairs[9]));
   for(const [name,body,warning] of [
     ['adobe.epr','<Preset/>','Adobe .epr'],
     ['bad.json','not JSON','유효한'],
     ['large.json',' '.repeat(8193),'8KB'],
     ['future.json',JSON.stringify({...fixture('Future','hevc','off'),version:2}),'지원하지 않는'],
     ['unsupported.json',JSON.stringify(fixture('Future','custom','off')),'지원하지 않는'],
     ['injected.json',JSON.stringify({...fixture('Extra','hevc','off'),settings:{format:'hevc',encodeAcceleration:'off',bitrate:'8M'}}),'지원하지 않는'],
   ]){
     await importFile(p,c.store,name,body);await waitText(p,$('status'),warning);
     assert.deepEqual(await state(p),pairs[9]);
   }
   await importFile(p,c.store,'valid.json',JSON.stringify(fixture('<portable>','hevc','off')));
   await waitText(p,$('status'),'적용 버튼');
   assert.deepEqual(await state(p),['hevc','off']);
   assert.equal(await p.$eval($('name'),e=>e.value),'<portable>');
   await p.click('#export-format-close');
   assert.equal(await p.$eval('#project-export span',e=>e.textContent),'MP4 내보내기');
   await p.select('#ui-language','en');await open(p);
   await p.waitForFunction(()=>document.querySelector('#export-presets summary').textContent==='Export presets');
   assert.deepEqual(await state(p),['mp4','auto']);
   await importFile(p,c.store,'valid.json',JSON.stringify(fixture('Portable','hevc','off')));
   await waitText(p,$('status'),'Use Apply');
   await waitText(p,'#export-encode-route','uses software encoding');
   await p.click('#export-format-form button[type=submit]');
   await p.waitForSelector('#export-format-dialog[open]',{hidden:true});
   assert.match(await p.$eval('#project-export span',e=>e.textContent),/HEVC/);

   const asset=path.join(c.store,'color.png');
   execFileSync(ff,['-v','error','-f','lavfi','-i','color=0x305ab6:size=320x180','-frames:v','1',asset]);
   await p.click('#project-new');await p.select('#new-project-form [name=profile]','1280x720');await p.click('#new-project-form button[type=submit]');
   await (await p.$('#media-input')).uploadFile(asset);await p.waitForSelector('.asset-add');await p.click('.asset-add');
   await p.$eval('[data-clip-field=duration]',e=>{e.value='.6';e.dispatchEvent(new Event('change',{bubbles:true}));});
   await p.click('#project-export');
   await p.waitForFunction(()=>!document.querySelector('#export-link').hidden,{timeout:30000});
   await waitText(p,'#export-status','libx265');
   const output=path.join(c.store,'exports',await p.$eval('#export-link',e=>e.download));
   const {streams}=JSON.parse(execFileSync(ffprobe,['-v','error','-show_streams','-of','json',output],{encoding:'utf8'}));
   assert.deepEqual(streams.map(x=>x.codec_name),['hevc','aac']);
   assert.deepEqual([streams[0].width,streams[0].height,streams[0].avg_frame_rate,streams[0].nb_frames],[1280,720,'30/1','18']);
   execFileSync(ff,['-v','error','-i',output,'-f','null','-']);
   assert.deepEqual(c.errors,[]);
   console.log('10 named presets survive reload; JSON download/import, unsupported fixtures, cancel, English, and real HEVC/AAC output passed');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});

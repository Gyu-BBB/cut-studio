'use strict';
// The MLT comparison uses an independently installed authorized stock bundle,
// not Cut Studio source or scripts provided by XML.
const {launch}=require('./test_audio_meter_browser.cjs');
const {execFileSync}=require('node:child_process');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',W=1280,H=720;
const app=process.env.CUT_STUDIO_KDENLIVE_BUNDLE;
assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
assert.ok(app,'An existing local Kdenlive installation is required for the independent reference');
const melt=path.join(app,'Contents','MacOS','melt');
const run=(exe,args,opts={})=>execFileSync(exe,args,{timeout:28000,maxBuffer:10*1024*1024,...opts});
const coords=Array.from({length:12},(_,i)=>[(i%4)*320+160,Math.floor(i/4)*240+120]);
const colors=[[0,0,0],[12,12,12],[95,95,95],[255,255,255],[245,13,51],[38,219,27],
 [19,49,252],[155,78,124],[243,226,10],[14,220,209],[180,25,224],[72,112,136]];
(async()=>{
 const c=await launch(),p=c.page;
 try{
  const root=fs.realpathSync(fs.mkdtempSync(path.join(c.store,'grey-fixture-'))),src=path.join(root,'sdr.mp4'),raw=Buffer.alloc(W*H*3);
  for(let y=0;y<H;y++)for(let x=0;x<W;x++)raw.set(colors[Math.floor(y/240)*4+Math.floor(x/320)],(y*W+x)*3);
  run(ff,['-v','error','-f','rawvideo','-pix_fmt','rgb24','-s','1280x720','-r','30','-i','-','-frames:v','1',
   '-vf','scale=out_color_matrix=bt709:out_range=tv,format=yuv420p','-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709','-color_range','tv',
   '-c:v','libx264','-crf','0','-threads','1',src],{input:raw});
  const spec=fs.readFileSync(path.join(app,'Contents/Resources/effects/greyscale.xml'),'utf8');
  assert.match(spec,/tag="greyscale" id="greyscale"/);assert.doesNotMatch(spec,/<parameter/);
  const sandbox=['-p','(version 1) (allow default) (deny file-write*) (allow file-write* (subpath '+JSON.stringify(root)+') (literal "/dev/null")) (deny network*)'];
  const env={...process.env,HOME:root,CFFIXED_USER_HOME:root,XDG_CONFIG_HOME:root,XDG_CACHE_HOME:root,XDG_DATA_HOME:root,TMPDIR:root,QT_QPA_PLATFORM:'offscreen'};
  const decode=file=>run(ff,['-v','error','-i',file,'-an','-frames:v','1','-threads','1','-pix_fmt','rgb24','-f','rawvideo','-']);
  const native=effects=>{
   const out=path.join(root,effects.length?'stock-grey.mkv':'stock-color.mkv');
   run('/usr/bin/sandbox-exec',[...sandbox,melt,'-profile','atsc_720p_30',src,'in=0','out=0',...effects.flatMap(e=>['-filter',e]),
    '-consumer','avformat:'+out,'vcodec=ffv1','pix_fmt=yuv420p','an=1','threads=1','real_time=-1','-silent'],{cwd:root,env});
   return decode(out);
  };
  const post=async (route,data,name)=>{
   const r=await fetch(c.info+route,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':name?'application/octet-stream':'application/json',...(name?{'X-Filename':name}:{})},body:name?data:JSON.stringify(data)});
   assert.ok(r.ok,await r.clone().text());return r.json();
  };
  const {asset}=await post('api/assets',fs.readFileSync(src),'sdr.mp4'),id='stock-greyscale-test';
  await post('api/save',{version:1,id,name:id,width:W,height:H,fps:30,tracks:[{id:'v',name:'Visual',type:'visual'}],assets:[asset],
    clips:[{id:'clip',kind:'video',trackId:'v',assetId:asset.id,start:0,duration:1/30}]});
  const savedPath=path.join(c.store,'projects',id+'.cutstudio.json');
  const clip=()=>JSON.parse(fs.readFileSync(savedPath)).clips[0],initial=clip();
  await p.goto(c.info,{waitUntil:'domcontentloaded'});
  await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);await p.reload({waitUntil:'domcontentloaded'});
  const selectClip=async()=>{
   await p.waitForFunction(id=>document.querySelector('#project-name')?.value===id&&document.querySelector('.tl-clip'),{},id);
   await p.focus('.tl-clip');await p.keyboard.press('Enter');await p.waitForSelector('#kdenlive-stack-file');
  };
  await selectClip();
  const xml=path.join(root,'stock-greyscale.xml'),bad=path.join(root,'bad-greyscale.xml');
  const input='<effectgroup id="Stock neutral grey" parentIn="4"><effect id="greyscale"/></effectgroup>';
  fs.writeFileSync(xml,input);
  fs.writeFileSync(bad,input.replace('/>','><property name="level">0=1</property></effect>'));
  let consent=true,confirmations=0;
  p.removeAllListeners('dialog');p.on('dialog',d=>{confirmations++;return consent?d.accept():d.dismiss();});
  async function importPreset(file,code){
   const request=p.waitForResponse(r=>r.url().endsWith('/api/kdenlive/effect-stack')&&r.request().method()==='POST');
   await (await p.$('#kdenlive-stack-file')).uploadFile(file);
   const r=await request;assert.equal(r.status(),code,await r.text());
   await p.waitForFunction(()=>!document.querySelector('#kdenlive-stack-import').disabled);
  }
  await importPreset(bad,400);assert.equal(confirmations,0);
  assert.equal(await p.$$eval('.fx-row',n=>n.length),0);
  consent=false;await importPreset(xml,200);assert.equal(confirmations,1);
  assert.equal(await p.$$eval('.fx-row',n=>n.length),0);
  consent=true;await importPreset(xml,200);
  await p.waitForSelector('[data-fx-type=photoGray]');assert.equal(confirmations,2);
  const save=p.waitForResponse(r=>r.url().endsWith('/api/save')&&r.request().method()==='POST');
  await p.click('#project-save');assert.equal((await save).status(),200);
  const {effects,...other}=clip();assert.deepEqual(other,initial);
  assert.deepEqual(clip().effects,[{type:'photoGray',enabled:true}]);
  await p.reload({waitUntil:'domcontentloaded'});await selectClip();await p.waitForSelector('[data-fx-type=photoGray]');
  const cdp=await p.browser().target().createCDPSession();
  const downloads=path.join(root,'downloads');fs.mkdirSync(downloads);
  await cdp.send('Browser.setDownloadBehavior',{behavior:'allowAndName',downloadPath:downloads,eventsEnabled:true});
  let state,guid;
  cdp.on('Browser.downloadWillBegin',e=>{if(e.suggestedFilename==='Native stock grey.xml')guid=e.guid;});
  cdp.on('Browser.downloadProgress',e=>{if(e.guid===guid)state=e.state;});
  await p.type('#preset-title','Native stock grey');await p.focus('#kdenlive-stack-export');await p.keyboard.press('Enter');
  for(let i=0;i<110&&state!=='completed';i++)await new Promise(r=>setTimeout(r,50));
  assert.equal(state,'completed');
  const saved=path.join(downloads,'Native stock grey.xml');fs.renameSync(path.join(downloads,guid),saved);
  const [effect]=JSON.parse(run(process.env.PYTHON||'python3',['-B','-c',`
import json,sys,xml.etree.ElementTree as E
root=E.parse(sys.argv[1]).getroot()
print(json.dumps([[e.get('id'),len(e)] for e in root.findall('effect')]))
`,saved]));
  assert.deepEqual(effect,['greyscale',0]);
  await importPreset(saved,200);assert.equal(confirmations,3);
  await p.click('#project-export');
  await p.waitForSelector('#export-link:not([hidden])',{timeout:20000});
  const output=path.join(c.store,'exports',await p.$eval('#export-link',e=>e.download));
  const mlt=native([effect[0]]),baseline=native([]),own=decode(output);
  const sample=(buf,x,y)=>Array.from(buf.subarray((y*W+x)*3,(y*W+x)*3+3));
  const rows=coords.map(([x,y])=>[sample(mlt,x,y),sample(own,x,y),sample(baseline,x,y)]);
  for(const [stock,result] of rows){assert.ok(stock.every(c=>c===stock[0]));assert.ok(result.every(c=>c===result[0]));}
  const diffs=rows.flatMap(([stock,result])=>stock.map((c,i)=>Math.abs(c-result[i])));
  assert.ok(Math.max(...diffs)<=2,JSON.stringify(rows));
  assert.ok(rows.slice(4).every(([, ,control])=>Math.max(...control)-Math.min(...control)>45));
  assert.deepEqual(c.errors,[]);
  console.log('Mac Chrome Kdenlive fixed greyscale UI stock XML import/export/reimport, saved unrelated state unchanged; 12 sampled BT.709 patches, maximum RGB difference '+Math.max(...diffs)+'/255.');
  if(process.env.CUT_STUDIO_STOCK_SERIAL==='1')console.log('CUT_STOCK_REPORT '+JSON.stringify({case:'greyscale',roundtrip:true,metrics:{crossRGB:Math.max(...diffs)},atomicUnsupported:true}));
 }finally{await c.cleanup();}
})().then(()=>process.exit(0)).catch(e=>{console.error(e);process.exit(1);});

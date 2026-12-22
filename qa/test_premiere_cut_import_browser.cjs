const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),cp=require('node:child_process');
const {launch}=require('./test_audio_meter_browser.cjs');
const {readActiveCuts}=require('../native/premiere-cut-handoff/cuts.js');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const c=await launch(),p=c.page,nativeExport=process.argv.includes('--native-export');
 try{
  const post=(url,data,file)=>fetch(c.info+url,{method:'POST',headers:{'X-Cut-Studio':'local',
   'Content-Type':file?'application/octet-stream':'application/json',...(file?{'X-Filename':file}:{})},body:file?data:JSON.stringify(data)});
  const assets=[],spec=[['a.mp4','yellow','red',3,12,6],['b.mp4','green','blue',15,6,9]],T=8467200000;
  const clips=[];
  for(const [filename,first,second,start,source,duration] of spec){
   const target=path.join(c.store,filename);
   cp.execFileSync(ff,['-v','error','-f','lavfi','-i',`color=${first}:s=1280x720:r=30:d=0.2`,
     '-f','lavfi','-i',`color=${second}:s=1280x720:r=30:d=0.8`,
     '-f','lavfi','-i','sine=frequency=440:sample_rate=48000:duration=1',
     '-filter_complex','[0:v][1:v]concat=n=2:v=1:a=0[v]','-map','[v]','-map','2:a','-c:a','aac',
     '-c:v','libx264','-preset','ultrafast','-threads','1','-pix_fmt','yuv420p',target]);
   const up=await post('api/assets',fs.readFileSync(target),filename);assert.ok(up.ok,await up.clone().text());
   assets.push((await up.json()).asset);
   const tick=f=>({ticks:String(f*T)});
   clips.push({getSpeed:()=>1,isSpeedReversed:()=>false,isDisabled:()=>false,isAdjustmentLayer:()=>false,
    getStartTime:()=>tick(start),getEndTime:()=>tick(start+duration),getInPoint:()=>tick(source),getOutPoint:()=>tick(source+duration),
    getProjectItem:()=>({getMediaFilePath:()=>'/not/accessed/'+filename,isOffline:()=>false,isSequence:()=>false,isMulticamClip:()=>false,isMergedClip:()=>false})});
  }
  const ppro={ClipProjectItem:{cast:x=>x},Constants:{TrackItemType:{CLIP:1,TRANSITION:2}},
   Project:{getActiveProject:()=>({getActiveSequence:()=>({
    getSettings:()=>({getVideoFrameRate:()=>({ticksPerFrame:T})}),getFrameSize:()=>({width:1280,height:720}),
    getVideoTrackCount:()=>1,getVideoTrack:()=>({getTrackItems:type=>type===1?clips:[],isMuted:()=>false})
   })})}};
  const data=await readActiveCuts(ppro);let manifest=JSON.stringify(data);const id='premiere-cut-source';
  const assetIds=assets.map(a=>a.id),mapping={src1:assetIds[0],src2:assetIds[1]};
  const nativeClips=nativeExport?spec.map((v,i)=>({id:'original-'+i,kind:'video',trackId:'v1',assetId:assetIds[i],
    start:v[3]/30,sourceIn:v[4]/30,duration:v[5]/30})):[];
  const seed=await post('api/save',{version:1,id,name:id,width:1280,height:720,fps:30,assets,clips:nativeClips,
   tracks:[{id:'v1',name:'Picture',type:'visual'}]});assert.ok(seed.ok,await seed.clone().text());
  const original=path.join(c.store,'projects',id+'.cutstudio.json'),before=fs.readFileSync(original);
  const endpoint='api/exchange/premiere-cuts/preview';
  const check=async(body,status)=>{const r=await post(endpoint,body);assert.equal(r.status,status,await r.clone().text());return r;};
  const good={manifest,mapping,assetIds,acknowledged:true};
  await check({...good,mapping:{src1:'not-a-project-id',src2:assetIds[1]}},400);
  await check({...good,mapping:{src1:assetIds[0],src2:assetIds[0]}},400);
  await check({...good,acknowledged:false},400);
  const falseSize={...data,width:720,height:720};
  await check({...good,manifest:JSON.stringify(falseSize)},400);
  await check({...good,manifest:JSON.stringify({...data,sources:[{...data.sources[0],name:'/tmp/a.mp4'},data.sources[1]]})},400);
  await p.goto(c.info,{waitUntil:'networkidle0'});
  await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);await p.reload({waitUntil:'networkidle0'});
  if(nativeExport){
   const trigger='api/exchange/premiere-cuts/export';
   const doc=JSON.parse(before);
   const declined=await post(trigger,{...doc,clips:doc.clips.map(x=>({...x,rotation:12}))});
   assert.equal(declined.status,400);
   const download=path.join(c.store,'native-manifest');fs.mkdirSync(download);
   await (await p.createCDPSession()).send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:download});
   const exporting=p.waitForResponse(r=>new URL(r.url()).pathname==='/'+trigger);
   await p.click('#exchange-menu summary');await p.click('#premiere-cut-export');
   const response=await exporting;assert.ok(response.ok(),await response.text());
   const expected=(await response.json()).manifest;
   let destination;
   for(let i=0;i<80&&!destination;i++){
    const n=fs.readdirSync(download).find(x=>x.endsWith('-premiere-cuts.json'));
    if(n)destination=path.join(download,n);else await new Promise(r=>setTimeout(r,50));
   }
   assert.ok(destination);manifest=fs.readFileSync(destination,'utf8');
   assert.equal(manifest,expected);assert.deepEqual(JSON.parse(manifest),data);
   assert.doesNotMatch(manifest,/not\/accessed|file:|\.cutstudio|assetId|\/tmp/);
  }
  const file=path.join(c.store,'from-uxp-mock.json');fs.writeFileSync(file,manifest);
  await (await p.$('#premiere-cut-file')).uploadFile(file);
  await p.waitForSelector('#premiere-cut-dialog[open]');
  assert.deepEqual(await p.$$eval('#premiere-cut-dialog select',els=>els.map(e=>e.value)),['','']);
  assert.match(await p.$eval('#premiere-cut-dialog',el=>el.innerText),/미검증|unverified/);
  await p.select('select[name=src1]',assetIds[0]);await p.select('select[name=src2]',assetIds[1]);
  const pending=p.waitForResponse(r=>new URL(r.url()).pathname==='/api/save'&&r.ok());
  await p.click('#premiere-cut-dialog button[type=submit]');
  const result=(await (await pending).json()).project;
  assert.notEqual(result.id,id);
  assert.deepEqual(result.clips.map(k=>[k.start*30,k.sourceIn*30,k.duration*30,k.volume]),spec.map(x=>x.slice(3).concat(0)));
  assert.deepEqual(fs.readFileSync(original),before);
  await p.waitForFunction(n=>localStorage.getItem('cutStudioLast')===n,{},result.id);
  await p.reload({waitUntil:'networkidle0'});
  await p.waitForFunction(()=>document.querySelectorAll('.tl-clip').length===2);
  await p.click('#project-export');
  await p.waitForFunction(()=>!document.querySelector('#export-link').hidden,{timeout:35000});
  const rendered=path.join(c.store,'exports',await p.$eval('#export-link',e=>e.download));
  const colors=[.04,.16,.38,.64].map(t=>[...cp.execFileSync(ff,['-v','error','-ss',String(t),'-i',rendered,'-vf','scale=1:1','-frames:v','1','-pix_fmt','rgb24','-f','rawvideo','-'])]);
  assert.ok(colors[0].every(x=>x<20)&&colors[1][0]>200&&colors[2].every(x=>x<20)&&colors[3][2]>200,JSON.stringify(colors));
  const audio=cp.execFileSync(ff,['-v','error','-i',rendered,'-vn','-ac','1','-f','s16le','-']);
  for(let i=0;i<audio.length-1;i+=2)assert.ok(Math.abs(audio.readInt16LE(i))<=1);
  assert.deepEqual(c.errors,[]);
  console.log(nativeExport?'Native manifest roundtrip: path-free real download, exact relink/offsets and silent output.':'UXP mock to native app: explicit relink, exact offsets/gaps, silent output despite source audio, unchanged original.',colors);
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});

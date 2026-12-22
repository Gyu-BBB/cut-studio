'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process'),{launch}=require('./test_audio_meter_browser.cjs');
const py=process.env.CUT_STUDIO_MCP_QA_PYTHON||'python3';

function fixture(){
 const frames=48000,w=Buffer.alloc(44+frames*2);
 w.write('RIFF');w.writeUInt32LE(w.length-8,4);w.write('WAVEfmt ',8);w.writeUInt32LE(16,16);
 w.writeUInt16LE(1,20);w.writeUInt16LE(1,22);w.writeUInt32LE(48000,24);
 w.writeUInt32LE(96000,28);w.writeUInt16LE(2,32);w.writeUInt16LE(16,34);
 w.write('data',36);w.writeUInt32LE(frames*2,40);
 for(let i=0;i<frames;i++){
  // Tones well away from transition intervals have known envelope extrema.
  const amplitude=i<4800||i>=43200?.95:i<14400?0:i<24000?.25:i<38400?.75:0;
  w.writeInt16LE(Math.round(amplitude*32767*Math.sin(Math.PI*i/24)),44+i*2);
 }
 return w;
}
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const c=await launch(),p=c.page,id='waveform-fixture';
 try{
  const bytes=fixture();
  const post=(route,body,file)=>fetch(c.info+'api/'+route,{method:'POST',headers:{
   'X-Cut-Studio':'local','Content-Type':file?'application/octet-stream':'application/json',...(file?{'X-Filename':file}:{})},
   body:file?body:JSON.stringify(body)});
  const registered=await post('assets',bytes,'fixture-name-hidden.wav');
  assert.equal(registered.status,201,await registered.clone().text());
  const {asset}=await registered.json();
  assert.equal(asset.nativeWavSamples,48000);
  const draft={id,version:1,name:id,width:1280,height:720,fps:30,assets:[asset],tracks:[{id:'a',name:'audio',type:'audio'}],
    clips:[{id:'wave-clip',assetId:asset.id,kind:'audio',trackId:'a',start:.2,duration:.8,sourceIn:.1}]};
  const saved=await post('save',draft);assert.equal(saved.status,200,await saved.clone().text());
  const files=[path.join(c.store,'projects',id+'.cutstudio.json'),path.join(c.store,'media',asset.id+'.wav')];
  const before=files.map(f=>fs.readFileSync(f));
  for(const dir of ['media','projects'])fs.chmodSync(path.join(c.store,dir),0o700);
  await p.goto(c.info,{waitUntil:'networkidle0'});
  await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
  const response=p.waitForResponse(r=>new URL(r.url()).pathname==='/api/waveform/'+asset.id&&r.ok());
  await p.reload({waitUntil:'networkidle0'});
  const native=await (await response).json();
  await p.waitForSelector('.tl-clip[data-clip-id="wave-clip"] .cs-clip-wave path:nth-of-type(2)');
  const mcp=JSON.parse(execFileSync(py,['-B','qa/test_mcp_waveform_bridge.py',c.store,id,asset.id],{
   env:{...process.env,PYTHONPATH:'.:qa'},encoding:'utf8',timeout:40000}));
  assert.deepEqual([mcp.kind,mcp.startFrame,mcp.endFrameExclusive,mcp.fps,mcp.sourceStartSeconds,mcp.durationSeconds,mcp.binStepSeconds],
   ['approved_clip_waveform',6,30,30,.1,.8,.0025]);
  assert.deepEqual(native,{state:'complete',step:mcp.binStepSeconds,duration:mcp.durationSeconds,peaks:mcp.peaks});
  assert.equal(mcp.peaks.length,320);
  for(const [bin,value] of [[36,0],[101,250],[221,750],[296,0]]){
   const [low,high]=mcp.peaks[bin];
   assert.ok(Math.abs(low+value)<=3&&Math.abs(high-value)<=3,JSON.stringify({bin,low,high,value}));
   const svg=await p.$eval('.tl-clip[data-clip-id="wave-clip"] .cs-clip-wave path:nth-of-type(2)',e=>e.getAttribute('d'));
   const x=(1000*bin*mcp.binStepSeconds/mcp.durationSeconds).toFixed(3),y=(50-Math.max(0,high/1000)*48).toFixed(2);
   assert.ok(svg.includes(x+','+y));
  }
  assert.deepEqual(files.map(f=>fs.readFileSync(f)),before);
  assert.deepEqual(c.errors,[]);
  console.log(JSON.stringify({nativeSvgBins:mcp.peaks.length,binStep:mcp.binStepSeconds,quiet:mcp.peaks[36],medium:mcp.peaks[101],loud:mcp.peaks[221]}));
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});

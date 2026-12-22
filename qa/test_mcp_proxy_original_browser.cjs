'use strict';
const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'), fs=require('node:fs'),path=require('node:path'),{execFileSync}=require('node:child_process');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
const py=process.env.CUT_STUDIO_MCP_QA_PYTHON||'python3';
const run=args=>execFileSync(ff,['-v','error','-nostdin','-threads','1',...args],{timeout:18000});
const tone=(buf,f)=>{
 let x=0,y=0;
 for(let i=0;i<buf.length/2;i++){
  const v=buf.readInt16LE(i*2)/32768,t=2*Math.PI*i*f/8000;
  x+=v*Math.cos(t);y+=v*Math.sin(t);
 }
 return Math.hypot(x,y)*4/buf.length;
};
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const c=await launch(),p=c.page;
 try{
  for(const d of ['projects','media'])fs.chmodSync(path.join(c.store,d),0o700);
  const out=path.join(c.store,'mcp-render-output');fs.mkdirSync(out,{mode:0o700});
  const make=(file,color,size,hz)=>run(['-f','lavfi','-i','color='+color+':s='+size+':r=30:d=0.2',
   '-f','lavfi','-i','sine=frequency='+hz+':sample_rate=48000:duration=0.2','-c:v','libx264','-threads','1',
   '-preset','ultrafast','-pix_fmt','yuv420p','-c:a','aac','-ac','2',file]);
  async function post(endpoint,body,file){
   const r=await fetch(c.info+'api/'+endpoint,{method:'POST',headers:{'X-Cut-Studio':'local',
    'Content-Type':file?'application/octet-stream':'application/json',...(file?{'X-Filename':file}:{})},
    body:file?body:JSON.stringify(body)});
   assert.ok(r.ok,await r.clone().text());return r.json();
  }
  const synthetic=path.join(c.store,'original-431.mp4');make(synthetic,'red','1280x720',431);
  const asset=(await post('assets',fs.readFileSync(synthetic),'original-431.mp4')).asset;
  const pid='original-proxy-proof',aid=asset.id;
  const proxy=path.join(c.store,'media',aid+'.proxy.mp4');make(proxy,'lime','320x180',953);
  await post('save',{id:pid,version:1,name:'Approved original while proxy QA',width:1280,height:720,fps:30,
   assets:[asset],tracks:[{id:'v1',name:'Video',type:'visual'}],
   clips:[{id:'only',kind:'video',trackId:'v1',assetId:aid,start:0,duration:0.2,sourceIn:0}],
   exportRange:{in:0,out:0.2}});
  await p.goto(c.info,{waitUntil:'networkidle0'});
  await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),pid);
  await p.reload({waitUntil:'networkidle0'});await p.waitForSelector('.tl-clip[data-clip-id=only]');
  const card='.asset-card[data-asset-id="'+aid+'"]';
  async function show(src,color){
   await p.$eval(card+' .asset-info',node=>node.click());
   await p.waitForFunction(request=>{
    const v=document.querySelector('#source-screen video');
    if(!v||v.readyState<2||new URL(v.currentSrc).pathname!==request.src)return false;
    const canvas=document.createElement('canvas');canvas.width=canvas.height=1;
    const g=canvas.getContext('2d');g.drawImage(v,0,0,1,1);
    const rgb=g.getImageData(0,0,1,1).data;
    return rgb[request.color]>205&&rgb[1-request.color]<25;
   },{timeout:12000},{src,color});
   await p.click('#source-close');
  }
  const rgb=file=>run(['-i',file,'-map','0:v:0','-vf','scale=2:2,format=rgb24','-threads','1','-f','rawvideo','-']);
  const pcm=file=>run(['-i',file,'-vn','-ac','1','-ar','8000','-f','s16le','-']);
  async function nativeRange(){
   await p.click('#sequence-marks');await p.waitForSelector('#marks-dialog[open]');
   const old=await p.$eval('#export-link',e=>e.getAttribute('href'));
   await p.click('#range-export');
   await p.waitForFunction(prior=>{const e=document.querySelector('#export-link');return !e.hidden&&e.getAttribute('href')!==prior;},{timeout:30000},old);
   const file=path.join(c.store,'exports',await p.$eval('#export-link',e=>e.download));
   return [rgb(file),pcm(file)];
  }
  await show('/media/'+aid,0);
  await p.click('#proxy-mode');await show('/proxy/'+aid,1);
  assert.ok(tone(pcm(proxy),953)>tone(pcm(proxy),431)*8);
  const ui=await nativeRange();
  const receipt=JSON.parse(execFileSync(py,['-B','qa/test_mcp_proxy_original.py',c.store,pid,aid],
   {env:{...process.env,PYTHONPATH:'.:qa'},encoding:'utf8',timeout:50000}));
  assert.equal(receipt.frameCount,6);assert.equal(receipt.sourceBasis,'approved_original_only');
  const artifact=path.join(out,receipt.outputId+'.mp4');
  assert.equal(fs.statSync(artifact).mode&0o777,0o600);
  const mcp=[rgb(artifact),pcm(artifact)];assert.deepEqual(mcp,ui);
  assert.equal(mcp[0].length,6*12);
  for(let i=0;i<mcp[0].length;i+=3)assert.ok(mcp[0][i]>235&&mcp[0][i+1]<20);
  assert.ok(tone(mcp[1],431)>tone(mcp[1],953)*8);
  assert.deepEqual(fs.readFileSync(path.join(c.store,'media',aid+'.mp4')),fs.readFileSync(synthetic));
  assert.deepEqual(c.errors,[]);
  console.log('MED-08: six frame Mac Chrome proxy-on native range and exact SDK A/V match original red/431Hz, not proxy green/953Hz; missing original refused.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});

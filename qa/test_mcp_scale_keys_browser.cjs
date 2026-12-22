'use strict';
const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
const keys={scale:[{t:0,v:.2,ease:'linear'},{t:1,v:.45,ease:'linear'}]};
const run=args=>execFileSync(ff,['-v','error','-threads','1',...args],{maxBuffer:1200000,timeout:15000});
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 assert.ok(process.env.CUT_STUDIO_MCP_PYTHON);
 const c=await launch(),p=c.page;
 try{
  const dir=path.join(c.store,'projects');fs.chmodSync(dir,0o700);
  const post=async(endpoint,body,name)=>{
    const r=await fetch(c.info+endpoint,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':name?'application/octet-stream':'application/json',
      ...(name?{'X-Filename':name}:{})},body:name?body:JSON.stringify(body)});
    assert.ok(r.ok,await r.clone().text());return r.json();
  };
  const file=path.join(c.store,'square.png');
  run(['-f','lavfi','-i','color=c=red:s=32x32','-frames:v','1','-threads','1',file]);
  const sourceBytes=fs.readFileSync(file);
  const asset=(await post('api/assets',sourceBytes,'square.png')).asset;
  const source=path.join(c.store,'media',asset.id+'.png');
  const project={id:'scale-keys',name:'PRIVATE_SYNTHETIC_SCALE_KEYS',version:1,width:1280,height:720,fps:30,
   assets:[asset],tracks:[{id:'v1',name:'Visual',type:'visual'}],
   clips:[{id:'target',trackId:'v1',kind:'image',assetId:asset.id,start:0,duration:.6,sourceIn:0,scale:.16,x:.5,y:.5}]};
  const {project:initial}=await post('api/save',project);
  const savedId=id=>path.join(dir,id+'.cutstudio.json');
  const original=fs.readFileSync(savedId(project.id));
  const receipt=JSON.parse(execFileSync(process.env.CUT_STUDIO_MCP_PYTHON,
    ['-B',path.join(__dirname,'test_mcp_approved_scale_keys_copy.py'),c.store],
    {cwd:path.join(__dirname,'..'),env:{...process.env,PYTHONPATH:path.join(__dirname,'..')+':'+__dirname},timeout:18000,encoding:'utf8'}));
  const sdk=JSON.parse(fs.readFileSync(savedId(receipt.projectId),'utf8'));
  assert.deepEqual(sdk,{...initial,id:receipt.projectId,clips:[{...initial.clips[0],transformKeys:keys}]});
  const manualId='scale-manual';
  await post('api/save',{...initial,id:manualId,name:'Manual scale keys'});
  await p.goto(c.info,{waitUntil:'networkidle0'});
  async function open(id){
   await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);await p.reload({waitUntil:'networkidle0'});
   await p.waitForSelector('.tl-clip[data-clip-id=target]');
   await p.focus('.tl-clip[data-clip-id=target]');await p.keyboard.press('Enter');
   await p.waitForSelector('#transform-key-add',{visible:true});
  }
  async function seek(frame){
   const xy=await p.$eval('.tl-ruler .tl-line',(e,t)=>{const r=e.getBoundingClientRect();return [r.left+t*Number(document.querySelector('#timeline-zoom').value),r.top+r.height/2];},frame/30);
   await p.mouse.click(...xy);
  }
  await open(manualId);await seek(9);await p.click('#transform-key-add');
  await p.waitForSelector('[data-transform-index="2"][data-transform-field="t"]');
  await p.$eval('[data-transform-index="1"][data-transform-field="t"]',e=>e.closest('.tfk-row').querySelector('button').click());
  assert.equal(await p.$$eval('[data-transform-field="t"]',e=>e.length),2);
  for(const [i,v] of [[0,20],[1,45]]){
   await p.$eval('[data-transform-index="'+i+'"][data-transform-field="v"]',(e,v)=>{
    e.value=String(v);e.dispatchEvent(new Event('change',{bubbles:true}));
   },v);
  }
  const save=p.waitForResponse(r=>r.ok()&&r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/save');
  await p.click('#project-save');await save;
  const manual=JSON.parse(fs.readFileSync(savedId(manualId),'utf8'));
  assert.deepEqual(manual,{...sdk,id:manualId,name:'Manual scale keys'});
  const scaleAt=i=>.2+.25*i/18;
  for(const id of [manualId,receipt.projectId]){
   await open(id);
   assert.deepEqual(await p.$$eval('[data-transform-field="t"]',inputs=>inputs.map(el=>Number(el.value))),[0,100]);
   assert.deepEqual(await p.$$eval('[data-transform-field="v"]',inputs=>inputs.map(el=>Number(el.value))),[20,45]);
   for(const i of [1,9,16]){
    await seek(i);
    await p.waitForFunction(wanted=>{
     const ctx=document.querySelector('#viewer-canvas').getContext('2d');
     const {width,height}=ctx.canvas;
     const data=ctx.getImageData(0,height>>1,width,1).data;
     let first=-1,last=-1;
     for(let x=0;x<width;x++)if(data[x*4]>200&&data[x*4+1]<50&&data[x*4+2]<50){
      if(first<0)first=x;last=x;
     }
     return first>=0&&Math.abs(last-first+1-height*wanted)<4&&Math.abs((last+first)/2-width/2)<2;
    },{timeout:6000},scaleAt(i));
   }
  }
  const render=async(snapshot)=>{
   const job=await post('api/render',{...snapshot,exportFormat:'prores422'});
   const stop=Date.now()+18000;
   while(Date.now()<stop){
    const state=await(await fetch(c.info+'api/render/'+job.id)).json();
    if(state.state==='complete')return path.join(c.store,'exports',state.filename);
    assert.notEqual(state.state,'failed',JSON.stringify(state));await new Promise(r=>setTimeout(r,40));
   }
   throw Error('render timed out');
  };
  const sdkOutput=await render(sdk),manualOutput=await render(manual);
  const full=f=>run(['-i',f,'-an','-c:v','rawvideo','-pix_fmt','rgb24','-threads','1','-f','framehash','-']);
  const hashes=full(sdkOutput);assert.deepEqual(hashes,full(manualOutput));
  assert.equal(hashes.toString().split('\n').filter(s=>s&&!s.startsWith('#')).length,18);
  const frameWidth=1280,scanRows=2,span=frameWidth*scanRows*3;
  const small=run(['-i',sdkOutput,'-an','-vf','crop=1280:2:0:360,format=rgb24','-threads','1','-f','rawvideo','-']);
  assert.equal(small.length,18*span);
  const widths=[];
  for(let i=0;i<18;i++){
   let first=-1,last=-1;
   for(let x=0;x<frameWidth;x++){
    const j=i*span+x*3;
    if(small[j]>200&&small[j+1]<40&&small[j+2]<40){if(first<0)first=x;last=x;}
   }
   const wanted=720*scaleAt(i),actual=last-first+1;
   assert.ok(first>=0&&Math.abs(actual-wanted)<=3&&Math.abs((first+last)/2-frameWidth/2)<2,JSON.stringify({i,wanted,actual,first,last}));
   widths.push(actual);
  }
  console.log('Linear scale measured working frame widths:',widths);
  assert.deepEqual(fs.readFileSync(savedId(project.id)),original);
  assert.deepEqual(fs.readFileSync(source),sourceBytes);
  assert.deepEqual(c.errors,[]);
  console.log('Mac Chrome manual and approved scale keys reopen and match preview; all 18 decoded RGB hashes match and every center-row width follows the expected scale.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});

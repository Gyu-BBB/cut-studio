'use strict';
const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
const keys=[{t:0,x:.3,y:.4,ease:'linear'},{t:1,x:.7,y:.6,ease:'linear'}];
const run=args=>execFileSync(ff,['-v','error','-threads','1',...args],{maxBuffer:1200000,timeout:15000});
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 assert.ok(process.env.CUT_STUDIO_MCP_PYTHON);
 const cutFrame=Number(process.env.CUT_STUDIO_QA_MOTION_SPLIT_FRAME||9);
 assert.ok([7,9].includes(cutFrame));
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
  const project={id:'motion-split',name:'PRIVATE_SYNTHETIC_MOTION_SPLIT',version:1,width:1280,height:720,fps:30,
   assets:[asset],tracks:[{id:'v1',name:'Visual',type:'visual'}],
   clips:[{id:'target',trackId:'v1',kind:'image',assetId:asset.id,start:0,duration:.6,sourceIn:0,scale:.16,x:.5,y:.5,motionKeys:keys}]};
  const {project:initial}=await post('api/save',project);
  const savedId=id=>path.join(dir,id+'.cutstudio.json');
  const original=fs.readFileSync(savedId(project.id));
  const receipt=JSON.parse(execFileSync(process.env.CUT_STUDIO_MCP_PYTHON,
    ['-B',path.join(__dirname,'test_mcp_approved_motion_split_copy.py'),c.store],
    {cwd:path.join(__dirname,'..'),env:{...process.env,PYTHONPATH:path.join(__dirname,'..')+':'+__dirname},timeout:18000,encoding:'utf8'}));
  const sdk=JSON.parse(fs.readFileSync(savedId(receipt.projectId),'utf8'));
  assert.equal(sdk.clips.length,2);assert.equal(sdk.clips[1].id,receipt.rightClipId);
  const manualId='motion-split-manual';
  await post('api/save',{...initial,id:manualId,name:'Manual motion split'});
  await p.goto(c.info,{waitUntil:'networkidle0'});
  async function open(id){
   await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);await p.reload({waitUntil:'networkidle0'});
   await p.waitForSelector('.tl-clip[data-clip-id=target]');
   await p.focus('.tl-clip[data-clip-id=target]');await p.keyboard.press('Enter');
   await p.waitForSelector('#motion-keyframes .motion-top button',{visible:true});
  }
  async function seek(frame){
   const xy=await p.$eval('.tl-ruler .tl-line',(e,t)=>{const r=e.getBoundingClientRect();return [r.left+t*Number(document.querySelector('#timeline-zoom').value),r.top+r.height/2];},frame/30);
   await p.mouse.click(...xy);
  }
  await open(manualId);await seek(cutFrame);await p.click('#split-clip');
  await p.waitForFunction(()=>document.querySelectorAll('.tl-clip').length===2);
  const save=p.waitForResponse(r=>r.ok()&&r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/save');
  await p.click('#project-save');await save;
  const manual=JSON.parse(fs.readFileSync(savedId(manualId),'utf8'));
  assert.deepEqual({...manual,clips:[manual.clips[0],{...manual.clips[1],id:receipt.rightClipId}]},{...sdk,id:manualId,name:'Manual motion split'});
  const projectXY=(i,w,h)=>[Math.round(w*(.3+.4*(i/18))),Math.round(h*(.4+.2*(i/18)))];
  for(const id of [manualId,receipt.projectId]){
   await open(id);
   assert.deepEqual(await p.$$eval('[data-motion-field="t"]',inputs=>inputs.map(el=>Number(el.value))),[0,100]);
   assert.equal(await p.$$eval('.tl-clip',nodes=>nodes.length),2);
   for(const i of [1,9,16]){
    await seek(i);
    const [x,y]=projectXY(i,1280,720);
    await p.waitForFunction((x,y)=>{
     const ctx=document.querySelector('#viewer-canvas').getContext('2d');
     const [r,g,b]=ctx.getImageData(x,y,1,1).data;
     return r>200&&g<50&&b<50;
    },{timeout:6000},x,y);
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
  const sdkOutput=await render(sdk),manualOutput=await render(manual),baseline=await render(initial);
  const full=f=>run(['-i',f,'-an','-c:v','rawvideo','-pix_fmt','rgb24','-threads','1','-f','framehash','-']);
  const hashes=full(sdkOutput);assert.deepEqual(hashes,full(manualOutput));
  const rows=b=>b.toString().split('\n').filter(s=>s&&!s.startsWith('#'));
  const beforeHashes=rows(full(baseline)),afterHashes=rows(hashes);
  const mismatch=afterHashes.flatMap((row,i)=>row===beforeHashes[i]?[]:[i]);
  assert.deepEqual(mismatch,[],'split and unsplit full decoded frames must match');
  assert.equal(hashes.toString().split('\n').filter(s=>s&&!s.startsWith('#')).length,18);
  const frameWidth=160,frameHeight=90,span=frameWidth*frameHeight*3;
  const small=run(['-i',sdkOutput,'-an','-vf','scale=160:90,format=rgb24','-threads','1','-f','rawvideo','-']);
  const oldSmall=run(['-i',baseline,'-an','-vf','scale=160:90,format=rgb24','-threads','1','-f','rawvideo','-']);
  assert.equal(small.length,18*span);assert.equal(oldSmall.length,18*span);
  for(let i=0;i<18;i++){
   let count=0,sx=0,sy=0,oldCount=0,oldSX=0,oldSY=0;
   for(let y=0;y<frameHeight;y++)for(let x=0;x<frameWidth;x++){
    const j=i*span+(y*frameWidth+x)*3;
    if(small[j]>200&&small[j+1]<40&&small[j+2]<40){count++;sx+=x;sy+=y;}
    if(oldSmall[j]>200&&oldSmall[j+1]<40&&oldSmall[j+2]<40){oldCount++;oldSX+=x;oldSY+=y;}
   }
   const [ex,ey]=projectXY(i,frameWidth,frameHeight);
   assert.deepEqual([sx,sy,count],[oldSX,oldSY,oldCount]);
   assert.ok(count>100&&Math.abs(sx/count-ex)<2&&Math.abs(sy/count-ey)<2,{i,ex,ey,count,actual:[sx/count,sy/count]});
  }
  assert.deepEqual(fs.readFileSync(savedId(project.id)),original);
  assert.deepEqual(fs.readFileSync(source),sourceBytes);
  assert.deepEqual(c.errors,[]);
  console.log('Frame '+cutFrame+': Mac Chrome manual and approved position splits reopen and match preview; all 18 full decoded RGB hashes equal to the unsplit source and every sprite centroid follows the expected X/Y path.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});

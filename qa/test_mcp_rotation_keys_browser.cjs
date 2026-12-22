'use strict';
const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
const keys={rotation:[{t:0,v:-36,ease:'linear'},{t:1,v:42,ease:'linear'}]};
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
  const file=path.join(c.store,'bar.png');
  run(['-f','lavfi','-i','color=c=black:s=64x64','-vf','drawbox=x=9:y=26:w=46:h=12:color=red:t=fill','-frames:v','1','-threads','1',file]);
  const sourceBytes=fs.readFileSync(file);
  const asset=(await post('api/assets',sourceBytes,'bar.png')).asset;
  const source=path.join(c.store,'media',asset.id+'.png');
  const project={id:'rotation-keys',name:'PRIVATE_SYNTHETIC_ROTATION_KEYS',version:1,width:1280,height:720,fps:30,
   assets:[asset],tracks:[{id:'v1',name:'Visual',type:'visual'}],
   clips:[{id:'target',trackId:'v1',kind:'image',assetId:asset.id,start:0,duration:.6,sourceIn:0,scale:.16,x:.5,y:.5}]};
  const {project:initial}=await post('api/save',project);
  const savedId=id=>path.join(dir,id+'.cutstudio.json');
  const original=fs.readFileSync(savedId(project.id));
  const receipt=JSON.parse(execFileSync(process.env.CUT_STUDIO_MCP_PYTHON,
    ['-B',path.join(__dirname,'test_mcp_approved_rotation_keys_copy.py'),c.store],
    {cwd:path.join(__dirname,'..'),env:{...process.env,PYTHONPATH:path.join(__dirname,'..')+':'+__dirname},timeout:18000,encoding:'utf8'}));
  const sdk=JSON.parse(fs.readFileSync(savedId(receipt.projectId),'utf8'));
  assert.deepEqual(sdk,{...initial,id:receipt.projectId,clips:[{...initial.clips[0],transformKeys:keys}]});
  const manualId='rotation-manual';
  await post('api/save',{...initial,id:manualId,name:'Manual rotation keys'});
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
  await open(manualId);await p.select('#transform-key-property','rotation');await seek(9);await p.click('#transform-key-add');
  await p.waitForSelector('[data-transform-index="2"][data-transform-field="t"]');
  await p.$eval('[data-transform-index="1"][data-transform-field="t"]',e=>e.closest('.tfk-row').querySelector('button').click());
  assert.equal(await p.$$eval('[data-transform-field="t"]',e=>e.length),2);
  for(const [i,v] of [[0,-36],[1,42]]){
   await p.$eval('[data-transform-index="'+i+'"][data-transform-field="v"]',(e,v)=>{
    e.value=String(v);e.dispatchEvent(new Event('change',{bubbles:true}));
   },v);
  }
  const save=p.waitForResponse(r=>r.ok()&&r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/save');
  await p.click('#project-save');await save;
  const manual=JSON.parse(fs.readFileSync(savedId(manualId),'utf8'));
  assert.deepEqual(manual,{...sdk,id:manualId,name:'Manual rotation keys'});
  const angleAt=i=>-36+78*i/18;
  for(const id of [manualId,receipt.projectId]){
   await open(id);await p.select('#transform-key-property','rotation');
   assert.deepEqual(await p.$$eval('[data-transform-field="t"]',inputs=>inputs.map(el=>Number(el.value))),[0,100]);
   assert.deepEqual(await p.$$eval('[data-transform-field="v"]',inputs=>inputs.map(el=>Number(el.value))),[-36,42]);
   for(const i of [1,9,16]){
    await seek(i);
    await p.waitForFunction(wanted=>{
     const ctx=document.querySelector('#viewer-canvas').getContext('2d');
     const {width,height}=ctx.canvas,W=128;
     const data=ctx.getImageData((width-W)>>1,(height-W)>>1,W,W).data;
     let n=0,sx=0,sy=0,xx=0,yy=0,xy=0;
     for(let y=0;y<W;y++)for(let x=0;x<W;x++){
      const j=(y*W+x)*4;
      if(data[j]>180&&data[j+1]<50&&data[j+2]<50){
       n++;sx+=x;sy+=y;xx+=x*x;yy+=y*y;xy+=x*y;
      }
     }
     const axis=.5*Math.atan2(2*(xy-sx*sy/n),xx-sx*sx/n-yy+sy*sy/n)*180/Math.PI;
     return n>1000&&Math.abs(axis-wanted)<2.5;
    },{timeout:6000},angleAt(i));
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
  const frameWidth=128,span=frameWidth*frameWidth*3;
  const small=run(['-i',sdkOutput,'-an','-vf','crop=128:128:576:296,format=rgb24','-threads','1','-f','rawvideo','-']);
  assert.equal(small.length,18*span);
  const angles=[];
  for(let i=0;i<18;i++){
   let n=0,sx=0,sy=0,xx=0,yy=0,xy=0;
   for(let y=0;y<frameWidth;y++)for(let x=0;x<frameWidth;x++){
    const j=i*span+(y*frameWidth+x)*3;
    if(small[j]>180&&small[j+1]<50&&small[j+2]<50){
     n++;sx+=x;sy+=y;xx+=x*x;yy+=y*y;xy+=x*y;
    }
   }
   const axis=.5*Math.atan2(2*(xy-sx*sy/n),xx-sx*sx/n-yy+sy*sy/n)*180/Math.PI,wanted=angleAt(i);
   assert.ok(n>1000&&Math.abs(axis-wanted)<2.5&&Math.abs(sx/n-64)<2&&Math.abs(sy/n-64)<2,
    JSON.stringify({i,wanted,axis,n,center:[sx/n,sy/n]}));
   angles.push(Math.round(axis*10)/10);
  }
  console.log('Linear rotation measured decoded major axes:',angles);
  assert.deepEqual(fs.readFileSync(savedId(project.id)),original);
  assert.deepEqual(fs.readFileSync(source),sourceBytes);
  assert.deepEqual(c.errors,[]);
  console.log('Mac Chrome manual and approved rotation keys reopen and match preview; all 18 decoded RGB hashes match and every major axis follows the expected signed rotation.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});

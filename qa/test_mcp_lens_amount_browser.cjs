'use strict';
const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),cp=require('node:child_process');
const python=process.env.CUT_STUDIO_MCP_TEST_PYTHON;
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',W=1280,H=720;
const run=(argv,input)=>cp.execFileSync(ff,['-v','error',...argv],{input,maxBuffer:W*H*5,timeout:15000});
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 assert.ok(python);
 const c=await launch(),p=c.page;
 try{
  const sourceId='lens-amount-source',manualId='lens-amount-native';
  const picture=path.join(c.store,'generated-lens-grid.png'),raw=Buffer.alloc(W*H*4);
  for(let y=0;y<H;y++)for(let x=0;x<W;x++){
    const v=(y>=110&&y<=121 || y>=350&&y<=361 || Math.abs(x-639.5)%160<4)?215:35;
    const i=(y*W+x)*4;
    raw[i]=raw[i+1]=raw[i+2]=v;raw[i+3]=255;
  }
  run(['-f','rawvideo','-pixel_format','rgba','-video_size',W+'x'+H,'-i','-',
    '-frames:v','1','-threads','1','-c:v','png',picture],raw);
  const sourceBytes=fs.readFileSync(picture);
  const upload=await fetch(c.info+'api/assets',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/octet-stream','X-Filename':path.basename(picture)},body:sourceBytes});
  assert.equal(upload.status,201,await upload.clone().text());const {asset}=await upload.json();
  const doc={id:sourceId,name:'Synthetic native lens grid',version:1,width:W,height:H,fps:30,
    tracks:[{id:'v1',name:'Video',type:'visual'}],assets:[asset],clips:[{id:'target',kind:'image',assetId:asset.id,
     trackId:'v1',start:0,duration:3/30,sourceIn:0,brightness:.04,contrast:1.04,saturation:.92,
     effects:[{type:'mirrorHorizontal',enabled:true},{type:'lensWarp',enabled:true,lensAmount:0}]}]};
  const file=id=>path.join(c.store,'projects',id+'.cutstudio.json');
  const read=id=>JSON.parse(fs.readFileSync(file(id)));
  const registered=path.join(c.store,'media',asset.id+'.png');
  assert.deepEqual(fs.readFileSync(registered),sourceBytes);
  const write=async project=>{
   const r=await fetch(c.info+'api/save',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},body:JSON.stringify(project)});
   assert.ok(r.ok,await r.clone().text());
  };
  await write(doc);
  fs.chmodSync(path.join(c.store,'projects'),0o700); // harness-owned only
  const untouched=fs.readFileSync(file(sourceId)),before=read(sourceId);
  const reply=JSON.parse(cp.execFileSync(python,['-B','-m','qa.test_mcp_lens_amount','--browser-copy',c.store],
    {encoding:'utf8',env:{...process.env,PYTHONPATH:'.:qa'},timeout:23000}));
  assert.equal(reply.beforeAmount,0);assert.equal(reply.targetAmount,24);assert.equal(reply.effectIndex,1);
  const mcpExpected=structuredClone(before);mcpExpected.id=reply.projectId;mcpExpected.clips[0].effects[1].lensAmount=24;
  assert.deepEqual(read(reply.projectId),mcpExpected);
  assert.deepEqual(fs.readFileSync(file(sourceId)),untouched);

  await p.goto(c.info,{waitUntil:'networkidle0'});
  const field='.fx-row[data-fx-type=lensWarp] [data-fx-field=lensAmount]';
  async function open(id){
   await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
   await p.reload({waitUntil:'networkidle0'});
   await p.waitForSelector('.tl-clip[data-clip-id=target]');
   await p.focus('.tl-clip[data-clip-id=target]');await p.keyboard.press('Enter');
   await p.waitForSelector(field,{visible:true});
   await p.waitForFunction(()=>!document.querySelector('#export-frame-png').disabled);
  }
  const session=await p.browser().target().createCDPSession();
  async function png(){
   const dir=fs.mkdtempSync(path.join(c.store,'sharpen-png-'));
   await session.send('Browser.setDownloadBehavior',{behavior:'allowAndName',downloadPath:dir,eventsEnabled:true});
   let name,state;
   const start=e=>{if(e.suggestedFilename.endsWith('.png'))name=e.guid;};
   const progress=e=>{if(e.guid===name)state=e.state;};
   session.on('Browser.downloadWillBegin',start);session.on('Browser.downloadProgress',progress);
   try{
    await p.focus('#export-frame-png');await p.keyboard.press('Enter');
    for(let i=0;i<140&&state!=='completed';i++)await new Promise(r=>setTimeout(r,45));
    assert.equal(state,'completed');
    return run(['-i',path.join(dir,name),'-frames:v','1','-pix_fmt','rgba','-threads','1','-f','rawvideo','-']);
   }finally{session.off('Browser.downloadWillBegin',start);session.off('Browser.downloadProgress',progress);}
  }
  async function mov(){
   await p.click('#export-format-open');await p.click('#export-format-form input[value=prores4444Alpha]');
   await p.click('#export-format-form button[type=submit]');
   const old=await p.$eval('#export-link',n=>n.getAttribute('href'));
   await p.click('#project-export');
   await p.waitForFunction(old=>{const n=document.querySelector('#export-link');return !n.hidden&&n.getAttribute('href')!==old;},{timeout:21000},old);
   const f=path.join(c.store,'exports',await p.$eval('#export-link',n=>n.download));
   return run(['-i',f,'-frames:v','1','-pix_fmt','rgba','-threads','1','-f','rawvideo','-']);
  }
  await open(sourceId);const orig=await png();
  await open(reply.projectId);
  assert.equal(Number(await p.$eval(field,e=>e.value)),24);
  const copied=await png(),copiedMOV=await mov();
  await write({...before,id:manualId});await open(manualId);
  await p.$eval(field,e=>{e.value='24';e.dispatchEvent(new Event('change',{bubbles:true}));});
  const save=p.waitForResponse(r=>r.ok()&&r.request().method()==='POST'&&r.url().endsWith('/api/save'));
  await p.click('#project-save');await save;
  assert.deepEqual(read(manualId),{...mcpExpected,id:manualId});
  await open(manualId);
  assert.deepEqual(await png(),copied);
  assert.deepEqual(await mov(),copiedMOV);
  function stripe(bytes,x){
    const ys=[];
    for(let y=90;y<=170;y++){
      const i=(y*W+x)*4;
      if(bytes[i]>160&&bytes[i+3]>240)ys.push(y);
    }
    assert.ok(ys.length>=7&&ys.length<=20,{x,ys});
    return ys.reduce((a,b)=>a+b,0)/ys.length;
  }
  const base=[stripe(orig,580),stripe(orig,185)];
  const output=[stripe(copied,580),stripe(copied,185)],video=[stripe(copiedMOV,580),stripe(copiedMOV,185)];
  assert.deepEqual(base,[115.5,115.5]);
  for(const [center,edge] of [output,video])assert.ok(center>=119&&center<=126&&edge>=130&&edge<=142&&edge-center>=8,{center,edge});
  assert.equal(orig[3],255); assert.equal(copied[3],0); assert.equal(copiedMOV[3],0);
  console.log('Lens grid original and bowed stripe y:',{base,output,video});
  let changed=0;
  for(let i=0;i<orig.length;i+=4)if(Math.abs(copied[i]-orig[i])>=12||copied[i+3]!==orig[i+3])changed++;
  assert.ok(changed>=1000,changed);
  assert.deepEqual(fs.readFileSync(file(sourceId)),untouched);
  assert.deepEqual(fs.readFileSync(registered),sourceBytes);
  assert.deepEqual(c.errors,[]);
  console.log('FX-14 native edit versus approved MCP lens warp copy: byte-exact decoded RGBA of both still PNG and ProRes 4444, other FX preserved, source unchanged.',changed);
 }finally{await c.cleanup();}
})().then(()=>process.exit(0)).catch(e=>{console.error(e);process.exit(1);});

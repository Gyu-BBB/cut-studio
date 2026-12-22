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
  const sourceId='highlight-glow-source',manualId='highlight-glow-native';
  const picture=path.join(c.store,'generated-glow.png'),raw=Buffer.alloc(W*H*4);
  raw.fill(Buffer.from([26,26,26,255]));
  for(let y=320;y<400;y++)for(let x=600;x<648;x++)raw.set([239,110,62,255],(y*W+x)*4);
  run(['-f','rawvideo','-pixel_format','rgba','-video_size',W+'x'+H,'-i','-',
    '-frames:v','1','-threads','1','-c:v','png',picture],raw);
  const sourceBytes=fs.readFileSync(picture);
  const upload=await fetch(c.info+'api/assets',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/octet-stream','X-Filename':path.basename(picture)},body:sourceBytes});
  assert.equal(upload.status,201,await upload.clone().text());const {asset}=await upload.json();
  const doc={id:sourceId,name:'Synthetic native highlight glow',version:1,width:W,height:H,fps:30,
    tracks:[{id:'v1',name:'Video',type:'visual'}],assets:[asset],clips:[{id:'target',kind:'image',assetId:asset.id,
     trackId:'v1',start:0,duration:3/30,sourceIn:0,brightness:.04,contrast:1.04,saturation:.92,
     effects:[{type:'mirrorHorizontal',enabled:true},{type:'highlightGlow',enabled:true,glowThreshold:100,glowRadius:4,glowStrength:40}]}]};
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
  const reply=JSON.parse(cp.execFileSync(python,['-B','-m','qa.test_mcp_highlight_glow','--browser-copy',c.store],
    {encoding:'utf8',env:{...process.env,PYTHONPATH:'.:qa'},timeout:23000}));
  const target={glowThreshold:58,glowRadius:12,glowStrength:130};
  assert.deepEqual(reply.before,{glowThreshold:100,glowRadius:4,glowStrength:40});assert.deepEqual(reply.target,target);assert.equal(reply.effectIndex,1);
  const mcpExpected=structuredClone(before);mcpExpected.id=reply.projectId;Object.assign(mcpExpected.clips[0].effects[1],target);
  assert.deepEqual(read(reply.projectId),mcpExpected);
  assert.deepEqual(fs.readFileSync(file(sourceId)),untouched);

  await p.goto(c.info,{waitUntil:'networkidle0'});
  const selector=key=>'.fx-row[data-fx-type=highlightGlow] [data-fx-field='+key+']';
  const field=selector('glowRadius');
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
  for(const [key,value] of Object.entries(target))assert.equal(await p.$eval(selector(key),e=>e.value),String(value));
  const copied=await png(),copiedMOV=await mov();
  await write({...before,id:manualId});await open(manualId);
  for(const [key,value] of Object.entries(target))await p.$eval(selector(key),(e,v)=>{e.value=String(v);e.dispatchEvent(new Event('change',{bubbles:true}));},value);
  const save=p.waitForResponse(r=>r.ok()&&r.request().method()==='POST'&&r.url().endsWith('/api/save'));
  await p.click('#project-save');await save;
  assert.deepEqual(read(manualId),{...mcpExpected,id:manualId});
  await open(manualId);
  assert.deepEqual(await png(),copied);
  assert.deepEqual(await mov(),copiedMOV);
  const pixel=(rgba,x,y)=>[...rgba.subarray((y*W+x)*4,(y*W+x)*4+4)];
  const samples=out=>({edge:pixel(out,W-1-654,360),far:pixel(out,300,360),center:pixel(out,W-1-620,360)});
  const beforeSamples=samples(orig), pngSamples=samples(copied), movSamples=samples(copiedMOV);
  for(const {edge,far,center} of [pngSamples,movSamples]){
    assert.ok(edge[0]-far[0]>=10 && edge[0]-edge[1]>=7,JSON.stringify({edge,far,center}));
    assert.equal(edge[3],255);
    assert.ok(center[0]-far[0]>100);
  }
  assert.equal(beforeSamples.edge[0],beforeSamples.far[0]);
  assert.deepEqual(pngSamples.far,beforeSamples.far);
  let changed=0;
  for(let i=0;i<orig.length;i+=4){
   assert.equal(copied[i+3],orig[i+3]);
   if(Math.max(...[0,1,2].map(k=>Math.abs(copied[i+k]-orig[i+k])))>=4)changed++;
  }
  assert.ok(changed>=1000,changed);
  console.log('Synthetic warm glow spread:',{beforeSamples,pngSamples,movSamples});
  assert.deepEqual(fs.readFileSync(file(sourceId)),untouched);
  assert.deepEqual(fs.readFileSync(registered),sourceBytes);
  assert.deepEqual(c.errors,[]);
  console.log('FX-13 native edit versus approved MCP highlight glow copy: byte-exact decoded RGBA of both still PNG and ProRes 4444, other FX preserved, source unchanged.',changed);
 }finally{await c.cleanup();}
})().then(()=>process.exit(0)).catch(e=>{console.error(e);process.exit(1);});

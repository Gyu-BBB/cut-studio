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
  const sourceId='static-grain-source',manualId='static-grain-native';
  const picture=path.join(c.store,'generated-grain.png'),raw=Buffer.alloc(W*H*4);
  raw.fill(Buffer.from([120,120,120,255]));
  const patches=[[220,320,[46,46,46,255]],[490,320,[117,117,117,180]],
                 [750,320,[137,76,50,255]],[1030,320,[112,91,157,255]]];
  for(const [x,y,rgba] of patches)for(let j=y-27;j<=y+27;j++)for(let i=x-27;i<=x+27;i++)
    raw.set(rgba,(j*W+i)*4);
  run(['-f','rawvideo','-pixel_format','rgba','-video_size',W+'x'+H,'-i','-',
    '-frames:v','1','-threads','1','-c:v','png',picture],raw);
  const sourceBytes=fs.readFileSync(picture);
  const upload=await fetch(c.info+'api/assets',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/octet-stream','X-Filename':path.basename(picture)},body:sourceBytes});
  assert.equal(upload.status,201,await upload.clone().text());const {asset}=await upload.json();
  const doc={id:sourceId,name:'Synthetic native static grain',version:1,width:W,height:H,fps:30,
    tracks:[{id:'v1',name:'Video',type:'visual'}],assets:[asset],clips:[{id:'target',kind:'image',assetId:asset.id,
     trackId:'v1',start:0,duration:3/30,sourceIn:0,brightness:.04,contrast:1.04,saturation:.92,
     effects:[{type:'mirrorHorizontal',enabled:true},{type:'noiseGrain',enabled:true,grainAmount:0,grainSeed:9,noiseReduction:23}]}]};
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
  const reply=JSON.parse(cp.execFileSync(python,['-B','-m','qa.test_mcp_static_grain','--browser-copy',c.store],
    {encoding:'utf8',env:{...process.env,PYTHONPATH:'.:qa'},timeout:23000}));
  assert.deepEqual(reply.before,{amount:0,seed:9});assert.deepEqual(reply.target,{amount:80,seed:97});assert.equal(reply.effectIndex,1);
  const mcpExpected=structuredClone(before);mcpExpected.id=reply.projectId;Object.assign(mcpExpected.clips[0].effects[1],{grainAmount:80,grainSeed:97});
  assert.deepEqual(read(reply.projectId),mcpExpected);
  assert.deepEqual(fs.readFileSync(file(sourceId)),untouched);

  await p.goto(c.info,{waitUntil:'networkidle0'});
  const field='.fx-row[data-fx-type=noiseGrain] [data-fx-field=grainAmount]';
  const lengthField='.fx-row[data-fx-type=noiseGrain] [data-fx-field=grainSeed]';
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
  async function mov(checkStatic=false){
   await p.click('#export-format-open');await p.click('#export-format-form input[value=prores4444Alpha]');
   await p.click('#export-format-form button[type=submit]');
   const old=await p.$eval('#export-link',n=>n.getAttribute('href'));
   await p.click('#project-export');
   await p.waitForFunction(old=>{const n=document.querySelector('#export-link');return !n.hidden&&n.getAttribute('href')!==old;},{timeout:21000},old);
   const f=path.join(c.store,'exports',await p.$eval('#export-link',n=>n.download));
   const first=run(['-i',f,'-frames:v','1','-pix_fmt','rgba','-threads','1','-f','rawvideo','-']);
   if(checkStatic)assert.deepEqual(run(['-i',f,'-vf','select=eq(n\\,2)','-frames:v','1','-pix_fmt','rgba','-threads','1','-f','rawvideo','-']),first);
   return first;
  }
  await open(sourceId);const orig=await png();
  await open(reply.projectId);
  assert.equal(Number(await p.$eval(field,e=>e.value)),80);
  assert.equal(Number(await p.$eval(lengthField,e=>e.value)),97);
  const copied=await png(),copiedMOV=await mov(true);
  await write({...before,id:manualId});await open(manualId);
  for(const [selector,value] of [[field,80],[lengthField,97]])await p.$eval(selector,(e,v)=>{e.value=String(v);e.dispatchEvent(new Event('change',{bubbles:true}));},value);
  const save=p.waitForResponse(r=>r.ok()&&r.request().method()==='POST'&&r.url().endsWith('/api/save'));
  await p.click('#project-save');await save;
  assert.deepEqual(read(manualId),{...mcpExpected,id:manualId});
  await open(manualId);
  assert.deepEqual(await png(),copied);
  assert.deepEqual(await mov(),copiedMOV);
  function levels(rgba){
    const out=new Set();
    for(let y=60;y<124;y++)for(let x=60;x<124;x++)out.add(rgba[(y*W+x)*4]);
    return [...out].sort((a,b)=>a-b);
  }
  const baseLevels=levels(orig);
  assert.equal(baseLevels.length,1);
  for(const output of [copied,copiedMOV]){
    const v=levels(output);
    assert.ok(v.length>=20 && v[0]<baseLevels[0]-12 && v.at(-1)>baseLevels[0]+12,v);
  }
  console.log('Static grain flat-patch level count:',[orig,copied,copiedMOV].map(im=>levels(im).length));
  const changed=[];
  for(let i=0;i<orig.length;i+=4){
   assert.equal(orig[i+3],copied[i+3]);
   const delta=Math.max(...[0,1,2].map(c=>Math.abs(copied[i+c]-orig[i+c])));
   if(delta>=4)changed.push(delta);
  }
  assert.ok(changed.length>=100&&changed.some(n=>n>=10),JSON.stringify(changed.slice(0,40)));
  assert.deepEqual(fs.readFileSync(file(sourceId)),untouched);
  assert.deepEqual(fs.readFileSync(registered),sourceBytes);
  assert.deepEqual(c.errors,[]);
  console.log('FX-10 native edit versus approved MCP static grain copy: byte-exact decoded RGBA of both still PNG and ProRes 4444, other FX preserved, source unchanged.',changed.length);
 }finally{await c.cleanup();}
})().then(()=>process.exit(0)).catch(e=>{console.error(e);process.exit(1);});

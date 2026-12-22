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
  const sourceId='lut-detach-source',manualId='lut-detach-native';
  const picture=path.join(c.store,'generated-lut.png'),raw=Buffer.alloc(W*H*4);
  raw.fill(Buffer.from([32,32,32,255]));
  for(let y=260;y<460;y++)for(let x=520;x<760;x++)raw.set([204,51,85,255],(y*W+x)*4);
  run(['-f','rawvideo','-pixel_format','rgba','-video_size',W+'x'+H,'-i','-',
    '-frames:v','1','-threads','1','-c:v','png',picture],raw);
  const sourceBytes=fs.readFileSync(picture);
  const upload=await fetch(c.info+'api/assets',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/octet-stream','X-Filename':path.basename(picture)},body:sourceBytes});
  assert.equal(upload.status,201,await upload.clone().text());const {asset}=await upload.json();
  const values=[];for(let b=0;b<2;b++)for(let g=0;g<2;g++)for(let r=0;r<2;r++)values.push([1-r,1-g,1-b].join(' '));
  const lutResponse=await fetch(c.info+'api/lut',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},
    body:JSON.stringify({name:'Synthetic invert',cube:'LUT_3D_SIZE 2\n'+values.join('\n')+'\n'})});
  assert.equal(lutResponse.status,201,await lutResponse.clone().text());
  const lut=await lutResponse.json();
  assert.match(lut.id,/^[0-9a-f]{64}$/);
  const lutPath=path.join(c.store,'luts',lut.id+'.cube'), lutBytes=fs.readFileSync(lutPath);
  const doc={id:sourceId,name:'Synthetic native sharpen amount',version:1,width:W,height:H,fps:30,
    tracks:[{id:'v1',name:'Video',type:'visual'}],assets:[asset],clips:[{id:'target',kind:'image',assetId:asset.id,
     trackId:'v1',start:0,duration:3/30,sourceIn:0,brightness:0,contrast:1,saturation:1,
     effects:[{type:'mirrorHorizontal',enabled:true}],lutId:lut.id,lutName:lut.name}]};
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
  const reply=JSON.parse(cp.execFileSync(python,['-B','-m','qa.test_mcp_lut_detach','--browser-copy',c.store],
    {encoding:'utf8',env:{...process.env,PYTHONPATH:'.:qa'},timeout:23000}));
  assert.equal(reply.operation,'detach');assert.equal(reply.filesVerified,false);
  const mcpExpected=structuredClone(before);mcpExpected.id=reply.projectId;delete mcpExpected.clips[0].lutId;delete mcpExpected.clips[0].lutName;
  assert.deepEqual(read(reply.projectId),mcpExpected);
  assert.deepEqual(fs.readFileSync(file(sourceId)),untouched);

  await p.goto(c.info,{waitUntil:'networkidle0'});
  const field='#browse-clip-lut';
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
  await open(sourceId);const orig=await png(),originalMOV=await mov();
  await open(reply.projectId);
  const copied=await png(),copiedMOV=await mov();
  await write({...before,id:manualId});await open(manualId);
  await p.evaluate(()=>{const button=[...document.querySelectorAll('button')].find(e=>e.textContent==='LUT 제거');if(!button||button.disabled)throw Error('Native LUT remove unavailable');button.click();});
  const save=p.waitForResponse(r=>r.ok()&&r.request().method()==='POST'&&r.url().endsWith('/api/save'));
  await p.click('#project-save');await save;
  assert.deepEqual(read(manualId),{...mcpExpected,id:manualId});
  await open(manualId);
  assert.deepEqual(await png(),copied);
  assert.deepEqual(await mov(),copiedMOV);
  const center=rgba=>[...rgba.subarray((360*W+640)*4,(360*W+640)*4+4)];
  const near=(actual,ref,tol)=>actual.every((value,i)=>Math.abs(value-ref[i])<=tol);
  assert.ok(near(center(orig),[51,204,170,255],1),center(orig));
  assert.ok(near(center(copied),[204,51,85,255],1),center(copied));
  assert.ok(near(center(copiedMOV),[204,51,85,255],4),center(copiedMOV));
  assert.ok(near(center(originalMOV),[51,204,170,255],4),center(originalMOV));
  assert.deepEqual(fs.readFileSync(lutPath),lutBytes);
  console.log('Native LUT patch before/after PNG and MOV:',center(orig),center(copied),center(originalMOV),center(copiedMOV));
  assert.deepEqual(fs.readFileSync(file(sourceId)),untouched);
  assert.deepEqual(fs.readFileSync(registered),sourceBytes);
  assert.deepEqual(c.errors,[]);
  console.log('COL-03 native edit versus approved MCP LUT detach: byte-exact decoded RGBA of both still PNG and ProRes 4444, other FX preserved, source unchanged.');
 }finally{await c.cleanup();}
})().then(()=>process.exit(0)).catch(e=>{console.error(e);process.exit(1);});

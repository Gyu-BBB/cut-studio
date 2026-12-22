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
  const shape=process.env.CUT_STUDIO_QA_MASK_SHAPE||'rectangle';
  assert.ok(['rectangle','ellipse'].includes(shape));
  const sourceId='mask-geometry-source',manualId='mask-geometry-native';
  const picture=path.join(c.store,'generated-matte.png'),raw=Buffer.alloc(W*H*4);
  raw.fill(Buffer.from([145,93,51,210]));
  const patches=[[220,320,[46,46,46,255]],[490,320,[117,117,117,180]],
                 [750,320,[137,76,50,255]],[1030,320,[112,91,157,255]]];
  for(const [x,y,rgba] of patches)for(let j=y-27;j<=y+27;j++)for(let i=x-27;i<=x+27;i++)
    raw.set(rgba,(j*W+i)*4);
  run(['-f','rawvideo','-pixel_format','rgba','-video_size',W+'x'+H,'-i','-',
    '-frames:v','1','-threads','1','-c:v','png',picture],raw);
  const sourceBytes=fs.readFileSync(picture);
  const upload=await fetch(c.info+'api/assets',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/octet-stream','X-Filename':path.basename(picture)},body:sourceBytes});
  assert.equal(upload.status,201,await upload.clone().text());const {asset}=await upload.json();
  const doc={id:sourceId,name:'Synthetic native static mask geometry',version:1,width:W,height:H,fps:30,
    tracks:[{id:'v1',name:'Video',type:'visual'}],assets:[asset],clips:[{id:'target',kind:'image',assetId:asset.id,
     trackId:'v1',start:0,duration:3/30,sourceIn:0,brightness:.04,contrast:1.04,saturation:.92,
     maskShape:shape,maskX:.5,maskY:.5,maskWidth:.4,maskHeight:.5,maskFeather:8,maskInvert:false}]};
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
  const reply=JSON.parse(cp.execFileSync(python,['-B','-m','qa.test_mcp_mask_geometry','--browser-copy',c.store],
    {encoding:'utf8',env:{...process.env,PYTHONPATH:'.:qa'},timeout:23000}));
  assert.equal(reply.shape,shape);
  assert.deepEqual(reply.beforeScalars,{centerX:.5,centerY:.5,width:.4,height:.5});
  assert.deepEqual(reply.targetPercent,{centerX:65,centerY:45,width:50,height:50});
  const mcpExpected=structuredClone(before);mcpExpected.id=reply.projectId;Object.assign(mcpExpected.clips[0],{maskX:.65,maskY:.45,maskWidth:.5,maskHeight:.5});
  assert.deepEqual(read(reply.projectId),mcpExpected);
  assert.deepEqual(fs.readFileSync(file(sourceId)),untouched);

  await p.goto(c.info,{waitUntil:'networkidle0'});
  const select=key=>'[data-clip-field='+key+']';
  const field=select('maskX');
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
  assert.equal(Number(await p.$eval(field,e=>e.value)),65);
  const copied=await png(),copiedMOV=await mov();
  await write({...before,id:manualId});await open(manualId);
  for(const [k,v] of [['maskX',65],['maskY',45],['maskWidth',50],['maskHeight',50]])
   await p.$eval(select(k),(e,v)=>{e.value=String(v);e.dispatchEvent(new Event('change',{bubbles:true}));},v);
  const save=p.waitForResponse(r=>r.ok()&&r.request().method()==='POST'&&r.url().endsWith('/api/save'));
  await p.click('#project-save');await save;
  assert.deepEqual(read(manualId),{...mcpExpected,id:manualId});
  await open(manualId);
  assert.deepEqual(await png(),copied);
  assert.deepEqual(await mov(),copiedMOV);
  const changed=[];
  for(let i=0;i<orig.length;i+=4){
   const delta=Math.abs(copied[i+3]-orig[i+3]);
   if(delta>=4)changed.push(delta);
  }
  const alpha=(rgba,x,y)=>rgba[(y*W+x)*4+3];
  const boundary=rgba=>{for(let x=100;x<W;x++)if(alpha(rgba,x,324)>=105)return x;};
  const left=[boundary(orig),boundary(copied),boundary(copiedMOV)];
  assert.ok(left[0]>=383&&left[0]<=389,left);
  assert.ok(left[1]>=510&&left[1]<=514&&Math.abs(left[1]-left[2])<=1,left);
  assert.ok(alpha(orig,440,324)>200&&alpha(copied,440,324)===0&&alpha(copiedMOV,440,324)===0);
  assert.ok(alpha(orig,1040,324)===0&&alpha(copied,1040,324)>200&&alpha(copiedMOV,1040,324)>200);
  assert.equal(alpha(copied,50,50),0);
  assert.ok(changed.length>=50000&&changed.some(n=>n>=150),changed.length);
  console.log('Static mask left edge before/after:',{shape,left});
  assert.deepEqual(fs.readFileSync(file(sourceId)),untouched);
  assert.deepEqual(fs.readFileSync(registered),sourceBytes);
  assert.deepEqual(c.errors,[]);
  console.log('MSK-02 native edit versus approved MCP static mask geometry: byte-exact decoded RGBA of both still PNG and ProRes 4444, shape, feather and other settings preserved, source unchanged.',changed.length);
 }finally{await c.cleanup();}
})().then(()=>process.exit(0)).catch(e=>{console.error(e);process.exit(1);});

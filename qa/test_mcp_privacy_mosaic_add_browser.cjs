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
  const sourceId='privacy-mosaic-add-source',manualId='privacy-mosaic-add-native';
  const picture=path.join(c.store,'generated-matte.png'),raw=Buffer.alloc(W*H*4);
  for(let y=0;y<H;y++)for(let x=0;x<W;x++){
    const v=(Math.floor(x/8)+Math.floor(y/8))%2?218:32,i=(y*W+x)*4;
    raw[i]=raw[i+1]=raw[i+2]=v;raw[i+3]=255;
  }
  run(['-f','rawvideo','-pixel_format','rgba','-video_size',W+'x'+H,'-i','-',
    '-frames:v','1','-threads','1','-c:v','png',picture],raw);
  const sourceBytes=fs.readFileSync(picture);
  const upload=await fetch(c.info+'api/assets',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/octet-stream','X-Filename':path.basename(picture)},body:sourceBytes});
  assert.equal(upload.status,201,await upload.clone().text());const {asset}=await upload.json();
  const doc={id:sourceId,name:'Synthetic native privacy mosaic addition',version:1,width:W,height:H,fps:30,
    tracks:[{id:'v1',name:'Video',type:'visual'}],assets:[asset],clips:[{id:'target',kind:'image',assetId:asset.id,
     trackId:'v1',start:0,duration:3/30,sourceIn:0,brightness:0,contrast:1,saturation:1,
     effects:[]}]};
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
  const reply=JSON.parse(cp.execFileSync(python,['-B','-m','qa.test_mcp_privacy_mosaic_add','--browser-copy',c.store],
    {encoding:'utf8',env:{...process.env,PYTHONPATH:'.:qa'},timeout:23000}));
  assert.equal(reply.operation,'add_enabled_privacy_mosaic');
  assert.deepEqual(reply.targetPercent,{left:20,top:22,width:55,height:50,size:18});
  const row={type:'privacyMosaic',enabled:true,mosaicLeft:20,mosaicTop:22,mosaicWidth:55,mosaicHeight:50,mosaicSize:18};
  const mcpExpected=structuredClone(before);mcpExpected.id=reply.projectId;mcpExpected.clips[0].effects=[row];
  assert.deepEqual(read(reply.projectId),mcpExpected);
  assert.deepEqual(fs.readFileSync(file(sourceId)),untouched);

  await p.goto(c.info,{waitUntil:'networkidle0'});
  const select=key=>'.fx-row[data-fx-type=privacyMosaic] [data-fx-field='+key+']';
  const field='#fx-type';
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
  await open(sourceId);const orig=await png(),origMOV=await mov();
  await open(reply.projectId);
  assert.equal(Number(await p.$eval(select('mosaicSize'),e=>e.value)),18);
  const copied=await png(),copiedMOV=await mov();
  await write({...before,id:manualId});await open(manualId);
  await p.select('#fx-type','privacyMosaic');await p.click('#fx-add');
  await p.waitForSelector(select('mosaicSize'));
  for(const [k,v] of Object.entries(row).filter(([k])=>k.startsWith('mosaic')))
   await p.$eval(select(k),(e,v)=>{e.value=String(v);e.dispatchEvent(new Event('change',{bubbles:true}));},v);
  const save=p.waitForResponse(r=>r.ok()&&r.request().method()==='POST'&&r.url().endsWith('/api/save'));
  await p.click('#project-save');await save;
  assert.deepEqual(read(manualId),{...mcpExpected,id:manualId});
  await open(manualId);
  assert.deepEqual(await png(),copied);
  assert.deepEqual(await mov(),copiedMOV);
  const px=(rgba,x,y)=>[...rgba.subarray((y*W+x)*4,(y*W+x)*4+4)];
  assert.ok(Math.abs(px(orig,400,250)[0]-px(orig,408,250)[0])>150);
  assert.ok(Math.abs(px(origMOV,400,250)[0]-px(origMOV,408,250)[0])>150);
  for(const [beforeFrame,afterFrame] of [[orig,copied],[origMOV,copiedMOV]]){
    assert.deepEqual(px(afterFrame,400,250),px(afterFrame,408,250));
    for(const [x,y] of [[150,250],[900,100],[1030,250],[550,600]])assert.deepEqual(px(afterFrame,x,y),px(beforeFrame,x,y));
  }
  let changed=0,escaped=0;
  for(let y=0;y<H;y++)for(let x=0;x<W;x++){
    const i=(y*W+x)*4;
    if(Math.abs(copied[i]-orig[i])>=12){
      changed++;
      if(x<256||x>=960||y<158||y>=518)escaped++;
    }
  }
  assert.equal(escaped,0);assert.ok(changed>=100000,changed);
  console.log('Privacy mosaic adds native block equality, untouched exterior:',changed,escaped);
  assert.deepEqual(fs.readFileSync(file(sourceId)),untouched);
  assert.deepEqual(fs.readFileSync(registered),sourceBytes);
  assert.deepEqual(c.errors,[]);
  console.log('FX-12 native edit versus approved MCP privacy mosaic addition: byte-exact decoded RGBA of both still PNG and ProRes 4444, other settings and effects preserved, source unchanged.',changed);
 }finally{await c.cleanup();}
})().then(()=>process.exit(0)).catch(e=>{console.error(e);process.exit(1);});

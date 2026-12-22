'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),cp=require('node:child_process');
const {launch}=require('./test_audio_meter_browser.cjs');
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');const python=process.env.CUT_STUDIO_MCP_TEST_PYTHON;assert.ok(python);
 const c=await launch(),p=c.page,ff='/opt/homebrew/bin/ffmpeg';
 try{
  const raw=Buffer.alloc(320*180*4);
  raw.fill(Buffer.from([80,90,100,255]));
  for(let y=140;y<180;y++)for(let x=280;x<320;x++)raw.set([22,50,170,255],(y*320+x)*4);
  const original=cp.execFileSync(ff,['-v','error','-f','rawvideo','-pixel_format','rgba','-video_size','320x180','-i','-',
      '-frames:v','1','-threads','1','-c:v','png','-f','image2pipe','-'],{input:raw,maxBuffer:1024*1024});
  const res=await fetch(c.info+'api/assets',{method:'POST',headers:{'X-Cut-Studio':'local',
   'Content-Type':'application/octet-stream','X-Filename':'synthetic-region.png'},body:original});
  assert.equal(res.status,201);const {asset}=await res.json();
  const source={id:'region-original',version:1,name:'Synthetic native rectangle fill',width:1280,height:720,fps:30,
    assets:[asset],tracks:[{id:'v1',name:'Image',type:'visual'}],
    clips:[{id:'still',kind:'image',trackId:'v1',assetId:asset.id,start:0,duration:1,sourceIn:0}]};
  const file=id=>path.join(c.store,'projects',id+'.cutstudio.json'),read=id=>JSON.parse(fs.readFileSync(file(id)));
  const assetFile=(id,ext)=>path.join(c.store,'media',id+'.'+ext);
  const write=async project=>{
   const r=await fetch(c.info+'api/save',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},body:JSON.stringify(project)});
   assert.ok(r.ok,await r.clone().text());
  };
  await write(source);await p.goto(c.info,{waitUntil:'networkidle0'});
  async function open(id){
   await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
   await p.reload({waitUntil:'networkidle0'});
   await p.waitForFunction(name=>document.querySelector('#project-name').value===name&&document.querySelector('.tl-clip'),{},source.name);
   await p.$eval('.tl-clip[data-clip-id=still]',n=>n.focus());await p.keyboard.press('Enter');
   await p.waitForSelector('#region-edit',{visible:true});
  }
  async function native(color){
   await p.click('#region-edit');await p.waitForSelector('#region-dialog[open]');
   await p.waitForFunction(()=>!document.querySelector('#region-save').disabled);
   assert.equal(await p.$eval('#region-mode',n=>n.value),'rectangle');
   assert.deepEqual(await p.evaluate(()=>['x','y','width','height'].map(k=>document.querySelector('#region-'+k).value)),
    ['25','25','50','50']);
   await p.$eval('#region-color',(n,v)=>{n.value=v;n.dispatchEvent(new Event('input',{bubbles:true}));},color);
   await p.click('#region-save');await p.waitForFunction(()=>!document.querySelector('#region-dialog').open);
   const saved=p.waitForResponse(r=>r.ok()&&r.request().method()==='POST'&&r.url().endsWith('/api/save'));
   await p.click('#project-save');await saved;
  }
  await open(source.id);await native('#cf3722');
  const originalProject=fs.readFileSync(file(source.id)),before=read(source.id),prior=before.clips[0].assetId;
  const firstRaster=fs.readFileSync(assetFile(prior,'png')),priorSidecar=fs.readFileSync(assetFile(prior,'json'));
  fs.chmodSync(path.join(c.store,'projects'),0o700);fs.chmodSync(path.join(c.store,'media'),0o700);
  const result=JSON.parse(cp.execFileSync(python,['-B','-m','qa.test_mcp_region_rectangle_fill','--browser-copy',c.store],
    {encoding:'utf8',env:{...process.env,PYTHONPATH:'.:qa'},timeout:35000}));
  assert.equal(result.targetColorHex,'#21a870');
  const approved=read(result.projectId),generated=approved.clips[0].assetId;
  assert.deepEqual(approved.clips[0].regionDocument,{...before.clips[0].regionDocument,color:'#21a870'});
  const session=await p.createCDPSession(),decode=f=>cp.execFileSync(ff,['-v','error','-threads','1','-i',f,'-frames:v','1',
             '-pix_fmt','rgba','-threads','1','-f','rawvideo','-'],{maxBuffer:1280*720*4+65536});
  async function png(){
   const out=fs.mkdtempSync(path.join(c.store,'region-png-'));
   await session.send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:out});
   await p.click('#export-frame-png');
   for(let i=0;i<150;i++){
    const n=fs.readdirSync(out).find(n=>n.endsWith('.png'));if(n)return decode(path.join(out,n));
    await new Promise(r=>setTimeout(r,50));
   }
   assert.fail('Expected PNG download');
  }
  const mcpPixels=decode(assetFile(generated,'png'));
  const px=(buf,x,y,w)=>[...buf.subarray((y*w+x)*4,(y*w+x)*4+4)];
  assert.deepEqual(px(mcpPixels,80,45,320),[33,168,112,255]);
  assert.deepEqual(px(mcpPixels,79,45,320),[80,90,100,255]);
  assert.deepEqual(px(mcpPixels,290,150,320),[22,50,170,255]);
  await open(result.projectId);const mcpFrame=await png();
  await write({...before,id:'region-manual'});await open('region-manual');await native('#21a870');
  const manual=read('region-manual'),manualId=manual.clips[0].assetId;
  assert.deepEqual({...manual.clips[0],assetId:generated},approved.clips[0]);
  assert.deepEqual(decode(assetFile(manualId,'png')),mcpPixels);
  await open('region-manual');assert.deepEqual(await png(),mcpFrame);
  assert.ok(fs.readFileSync(assetFile(asset.id,'png')).equals(original));
  assert.ok(fs.readFileSync(assetFile(prior,'png')).equals(firstRaster));
  assert.ok(fs.readFileSync(assetFile(prior,'json')).equals(priorSidecar));
  assert.ok(fs.readFileSync(file(source.id)).equals(originalProject));
  assert.deepEqual(c.errors,[]);
  console.log('GFX-12: exact native same-rectangle recolor, editable records and decoded asset/frame identical, outside pixels and original files unchanged.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});

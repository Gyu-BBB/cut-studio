'use strict';
const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),cp=require('node:child_process');
const python=process.env.CUT_STUDIO_MCP_TEST_PYTHON;
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 assert.ok(python);
 const c=await launch(),p=c.page;
 try{
  const sourceId='outline-source',manualId='outline-native';
  await p.goto(c.info,{waitUntil:'networkidle0'});
  const png=Buffer.from(await p.evaluate(()=>{
   const cv=document.createElement('canvas');cv.width=320;cv.height=180;
   const g=cv.getContext('2d');g.fillStyle='#e22040';g.fillRect(80,65,40,40);
   return cv.toDataURL().split(',')[1];
  }),'base64');
  const uploaded=await fetch(c.info+'api/assets',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/octet-stream','X-Filename':'synthetic.png'},body:png});
  assert.equal(uploaded.status,201);
  const {asset}=await uploaded.json();
  const doc={id:sourceId,name:'Synthetic image outline',version:1,width:1280,height:720,fps:30,
    tracks:[{id:'v1',name:'Image',type:'visual'}],assets:[asset],
    clips:[{id:'target',kind:'image',assetId:asset.id,trackId:'v1',start:0,duration:1,sourceIn:0,
     layerOutline:{version:1,enabled:true,color:'#00ff66',opacity:75,width:2}}]};
  const file=id=>path.join(c.store,'projects',id+'.cutstudio.json');
  const read=id=>JSON.parse(fs.readFileSync(file(id)));
  const write=async project=>{
   const r=await fetch(c.info+'api/save',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},body:JSON.stringify(project)});
   assert.ok(r.ok,await r.clone().text());
  };
  await write(doc);
  // This is the harness-owned scratch directory, not a user's project store.
  fs.chmodSync(path.join(c.store,'projects'),0o700);
  const untouched=fs.readFileSync(file(sourceId)),before=read(sourceId);
  const reply=JSON.parse(cp.execFileSync(python,['-B','-m','qa.test_mcp_approved_image_outline_width_copy','--browser-copy',c.store],
    {encoding:'utf8',env:{...process.env,PYTHONPATH:'.:qa'},timeout:25000}));
  assert.equal(reply.beforeOutlineWidthPx,2);assert.equal(reply.targetOutlineWidthPx,12);
  const fromMcp=read(reply.projectId),mcpExpected=structuredClone(before);
  mcpExpected.id=reply.projectId;mcpExpected.clips[0].layerOutline.width=12;
  assert.deepEqual(fromMcp,mcpExpected);
  assert.ok(fs.readFileSync(file(sourceId)).equals(untouched));

  await p.goto(c.info,{waitUntil:'networkidle0'});
  async function open(id){
   await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
   await p.reload({waitUntil:'networkidle0'});
   await p.waitForSelector('.tl-clip[data-clip-id=target]');
   assert.equal(await p.$eval('#project-name',n=>n.value),'Synthetic image outline');
   await p.$eval('.tl-clip[data-clip-id=target]',n=>n.focus());await p.keyboard.press('Enter');
   await p.waitForSelector('#layer-outline-width',{visible:true});
  }
  const session=await p.createCDPSession();
  async function decoded(){
   const out=fs.mkdtempSync(path.join(c.store,'outline-png-'));
   await session.send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:out});
   await p.click('#export-frame-png');
   let name;
   for(let i=0;i<120&&!name;i++){name=fs.readdirSync(out).find(n=>n.endsWith('.png'));if(!name)await new Promise(r=>setTimeout(r,40));}
   assert.ok(name);
   return cp.execFileSync('/opt/homebrew/bin/ffmpeg',['-v','error','-threads','1','-i',path.join(out,name),'-frames:v','1','-pix_fmt','rgba','-threads','1','-f','rawvideo','-'],
    {maxBuffer:1280*720*4+65536});
  }
  await open(sourceId);
  const original=await decoded();
  await open(reply.projectId);
  assert.equal(await p.$eval('#layer-outline-width',n=>n.value),'12');
  const copied=await decoded();
  await write({...before,id:manualId});await open(manualId);
  await p.$eval('#layer-outline-width', n=>{
   n.value='12';n.dispatchEvent(new Event('change',{bubbles:true}));
  });
  const save=p.waitForResponse(r=>r.ok()&&r.request().method()==='POST'&&r.url().endsWith('/api/save'));
  await p.click('#project-save');await save;
  const manual=read(manualId);
  assert.deepEqual(manual,{...mcpExpected,id:manualId});
  await open(manualId);
  assert.equal(await p.$eval('#layer-outline-width',n=>n.value),'12');
  assert.ok((await decoded()).equals(copied));
  const rgba=(raw,x,y)=>[...raw.subarray((y*1280+x)*4,(y*1280+x)*4+4)];
  assert.deepEqual(rgba(original,485,267),[0,0,0,0]);
  assert.ok(rgba(copied,485,267).every((value,i)=>Math.abs(value-[0,255,102,191][i])<=1));
  assert.deepEqual(rgba(copied,360,300),[226,32,64,255]);
  assert.ok(fs.readFileSync(path.join(c.store,'media',asset.id+'.png')).equals(png));
  assert.ok(fs.readFileSync(file(sourceId)).equals(untouched));assert.deepEqual(c.errors,[]);
  console.log('GFX-17 MCP image outline width: official SDK private copy and actual Chrome manual 12px outline save/reopen and decoded PNG match exactly.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});

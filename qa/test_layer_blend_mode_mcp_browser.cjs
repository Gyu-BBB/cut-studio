'use strict';
const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),cp=require('node:child_process');
const python=process.env.CUT_STUDIO_MCP_TEST_PYTHON;
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 assert.ok(python);
 const c=await launch(),p=c.page;
 try{
  const sourceId='layer-blend-source',manualId='layer-blend-native';
  await p.goto(c.info,{waitUntil:'networkidle0'});
  const hues=[[64,128,192],[192,128,64]];
  const fixture=(rgb,left)=>p.evaluate((rgb,left)=>{
   const cv=document.createElement('canvas');cv.width=320;cv.height=180;
   const g=cv.getContext('2d');g.fillStyle='rgba('+rgb.join(',')+',.5)';g.fillRect(left,35,150,90);
   return cv.toDataURL().split(',')[1];
  },rgb,left).then(data=>Buffer.from(data,'base64'));
  const pngs=await Promise.all([fixture(hues[0],30),fixture(hues[1],125)]);
  const assets=await Promise.all(pngs.map(async (png,i)=>{
   const uploaded=await fetch(c.info+'api/assets',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/octet-stream','X-Filename':'synthetic-'+i+'.png'},body:png});
   assert.equal(uploaded.status,201);
   return (await uploaded.json()).asset;
  }));
  const doc={id:sourceId,name:'Synthetic image blend',version:1,width:1280,height:720,fps:30,
    tracks:[{id:'v0',name:'Base image',type:'visual'},{id:'v1',name:'Front image',type:'visual'}],assets,
    clips:[{id:'base',kind:'image',assetId:assets[0].id,trackId:'v0',start:0,duration:1,sourceIn:0},
           {id:'target',kind:'image',assetId:assets[1].id,trackId:'v1',start:0,duration:1,sourceIn:0}]};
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
  const reply=JSON.parse(cp.execFileSync(python,['-B','-m','qa.test_mcp_approved_layer_blend_mode_copy','--browser-copy',c.store],
    {encoding:'utf8',env:{...process.env,PYTHONPATH:'.:qa'},timeout:25000}));
  assert.equal(reply.beforeBlendMode,'normal');assert.equal(reply.targetBlendMode,'multiply');
  const fromMcp=read(reply.projectId),mcpExpected=structuredClone(before);
  mcpExpected.id=reply.projectId;mcpExpected.clips[1].blendMode='multiply';
  assert.deepEqual(fromMcp,mcpExpected);
  assert.ok(fs.readFileSync(file(sourceId)).equals(untouched));

  await p.goto(c.info,{waitUntil:'networkidle0'});
  async function open(id){
   await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
   await p.reload({waitUntil:'networkidle0'});
   await p.waitForSelector('.tl-clip[data-clip-id=target]');
   assert.equal(await p.$eval('#project-name',n=>n.value),'Synthetic image blend');
   await p.$eval('.tl-clip[data-clip-id=target]',n=>n.focus());await p.keyboard.press('Enter');
   await p.waitForSelector('[data-clip-field=blendMode]',{visible:true});
  }
  const session=await p.createCDPSession();
  async function decoded(){
   const out=fs.mkdtempSync(path.join(c.store,'layer-blend-png-'));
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
  assert.equal(await p.$eval('[data-clip-field=blendMode]',n=>n.value),'multiply');
  const copied=await decoded();
  await write({...before,id:manualId});await open(manualId);
  await p.$eval('[data-clip-field=blendMode]', n=>{
   n.value='multiply';n.dispatchEvent(new Event('change',{bubbles:true}));
  });
  const save=p.waitForResponse(r=>r.ok()&&r.request().method()==='POST'&&r.url().endsWith('/api/save'));
  await p.click('#project-save');await save;
  const manual=read(manualId);
  assert.deepEqual(manual,{...mcpExpected,id:manualId});
  await open(manualId);
  assert.equal(await p.$eval('[data-clip-field=blendMode]',n=>n.value),'multiply');
  assert.ok((await decoded()).equals(copied));
  const rgba=(raw,x,y)=>[...raw.subarray((y*1280+x)*4,(y*1280+x)*4+4)];
  const [bottom,top]=hues,ba=128/255,sa=128/255,a=ba+sa-ba*sa;
  function reference(mode){
   return bottom.map((b,i)=>{
    const f=top[i],mixed=mode==='multiply'?b*f/255:f;
    return Math.round(((1-sa)*ba*b+(1-ba)*sa*f+ba*sa*mixed)/a);
   }).concat(Math.round(a*255));
  }
  function near(actual,expected){assert.ok(actual.every((v,i)=>Math.abs(v-expected[i])<=3),JSON.stringify({actual,expected}));}
  near(rgba(original,520,220),reference('normal'));
  near(rgba(copied,520,220),reference('multiply'));
  near(rgba(copied,300,220),bottom.concat(128));
  near(rgba(copied,1000,220),top.concat(128));
  assert.deepEqual(rgba(copied,20,20),[0,0,0,0]);
  assert.ok(!original.equals(copied));
  for(const [i,asset] of assets.entries()){
   assert.ok(fs.readFileSync(path.join(c.store,'media',asset.id+'.png')).equals(pngs[i]));
  }
  assert.ok(fs.readFileSync(file(sourceId)).equals(untouched));assert.deepEqual(c.errors,[]);
  console.log('GFX-06 MCP image blend mode: official SDK private copy and actual Chrome manual Multiply save/reopen and decoded PNG match exactly.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});

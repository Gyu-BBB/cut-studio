'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),cp=require('node:child_process');
const {launch}=require('./test_audio_meter_browser.cjs');
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const python=process.env.CUT_STUDIO_MCP_TEST_PYTHON;assert.ok(python);
 const c=await launch(),p=c.page;
 try{
  await p.goto(c.info,{waitUntil:'networkidle0'});
  const assets=[],data=[];
  for(const color of ['#ffe050','#124072']){
   const png=Buffer.from(await p.evaluate(color=>{
    const input=document.createElement('canvas');input.width=320;input.height=180;
    const g=input.getContext('2d');g.fillStyle=color;g.fillRect(5,7,305,169);
    return input.toDataURL().split(',')[1];
   },color),'base64');
   const res=await fetch(c.info+'api/assets',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/octet-stream',
     'X-Filename':'synthetic-linked-'+assets.length+'.png'},body:png});
   assert.equal(res.status,201);
   assets.push((await res.json()).asset);data.push(png);
  }
  const source={id:'linked-source',version:1,name:'Synthetic linked raster proof',width:1280,height:720,fps:30,assets,
   tracks:[{id:'v1',name:'Linked',type:'visual'}],clips:[{id:'still',trackId:'v1',kind:'image',assetId:assets[0].id,
      start:0,duration:1,sourceIn:0,x:.56,scale:.85,rotation:4,opacity:.9,effects:[
      {type:'posterize',enabled:true,levels:6},{type:'photoGray',enabled:true}]}]};
  const file=id=>path.join(c.store,'projects',id+'.cutstudio.json');
  const read=id=>JSON.parse(fs.readFileSync(file(id)));
  const write=async doc=>{
   const r=await fetch(c.info+'api/save',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},body:JSON.stringify(doc)});
   assert.ok(r.ok,await r.clone().text());
  };
  await write(source);
  fs.chmodSync(path.join(c.store,'projects'),0o700);
  async function open(id,picker=true){
   await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
   await p.reload({waitUntil:'networkidle0'});
   await p.waitForFunction(name=>document.querySelector('#project-name').value===name&&document.querySelector('.tl-clip'),{},source.name);
   await p.$eval('.tl-clip[data-clip-id=still]',n=>n.focus());await p.keyboard.press('Enter');
   await p.waitForSelector(picker?'#source-link-picker':'#source-link-enable',{visible:true});
  }
  async function save(){
   const saved=p.waitForResponse(r=>r.ok()&&r.request().method()==='POST'&&r.url().endsWith('/api/save'));
   await p.click('#project-save');await saved;
  }
  const session=await p.createCDPSession();
  async function png(){
   const tmp=fs.mkdtempSync(path.join(c.store,'linked-preview-'));
   await session.send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:tmp});
   await p.click('#export-frame-png');
   for(let i=0;i<160;i++){
    const n=fs.readdirSync(tmp).find(n=>n.endsWith('.png'));
    if(n)return cp.execFileSync('/opt/homebrew/bin/ffmpeg',['-v','error','-threads','1','-i',path.join(tmp,n),'-frames:v','1',
      '-pix_fmt','rgba','-threads','1','-f','rawvideo','-'],{maxBuffer:1280*720*4+65536});
    await new Promise(r=>setTimeout(r,50));
   }
   assert.fail('Expected native PNG download');
  }
  await open(source.id,false);await p.click('#source-link-enable');await save();
  const sourceBytes=fs.readFileSync(file(source.id)),before=read(source.id),base=await png();
  const approve=(id,target)=>JSON.parse(cp.execFileSync(python,['-B','-m','qa.test_mcp_linked_raster_source',
      '--browser-copy',c.store,id,target],{encoding:'utf8',env:{...process.env,PYTHONPATH:'.:qa'},timeout:25000}));
  const replacement=approve(source.id,assets[1].id);assert.equal(replacement.restoresOriginal,false);
  const replaced=read(replacement.projectId),want=structuredClone(before);
  want.id=replacement.projectId;want.clips[0].assetId=assets[1].id;assert.deepEqual(replaced,want);
  await open(replacement.projectId);
  assert.equal(await p.$eval('#source-link-picker',n=>n.value),assets[1].id);
  const mcpReplacement=await png();assert.ok(!mcpReplacement.equals(base));
  const restored=approve(replacement.projectId,assets[0].id);assert.equal(restored.restoresOriginal,true);
  assert.deepEqual(read(restored.projectId),{...before,id:restored.projectId});
  await open(restored.projectId);assert.deepEqual(await png(),base);
  const manual='linked-native';await write({...before,id:manual});await open(manual);
  await p.select('#source-link-picker',assets[1].id);await save();
  await open(manual);assert.deepEqual(await png(),mcpReplacement);
  assert.deepEqual(read(manual),{...replaced,id:manual});
  await p.click('#source-link-reset');await save();
  await open(manual);assert.deepEqual(await png(),base);
  assert.deepEqual(read(manual),{...before,id:manual});
  for(let i=0;i<2;i++)assert.deepEqual(fs.readFileSync(path.join(c.store,'media',assets[i].id+'.png')),data[i]);
  assert.ok(fs.readFileSync(file(source.id)).equals(sourceBytes));
  assert.deepEqual(c.errors,[]);
  console.log('GFX-15: native registered PNG picker/restore and exact approved project copies match decoded frames after reopen; transforms, effects, original link and bytes unchanged.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});

'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),cp=require('node:child_process');
const {launch}=require('./test_audio_meter_browser.cjs');
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const python=process.env.CUT_STUDIO_MCP_TEST_PYTHON;assert.ok(python);
 const c=await launch(),p=c.page,ff='/opt/homebrew/bin/ffmpeg';
 try{
  await p.goto(c.info,{waitUntil:'networkidle0'});
  const assets=[];
  for(const [i,color] of ['#787878','#2fc840','#506478'].entries()){
   const data=await p.evaluate(shade=>{const cv=document.createElement('canvas');cv.width=320;cv.height=180;const g=cv.getContext('2d');g.fillStyle=shade;g.fillRect(0,0,320,180);return cv.toDataURL().split(',')[1];},color);
   const res=await fetch(c.info+'api/assets',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/octet-stream','X-Filename':'adjust-'+i+'.png'},body:Buffer.from(data,'base64')});
   assert.equal(res.status,201);assets.push((await res.json()).asset);
  }
  const project={version:1,id:'group-rgb-fixture',name:'Scoped native RGB fixture',width:1280,height:720,fps:24,
   tracks:[{id:'target',name:'Target',type:'visual'},{id:'unchanged',name:'Peer',type:'visual'},{id:'second',name:'Second group',type:'visual'},{id:'owner',name:'Control',type:'visual'}],
   assets,clips:[{id:'base',trackId:'target',assetId:assets[0].id,kind:'image',start:0,duration:.5},
   {id:'peer',trackId:'unchanged',assetId:assets[1].id,kind:'image',start:0,duration:.5,x:.82,scale:.28},
   {id:'secondary',trackId:'second',assetId:assets[2].id,kind:'image',start:0,duration:.5,x:.6,scale:.2}]};
  async function write(d){
   const r=await fetch(c.info+'api/save',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},body:JSON.stringify(d)});
   assert.ok(r.ok,await r.clone().text());
  }
  async function open(id){
   await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);await p.reload({waitUntil:'networkidle0'});
   await p.waitForFunction(name=>document.querySelector('#project-name').value===name&&Boolean(document.querySelector('.tl-clip')),{},project.name);
  }
  async function rgb(values,first=false){
   await p.click('#adjustment-color-open');
   if(first){await p.select('#adjustment-owner','owner');await p.select('#adjustment-target','second','target');}
   else assert.deepEqual(await p.$$eval('#adjustment-target option:checked',rows=>rows.map(x=>x.value)),['second','target']);
   for(const [field,value] of ['red','green','blue'].map((field,i)=>[field,values[i]]))await p.$eval('#adjustment-'+field,(e,v)=>{e.value=String(v);},value);
   await p.click('#adjustment-apply');await p.waitForFunction(()=>!document.querySelector('#adjustment-dialog').open);
   const sent=p.waitForResponse(r=>r.ok()&&r.request().method()==='POST'&&r.url().endsWith('/api/save'));await p.click('#project-save');await sent;
  }
  const file=id=>path.join(c.store,'projects',id+'.cutstudio.json'),read=id=>JSON.parse(fs.readFileSync(file(id)));
  const mediaPaths=assets.flatMap(a=>['png','json'].map(ext=>path.join(c.store,'media',a.id+'.'+ext)));
  const originals=mediaPaths.map(f=>fs.readFileSync(f));
  await write(project);await open(project.id);await rgb([10,-5,5],true);
  const prior=read(project.id),originalProject=fs.readFileSync(file(project.id));
  const session=await p.createCDPSession();
  async function png(){
   const folder=fs.mkdtempSync(path.join(c.store,'group-color-frame-'));
   await session.send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:folder});await p.click('#export-frame-png');
   for(let i=0;i<150;i++){
    const n=fs.readdirSync(folder).find(n=>n.endsWith('.png'));
    if(n)return cp.execFileSync(ff,['-v','error','-threads','1','-i',path.join(folder,n),'-frames:v','1','-pix_fmt','rgba','-threads','1','-f','rawvideo','-'],{maxBuffer:1280*720*4+65536});
    await new Promise(r=>setTimeout(r,50));
   }
   assert.fail('Expected frame PNG download');
  }
  const before=await png();
  fs.chmodSync(path.join(c.store,'projects'),0o700);
  const result=JSON.parse(cp.execFileSync(python,['-B','-m','qa.test_mcp_group_rgb','--browser-copy',c.store],
   {encoding:'utf8',env:{...process.env,PYTHONPATH:'.:qa'},timeout:35000}));
  const approved=read(result.projectId);
  assert.deepEqual(approved,{...prior,id:result.projectId,trackColorAdjustment:{...prior.trackColorAdjustment,rgb:[30,-20,10]}});
  await open(result.projectId);const mcp=await png();
  await write({...prior,id:'rgb-manual'});await open('rgb-manual');await rgb([30,-20,10]);
  const native=read('rgb-manual');
  assert.deepEqual({...native,id:result.projectId},approved);
  await open('rgb-manual');assert.deepEqual(await png(),mcp);
  const pixel=(buf,x,y)=>{const i=4*(y*1280+x);return [...buf.subarray(i,i+4)]};
  for(const [x,y,baseline,edited] of [[430,360,[130,115,125,255],[150,100,130,255]],
   [100,300,[120,120,120,255],[120,120,120,255]],
   [1050,360,[47,200,64,255],[47,200,64,255]],[768,360,[90,95,125,255],[110,80,130,255]]]){
   assert.deepEqual(pixel(before,x,y),baseline);assert.deepEqual(pixel(mcp,x,y),edited);
  }
  // Stronger than sample-only: the unselected foreground plate and the
  // whole top/outside strip must retain exact RGBA bytes.
  for(let y=0;y<720;y++)for(const [x0,x1] of (y<160?[[0,1280]]:[[1000,1100]])){
   const start=4*(y*1280+x0),stop=4*(y*1280+x1);
   assert.ok(mcp.subarray(start,stop).equals(before.subarray(start,stop)),{y,x0,x1});
  }
  assert.deepEqual(fs.readFileSync(file(project.id)),originalProject);
  mediaPaths.forEach((f,i)=>assert.deepEqual(fs.readFileSync(f),originals[i]));assert.deepEqual(c.errors,[]);
  console.log('COL-10 Mac Chrome exact grouped RGB: manual vs approved MCP saved/reopened decoded PNG parity, two targets changed, exterior and unrelated track are unchanged.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});

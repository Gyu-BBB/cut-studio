'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),cp=require('node:child_process');
const {launch}=require('./test_audio_meter_browser.cjs');
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const python=process.env.CUT_STUDIO_MCP_TEST_PYTHON;assert.ok(python);
 const c=await launch(),p=c.page,ff='/opt/homebrew/bin/ffmpeg';
 try{
  await p.goto(c.info,{waitUntil:'networkidle0'});await p.click('#project-new');
  await p.type('#new-project-form [name=name]','Synthetic transparent native brush art');
  await p.select('#new-project-form [name=profile]','1280x720');await p.click('#new-project-form button[type=submit]');
  await p.waitForFunction(()=>document.querySelector('#project-name').value==='Synthetic transparent native brush art'&&!document.querySelector('#new-project-form').closest('dialog')?.open);
  await p.click('#paint-layer');
  const box=await (await p.$('#paint-ink')).boundingBox();assert.ok(box?.width&&box?.height);
  for(const [i,color] of ['#ff0000','#0000ff'].entries()){
   await p.$eval('#paint-color',(e,v)=>{e.value=v;},color);
   await p.mouse.click(box.x+box.width*(i?0.72:0.24),box.y+box.height*(i?0.59:0.40));
  }
  assert.equal(await p.$$eval('#paint-strokes li',rows=>rows.length),2);
  await p.click('#paint-add');
  await p.waitForFunction(()=>!document.querySelector('#paint-dialog').open&&document.querySelectorAll('.tl-clip[data-kind=image]').length===1);
  const dir=path.join(c.store,'projects'),media=path.join(c.store,'media');
  const file=id=>path.join(dir,id+'.cutstudio.json'),read=id=>JSON.parse(fs.readFileSync(file(id)));
  const assetFile=(id,ext)=>path.join(media,id+'.'+ext);
  async function save(){
   const sent=p.waitForResponse(r=>r.ok()&&r.request().method()==='POST'&&r.url().endsWith('/api/save'));
   await p.click('#project-save');return (await (await sent).json()).project;
  }
  await save();
  const before=fs.readdirSync(dir).filter(n=>n.endsWith('.cutstudio.json')).map(n=>JSON.parse(fs.readFileSync(path.join(dir,n)))).find(o=>o.clips?.some(x=>x.brushDocument));
  assert.ok(before);const old=before.clips[0],originalProject=fs.readFileSync(file(before.id));
  const oldPng=fs.readFileSync(assetFile(old.assetId,'png')),oldSide=fs.readFileSync(assetFile(old.assetId,'json'));
  fs.chmodSync(dir,0o700);fs.chmodSync(media,0o700);
  const approved=JSON.parse(cp.execFileSync(python,['-B','-m','qa.test_mcp_brush_dab_add','--browser-copy',c.store,before.id],
   {encoding:'utf8',env:{...process.env,PYTHONPATH:'.:qa'},timeout:35000}));
  const tested=read(approved.projectId).clips[0];assert.deepEqual(tested.brushDocument.strokes,[...old.brushDocument.strokes,{erase:false,width:48,color:'#00ff00',points:[[640,360,1]],tip:{curve:'linear',hardness:1,texture:'smooth',spacing:.15}}]);
  const session=await p.createCDPSession(),decode=f=>cp.execFileSync(ff,['-v','error','-threads','1','-i',f,'-frames:v','1',
             '-pix_fmt','rgba','-threads','1','-f','rawvideo','-'],{maxBuffer:1280*720*4+65536});
  async function open(id){
   await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);await p.reload({waitUntil:'networkidle0'});
   await p.waitForSelector('.tl-clip[data-clip-id="'+old.id+'"]');
   await p.click('.tl-clip[data-clip-id="'+old.id+'"]');await p.waitForSelector('#paint-edit',{visible:true});
  }
  async function png(){
   const out=fs.mkdtempSync(path.join(c.store,'brush-frame-'));
   await session.send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:out});
   await p.click('#export-frame-png');
   for(let i=0;i<150;i++){
    const n=fs.readdirSync(out).find(n=>n.endsWith('.png'));if(n)return decode(path.join(out,n));
    await new Promise(r=>setTimeout(r,50));
   }
   assert.fail('Expected PNG download');
  }
  await open(approved.projectId);const mcpFrame=await png();
  const create=await fetch(c.info+'api/save',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},
   body:JSON.stringify({...before,id:'brush-manual'})});
  assert.ok(create.ok,await create.clone().text());await open('brush-manual');
  await p.click('#paint-edit');
  await p.$eval('#paint-ink',n=>Object.assign(n.style,{position:'fixed',inset:'auto',left:'0px',top:'0px',width:'1280px',height:'720px',zIndex:9999}));
  const dabBounds=await (await p.$('#paint-ink')).boundingBox();assert.deepEqual(dabBounds,{x:0,y:0,width:1280,height:720});
  await p.$eval('#paint-color',n=>{n.value='#00ff00';});await p.$eval('#paint-size',n=>{n.value='48';});
  await p.mouse.click(640,360);
  assert.equal(await p.$$eval('#paint-strokes li',rows=>rows.length),3);
  await p.$eval('#paint-ink',n=>n.removeAttribute('style'));await p.click('#paint-add');await p.waitForFunction(()=>!document.querySelector('#paint-dialog').open);await save();
  const native=read('brush-manual').clips[0];
  assert.deepEqual({...native,assetId:tested.assetId},tested);
  const actual=decode(assetFile(tested.assetId,'png'));
  assert.deepEqual(actual,decode(assetFile(native.assetId,'png')));
  await open('brush-manual');assert.deepEqual(await png(),mcpFrame);
  const px=(r,[x,y])=>{const i=4*(Math.round(x)+Math.round(y)*old.brushDocument.width);return [...r.subarray(i,i+4)]};
  const [a,b]=old.brushDocument.strokes.map(s=>s.points[0]);
  assert.deepEqual(px(decode(assetFile(old.assetId,'png')),a),[255,0,0,255]);
  assert.deepEqual(px(actual,a),[255,0,0,255]);assert.deepEqual(px(actual,[640,360]),[0,255,0,255]);assert.deepEqual(px(actual,b),[0,0,255,255]);
  assert.ok(fs.readFileSync(file(before.id)).equals(originalProject));
  assert.ok(fs.readFileSync(assetFile(old.assetId,'png')).equals(oldPng));
  assert.ok(fs.readFileSync(assetFile(old.assetId,'json')).equals(oldSide));assert.deepEqual(c.errors,[]);
  console.log('GFX-04 isolated dab addition: native Mac Chrome vs approved MCP, exact remaining brush metadata, decoded transparent raster + whole saved frame parity, original unchanged.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});

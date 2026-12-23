'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),cp=require('node:child_process'),crypto=require('node:crypto');
const {launch}=require('./test_audio_meter_browser.cjs');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
const W=1280,H=720,C=[17,121,233,255],sha=b=>crypto.createHash('sha256').update(b).digest('hex');
function oracle(left,right){
 const buf=Buffer.alloc(W*H*4),row=Buffer.alloc((right-left)*4);
 for(let x=0;x<row.length;x+=4)row.set(C,x);
 for(let y=H/4;y<3*H/4;y++)row.copy(buf,(y*W+left)*4);
 return buf;
}
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const c=await launch(),p=c.page;let id='safe-vector-rectangle';
 try{
  const py=process.env.CUT_STUDIO_MCP_QA_PYTHON||'python3';
  const mcp=JSON.parse(cp.execFileSync(py,['-B','qa/test_mcp_psd_vector_rectangle.py','--browser-bridge',c.store],{env:{...process.env,PYTHONPATH:'.:qa'},encoding:'utf8',timeout:45000}));
  const fixture=path.join(c.store,'mcp-media-import','c'.repeat(32)+'.psd');
  const mcpDoc=JSON.parse(fs.readFileSync(path.join(c.store,'projects',mcp.projectId+'.cutstudio.json')));
  const bytes=fs.readFileSync(fixture),negative=process.env.CUT_STUDIO_PSD_VECTOR_NEGATIVE;
  assert.equal(sha(fs.readFileSync(negative)),'52e1273b413ac43eab48581e8c1da0bd9c1d4e44eb8dce78be15325aefadb0d3');
  const post=(route,body)=>fetch(c.info+'api/'+route,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},body:JSON.stringify(body)});
  assert.ok((await post('save',{id,name:id,version:1,width:W,height:H,fps:30,assets:[],clips:[],tracks:[{id:'v',name:'Empty',type:'visual'}]})).ok);
  await p.goto(c.info,{waitUntil:'networkidle0'});
  async function reopen(n){
   await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);await p.reload({waitUntil:'networkidle0'});
   await p.waitForFunction((name,n,id)=>localStorage.getItem('cutStudioLast')===id&&document.querySelector('#project-name').value===name&&document.querySelectorAll('.tl-clip').length===n,{},id===mcp.projectId?mcpDoc.name:id,n,id);
  }
  await reopen(0);
  const originalProject=fs.readFileSync(path.join(c.store,'projects',id+'.cutstudio.json'));
  const media=()=>fs.readdirSync(path.join(c.store,'media')).sort();
  const before=media(),dialog='.psd-import-report[open]';
  const upload=async file=>{
   await p.waitForSelector('#psd-vector-rectangle-button:not([disabled])');
   await (await p.$('#psd-vector-rectangle-input')).uploadFile(file);await p.waitForSelector(dialog);
  };
  const cancel=async()=>{await p.click(dialog+' .psd-report-actions button:first-child');await p.waitForSelector(dialog,{hidden:true});};
  await upload(negative);
  assert.match(await p.$eval(dialog,e=>e.textContent),/복합 마스크/);
  assert.equal(await p.$$eval(dialog+' button',els=>els.length),1);
  await cancel();assert.deepEqual(media(),before);
  await upload(fixture);
  assert.match(await p.$eval(dialog,e=>e.textContent),/숨겨진 내용을 복원하지/);
  await cancel();assert.deepEqual(media(),before);
  const wrong=await fetch(c.info+'api/psd/vector-rectangle',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/octet-stream',
   'X-PSD-Max-Layers':'1','X-PSD-Project-Width':String(W),'X-PSD-Project-Height':String(H),
   'X-PSD-Confirm-Loss':'1','X-PSD-Vector-Digest':'0'.repeat(64)},body:bytes});
  assert.equal(wrong.status,422);assert.deepEqual(media(),before);
  assert.deepEqual(fs.readFileSync(path.join(c.store,'projects',id+'.cutstudio.json')),originalProject);
  await upload(fixture);await p.click(dialog+' .psd-report-actions button:last-child');
  await p.waitForSelector('.tl-clip[data-kind=image]');
  const save=async()=>{
   const ack=p.waitForResponse(r=>r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/save');
   await p.click('#project-save');assert.equal((await ack).status(),200);
   return JSON.parse(fs.readFileSync(path.join(c.store,'projects',id+'.cutstudio.json')));
  };
  let doc=await save(),clip=doc.clips[0];
  assert.equal(clip.maskShape,'rectangle');assert.equal(clip.maskX,.5);assert.equal(clip.maskY,.5);
  assert.equal(clip.maskWidth,.5);assert.equal(clip.maskHeight,.5);
  const decode=file=>cp.execFileSync(ff,['-v','error','-threads','1','-i',file,'-frames:v','1','-pix_fmt','rgba','-f','rawvideo','-'],{maxBuffer:W*H*4+65536});
  const registered=path.join(c.store,'media',clip.assetId+'.png');
  const sourceBefore=sha(fs.readFileSync(registered));
  assert.deepEqual(decode(registered),oracle(W/4,3*W/4));
  const session=await p.createCDPSession();
  async function exportFrame(){
   const dir=fs.mkdtempSync(path.join(c.store,'vector-frame-'));
   await session.send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:dir});await p.click('#export-frame-png');
   for(let i=0;i<120;i++){
    const name=fs.readdirSync(dir).find(n=>n.endsWith('.png'));
    if(name)return decode(path.join(dir,name));
    await new Promise(r=>setTimeout(r,50));
   }
   throw Error('PNG missing');
  }
  await reopen(1);
  await p.waitForFunction(()=>{const v=document.querySelector('#viewer-canvas'),g=v.getContext('2d'),x=Math.floor(v.width/2),y=Math.floor(v.height/2);return [...g.getImageData(x,y,1,1).data].slice(0,3).join(',')==='17,121,233';});
  const nativeInitial=await exportFrame();assert.deepEqual(nativeInitial,oracle(W/4,3*W/4));
  const px=()=>p.$eval('#viewer-canvas',v=>[...v.getContext('2d').getImageData(Math.floor(v.width*5/16),Math.floor(v.height/2),1,1).data]);
  const visible=await px();assert.deepEqual(visible.slice(0,3),C.slice(0,3));
  await p.$eval('.tl-clip[data-kind=image]',e=>e.focus());await p.keyboard.press('Enter');
  await p.waitForSelector('[data-clip-field=maskWidth]');
  await p.$eval('[data-clip-field=maskWidth]',e=>{e.value='25';e.dispatchEvent(new Event('input',{bubbles:true}));e.dispatchEvent(new Event('change',{bubbles:true}));});
  doc=await save();assert.equal(doc.clips[0].maskWidth,.25);assert.equal(doc.clips[0].maskShape,'rectangle');
  await reopen(1);
  await p.waitForFunction(()=>{const v=document.querySelector('#viewer-canvas'),g=v.getContext('2d');return [...g.getImageData(Math.floor(v.width/2),Math.floor(v.height/2),1,1).data].slice(0,3).join(',')==='17,121,233';});
  assert.notDeepEqual(await px(),visible);
  const nativeEdited=await exportFrame();assert.deepEqual(nativeEdited,oracle(3*W/8,5*W/8));
  assert.equal(sha(fs.readFileSync(registered)),sourceBefore);assert.deepEqual(fs.readFileSync(fixture),bytes);
  // Compare the independently SDK-created project with actual native import,
  // then edit through the same ordinary native mask inspector after reopen.
  const originalMask=mcpDoc.clips[0],mcpSource=path.join(c.store,'media',originalMask.assetId+'.png');
  assert.equal(originalMask.kind,'image');
  assert.deepEqual(decode(mcpSource),oracle(W/4,3*W/4));
  for(const key of ['maskShape','maskX','maskY','maskWidth','maskHeight','maskFeather','maskInvert'])
   assert.equal(originalMask[key],mcp[key]);
  id=mcp.projectId;await reopen(1);
  await p.waitForFunction(()=>{const v=document.querySelector('#viewer-canvas'),g=v.getContext('2d');return [...g.getImageData(Math.floor(v.width/2),Math.floor(v.height/2),1,1).data].slice(0,3).join(',')==='17,121,233';});
  assert.deepEqual(await exportFrame(),nativeInitial);
  await p.$eval('.tl-clip[data-kind=image]',e=>e.focus());await p.keyboard.press('Enter');
  await p.waitForSelector('[data-clip-field=maskWidth]');
  await p.$eval('[data-clip-field=maskWidth]',e=>{e.value='25';e.dispatchEvent(new Event('input',{bubbles:true}));e.dispatchEvent(new Event('change',{bubbles:true}));});
  const mcpEdited=await save();assert.equal(mcpEdited.clips[0].maskWidth,.25);
  await reopen(1);assert.deepEqual(await exportFrame(),nativeEdited);
  assert.deepEqual(decode(mcpSource),oracle(W/4,3*W/4));
  assert.deepEqual(fs.readFileSync(fixture),bytes);
  assert.deepEqual(c.errors,[]);
  console.log('Mac native and approved MCP editable PSD vector rectangle projects: exact initial and edited transparent PNG pixels, native mask geometry save/reopen, source unchanged.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});

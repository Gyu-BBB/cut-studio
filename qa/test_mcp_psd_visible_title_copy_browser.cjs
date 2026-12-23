'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),cp=require('node:child_process'),crypto=require('node:crypto');
const {launch}=require('./test_audio_meter_browser.cjs');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
const W=1280,H=720,sha=b=>crypto.createHash('sha256').update(b).digest('hex');
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const c=await launch(),p=c.page;let id='visible-title-copy';
 try{
  const py=process.env.CUT_STUDIO_MCP_QA_PYTHON||'python3';
  const mcp=JSON.parse(cp.execFileSync(py,['-B','qa/test_mcp_psd_visible_title_copy.py','--browser-bridge',c.store],{env:{...process.env,PYTHONPATH:'.:qa'},encoding:'utf8',timeout:45000}));
  const fixture=path.join(c.store,'mcp-media-import','c'.repeat(32)+'.psd');
  const mcpDoc=JSON.parse(fs.readFileSync(path.join(c.store,'projects',mcp.projectId+'.cutstudio.json')));
  const bytes=fs.readFileSync(fixture),negative=process.env.CUT_STUDIO_PSD_TEXT_NEGATIVE;
  assert.equal(sha(fs.readFileSync(negative)),'eb40ec54a5f270913463bcc847be65672ce6fff0d0d56288725f58e299e00f1c');
  const post=(route,body)=>fetch(c.info+'api/'+route,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},body:JSON.stringify(body)});
  assert.ok((await post('save',{id,name:id,version:1,width:W,height:H,fps:30,assets:[],clips:[],tracks:[{id:'v',name:'Empty',type:'visual'}]})).ok);
  await p.goto(c.info,{waitUntil:'networkidle0'});
  async function reopen(n){
   await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);await p.reload({waitUntil:'networkidle0'});
   await p.waitForFunction((name,n,id)=>localStorage.getItem('cutStudioLast')===id&&document.querySelector('#project-name').value===name&&document.querySelectorAll('.tl-clip').length===n,{},id===mcp.projectId?mcpDoc.name:id,n,id);
  }
  await reopen(0);
  let saved=path.join(c.store,'projects',id+'.cutstudio.json');const orig=fs.readFileSync(saved);
  const media=()=>fs.readdirSync(path.join(c.store,'media')).sort(),before=media(),dialog='.psd-import-report[open]';
  const upload=async file=>{await p.waitForSelector('#psd-visible-title-copy-button:not([disabled])');await (await p.$('#psd-visible-title-copy-input')).uploadFile(file);await p.waitForSelector(dialog);};
  const cancel=async()=>{await p.click(dialog+' .psd-report-actions button:first-child');await p.waitForSelector(dialog,{hidden:true});};
  await upload(negative);assert.equal(await p.$$eval(dialog+' button',els=>els.length),1);await cancel();
  await upload(fixture);
  assert.match(await p.$eval(dialog,e=>e.textContent),/원본 글꼴·스타일·배치는 보존하지 않습니다/);
  assert.equal(await p.$eval('#psd-title-candidate',e=>e.textContent),'CUT');
  await p.waitForFunction(()=>document.querySelector('#psd-title-preview')?.naturalWidth===1280);
  await cancel();assert.deepEqual(media(),before);
  const wrong=await fetch(c.info+'api/psd/visible-title-copy',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/octet-stream','X-PSD-Max-Layers':'2','X-PSD-Project-Width':String(W),'X-PSD-Project-Height':String(H),'X-PSD-Confirm-Loss':'1','X-PSD-Title-Digest':'0'.repeat(64)},body:bytes});
  assert.equal(wrong.status,422);assert.deepEqual(media(),before);assert.deepEqual(fs.readFileSync(saved),orig);
  await upload(fixture);await p.click(dialog+' .psd-report-actions button:last-child');await p.waitForSelector('.tl-clip[data-kind=text]');
  const save=async()=>{const ack=p.waitForResponse(r=>r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/save');await p.click('#project-save');assert.equal((await ack).status(),200);return JSON.parse(fs.readFileSync(saved));};
  let doc=await save(),raster=doc.clips.find(x=>x.kind==='image'),title=doc.clips.find(x=>x.kind==='text');
  assert.equal(title.text,'CUT');assert.equal(doc.tracks.find(t=>t.id===title.trackId).muted,true);
  const source=path.join(c.store,'media',raster.assetId+'.png');const sourceBefore=sha(fs.readFileSync(source));
  const decode=file=>cp.execFileSync(ff,['-v','error','-threads','1','-i',file,'-frames:v','1','-pix_fmt','rgba','-f','rawvideo','-'],{maxBuffer:W*H*4+65536});
  const sess=await p.createCDPSession();
  async function exportFrame(){
   const dir=fs.mkdtempSync(path.join(c.store,'title-frame-'));await sess.send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:dir});await p.click('#export-frame-png');
   for(let i=0;i<180;i++){const name=fs.readdirSync(dir).find(n=>n.endsWith('.png'));if(name)return decode(path.join(dir,name));await new Promise(r=>setTimeout(r,50));}throw Error('PNG missing');
  }
  await reopen(2);await p.waitForFunction(()=>{const v=document.querySelector('#viewer-canvas');return v.getContext('2d').getImageData(0,0,1,1).data.length===4;});
  const initial=await exportFrame();assert.deepEqual(initial,decode(source));
  // Explicitly show the new copy and keep the original raster track untouched.
  await p.$$eval('.tl-track-mute',(buttons)=>{const b=buttons.find(b=>b.getAttribute('aria-label').includes('편집 제목 사본'));if(!b)throw Error('Missing title track');b.click();});
  await p.$eval('.tl-clip[data-kind=text]',e=>e.focus());await p.keyboard.press('Enter');await p.waitForSelector('[data-clip-field=text]');
  await p.$eval('[data-clip-field=text]',e=>{e.value='NATIVE TITLE';e.dispatchEvent(new Event('input',{bubbles:true}));e.dispatchEvent(new Event('change',{bubbles:true}));});
  doc=await save();assert.equal(doc.clips.find(x=>x.kind==='text').text,'NATIVE TITLE');
  assert.equal(doc.tracks.find(t=>t.id===title.trackId).muted,false);
  await reopen(2);
  const after=await exportFrame();assert.notDeepEqual(after,decode(source));
  assert.equal(sha(fs.readFileSync(source)),sourceBefore);assert.deepEqual(fs.readFileSync(fixture),bytes);
  // Compare independently SDK-created project through the same native browser.
  const mcRaster=mcpDoc.clips.find(x=>x.kind==='image'),mcTitle=mcpDoc.clips.find(x=>x.kind==='text');
  const mcSource=path.join(c.store,'media',mcRaster.assetId+'.png'),mcSha=sha(fs.readFileSync(mcSource));
  assert.deepEqual(decode(mcSource),decode(source));
  for(const key of ['text','fontSize','fontFamily','color','x','y','start','duration'])assert.equal(mcTitle[key],title[key],key);
  assert.equal(mcpDoc.tracks.find(t=>t.id===mcTitle.trackId).muted,true);
  id=mcp.projectId;saved=path.join(c.store,'projects',id+'.cutstudio.json');await reopen(2);
  assert.deepEqual(await exportFrame(),initial);
  await p.$$eval('.tl-track-mute',buttons=>{const b=buttons.find(b=>b.getAttribute('aria-label').includes('Editable title copy'));if(!b)throw Error('Missing MCP title track');b.click();});
  await p.$eval('.tl-clip[data-kind=text]',e=>e.focus());await p.keyboard.press('Enter');await p.waitForSelector('[data-clip-field=text]');
  await p.$eval('[data-clip-field=text]',e=>{e.value='NATIVE TITLE';e.dispatchEvent(new Event('input',{bubbles:true}));e.dispatchEvent(new Event('change',{bubbles:true}));});
  const mcEdited=await save();assert.equal(mcEdited.clips.find(x=>x.kind==='text').text,'NATIVE TITLE');
  await reopen(2);assert.deepEqual(await exportFrame(),after);
  assert.equal(sha(fs.readFileSync(mcSource)),mcSha);assert.deepEqual(fs.readFileSync(fixture),bytes);
  assert.deepEqual(c.errors,[]);
  console.log('Mac native and SDK visible PSD title copies: exact initial/edited output, muted title edited after reopen, source unchanged.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});

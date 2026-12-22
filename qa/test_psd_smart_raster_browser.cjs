const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),cp=require('node:child_process'),crypto=require('node:crypto');
const {launch}=require('./test_audio_meter_browser.cjs');
const sha=b=>crypto.createHash('sha256').update(b).digest('hex');
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const folder=process.env.CUT_STUDIO_SMART_PSD_DIR;
 const original=path.join(folder,'identity.psd'),negative=path.join(folder,'unsupported.psd');
 assert.equal(sha(fs.readFileSync(original)),'f451b816bb5292564eaad9a29eb7543c3b2ad6b5dc35d1babc0a4c799502ee01');
 assert.equal(sha(fs.readFileSync(negative)),'a34abf773a64f21b59d5a854f7d394e7ac41e402d0ce546ddd86d19c764a63a2');
 const c=await launch(),p=c.page,id='smart-raster';
 try{
  const send=(route,body)=>fetch(c.info+'api/'+route,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},body:JSON.stringify(body)});
  assert.ok((await send('save',{version:1,id,name:id,width:1280,height:720,fps:24,assets:[],clips:[],tracks:[{id:'empty',name:'Empty',type:'visual'}]})).ok);
  await p.goto(c.info,{waitUntil:'networkidle0'});
  async function open(count){
   await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);await p.reload({waitUntil:'networkidle0'});
   await p.waitForFunction((id,n)=>document.querySelector('#project-name').value===id&&document.querySelectorAll('.tl-clip').length===n,{},id,count);
  }
  const save=async()=>{
   const pending=p.waitForResponse(r=>r.request().method()==='POST'&&r.url().endsWith('/api/save'));
   await p.click('#project-save');assert.equal((await pending).status(),200);
   return JSON.parse(fs.readFileSync(path.join(c.store,'projects',id+'.cutstudio.json')));
  };
  await open(0);
  const registered=()=>fs.readdirSync(path.join(c.store,'media')).sort(),initial=registered();
  const dialog='.psd-import-report[open]';
  const load=async f=>{
   await p.waitForSelector('#psd-smart-raster-button:not([disabled])');
   await (await p.$('#psd-smart-raster-input')).uploadFile(f);await p.waitForSelector(dialog);
  };
  const answer=async which=>{
   await p.$eval(dialog+' .psd-report-actions button:'+which+'-child',n=>n.focus());
   await p.keyboard.press('Enter');await p.waitForSelector(dialog,{hidden:true});
  };
  await load(negative);assert.equal(await p.$$eval(dialog+' button',a=>a.length),1);
  assert.match(await p.$eval(dialog,n=>n.textContent),/외부 링크와 변형은 지원하지/);
  await answer('first');assert.deepEqual(registered(),initial);
  await load(original);assert.match(await p.$eval(dialog,n=>n.textContent),/원본 PNG를 바이트 그대로/);
  await answer('first');assert.deepEqual(registered(),initial);
  await load(original);await answer('last');await p.waitForSelector('.tl-clip');
  let doc=await save(),clip=doc.clips[0],ref=clip.assetId;
  assert.equal(clip.linkedSource.originalId,ref);
  const originalRegistered=path.join(c.store,'media',ref+'.png');
  assert.equal(sha(fs.readFileSync(originalRegistered)),'582ae5daa72a495b9d8fcee8593d5253f62ea268c357d0816b3bd00b5065267c');
  await open(1);
  const session=await p.createCDPSession();
  async function screenshot(){
   const dir=fs.mkdtempSync(path.join(c.store,'smart-preview-'));
   await session.send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:dir});
   await p.click('#export-frame-png');
   let name;
   for(let i=0;i<130&&!name;i++){name=fs.readdirSync(dir).find(n=>n.endsWith('.png'));if(!name)await new Promise(r=>setTimeout(r,40));}
   assert.ok(name);
   return cp.execFileSync('/opt/homebrew/bin/ffmpeg',['-v','error','-threads','1','-i',path.join(dir,name),'-frames:v','1','-pix_fmt','rgba','-threads','1','-f','rawvideo','-'],
      {maxBuffer:1280*720*4+65536});
  }
  const baseline=await screenshot();
  const png=await p.evaluate(()=>{
   const canvas=document.createElement('canvas');canvas.width=canvas.height=32;
   const g=canvas.getContext('2d');g.fillStyle='#2be362';g.fillRect(0,0,32,32);return canvas.toDataURL().split(',')[1];
  });
  const uploaded=await fetch(c.info+'api/assets',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/octet-stream','X-Filename':'replacement.png'},body:Buffer.from(png,'base64')});
  assert.equal(uploaded.status,201);const replacement=(await uploaded.json()).asset;
  assert.ok((await send('save',{...doc,assets:[...doc.assets,replacement]})).ok);await open(1);
  const focus=async()=>{
   await p.$eval('.tl-clip[data-clip-id="'+clip.id+'"]',n=>n.focus());await p.keyboard.press('Enter');
   await p.waitForSelector('#source-link-picker');
  };
  await focus();await p.select('#source-link-picker',replacement.id);
  doc=await save();assert.equal(doc.clips[0].assetId,replacement.id);assert.equal(doc.clips[0].linkedSource.originalId,ref);
  await open(1);
  const changed=await screenshot();assert.notDeepEqual(changed,baseline);
  assert.deepEqual([...changed.subarray((1280*360+640)*4,(1280*360+640)*4+4)],[43,227,98,255]);
  await focus();await p.click('#source-link-reset');
  assert.equal((await save()).clips[0].assetId,ref);await open(1);assert.ok((await screenshot()).equals(baseline));
  assert.equal(sha(fs.readFileSync(originalRegistered)),'582ae5daa72a495b9d8fcee8593d5253f62ea268c357d0816b3bd00b5065267c');
  assert.deepEqual(c.errors,[]);
  console.log('Embedded smart PNG: licensed native PSD, unchanged source bytes, independent cached alpha/RGB proof, native replacement/restoration and decoded output after reopen.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});

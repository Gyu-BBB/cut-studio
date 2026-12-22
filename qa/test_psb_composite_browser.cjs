const assert=require('node:assert/strict'),path=require('node:path'),fs=require('node:fs');
const {createHash}=require('node:crypto'),{execFileSync}=require('node:child_process');
const {launch}=require('./test_audio_meter_browser.cjs');
function file(dir,name,kind,{big=false}={}){
 const w=9,h=5,header=Buffer.alloc(44);
 header.write('8BPS');header.writeUInt16BE(2,4);header.writeUInt16BE(3,12);header.writeUInt32BE(h,14);
 header.writeUInt32BE(big?8193:w,18);header.writeUInt16BE(8,22);header.writeUInt16BE(3,24);
 header.writeUInt16BE(kind,42);
 const planes=[...Array(3*h)].map((_,i)=>Buffer.alloc(w,20+55*Math.floor(i/h)+i%h));
 const rowCounts=Buffer.alloc(4*planes.length);
 const data=kind===0?planes:planes.map((p,i)=>{rowCounts.writeUInt32BE(2,i*4);return Buffer.from([257-w,p[0]]);});
 const f=path.join(dir,name+'.psb');fs.writeFileSync(f,Buffer.concat([header,...(kind?[rowCounts]:[]),...data]));return f;
}
(async()=>{
 const c=await launch(),p=c.page;
 try{
  const raw=file(c.store,'Raw',0),rle=file(c.store,'RLE',1),big=file(c.store,'Too large',0,{big:true});
  const source=[raw,rle,big].map(f=>fs.readFileSync(f));
  await p.goto(c.info,{waitUntil:'networkidle0'});await p.waitForSelector('.tl-clip');
  await p.click('#project-new');await p.select('#new-project-form [name=profile]','1280x720');
  await p.$eval('#new-project-form [name=name]',e=>e.value='PSB fixture');await p.click('#new-project-form button[type=submit]');
  await p.waitForSelector('#psd-import-button');
  const picker='#psd-import-button + input';
  assert.match(await p.$eval(picker,e=>e.accept),/\.psb/);
  const media=()=>fs.readdirSync(path.join(c.store,'media')).sort();
  const empty=media();
  const attempt=async f=>{await p.waitForSelector('#psd-import-button:not([disabled])');await (await p.$(picker)).uploadFile(f);await p.waitForSelector('.psd-import-report[open]');};
  await attempt(raw);assert.match(await p.$eval('.psd-import-report',e=>e.innerText),/원본 레이어·편집 효과는 가져오지/);
  assert.deepEqual(media(),empty);
  await p.click('.psd-report-actions button:first-child');await p.waitForSelector('.psd-import-report',{hidden:true});assert.deepEqual(media(),empty);
  await attempt(big);assert.match(await p.$eval('.psd-import-report',e=>e.innerText),/8192픽셀/);
  assert.equal(await p.$$eval('.psd-report-actions button',x=>x.length),1);
  await p.click('.psd-report-actions button');await p.waitForSelector('.psd-import-report',{hidden:true});assert.deepEqual(media(),empty);
  const external=process.env.CUT_STUDIO_PSB_FIXTURE;
  if(external){
   const save=fs.readFileSync(external), digest=createHash('sha256').update(save).digest('hex');
   assert.equal(digest,'863c51eb4d4e72214a3cbdf06a0594c485e4262d899318b1ba914d4c848382ab','Require the pinned MIT upstream 2layers.psb');
   await attempt(external);
   const dialog=await p.$eval('.psd-import-report',e=>e.innerText);
   assert.match(dialog,/101 × 55/);
   assert.match(dialog,/원본 레이어 레코드 2개 \(편집 가능한 레이어 수 아님\)/);
   assert.match(dialog,/원본 레이어·편집 효과는 가져오지/);
   assert.deepEqual(await p.$$eval('.psd-report-actions button',els=>els.map(x=>x.textContent)),['취소','합성 이미지로 가져오기']);
   assert.deepEqual(media(),empty);
   await p.click('.psd-report-actions button:first-child');
   await p.waitForSelector('.psd-import-report',{hidden:true});assert.deepEqual(media(),empty);
   await attempt(external);await p.click('.psd-report-actions button:last-child');
   await p.waitForSelector('.asset-card');
   assert.equal(await p.$$eval('.asset-card',x=>x.length),1);
   assert.equal(await p.$$eval('.tl-clip',x=>x.length),0);
   const id=await p.$eval('.asset-card',e=>e.dataset.assetId);
   const row=JSON.parse(fs.readFileSync(path.join(c.store,'media',id+'.json')));
   const imported=path.join(c.store,'media',row.filename), ref=path.join(c.store,'macos-reference.png');
   execFileSync('/usr/bin/sips',['-s','format','png',external,'--out',ref]);
   const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
   const rgb=f=>execFileSync(ff,['-v','error','-xerror','-i',f,'-frames:v','1','-pix_fmt','rgb24','-f','rawvideo','-']);
   const originalPixels=rgb(ref), importedPixels=rgb(imported);
   assert.equal(importedPixels.length,101*55*3);
   assert.deepEqual(importedPixels,originalPixels);
   assert.deepEqual(fs.readFileSync(external),save);
   console.log('Pinned upstream two-layer PSB: both records reported; explicit flatten only, all 5,555 composite pixels match macOS decoder.');
  }
  const offset=external?1:0;
  for(const [i,src] of [raw,rle].entries()){
   await attempt(src);await p.click('.psd-report-actions button:last-child');
   await p.waitForFunction(n=>document.querySelectorAll('.asset-card').length===n,{},i+1+offset);
   const card='.asset-card:nth-child('+(i+1+offset)+')';
   assert.match(await p.$eval(card+' .asset-name',e=>e.textContent),/\(PSB\)\.png$/);
   await p.waitForSelector('.psd-import-report[open]',{hidden:true});
   await p.$eval(card+' .asset-info',n=>n.focus());
   await p.keyboard.press('Enter');
   await p.waitForSelector('#source-overlay[open] #source-screen img');
   const px=await p.$eval('#source-screen img',async img=>{
    await img.decode();const c=document.createElement('canvas');c.width=img.naturalWidth;c.height=img.naturalHeight;
    const ctx=c.getContext('2d');ctx.drawImage(img,0,0);
    return [c.width,c.height,...ctx.getImageData(8,4,1,1).data,...ctx.getImageData(0,0,1,1).data];
   });
   assert.deepEqual(px,[9,5,24,79,134,255,20,75,130,255]);
   await p.$eval(i===1?'#source-add':'#source-close',n=>n.focus());
   await p.keyboard.press('Enter');
   await p.waitForSelector('#source-overlay[open]',{hidden:true});
  }
  await p.waitForSelector('.tl-clip[data-kind=image]');
  const saved=p.waitForResponse(r=>r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/save');
  await p.click('#project-save');assert.equal((await saved).status(),200);await p.waitForFunction(()=>document.querySelector('#project-status').textContent.includes('저장했어요'));
  await p.reload({waitUntil:'networkidle0'});await p.waitForSelector('.tl-clip[data-kind=image]');
  assert.equal(await p.$$eval('.asset-card',x=>x.length),2+offset);
  await p.select('#ui-language','en');assert.match(await p.$eval('#psd-import-button',e=>e.textContent),/PSD\/PSB composite/);
  [raw,rle,big].forEach((f,i)=>assert.ok(fs.readFileSync(f).equals(source[i])));
  assert.deepEqual(c.errors,[]);
  console.log('XCH-16 Chrome: PSB RAW/RLE true pixels, consent/cancel, oversized refusal, timeline save/reopen, source preservation');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1});

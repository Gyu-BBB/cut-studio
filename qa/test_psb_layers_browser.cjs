const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),cp=require('node:child_process'),crypto=require('node:crypto');
const {launch}=require('./test_audio_meter_browser.cjs');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const c=await launch(),p=c.page;
 try{
  const good=path.join(c.store,'synthetic-raw.psb'),bad=path.join(c.store,'unsupported-blend.psb');
  cp.execFileSync('python3',['-B','-c','from qa.test_psb_layers import fixture; from pathlib import Path; import sys; Path(sys.argv[1]).write_bytes(fixture(720,720,third=True)); Path(sys.argv[2]).write_bytes(fixture(720,720,blend=b"mul "))',good,bad]);
  let id='psb-editable-native';
  const init=async()=>{
   const r=await fetch(c.info+'api/save',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},
    body:JSON.stringify({version:1,id,name:id,width:720,height:720,fps:30,assets:[],clips:[],tracks:[{id:'v',name:'Empty',type:'visual'}]})});
   assert.ok(r.ok,await r.clone().text());
  };
  await init();await p.goto(c.info,{waitUntil:'networkidle0'});
  const reopen=async(n)=>{
   await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
   await p.reload({waitUntil:'networkidle0'});
   await p.waitForFunction((id,n)=>document.querySelector('#project-name').value===id&&document.querySelectorAll('.tl-clip').length===n,{},id,n);
  };
  const save=async()=>{
   const reply=p.waitForResponse(r=>r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/save');
   await p.click('#project-save');assert.ok((await reply).ok());
   return JSON.parse(fs.readFileSync(path.join(c.store,'projects',id+'.cutstudio.json'),'utf8'));
  };
  const picker='#psb-editable-layers-input',dialog='.psd-import-report[open]';
  const upload=async file=>{
   await p.waitForSelector('#psb-editable-layers-button:not([disabled])');
   await (await p.$(picker)).uploadFile(file);
   await p.waitForSelector(dialog);
  };
  const settle=async which=>{
   await p.$eval(dialog+' .psd-report-actions button:'+which+'-child',n=>n.focus());
   await p.keyboard.press('Enter');await p.waitForSelector(dialog,{hidden:true});
  };
  const files=()=>fs.readdirSync(path.join(c.store,'media')).sort();
  const actualSource=a=>path.join(c.store,'media',JSON.parse(fs.readFileSync(path.join(c.store,'media',a+'.json'))).filename);
  const decode=(file,fmt='rgba')=>cp.execFileSync(ff,['-v','error','-i',file,'-pix_fmt',fmt,'-frames:v','1','-f','rawvideo','-'],
    {maxBuffer:720*720*4+65536});
  const session=await p.createCDPSession();
  async function download(){
   const dest=fs.mkdtempSync(path.join(c.store,'psb-out-'));
   await session.send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:dest});
   await p.click('#export-frame-png');
   for(let i=0;i<130;i++){
    const file=fs.readdirSync(dest).find(x=>x.endsWith('.png'));
    if(file)return decode(path.join(dest,file));
    await new Promise(r=>setTimeout(r,50));
   }
   throw Error('No PNG download');
  }
  await reopen(0);
  const before=files();
  await upload(bad);assert.equal(await p.$$eval(dialog+' button',a=>a.length),1);await settle('first');
  assert.deepEqual(files(),before);
  const tooLarge=path.join(c.store,'outside-editable-raster-budget.psb');
  cp.execFileSync('python3',['-B','-c','from qa.test_psb_layers import fixture; from pathlib import Path; import sys; Path(sys.argv[1]).write_bytes(fixture(1500,1000,third=True))',tooLarge]);
  await upload(tooLarge);
  assert.match(await p.$eval(dialog,n=>n.textContent),/픽셀 예산을 초과/);
  assert.match(await p.$eval(dialog,n=>n.textContent),/22\.5|21\.46/);
  assert.equal(await p.$$eval(dialog+' button',els=>els.length),1);await settle('first');
  assert.deepEqual(files(),before);
  await upload(good);
  assert.match(await p.$eval(dialog,n=>n.textContent),/문서 설정·잠금은 유지하지/);
  assert.match(await p.$eval(dialog,n=>n.textContent),/레이어·합성 픽셀 추정/);
  assert.deepEqual(files(),before);await settle('first');assert.deepEqual(files(),before);
  await upload(good);await settle('last');await p.waitForFunction(()=>document.querySelectorAll('.tl-clip').length===3);
  let doc=await save();
  assert.deepEqual(doc.tracks.map(t=>t.name),['Empty','Bottom RGB','위 레이어','Blue upper']);
  assert.deepEqual(doc.clips.map(q=>q.opacity),[1,191/255,1]);
  const source=decode(actualSource(doc.clips[1].assetId));
  assert.deepEqual([...source.subarray(4*(100*720+100),4*(100*720+100)+4)],[0,255,0,128]);
  assert.equal(source[3],0);
  await reopen(3);let program=await download();
  const pix=(buf,x,y)=>[...buf.subarray(4*(y*720+x),4*(y*720+x)+4)];
  assert.deepEqual(pix(program,10,10),[255,0,0,255]);
  assert.deepEqual(pix(program,100,100),[159,96,0,255]);
  assert.deepEqual(pix(program,150,150),[79,48,128,255]);
  assert.deepEqual(pix(program,270,270),[127,0,128,255]);

  const sourceDoc=id, original=doc;
  const exportPsb=async()=>{
   const out=fs.mkdtempSync(path.join(c.store,'psb-raw-'));
   await session.send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:out});
   const reply=p.waitForResponse(r=>new URL(r.url()).pathname==='/api/psb/export-layers');
   await p.click('#psb-layered-export');
   const response=await reply;if(!response.ok())throw Error(await response.text());
   for(let i=0;i<120;i++){
    const n=fs.readdirSync(out).find(f=>f.endsWith('.psb'));
    if(n)return path.join(out,n);
    await new Promise(r=>setTimeout(r,50));
   }
   throw Error('Expected actual PSB download');
  };
  const exported=await exportPsb();
  const nativePsb=fs.readFileSync(exported);
  const flat=exported+'.png';
  cp.execFileSync('/usr/bin/sips',['-s','format','png',exported,'--out',flat]);assert.deepEqual(decode(flat),program);
  id='psb-export-roundtrip';await init();await reopen(0);
  await upload(exported);await settle('last');await p.waitForFunction(()=>document.querySelectorAll('.tl-clip').length===3);
  const roundtrip=await save();
  assert.deepEqual(roundtrip.tracks.map(x=>x.name),original.tracks.map(x=>x.name));
  assert.deepEqual(roundtrip.clips.map(x=>x.opacity),original.clips.map(x=>x.opacity));
  for(const [i,clip] of roundtrip.clips.entries()){
   assert.deepEqual(decode(actualSource(clip.assetId)),decode(actualSource(original.clips[i].assetId)));
  }
  await reopen(3);assert.deepEqual(await download(),program);assert.deepEqual(fs.readFileSync(exported),nativePsb);
  id=sourceDoc;await reopen(3);
  await p.$eval('.tl-clip[data-clip-id="'+doc.clips[2].id+'"]',n=>n.focus());await p.keyboard.press('Enter');
  await p.$eval('#inspector [data-clip-field=opacity]',n=>{n.value='0';n.dispatchEvent(new Event('input',{bubbles:true}));n.dispatchEvent(new Event('change',{bubbles:true}));});
  assert.equal((await save()).clips[2].opacity,0);
  await reopen(3);program=await download();assert.deepEqual(pix(program,150,150),[159,96,0,255]);

  const invalid={...doc,clips:doc.clips.map((r,i)=>i===0?{...r,opacity:.5}:r)};
  const refusal=await fetch(c.info+'api/psb/export-layers',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},body:JSON.stringify({project:invalid,frame:0})});
  assert.equal(refusal.status,400);
  if(process.env.CUT_STUDIO_PSB_LAYER_FIXTURE){
   const real=process.env.CUT_STUDIO_PSB_LAYER_FIXTURE;
   const sha=()=>crypto.createHash('sha256').update(fs.readFileSync(real)).digest('hex');
   assert.equal(sha(),'863c51eb4d4e72214a3cbdf06a0594c485e4262d899318b1ba914d4c848382ab');
   id='psb-editable-external';await init();await reopen(0);
   await upload(real);await settle('last');await p.waitForFunction(()=>document.querySelectorAll('.tl-clip').length===2);
   const actual=await save();assert.deepEqual(actual.tracks.map(t=>t.name),['Empty','Фон','Слой']);
   const separate=actual.clips.map(q=>decode(actualSource(q.assetId)));
   const comparison=path.join(c.store,'independent-sips.png');
   cp.execFileSync('/usr/bin/sips',['-s','format','png',real,'--out',comparison]);
   const expected=decode(comparison,'rgb24');
   const rebuilt=Buffer.alloc(3*101*55);
   for(let i=0;i<101*55;i++)for(let j=0;j<3;j++){
    const p=i*4, a=separate[1][p+3];
    rebuilt[3*i+j]=Math.round((separate[0][p+j]*(255-a)+separate[1][p+j]*a)/255);
   }
   assert.deepEqual(rebuilt,expected);
   await reopen(2);assert.ok((await download()).length>0);
   assert.equal(sha(),'863c51eb4d4e72214a3cbdf06a0594c485e4262d899318b1ba914d4c848382ab');
  }
  assert.deepEqual(c.errors,[]);
  console.log('Editable PSB: strict consent/refusal, native layers and edits survive reopen, PSB native export/sips/reimport exact, synthetic PNG and pinned actual independent sips composite.');
 }finally{await c.cleanup();}
})().catch(err=>{console.error(err);process.exitCode=1;});

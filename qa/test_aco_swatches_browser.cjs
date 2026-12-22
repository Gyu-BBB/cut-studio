const {launch}=require('./test_audio_meter_browser.cjs');
const {parseAco}=require('../static/ase-swatches.js');
const {aco,section,row}=require('./aco_swatches_check.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto'),cp=require('node:child_process');
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const c=await launch(),p=c.page;
 try{
  const f=path.join(c.store,'synthetic.aco');fs.writeFileSync(f,aco);
  const none=path.join(c.store,'unsupported-only.aco');fs.writeFileSync(none,section(2,[[row(2,0,0,0,0),'CMYK only']]));
  const bad=path.join(c.store,'inconsistent.aco');fs.writeFileSync(bad,Buffer.concat([section(1,[[row(0,0,0,0,0),'Black']]),section(2,[[row(0,65535,0,0,0),'Red']])]));
  const id='aco-native',name='Swatch test';
  const sent=await fetch(c.info+'api/save',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},
    body:JSON.stringify({version:1,id,name,width:1280,height:720,fps:30,assets:[],clips:[],tracks:[{id:'v',name:'Visual',type:'visual'}]})});
  assert.ok(sent.ok);
  const reopen=async expected=>{
   await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
   await p.reload({waitUntil:'networkidle0'});
   await p.waitForFunction((name,count)=>document.querySelector('#project-name').value===name&&document.querySelectorAll('.tl-clip').length===count,{},name,expected);
  };
  await p.goto(c.info,{waitUntil:'networkidle0'});await reopen(0);
  const requests=[];let record=true;p.on('request',r=>{if(record)requests.push(r.url());});
  const dialog='.ase-swatches-dialog[open]';
  const read=async(file,label)=>{
   if(!await p.$(dialog))await p.click('#ase-swatches');
   await p.waitForSelector(dialog);
   await (await p.$('#ase-swatches-file')).uploadFile(file);
   await p.waitForFunction(text=>document.querySelector('.ase-swatches-dialog[open]')?.innerText.includes(text),{},label);
  };
  const close=async selector=>{await p.click(selector);if(selector==='#ase-swatches-close')await p.waitForSelector(dialog,{hidden:true});};
  const store=()=>p.evaluate(()=>localStorage.getItem('cutStudioAsePaletteV1'));
  await read(f,'컬러 🌈 · #0080FF');
  assert.match(await p.$eval(dialog,e=>e.innerText),/CMYK.*제외/);assert.equal(await store(),null);
  await close('#ase-swatches-close');assert.equal(await store(),null);
  await read(f,'컬러 🌈 · #0080FF');await close('#ase-swatches-apply');
  const syn=await store();assert.ok(syn);await close('#ase-swatches-close');
  await read(none,'사용 가능한 RGB/Gray');assert.ok(await p.$eval('#ase-swatches-apply',b=>b.disabled));await close('#ase-swatches-close');
  await read(bad,'색상 섹션이 서로 다르거나');await close('#ase-swatches-close');assert.equal(await store(),syn);
  let color='#0080ff',swatch=0;
  const pinned=process.env.CUT_STUDIO_REAL_ACO;
  if(pinned){
   assert.equal(crypto.createHash('sha256').update(fs.readFileSync(pinned)).digest('hex'),'8290cf6478545f280a8af76c773598314c796339e5037c73fa5b6ca838bcd820');
   await read(pinned,'Tomorrow-Night-Eighties-Red · #F2777A');
   await close('#ase-swatches-apply');await close('#ase-swatches-close');
   const loaded=JSON.parse(await store());assert.equal(loaded.items.length,12);
   assert.equal(loaded.items[5].hex,'#f2777a');color='#f2777a';swatch=5;
  }
  if(process.env.CUT_STUDIO_HSB_ACO){
   const hsb=process.env.CUT_STUDIO_HSB_ACO,rgb=process.env.CUT_STUDIO_HSB_REFERENCE;
   const pins=[['8491aabcf2b0604315c7c53135a3637b0626368472301cfbef735bcd10710bcb',hsb],
     ['75c4770ddaa25ba372b9a32ed8e21cdb08b16951453a0d9c24f4a5f8e85feefe',rgb]];
   for(const [digest,path] of pins)assert.equal(crypto.createHash('sha256').update(fs.readFileSync(path)).digest('hex'),digest);
   const expected=parseAco(fs.readFileSync(rgb)).items.map(x=>x.hex);
   assert.equal(expected.length,14);
   await read(hsb,'#F27A2A');
   assert.match(await p.$eval(dialog,e=>e.innerText),/HSB를 고정 sRGB/);
   await close('#ase-swatches-apply');await close('#ase-swatches-close');
   assert.deepEqual(JSON.parse(await store()).items.map(x=>x.hex),expected);
   color='#f27a2a';swatch=3;
  }
  if(process.env.CUT_STUDIO_REAL_ASE){
   const pinned=process.env.CUT_STUDIO_REAL_ASE, input=fs.readFileSync(pinned);
   assert.equal(crypto.createHash('sha256').update(input).digest('hex'),'42eb41b1dc5cc2fe3280f07cf78a14dddb8ce15fc0032033aac4cbc298eaca1e');
   await read(pinned,'dc3a3a · #DC3A3A');
   assert.ok(await p.$eval('#ase-swatches-export',b=>b.hidden));
   await close('#ase-swatches-apply');
   const exportDir=fs.mkdtempSync(path.join(c.store,'ase-output-'));
   await (await p.createCDPSession()).send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:exportDir});
   const saved=await store();
   await p.click('#ase-swatches-export');
   const ase=path.join(exportDir,'cut-studio-swatches.ase');
   for(let i=0;i<150&&!fs.existsSync(ase);i++)await sleep(50);
   assert.ok(fs.existsSync(ase));
   assert.deepEqual(fs.readFileSync(ase),input);
   assert.equal(await store(),saved);
   await read(ase,'dc3a3a · #DC3A3A');
   await close('#ase-swatches-apply');await close('#ase-swatches-close');
   const applied=JSON.parse(await store());
   assert.equal(applied.groups[0].name,'Palette');assert.equal(applied.items.length,14);
   color='#dc3a3a';swatch=2;
  }
  assert.deepEqual(requests,[]);record=false;
  await p.click('#add-text');
  const select='select[data-ase-for=color]';await p.waitForSelector(select);
  await p.select(select,String(swatch));
  const save=p.waitForResponse(r=>r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/save');
  await p.click('#project-save');assert.equal((await save).status(),200);
  assert.equal(JSON.parse(fs.readFileSync(path.join(c.store,'projects',id+'.cutstudio.json'))).clips[0].color,color);
  await reopen(1);
  const downloads=fs.mkdtempSync(path.join(c.store,'aco-title-'));
  await (await p.createCDPSession()).send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:downloads});
  await p.click('#export-frame-png');
  let file;
  for(let i=0;i<100&&!file;i++){file=fs.readdirSync(downloads).find(f=>f.endsWith('.png'));if(!file)await sleep(50);}
  assert.ok(file,'Expected transparent title PNG');
  const pixels=cp.execFileSync('/opt/homebrew/bin/ffmpeg',['-v','error','-i',path.join(downloads,file),'-pix_fmt','rgba','-frames:v','1','-f','rawvideo','-'],{maxBuffer:1280*720*4+65536});
  const expected=[1,3,5].map(x=>Number.parseInt(color.slice(x,x+2),16));let known=0;
  for(let i=0;i<pixels.length;i+=4)if(pixels[i+3]===255){assert.deepEqual([...pixels.subarray(i,i+3)],expected);known++;}
  assert.ok(known>500);assert.equal(pixels[3],0);
  assert.deepEqual(c.errors,[]);
  console.log('ACO imported locally, skip notices and failed-import preservation; swatch selected, saved, reopened and exact title PNG RGB',expected,known);
 }finally{await c.cleanup();}
})().catch(error=>{console.error(error);process.exitCode=1;});

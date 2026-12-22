const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),cp=require('node:child_process'),crypto=require('node:crypto');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
(async()=>{
 const c=await launch(),p=c.page;
 try{
  const fixture=path.join(c.store,'authored.psd');
  cp.execFileSync('python3',['-B','-c',"from qa.test_psd_raster_matte import sample; import sys; open(sys.argv[1],'wb').write(sample())",fixture],{cwd:path.resolve(__dirname,'..')});
  const id='psd-mask-native';
  const saved=path.join(c.store,'projects',id+'.cutstudio.json');
  const res=await fetch(c.info+'api/save',{method:'POST',headers:{'Content-Type':'application/json','X-Cut-Studio':'local'},
    body:JSON.stringify({version:1,id,name:id,width:1280,height:720,fps:30,assets:[],tracks:[{id:'v',type:'visual',name:'Video'}],clips:[]})});
  assert.ok(res.ok,await res.clone().text()); const before=fs.readFileSync(saved);
  await p.goto(c.info,{waitUntil:'networkidle0'});
  const reopen=async()=>{
    await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
    await p.reload({waitUntil:'networkidle0'});
    await p.waitForFunction(id=>document.querySelector('#project-name').value===id,{},id);
  };
  await reopen();
  const picker='#psd-raster-matte-input', dialog='.psd-import-report[open]';
  const ask=async file=>{
   await p.waitForSelector('#psd-raster-matte-button:not([disabled])');
   await (await p.$(picker)).uploadFile(file);
   await p.waitForSelector(dialog);
  };
  const cancel=async()=>{
   await p.$eval(dialog+' .psd-report-actions button:first-child',b=>b.focus());await p.keyboard.press('Enter');
   await p.waitForSelector(dialog,{hidden:true});
  };
  const fileSet=()=>fs.readdirSync(path.join(c.store,'media')).sort();
  const initial=fileSet();
  const real=process.env.CUT_STUDIO_PSD_MASK_REAL;
  if(real){
   const digest=crypto.createHash('sha256').update(fs.readFileSync(real)).digest('hex');
   assert.equal(digest,'0fa601f84afa646472484a21556b6947f89773e9ce9fa172b96b4f37d8846963');
   await ask(real);
   assert.equal(await p.$$eval(dialog+' .psd-report-actions button',a=>a.length),1);
   assert.match(await p.$eval(dialog,n=>n.textContent),/래스터 마스크/);
   await cancel();assert.deepEqual(fileSet(),initial);
  }
  await ask(fixture);
  assert.match(await p.$eval(dialog,n=>n.textContent),/따로 가져와요/);
  assert.equal(await p.$$eval(dialog+' .psd-report-actions button',a=>a.length),2);
  assert.deepEqual(fileSet(),initial);
  await cancel();assert.deepEqual(fileSet(),initial);
  assert.deepEqual(fs.readFileSync(saved),before);
  await ask(fixture);
  await p.$eval(dialog+' .psd-report-actions button:last-child',b=>b.focus());await p.keyboard.press('Enter');
  await p.waitForFunction(()=>document.querySelectorAll('.tl-clip[data-kind=image]').length===2);
  const save=async()=>{
   const request=p.waitForResponse(r=>r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/save');
   await p.$eval('#project-save',b=>b.focus());await p.keyboard.press('Enter');
   assert.equal((await request).status(),200);
   await p.waitForFunction(()=>document.querySelector('#project-status').textContent.includes('저장했어요'));
   return JSON.parse(fs.readFileSync(saved));
  };
  let pr=await save();
  assert.equal(pr.assets.length,2);
  const target=pr.clips.find(l=>l.trackMatte), matte=pr.clips.find(l=>l.trackId===target.trackMatte.track);
  assert.equal(target.trackMatte.mode,'alpha');
  assert.equal(pr.tracks.find(t=>t.id===matte.trackId).muted,true);
  const cdp=await p.createCDPSession();
  const decode=(file)=>cp.execFileSync(ff,['-v','error','-i',file,'-pix_fmt','rgba','-frames:v','1','-f','rawvideo','-'],
    {maxBuffer:1280*720*4+65536});
  const xs=[100,530,1070],samples=buffer=>xs.map(x=>[...buffer.subarray(4*(360*1280+x),4*(360*1280+x)+4)]);
  async function exportFrame(){
   const dirs=fs.mkdtempSync(path.join(c.store,'download-'));
   await cdp.send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:dirs});
   await p.$eval('#export-frame-png',n=>n.focus());await p.keyboard.press('Enter');
   let file;
   for(let i=0;i<200&&!file;i++){
    file=fs.readdirSync(dirs).find(n=>n.endsWith('.png'));
    if(!file)await new Promise(r=>setTimeout(r,50));
   }
   assert.ok(file,'A PNG should be downloaded');
   return samples(decode(path.join(dirs,file)));
  }
  const source=id=>{const row=JSON.parse(fs.readFileSync(path.join(c.store,'media',id+'.json')));return path.join(c.store,'media',row.filename);};
  assert.deepEqual(samples(decode(source(target.assetId))),xs.map(()=>[240,40,20,192]));
  assert.deepEqual(samples(decode(source(matte.assetId))).map(p=>p[3]),[0,128,255]);
  await reopen();
  await p.waitForFunction(()=>{const g=document.querySelector('#viewer-canvas').getContext('2d');return [100,530,1070]
    .map(x=>g.getImageData(x,360,1,1).data[0]).every((r,i)=>Math.abs(r-[0,90,181][i])<=4);});
  const masked=await exportFrame();assert.deepEqual(masked.map(p=>p[3]),[0,96,192]);
  await p.$eval('.tl-clip[data-clip-id="'+target.id+'"]',n=>n.focus());await p.keyboard.press('Enter');
  await p.select('#track-matte-source','');
  pr=await save();assert.ok(!pr.clips.find(l=>l.id===target.id).trackMatte);
  assert.equal(pr.tracks.find(t=>t.id===matte.trackId).muted,true);
  const unmasked=await exportFrame();assert.deepEqual(unmasked.map(p=>p[3]),[192,192,192]);
  assert.deepEqual(c.errors,[]);
  console.log({maskedAlpha:masked.map(p=>p[3]),detachedAlpha:unmasked.map(p=>p[3]),sourceAlpha:192,filesPreserved:true});
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});

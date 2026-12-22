const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),cp=require('node:child_process');
const {launch}=require('./test_audio_meter_browser.cjs');
const qhd=process.env.CUT_STUDIO_PSB_QHD==='1';
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg', W=qhd?2560:1920,H=qhd?1440:1080;
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const c=await launch(),p=c.page;
 const rss=()=>Number(cp.execFileSync('/bin/ps',['-o','rss=','-p',String(c.serverPid)],{encoding:'utf8'}).trim());
 const initialRss=rss();
 let peakRss=initialRss;
 const timer=setInterval(()=>{try{peakRss=Math.max(peakRss,rss());}catch{}},70);
 try{
  const input=path.join(c.store,'sparse-full-hd.psb');
  const eight=qhd||process.env.CUT_STUDIO_PSB_EIGHT==='1',count=eight?8:3;
  cp.execFileSync('python3',['-B','-c','from qa.test_psb_layers import fixture; from pathlib import Path; import sys; Path(sys.argv[1]).write_bytes(fixture(int(sys.argv[3]),int(sys.argv[4]),third=True,packed=True,extra_count=int(sys.argv[2])))',input,eight?'5':'0',String(W),String(H)]);
  const post=(r,x)=>fetch(c.info+r,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},body:JSON.stringify(x)});
  const doc={id:'sparse-full-hd',name:'sparse-full-hd',version:1,width:W,height:H,fps:24,tracks:[{id:'v',name:'Empty',type:'visual'}],assets:[],clips:[]};
  assert.ok((await post('api/save',doc)).ok);
  await p.goto(c.info,{waitUntil:'networkidle0'});
  if(qhd){
   await p.click('#project-new');await p.waitForSelector('#new-overlay[open]');
   await p.$eval('#new-project-form [name=name]',n=>n.value='QHD preset proof');
   await p.select('#new-project-form [name=profile]','2560x1440');
   await p.click('#new-project-form button[type=submit]');
   await p.waitForFunction(()=>document.querySelector('#project-name').value==='QHD preset proof');
   const pending=p.waitForResponse(r=>new URL(r.url()).pathname==='/api/save'&&r.ok());
   await p.click('#project-save');const fresh=(await (await pending).json()).project;
   assert.deepEqual([fresh.width,fresh.height],[2560,1440]);
  }
  await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),doc.id);
  await p.reload({waitUntil:'networkidle0'});
  const dialog='.psd-import-report[open]';
  if(qhd){
   const huge=path.join(c.store,'qhd-over-budget.psb');
   cp.execFileSync('python3',['-B','-c','from qa.test_psb_layers import fixture; from pathlib import Path; import sys; Path(sys.argv[1]).write_bytes(fixture(2560,1440,third=True,packed=True,extra_count=4,over_budget_box=True))',huge]);
   const prior=fs.readdirSync(path.join(c.store,'media')).sort();
   await (await p.$('#psb-editable-layers-input')).uploadFile(huge);await p.waitForSelector(dialog);
   assert.match(await p.$eval(dialog,n=>n.textContent),/픽셀 예산을 초과했어요/);
   assert.match(await p.$eval(dialog,n=>n.textContent),/28\.61/);
   assert.equal(await p.$$eval(dialog+' button',bs=>bs.length),1);
   await p.click(dialog+' .psd-report-actions button');await p.waitForSelector(dialog,{hidden:true});
   await p.waitForSelector('#psb-editable-layers-button:not([disabled])');
   assert.deepEqual(fs.readdirSync(path.join(c.store,'media')).sort(),prior);
  }
  await (await p.$('#psb-editable-layers-input')).uploadFile(input);
  await p.waitForSelector(dialog);
  assert.match(await p.$eval(dialog,n=>n.textContent),/실제 픽셀 사각형/);
  assert.match(await p.$eval(dialog,n=>n.textContent),qhd?/25\.29/:eight?/14\.53/:/14\.04/);
  const before=fs.readdirSync(path.join(c.store,'media')).sort();
  await p.click(dialog+' .psd-report-actions button:first-child');await p.waitForSelector(dialog,{hidden:true});
  assert.deepEqual(fs.readdirSync(path.join(c.store,'media')).sort(),before);
  await p.waitForSelector('#psb-editable-layers-button:not([disabled])');
  await (await p.$('#psb-editable-layers-input')).uploadFile(input);await p.waitForSelector(dialog);
  await p.click(dialog+' .psd-report-actions button:last-child');
  await p.waitForFunction(n=>document.querySelectorAll('.tl-clip').length===n,{timeout:45000},count);
  const write=async()=>{
   const pending=p.waitForResponse(r=>new URL(r.url()).pathname==='/api/save'&&r.ok());
   await p.click('#project-save');return (await (await pending).json()).project;
  };
  const saved=await write();
  assert.deepEqual(saved.assets.map(a=>[a.width,a.height]),[[W,H],...Array(count-1).fill([160,160])]);
  assert.deepEqual(saved.clips.map(c=>[Math.round(c.x*W),Math.round(c.y*H),c.opacity]),[[W/2,H/2,1],[160,160,191/255],[200,200,1],
    ...Array.from({length:count-3},(_,i)=>[400+(i%3)*200,400+Math.floor(i/3)*200,(200-i*11)/255])]);
  await p.reload({waitUntil:'networkidle0'});await p.waitForFunction(n=>document.querySelectorAll('.tl-clip').length===n,{},count);
  const browserSession=await p.createCDPSession();
  async function frame(){
   const out=fs.mkdtempSync(path.join(c.store,'sparse-frames-'));
   await browserSession.send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:out});
   await p.click('#export-frame-png');
   for(let n=0;n<160;n++){
    const file=fs.readdirSync(out).find(x=>x.endsWith('.png'));
    if(file)return path.join(out,file);
    await new Promise(r=>setTimeout(r,50));
   }
   throw Error('No frame download');
  }
  const actual=await frame(), reference=path.join(c.store,'independent.png');
  cp.execFileSync('/usr/bin/sips',['-s','format','png',input,'--out',reference]);
  const decode=file=>cp.execFileSync(ff,['-v','error','-threads','1','-i',file,'-pix_fmt','rgba','-frames:v','1','-f','rawvideo','-'],
   {maxBuffer:W*H*4+65536});
  const observed=decode(actual), expected=decode(reference);
  let peak=0;
  assert.equal(observed.length,expected.length);
  for(let k=0;k<observed.length;k++)peak=Math.max(peak,Math.abs(observed[k]-expected[k]));
  assert.ok(peak<=(eight?1:0),'Actual decoded PNG vs independent PSB composite peak error '+peak);
  const incompatible=await post('api/psb/export-layers',{project:{...saved,
   clips:saved.clips.map((row,i)=>i===1?{...row,rotation:2}:row)},frame:0});
  assert.equal(incompatible.status,400);
  const psbDir=fs.mkdtempSync(path.join(c.store,'sparse-psb-'));
  await browserSession.send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:psbDir});
  const reply=p.waitForResponse(r=>new URL(r.url()).pathname==='/api/psb/export-layers');
  await p.click('#psb-layered-export');const resp=await reply;if(!resp.ok())throw Error(await resp.text());
  const exported=path.join(psbDir,'cut-studio-layers.psb');
  for(let n=0;n<150&&!fs.existsSync(exported);n++)await new Promise(r=>setTimeout(r,50));
  assert.ok(fs.existsSync(exported));
  const exportedPNG=path.join(c.store,'native-decoded.png');
  cp.execFileSync('/usr/bin/sips',['-s','format','png',exported,'--out',exportedPNG]);
  assert.ok(decode(exportedPNG).equals(expected),'Exported native PSB must match the independent source composite');
  const next={...doc,id:'sparse-new-edit',name:'sparse-new-edit'};
  assert.ok((await post('api/save',next)).ok);
  await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),next.id);await p.reload({waitUntil:'networkidle0'});
  await (await p.$('#psb-editable-layers-input')).uploadFile(exported);
  await p.waitForSelector(dialog);await p.click(dialog+' .psd-report-actions button:last-child');
  await p.waitForFunction(n=>document.querySelectorAll('.tl-clip').length===n,{timeout:45000},count);
  const copied=await write();
  assert.deepEqual(copied.tracks.map(t=>t.name),saved.tracks.map(t=>t.name));
  assert.deepEqual(copied.clips.map(k=>[k.x,k.y,k.scale,k.opacity]),saved.clips.map(k=>[k.x,k.y,k.scale,k.opacity]));
  const png=id=>path.join(c.store,'media',JSON.parse(fs.readFileSync(path.join(c.store,'media',id+'.json'))).filename);
  for(const [i,clip] of copied.clips.entries())assert.ok(decode(png(clip.assetId)).equals(decode(png(saved.clips[i].assetId))), 'Editable raster '+i);
  const topIndex=count-1;
  const top='.tl-clip[data-clip-id="'+copied.clips[topIndex].id+'"]';
  await p.$eval(top,n=>n.focus());await p.keyboard.press('Enter');
  await p.$eval('#inspector [data-clip-field=opacity]',n=>{n.value='0';n.dispatchEvent(new Event('input',{bubbles:true}));n.dispatchEvent(new Event('change',{bubbles:true}));});
  assert.equal((await write()).clips[topIndex].opacity,0);
  await p.reload({waitUntil:'networkidle0'});await p.waitForFunction(n=>document.querySelectorAll('.tl-clip').length===n,{},count);
  const changed=decode(await frame());
  const at=(b,x,y)=>[...b.subarray(4*(y*W+x),4*(y*W+x)+4)];
  assert.deepEqual(at(observed,150,150),[79,48,128,255]);
  if(eight){
   assert.deepEqual(at(changed,150,150),[79,48,128,255]);
   assert.notDeepEqual(at(observed,550,550),[255,0,0,255]);
   assert.deepEqual(at(changed,550,550),[255,0,0,255]);
  }else assert.deepEqual(at(changed,150,150),[159,96,0,255]);
  assert.deepEqual(at(changed,600,200),[255,0,0,255]);
  assert.deepEqual(c.errors,[]);
  if(qhd){
   assert.ok(peakRss<160*1024,'Isolated Python RSS exceeded the light-workload test ceiling: '+peakRss+' KiB');
   console.log('QHD isolated Python RSS sampled every 70 ms; baseline '+initialRss+' KiB, peak '+peakRss+' KiB; browser and encoder processes excluded.');
  }
  console.log((qhd?'QHD':'Full HD')+' sparse PSB: '+count+' independent layers with bounded native surfaces, independent sips PSB pixels exact; browser peak difference '+peak+', top-only opacity saved and reopened.');
 }finally{clearInterval(timer);await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});

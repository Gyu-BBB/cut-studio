const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),cp=require('node:child_process'),crypto=require('node:crypto');
const ff='/opt/homebrew/bin/ffmpeg';
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const c=await launch(),p=c.page;
 try{
  const source=path.join(c.store,'invert.psd'),png=path.join(c.store,'reference.png'),id='psd-invert';
  cp.execFileSync('python3',['-B','-c','from qa.test_psd_invert import fixture; from pathlib import Path; import sys; Path(sys.argv[1]).write_bytes(fixture())',source]);
  cp.execFileSync('/usr/bin/sips',['-s','format','png',source,'--out',png]);
  const decoded=file=>cp.execFileSync(ff,['-v','error','-threads','1','-i',file,'-frames:v','1','-pix_fmt','rgba','-threads','1','-f','rawvideo','-'],{maxBuffer:1280*720*4+65536});
  const independent=decoded(png), pixel=b=>[...b.subarray(4*(1280*350+600),4*(1280*350+600)+4)];
  assert.deepEqual(pixel(independent),[235,180,135,255]);
  const json=body=>({method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},body:JSON.stringify(body)});
  assert.ok((await fetch(c.info+'api/save',json({version:1,id,name:id,width:1280,height:720,fps:24,assets:[],clips:[],tracks:[{id:'base',name:'Empty',type:'visual'}]}))).ok);
  const file=path.join(c.store,'projects',id+'.cutstudio.json');
  const registered=()=>fs.readdirSync(path.join(c.store,'media')).sort();
  const save=async()=>{
    const pending=p.waitForResponse(r=>r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/save');
    await p.click('#project-save');assert.equal((await pending).status(),200);return JSON.parse(fs.readFileSync(file));
  };
  const open=async n=>{
    await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
    await p.reload({waitUntil:'networkidle0'});
    await p.waitForFunction((id,n)=>document.querySelector('#project-name').value===id&&document.querySelectorAll('.tl-clip').length===n,{},id,n);
  };
  await p.goto(c.info,{waitUntil:'networkidle0'});await open(0);
  const dialog='.psd-import-report[open]';
  const load=async f=>{
    await p.waitForSelector('#psd-invert-button:not([disabled])');
    await (await p.$('#psd-invert-input')).uploadFile(f);
    await p.waitForSelector(dialog);
  };
  const answer=async which=>{
    await p.$eval(dialog+' .psd-report-actions button:'+which+'-child',n=>n.focus());await p.keyboard.press('Enter');
    await p.waitForSelector(dialog,{hidden:true});
  };
  const before=registered();
  if(process.env.CUT_STUDIO_INVERT_MASK_PSD){
    const negative=process.env.CUT_STUDIO_INVERT_MASK_PSD;
    assert.equal(crypto.createHash('sha256').update(fs.readFileSync(negative)).digest('hex'),'6a48998f4d0c970b973eab4d465997f8fe7183f1d757013089a3144c124152a4');
    await load(negative);assert.equal(await p.$$eval(dialog+' button',a=>a.length),1);await answer('first');
    assert.deepEqual(registered(),before);
  }
  await load(source);assert.match(await p.$eval(dialog,d=>d.textContent),/각각 편집/);await answer('first');assert.deepEqual(registered(),before);
  await load(source);await answer('last');await p.waitForSelector('.tl-clip');
  const doc=await save();
  assert.equal(doc.trackAdjustment.operation,'invert');
  assert.deepEqual(doc.tracks.map(r=>r.name),['Empty','Editable base','리버스 Invert']);
  assert.deepEqual(pixel(decoded(path.join(c.store,'media',doc.clips[0].assetId+'.png'))),[20,75,120,255]);
  const expect=rgba=>p.waitForFunction(values=>[...document.querySelector('#viewer-canvas').getContext('2d').getImageData(600,350,1,1).data].every((v,i)=>v===values[i]),{},rgba);
  await open(1);await expect([235,180,135,255]);
  const session=await p.createCDPSession();
  const dir=fs.mkdtempSync(path.join(c.store,'png-'));
  await session.send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:dir});
  await p.click('#export-frame-png');
  let out;
  for(let i=0;i<100&&!out;i++){out=fs.readdirSync(dir).find(f=>f.endsWith('.png'));if(!out)await new Promise(r=>setTimeout(r,50));}
  assert.ok(out);assert.ok(decoded(path.join(dir,out)).equals(independent));
  await p.click('#adjustment-open');assert.match(await p.$eval('#adjustment-heading',n=>n.textContent),/PSD 색 반전/);
  await p.click('#adjustment-enabled');await p.click('#adjustment-apply');await expect([20,75,120,255]);
  assert.equal((await save()).trackAdjustment.enabled,false);await open(1);await expect([20,75,120,255]);
  assert.ok((await fetch(c.info+'api/save',json({...doc,clips:[{...doc.clips[0],duration:.25}]}))).ok);
  await open(1);await p.click('#project-export');await p.waitForSelector('#export-link:not([hidden])',{timeout:30000});
  const movie=path.join(c.store,'exports',await p.$eval('#export-link',e=>e.download));
  assert.ok(pixel(decoded(movie)).every((v,i)=>Math.abs(v-[235,180,135,255][i])<=5));
  assert.deepEqual(c.errors,[]);
  console.log('PSD Invert: independent composite byte-exact, original raster retained, editable toggle and reopen verified; consent and masked refusal unchanged.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});

const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),cp=require('node:child_process'),crypto=require('node:crypto');
const {launch}=require('./test_audio_meter_browser.cjs');
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const outer=process.env.CUT_STUDIO_ADOBE_MOGRT_COLOR;
 const raw=cp.execFileSync('/usr/bin/unzip',['-p',outer,'Miami Moon Intro.mogrt'],{maxBuffer:16*1024**2});
 assert.equal(crypto.createHash('sha256').update(raw).digest('hex'),'1f399106d1d2e4b7c0c62e2949879b2cec80cfa7dd46b3b759412b0d830d98e8');
 const c=await launch(),p=c.page,id='title-color-native';
 try{
  const file=path.join(c.store,'verified.mogrt');fs.writeFileSync(file,raw);
  const response=await fetch(c.info+'api/save',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},
    body:JSON.stringify({version:1,id,name:id,width:1280,height:720,fps:30,assets:[],clips:[],tracks:[{id:'v',name:'Title',type:'visual'}]})});assert.ok(response.ok);
  await p.goto(c.info,{waitUntil:'networkidle0'});
  const reopen=async count=>{
   await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);await p.reload({waitUntil:'networkidle0'});
   await p.waitForFunction((id,n)=>document.querySelector('#project-name').value===id&&document.querySelectorAll('.tl-clip').length===n,{},id,count);
  };
  await reopen(0);
  const files=()=>['projects','media','exports'].map(sub=>fs.readdirSync(path.join(c.store,sub)).sort());
  const before=files(), requests=[];
  p.on('request',r=>requests.push(r.url()));
  await p.click('#mogrt-open');
  const ack=p.waitForResponse(r=>r.url().endsWith('/api/exchange/mogrt/inspect'));
  await (await p.$('#mogrt-file')).uploadFile(file);
  const inspected=await ack;assert.equal(inspected.status(),200);
  const direct=await fetch(c.info+'api/exchange/mogrt/inspect',{method:'POST',headers:{
   'Content-Type':'application/octet-stream','X-Cut-Studio':'local'},body:raw});
  const data=await direct.json();assert.equal(data.apiVersion,'1.7');
  assert.deepEqual(data.controls.find(c=>c.kind==='declared-color'),{label:'Title Color',type:4,kind:'declared-color',
    rgba:[.8999233841896057,.7114605903625488,.8027287125587463,1],swatch:'#e5b5cd'});
  await p.waitForSelector('#mogrt-title-swatch');
  assert.equal(await p.$eval('#mogrt-title-swatch',e=>e.value),'');
  assert.match(await p.$eval('#mogrt-report',n=>n.textContent),/Title Color선언 색 #e5b5cd/);
  assert.match(await p.$eval('#mogrt-report',n=>n.textContent),/Replace Media미지원 타입 10/);
  assert.equal(await p.$$('.tl-clip').then(n=>n.length),0);
  assert.deepEqual(files(),before);
  assert.ok(requests.every(u=>u===c.info+'api/exchange/mogrt/inspect'));
  await p.select('#mogrt-title-swatch','0');
  await p.$eval('[data-mogrt-plain-title]',n=>n.focus());await p.keyboard.press('Enter');
  await p.waitForSelector('.tl-clip[data-kind=text]');
  const save=async()=>{
   const pending=p.waitForResponse(r=>r.request().method()==='POST'&&r.url().endsWith('/api/save'));
   await p.click('#project-save');assert.equal((await pending).status(),200);
   return JSON.parse(fs.readFileSync(path.join(c.store,'projects',id+'.cutstudio.json')));
  };
  const doc=await save();assert.equal(doc.clips[0].text,'MIAMI MOON');assert.equal(doc.clips[0].color,'#e5b5cd');
  assert.equal(doc.assets.length,0);
  await reopen(1);await p.$eval('.tl-clip[data-kind=text]',n=>n.focus());await p.keyboard.press('Enter');
  assert.equal(await p.$eval('[data-clip-field=color]',e=>e.value),'#e5b5cd');
  await p.$eval('[data-clip-field=text]',e=>{e.value='Editable color title';e.dispatchEvent(new Event('input',{bubbles:true}));e.dispatchEvent(new Event('change',{bubbles:true}));});
  assert.equal((await save()).clips[0].color,'#e5b5cd');
  await reopen(1);
  const download=path.join(c.store,'color-title');fs.mkdirSync(download);
  await (await p.createCDPSession()).send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:download});
  await p.click('#export-frame-png');
  let name;
  for(let i=0;i<100&&!name;i++){name=fs.readdirSync(download).find(n=>n.endsWith('.png'));if(!name)await new Promise(r=>setTimeout(r,50));}
  assert.ok(name);
  const pixels=cp.execFileSync('/opt/homebrew/bin/ffmpeg',['-v','error','-threads','1','-i',path.join(download,name),'-frames:v','1','-pix_fmt','rgba','-threads','1','-f','rawvideo','-'],{maxBuffer:1280*720*4+65536});
  let opaque=0;
  for(let i=0;i<pixels.length;i+=4)
   if(pixels[i+3]===255){
    assert.deepEqual([...pixels.subarray(i,i+4)],[229,181,205,255]);opaque++;
   }
  assert.ok(opaque>500);
  assert.deepEqual(c.errors,[]);
  console.log('Official Adobe API 1.7 manifest RGBA, manual opaque title swatch, exact decoded native PNG and save/reopen; package contents never rendered.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});

const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const {launch}=require('./test_audio_meter_browser.cjs');
const ff='/opt/homebrew/bin/ffmpeg';
const wait=()=>new Promise(r=>setTimeout(r,100));
(async()=>{
 const c=await launch(),p=c.page;
 try{
  await p.goto(c.info,{waitUntil:'networkidle0'});
  const route=await p.$eval('#nested-workbench-open',a=>a.href);
  const files=()=>fs.readdirSync(path.join(c.store,'projects')).filter(x=>x.endsWith('.json')).sort();
  const originals=files().map(x=>fs.readFileSync(path.join(c.store,'projects',x)));
  await p.goto(route,{waitUntil:'networkidle0'});
  const colors=[[211,36,58],[30,93,207]];
  const pngs=[];
  for(const [i,rgb] of colors.entries()){
    const png=path.join(c.store,'owned'+i+'.png');
    const packed=await p.evaluate(r=>{
      const c=document.createElement('canvas');c.width=320;c.height=180;
      const g=c.getContext('2d');g.fillStyle='rgb('+r.join(',')+')';g.fillRect(0,0,320,180);
      return c.toDataURL().split(',')[1];
    },rgb);
    fs.writeFileSync(png,Buffer.from(packed,'base64'));pngs.push(png);
  }
  const upload=async(id,file)=>{await (await p.$('#'+id)).uploadFile(file);};
  const rev=()=>p.$eval('#revision',x=>x.textContent);
  const changed=async old=>p.waitForFunction(rev=>document.querySelector('#revision').textContent!==rev&&!document.querySelector('#export').disabled,{},old);
  const field=async(selector,v)=>p.$eval(selector,(el,v)=>{el.value=v;el.dispatchEvent(new Event('input',{bubbles:true}));},v);
  await upload('new',pngs[0]);await changed('');
  assert.equal(await p.$eval('html',d=>d.lang),'ko');
  await p.select('#language','en');assert.equal(await p.$eval('h1',x=>x.textContent),'Nested Editor (Experimental)');
  await p.select('#language','ko');
  const cdp=await p.createCDPSession();
  await cdp.send('Page.setDownloadBehavior',{behavior:'allow',downloadPath:c.store});
  async function save(){
    const name='nested-'+(await rev()).split(' ')[1]+'.json',dest=path.join(c.store,name);
    await p.click('#save');
    for(let i=0;i<100&&!fs.existsSync(dest);i++)await wait();
    assert.ok(fs.existsSync(dest));return dest;
  }
  async function preview(frame,rgb){
    await field('#frame',frame);
    await p.waitForFunction((frame,rgb)=>{
      const c=document.querySelector('#preview');
      return c.dataset.frame===String(frame)&&rgb.every((v,i)=>c.getContext('2d').getImageData(640,360,1,1).data[i]===v);
    },{timeout:5000},frame,rgb);
  }
  const previous=await save();const originalDoc=fs.readFileSync(previous);
  await preview(0,colors[0]);await preview(43,colors[0]);await preview(34,[0,0,0]);
  const initialRev=await rev();
  await field('[data-item="instance-1"] [data-key="startFrame"]',5);
  assert.equal(await p.$eval('#export',x=>x.disabled),true);
  await p.click('#apply');await changed(initialRev);
  await preview(0,[0,0,0]);await preview(5,colors[0]);await preview(43,colors[0]);
  await p.select('#node','child');
  const nextRev=await rev();
  await upload('add',pngs[1]);
  await p.waitForFunction(()=>document.querySelector('[data-key="assetId"]').options.length===2);
  const secondId=await p.$eval('[data-key="assetId"]',s=>s.options[1].value);
  await p.select('[data-key="assetId"]',secondId);
  await p.click('#apply');await changed(nextRev);
  await preview(5,colors[1]);await preview(43,colors[1]);
  const filename=await save(),stored=JSON.parse(fs.readFileSync(filename));
  assert.deepEqual(stored.graph.nodes.find(n=>n.id==='parent').items.map(i=>i.startFrame),[5,42]);
  await p.reload({waitUntil:'networkidle0'});await upload('open',filename);await changed('');
  await preview(0,[0,0,0]);await preview(5,colors[1]);await preview(34,colors[1]);await preview(35,[0,0,0]);await preview(71,colors[1]);
  await preview(65,colors[1]);await p.click('#play');
  await p.waitForFunction(()=>document.querySelector('#preview').dataset.frame==='71'&&document.querySelector('#play').textContent==='상위 재생');
  const stable=await rev();
  await p.select('#node','child');await field('#duration',29);await p.click('#apply');
  await p.waitForFunction(()=>document.querySelector('#status').textContent.includes('범위'));
  assert.equal(await rev(),stable);assert.equal(await p.$eval('#save',x=>x.disabled),true);
  await field('#duration',30);await p.click('#apply');
  await p.waitForFunction(()=>!document.querySelector('#export').disabled);
  await p.click('#export');
  await p.waitForFunction(()=>!document.querySelector('#output').hidden,{timeout:55000});
  const out=await p.$eval('#output',a=>decodeURIComponent(new URL(a.href).pathname.split('/').pop()));
  const raw=execFileSync(ff,['-v','error','-i',path.join(c.store,'exports',out),'-vf','crop=2:2:640:360,format=rgb24','-f','rawvideo','-']);
  assert.equal(raw.length,72*12);
  for(const [f,rgb] of [[0,[0,0,0]],[4,[0,0,0]],[5,colors[1]],[34,colors[1]],[35,[0,0,0]],[42,colors[1]],[71,colors[1]]])
    assert.ok(rgb.every((v,i)=>Math.abs(raw[12*f+i]-v)<=5),JSON.stringify([f,[...raw.subarray(12*f,12*f+3)],rgb]));
  const hdr={'X-Cut-Studio':'local','Content-Type':'application/json'};
  const post=(route,obj)=>fetch(c.info+route,{method:'POST',headers:hdr,body:JSON.stringify(obj)});
  const stale=await post('api/nested-edit',{recipe:stored,expectedRevision:'older',node:stored.graph.nodes[0],assetIds:stored.assetIds});
  assert.equal(stale.status,400);assert.match((await stale.json()).error,/바뀌/);
  const wav=path.join(c.store,'short-audio.wav');
  execFileSync(ff,['-v','error','-f','lavfi','-i','sine=frequency=440:sample_rate=48000','-t','0.1',wav]);
  const ar=await fetch(c.info+'api/assets',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/octet-stream','X-Filename':'short-audio.wav'},body:fs.readFileSync(wav)});
  assert.equal(ar.status,201);const {asset:audio}=await ar.json();
  const assetsBefore=fs.readdirSync(path.join(c.store,'media')).sort();
  const copy=stored.graph.nodes.find(n=>n.id==='child');
  const candidate={...copy,items:copy.items.map(i=>({...i,assetId:audio.id}))};
  const projection=await post('api/nested-preview',stored);assert.equal(projection.status,200);
  const audioRejected=await post('api/nested-edit',{recipe:stored,expectedRevision:(await projection.json()).graphRevision,node:candidate,assetIds:[...stored.assetIds,audio.id]});
  assert.equal(audioRejected.status,400);assert.match((await audioRejected.json()).error,/오디오/);
  assert.deepEqual(fs.readdirSync(path.join(c.store,'media')).sort(),assetsBefore);
  assert.deepEqual(fs.readFileSync(previous),originalDoc);
  assert.deepEqual(files().map(x=>fs.readFileSync(path.join(c.store,'projects',x))),originals);
  assert.deepEqual(c.errors,[]);
  console.log('Nested workbench Mac Chrome: browser save/reopen, independent parent position, shared child edit, exact gap and final frame, stale and bad bounds refusal; H.264 ±5.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});

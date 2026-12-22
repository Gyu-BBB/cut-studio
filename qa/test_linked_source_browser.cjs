const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const {launch}=require('./test_audio_meter_browser.cjs');
(async()=>{
 const c=await launch(),p=c.page,headers={'X-Cut-Studio':'local','Content-Type':'application/json'};
 try{
  await p.goto(c.info,{waitUntil:'networkidle0'});
  const assets=[],bytes=[];
  for(const [i,color] of ['#c85064','#1291d5','#553311'].entries()){
    const png=await p.evaluate(({color,i})=>{const a=document.createElement('canvas');a.width=i<2?320:160;a.height=180;
      const g=a.getContext('2d');g.fillStyle=color;g.fillRect(0,0,a.width,a.height);return a.toDataURL().split(',')[1];},{color,i});
    bytes.push(Buffer.from(png,'base64'));
    const res=await fetch(c.info+'api/assets',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/octet-stream','X-Filename':'linked-'+i+'.png'},body:bytes[i]});
    assert.equal(res.status,201);assets.push((await res.json()).asset);
  }
  const project={version:1,id:'linked-fixture',name:'Linked fixture',width:1280,height:720,fps:30,
    tracks:[{id:'v1',name:'Visual',type:'visual'}],assets,clips:[{id:'still',trackId:'v1',assetId:assets[0].id,kind:'image',start:0,duration:2,
      x:.56,opacity:.9,effects:[{id:'one',type:'posterize',enabled:true,levels:3},{id:'two',type:'photoGray',enabled:true}]}]};
  const first=await fetch(c.info+'api/save',{method:'POST',headers,body:JSON.stringify(project)});assert.ok(first.ok,await first.clone().text());
  await p.click('#project-open');await p.waitForSelector('#project-list button');
  await p.$$eval('#project-list button',rows=>rows.find(x=>x.textContent.includes('Linked fixture')).click());
  const selector='.tl-clip[data-clip-id="still"]';
  await p.waitForSelector(selector);await p.click(selector);await p.click('#source-link-enable');
  assert.deepEqual(await p.$$eval('#source-link-picker option',rows=>rows.map(r=>r.value)),assets.slice(0,2).map(a=>a.id));
  const center=()=>p.$eval('#viewer-canvas',n=>[...n.getContext('2d').getImageData(640,360,1,1).data]);
  const near=async target=>p.waitForFunction(value=>{
    const out=document.querySelector('#viewer-canvas').getContext('2d').getImageData(640,360,1,1).data;
    return [0,1,2].every(i=>Math.abs(out[i]-value)<=2);
  },{timeout:6000},target);
  await near(139);
  await p.select('#source-link-picker',assets[1].id);await near(99);
  const before=await center();
  await p.click('[data-fx-type="photoGray"] [data-fx-action="up"]');await near(115);
  const after=await center();assert.ok(after[0]-before[0]>=12);
  const saved=async()=>{
    const response=p.waitForResponse(r=>r.url().endsWith('/api/save')&&r.request().method()==='POST');
    await p.click('#project-save');assert.ok((await response).ok());
    await p.waitForFunction(()=>!document.querySelector('#project-save').disabled);
    return JSON.parse(fs.readFileSync(path.join(c.store,'projects','linked-fixture.cutstudio.json')));
  };
  const persisted=await saved(),clip=persisted.clips[0];
  assert.deepEqual(clip.linkedSource,{version:1,originalId:assets[0].id});assert.equal(clip.assetId,assets[1].id);
  assert.deepEqual(clip.effects.map(f=>f.type),['photoGray','posterize']);assert.equal(clip.x,.56);assert.equal(clip.opacity,.9);
  await p.reload({waitUntil:'networkidle0'});await p.waitForSelector(selector);await p.click(selector);await near(115);
  assert.equal(await p.$eval('#source-link-picker',p=>p.value),assets[1].id);
  await p.click('#source-link-reset');
  await p.waitForFunction(w=>document.querySelector('#source-link-picker').value===w,{timeout:5000},assets[0].id);
  const originalAgain=(await saved()).clips[0];assert.equal(originalAgain.assetId,assets[0].id);assert.deepEqual(originalAgain.effects,clip.effects);
  await p.select('#source-link-picker',assets[1].id);await near(115);
  const folder=path.join(c.store,'link-png');fs.mkdirSync(folder);
  await (await p.createCDPSession()).send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:folder});
  await p.click('#export-frame-png');let output;
  for(let i=0;i<100&&!output;i++){output=fs.readdirSync(folder).find(a=>a.endsWith('.png'));if(!output)await new Promise(r=>setTimeout(r,100));}
  assert.ok(output);
  const rgba=execFileSync('/opt/homebrew/bin/ffmpeg',['-v','error','-i',path.join(folder,output),'-pix_fmt','rgba','-frames:v','1','-f','rawvideo','-'],{maxBuffer:1280*720*4+65536});
  const decoded=[...rgba.subarray((360*1280+640)*4,(360*1280+640)*4+4)];
  assert.ok(decoded.slice(0,3).every(v=>Math.abs(v-128)<=2),JSON.stringify(decoded));assert.ok(decoded[3]>=228&&decoded[3]<=231);
  const make=await fetch(c.info+'api/package/export',{method:'POST',headers,body:JSON.stringify(persisted)});assert.ok(make.ok,await make.clone().text());
  const imp=await fetch(c.info+'api/package/import',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/zip'},body:await make.arrayBuffer()});
  assert.ok(imp.ok,await imp.clone().text());const revived=(await imp.json()).project.clips[0];
  assert.notEqual(revived.linkedSource.originalId,clip.linkedSource.originalId);assert.notEqual(revived.assetId,clip.assetId);
  assert.deepEqual(revived.effects,clip.effects);assert.deepEqual(fs.readFileSync(path.join(c.store,'media',revived.linkedSource.originalId+'.png')),bytes[0]);
  for(let i=0;i<2;i++)assert.deepEqual(fs.readFileSync(path.join(c.store,'media',assets[i].id+'.png')),bytes[i]);
  assert.deepEqual(c.errors,[]);console.log('GFX-15 linked source and ordered stack: Mac Chrome replacement / restore, native reload, PNG and portable ZIP.',{before,after,decoded});
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1});

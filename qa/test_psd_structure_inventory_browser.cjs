const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {createHash}=require('node:crypto');
const {launch}=require('./test_audio_meter_browser.cjs');
const cases=[
 {file:'text.psd',sha:'eb40ec54a5f270913463bcc847be65672ce6fff0d0d56288725f58e299e00f1c',scope:'partial',text:1,smartObject:0,rasterMask:0,vectorMask:0,labels:['문자 레이어: 1']},
 {file:'masks.psd',sha:'52e1273b413ac43eab48581e8c1da0bd9c1d4e44eb8dce78be15325aefadb0d3',scope:'partial',text:0,smartObject:0,rasterMask:1,vectorMask:1,labels:['Layers with raster masks: 1','Layers with vector masks: 1'],english:true},
 {file:'smart.psd',sha:'f451b816bb5292564eaad9a29eb7543c3b2ad6b5dc35d1babc0a4c799502ee01',scope:'primary_checked',text:0,smartObject:1,rasterMask:0,vectorMask:0,labels:['스마트 오브젝트 레이어: 1']}
];
(async()=>{
 const external=process.env.CUT_STUDIO_PSD_STRUCTURE_FIXTURES;
 if(!external)throw new Error('Set CUT_STUDIO_PSD_STRUCTURE_FIXTURES to the three pinned PSD fixtures in PSD-STRUCTURE-INVENTORY.md.');
 const c=await launch(),p=c.page;
 try{
  await p.goto(c.info,{waitUntil:'networkidle0'});
  const inventory=()=>Object.fromEntries(['projects','media','exports'].map(dir=>[
    dir,fs.readdirSync(path.join(c.store,dir)).sort().map(name=>{
      const file=path.join(c.store,dir,name);
      return [name,fs.statSync(file).size,fs.statSync(file).mtimeMs];
    })]));
  const before=inventory();
  for(const row of cases){
   const input=path.join(external,row.file),bytes=fs.readFileSync(input);
   assert.equal(createHash('sha256').update(bytes).digest('hex'),row.sha);
   const reply=await fetch(c.info+'api/psd/layers',{method:'POST',headers:{'X-Cut-Studio':'local',
       'X-Filename':row.file,'Content-Type':'application/octet-stream'},body:bytes});
   assert.ok(!reply.ok);
   const {report}=await reply.json();
   const {scope,text,smartObject,rasterMask,vectorMask}=row;
   assert.deepEqual(report.structureInventory,{scope,layersChecked:row.file==='smart.psd'?1:2,
       counts:{text,smartObject,rasterMask,vectorMask}});
   await p.select('#ui-language',row.english?'en':'ko');
   await (await p.$('#psd-layers-input')).uploadFile(input);
   await p.waitForSelector('.psd-import-report[open] .psd-structure-inventory');
   assert.deepEqual(await p.$$eval('.psd-structure-inventory li',el=>el.map(x=>x.textContent)),row.labels);
   const body=await p.$eval('.psd-import-report[open]',el=>el.textContent);
   assert.match(body,row.english?/not editable imports/:/편집 가져오기 미지원/);
   if(scope==='partial')assert.match(body,row.english?/Only part/:/일부 구조만/);
   assert.ok(!(await p.$$eval('.psd-report-actions button',el=>el.map(b=>b.textContent))).some(
       t=>t.includes('import layers')||t.includes('레이어 가져오기')));
   await p.click('.psd-report-actions button:first-child');
   await p.waitForFunction(()=>!document.querySelector('.psd-import-report[open]')&&!document.querySelector('#psd-layers-button').disabled);
   assert.deepEqual(inventory(),before);
   assert.deepEqual(fs.readFileSync(input),bytes);
  }
  const copied=path.join(c.store,'licensed-smart-copy.psd');fs.copyFileSync(path.join(external,'smart.psd'),copied);
  const assetCount=await p.$$eval('.asset-card',x=>x.length);
  await (await p.$('#psd-layers-input')).uploadFile(copied);
  await p.waitForSelector('.psd-import-report[open]');
  await p.click('.psd-report-actions button:last-child');
  await p.waitForFunction(length=>document.querySelectorAll('.asset-card').length===length+1,{},assetCount);
  assert.equal(fs.readdirSync(path.join(c.store,'media')).filter(f=>f.endsWith('.png')).length,
     before.media.filter(r=>r[0].endsWith('.png')).length+1);
  assert.deepEqual(c.errors,[]);
  console.log('PSD structure inventory: pinned text, mixed masks and smart object recognized; Cancel inert; confirmed single composite only.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});

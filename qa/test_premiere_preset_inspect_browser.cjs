const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');const crypto=require('node:crypto');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
const fixture=`<?xml version="1.0" encoding="UTF-8"?>
<PremiereData Version="3">
 <Tree ObjectRef="1"/>
 <Tree ObjectID="1" ClassID="177f2841-dd5b-43bd-9d9a-79e231bd47dd" Version="1"><RootBin ObjectRef="2"/></Tree>
 <BinTreeItem ObjectID="2" ClassID="5e0f46fa-384f-4c09-bc53-0b8e2b7005b5" Version="4">
  <TreeItemBase><Name>Root</Name></TreeItemBase><Items><Item Index="0" ObjectRef="3"/></Items>
 </BinTreeItem>
 <TreeItem ObjectID="3" ClassID="025f59ac-1f29-42c0-9897-ada1059bd547" Version="3">
  <TreeItemBase><Name>Synthetic clip effect</Name><Data ObjectRef="4"/></TreeItemBase>
 </TreeItem>
 <FilterPresetItem ObjectID="4" ClassID="e56c9ba0-91cb-4f21-9174-c1b52448c6c9" Version="2">
  <FilterPresets><FilterPreset Index="0" ObjectRef="5"/></FilterPresets>
 </FilterPresetItem>
 <FilterPreset ObjectID="5" ClassID="ee52a7d2-069e-47f7-aa30-e3e3286b65a3" Version="3">
  <Component ObjectRef="6"/><FilterMatchName>AE.ADBE Motion</FilterMatchName><Type>2</Type><AnchorInPoint>0</AnchorInPoint>
  <AnchorOutPoint>254016000000</AnchorOutPoint>
 </FilterPreset>
 <VideoFilterComponent ObjectID="6" ClassID="d10da199-beea-4dd1-b941-ed3a78766d50" Version="7">
  <MatchName>AE.ADBE Motion</MatchName><PremiereFilterPrivateData>PRIVATE_OPAQUE</PremiereFilterPrivateData>
  <Component><Params><Param Index="0" ObjectRef="7"/></Params><DisplayName>Motion</DisplayName><Bypass>false</Bypass></Component>
 </VideoFilterComponent>
 <VideoComponentParam Version="9" ObjectID="7">
  <Name>Rotation</Name><UnitsString>°</UnitsString><CurrentValue>30.</CurrentValue><IsTimeVarying>true</IsTimeVarying>
  <Keyframes>0,0.,5,0,0,1,0,1;254016000000,30.,5,0,0,1,0,1;</Keyframes>
 </VideoComponentParam>
 <Unused ObjectID="8"><Label>IGNORED_LABEL</Label></Unused>
</PremiereData>`;
(async()=>{
 const c=await launch(),p=c.page;
 try{
  async function post(route,d,filename){
   const r=await fetch(c.info+route,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':filename?'application/octet-stream':'application/json',
   ...(filename?{'X-Filename':filename}:{})},body:filename?d:JSON.stringify(d)});
   assert.ok(r.ok,await r.clone().text());return r.json();
  }
  const img=path.join(c.store,'clip.png');
  execFileSync(ff,['-v','error','-f','lavfi','-i','color=green:s=64x64','-frames:v','1','-threads','1',img]);
  const {asset}=await post('api/assets',fs.readFileSync(img),'clip.png');
  const id='prfpset-fixture',doc={version:1,id,name:id,width:720,height:720,fps:30,tracks:[{id:'v',name:'Visual',type:'visual'}],
    assets:[asset],clips:[{id:'clip',kind:'image',assetId:asset.id,trackId:'v',start:0,duration:1}]};
  await post('api/save',doc);
  const file=path.join(c.store,'projects',id+'.cutstudio.json'),before=fs.readFileSync(file);
  await p.goto(c.info,{waitUntil:'networkidle0'});
  await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
  await p.reload({waitUntil:'networkidle0'});
  await p.waitForSelector('.tl-clip');
  const reqs=[];p.on('request',r=>reqs.push(r.url()));
  const examples=[
    ['valid',fixture],
    ['dtd',fixture.replace('<PremiereData','<!DOCTYPE PremiereData><PremiereData')],
    ['pi',fixture.replace('<PremiereData','<?preview disabled?><PremiereData')],
    ['dangling',fixture.replace('Param Index="0" ObjectRef="7"','Param Index="0" ObjectRef="99"')],
    ['nonnumeric',fixture.replace('Param Index="0" ObjectRef="7"','Param Index="0" ObjectRef="not-an-object-id"')],
    ['wrong-class',fixture.replace('d10da199-beea-4dd1-b941-ed3a78766d50','unknown')],
    ['duplicate',fixture.replace('Unused ObjectID="8"','Unused ObjectID="7"')],
    ['cycle',fixture.replace('Item Index="0" ObjectRef="3"','Item Index="0" ObjectRef="2"')],
    ['truncated',fixture.slice(0,-8)],
    ['oversize',' '.repeat(540000)],
  ];
  const paths=Object.fromEntries(examples.map(([name,data])=>{
    const f=path.join(c.store,name+'.prfpset');fs.writeFileSync(f,data);return [name,f];
  }));
  await p.click('#prfpset-open');
  const upload=f=>p.$('#prfpset-file').then(n=>n.uploadFile(f));
  const status=s=>p.waitForFunction(s=>document.querySelector('#prfpset-status').textContent.includes(s),{timeout:8000},s);
  const read=f=>p.evaluate(t=>window.CutStudioPremierePreset.parse(t),fs.readFileSync(f,'utf8'));
  await upload(paths.valid);await status('프리셋 1개');
  const info=await read(paths.valid),effect=info.presets[0].effects[0];
  assert.equal(effect.matchName,'AE.ADBE Motion');assert.equal(effect.timingCode,2);assert.equal(effect.anchorOut.seconds,1);
  assert.equal(effect.hasOpaqueData,true);assert.equal(effect.parameters[0].units,'°');
  assert.deepEqual(effect.parameters[0].keyframes,[{ticks:'0',seconds:0,value:0},{ticks:'254016000000',seconds:1,value:30}]);
  const html=await p.$eval('#prfpset-report',n=>n.textContent);
  assert.doesNotMatch(html,/PRIVATE_OPAQUE|IGNORED_LABEL/);
  assert.equal(await p.$$('#prfpset-dialog button').then(n=>n.length),1);
  for(const name of ['dtd','pi','dangling','nonnumeric','wrong-class','duplicate','cycle','truncated','oversize']){
    await upload(paths[name]);await status(name==='oversize'?'한도':'지원하지 않는');
    assert.equal(await p.$('#prfpset-report details'),null);
  }
  const verifyHash=(f,expected)=>assert.equal(crypto.createHash('sha256').update(fs.readFileSync(f)).digest('hex'),expected);
  if(process.env.CUT_STUDIO_ADOBE_PRFPSET){
   const f=process.env.CUT_STUDIO_ADOBE_PRFPSET;
   verifyHash(f,'12d6bac5a56f081e2eafc0661ad58887d20c8483b623dd1dd755d71fa275d8f4');
   await upload(f);await status('프리셋 1개');
   const {presets:[a]}=await read(f);
   assert.equal(a.effects[0].matchName,'AE.ADBE Spherize');
   assert.deepEqual(a.effects[0].parameters.map(x=>[x.name,x.value,x.animated]),[['Radius',0,false],['Center of Sphere',[0,0],false]]);
  }
  if(process.env.CUT_STUDIO_ROTATION_PRFPSET){
   const f=process.env.CUT_STUDIO_ROTATION_PRFPSET;
   verifyHash(f,'32912484d5c5e531f0801feeb7a42b1516239adcfe3ab9392e3664ad7922395f');
   await upload(f);await status('프리셋 8개');
   const pack=await read(f);assert.equal(pack.presets.length,8);
   const rotation=pack.presets.flatMap(x=>x.effects).flatMap(x=>x.parameters||[])
     .find(x=>x.name==='Rotation'&&x.keyframes?.[0]?.ticks==='13370365008000');
   assert.deepEqual(rotation?.keyframes.map(k=>[k.ticks,k.value]),[['13370365008000',90],['13432346496426',0]]);
  }
  assert.deepEqual(reqs,[]);assert.deepEqual(fs.readFileSync(file),before);
  assert.deepEqual(c.errors,[]);
  console.log('Read-only Premiere presets: versioned in-file refs, scalar ticks/value and unit, no dispatch, XML malformed/unsafe rejection and exact project bytes'+
    (process.env.CUT_STUDIO_ADOBE_PRFPSET?' / independent Adobe sample':'')+
    (process.env.CUT_STUDIO_ROTATION_PRFPSET?' / independent animated sample':''));
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});

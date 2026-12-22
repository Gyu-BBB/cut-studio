// Mac: node qa/test_named_effect_presets_browser.cjs
const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',w=1280,h=720;
const fixture={type:'highlightGlow',enabled:true,glowThreshold:62,glowRadius:14,glowStrength:100};
(async()=>{
 const c=await launch(),p=c.page;
 let allowConfirm=true;
 p.removeAllListeners('dialog');p.on('dialog',d=>allowConfirm?d.accept():d.dismiss());
 try{
  const img=path.join(c.store,'fixture.png');
  execFileSync(ff,['-v','error','-f','lavfi','-i','color=c=0x202020:size=1280x720,drawbox=x=600:y=300:w=48:h=100:color=0xf0f0f0:t=fill','-frames:v','1','-threads','1',img]);
  const request=async(route,body,file)=>{
   const r=await fetch(c.info+route,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':file?'application/octet-stream':'application/json',...(file?{'X-Filename':file}:{})},body:file?body:JSON.stringify(body)});
   assert.ok(r.ok,await r.clone().text());return r.json();
  };
  const docs=[];
  for(const [id,fx] of [['named-source',[fixture]],['named-target',[]]]){
   const {asset}=await request('api/assets',fs.readFileSync(img),id+'.png');
   const doc={version:1,id,name:id,width:w,height:h,fps:30,tracks:[{id:'v',name:'Visual',type:'visual'}],assets:[asset],clips:[{id:'clip',kind:'image',trackId:'v',assetId:asset.id,start:0,duration:id==='named-source'?.4:.5,effects:fx}]};
   await request('api/save',doc);docs.push(doc);
  }
  await p.goto(c.info,{waitUntil:'networkidle0'});
  const read=(x,y)=>p.evaluate(([x,y])=>[...document.querySelector('#viewer-canvas').getContext('2d').getImageData(x,y,1,1).data],[x,y]);
  async function load(doc){
   await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),doc.id);
   await p.reload({waitUntil:'networkidle0'});
   await p.waitForFunction(name=>document.querySelector('#project-name').value===name&&document.querySelector('.tl-clip'),{},doc.name);
   await p.$eval('.tl-clip',n=>n.focus());await p.keyboard.press('Enter');
   await p.waitForSelector('#preset-library');
   await p.waitForFunction(()=>document.querySelector('#viewer-canvas').getContext('2d').getImageData(630,340,1,1).data[0]>190);
  }
  const glowAt=async n=>p.waitForFunction(n=>document.querySelector('#viewer-canvas').getContext('2d').getImageData(653,340,1,1).data[0]>n,{},n);
  async function exported(){
   const link=await p.$eval('#export-link',el=>el.getAttribute('href'));
   await p.click('#project-export');
   await p.waitForFunction(old=>{const e=document.querySelector('#export-link');return e&&!e.hidden&&e.getAttribute('href')!==old;},{timeout:35000},link);
   const file=path.join(c.store,'exports',await p.$eval('#export-link',n=>n.download));
   return execFileSync(ff,['-v','error','-i',file,'-frames:v','1','-pix_fmt','rgb24','-f','rawvideo','-'],{maxBuffer:w*h*4});
  }
  const waitNotice=async s=>p.waitForFunction(s=>document.querySelector('#project-status').textContent.includes(s),{timeout:8000},s);
  async function selectPreset(name){
   await p.waitForFunction(name=>[...document.querySelector('#preset-library').options].some(e=>e.value===name),{},name);
   await p.select('#preset-library',name);
  }
  const name='현장 글로우';
  await load(docs[0]);await glowAt(50);
  const sourcePixel=await read(653,340);
  const sourceBytes=await exported();
  const presetFile=path.join(c.store,'fixture.cutpreset.json');
  if(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY==='1'){
   await p.evaluate(()=>{window.testPresetBlob=null;const original=URL.createObjectURL;
     URL.createObjectURL=function(blob){window.testPresetBlob=blob;return original.call(this,blob);};});
   await p.click('#preset-export');
   await p.waitForFunction(()=>window.testPresetBlob instanceof Blob);
   const exportedPreset=await p.evaluate(()=>window.testPresetBlob?.text());
   assert.ok(exportedPreset);fs.writeFileSync(presetFile,exportedPreset);
  }
  await p.type('#preset-title',name);await p.click('#preset-save-named');await selectPreset(name);
  assert.deepEqual(await p.$$eval('#preset-library option',xs=>xs.map(o=>o.value)),['',name]);
  await p.click('#preset-save-named');await waitNotice('같은 이름');
  await load(docs[1]);assert.equal(await p.$('[data-fx-type=highlightGlow]'),null);
  const targetBase=await read(653,340);assert.ok(sourcePixel[0]-targetBase[0]>15,{sourcePixel,targetBase});
  if(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY==='1'){
   await (await p.$('#preset-file')).uploadFile(presetFile);
   await glowAt(50);
   assert.deepEqual(await read(653,340),sourcePixel);
   assert.deepEqual(await exported(),sourceBytes);
   await load(docs[1]);assert.deepEqual(await read(653,340),targetBase);
  }
  await selectPreset(name);allowConfirm=false;await p.click('#preset-load-named');
  await p.waitForFunction(()=>!document.querySelector('#preset-load-named').disabled);
  assert.deepEqual(await read(653,340),targetBase);
  allowConfirm=true;await p.click('#preset-load-named');await glowAt(50);
  assert.deepEqual(await read(653,340),sourcePixel);
  await p.click('#project-save');await waitNotice('저장했어요');
  const saved=JSON.parse(fs.readFileSync(path.join(c.store,'projects','named-target.cutstudio.json')));
  assert.deepEqual(saved.clips[0].effects,[fixture]);assert.equal(saved.clips[0].duration,.5);
  assert.equal(saved.clips[0].assetId,docs[1].assets[0].id);
  assert.deepEqual(await exported(),sourceBytes);
  await load(docs[1]);await glowAt(50);
  const bad='무효 프리셋';
  await p.evaluate(bad=>{
   const key='cut-studio-visual-preset-library-v1',presets=JSON.parse(localStorage.getItem(key));
   const malformed=JSON.parse(JSON.stringify(presets[0]));malformed.name=bad;malformed.settings.effects[0].unexpected='invalid';presets.push(malformed);
   localStorage.setItem(key,JSON.stringify(presets));
  },bad);
  await load(docs[1]);await selectPreset(bad);await p.click('#preset-load-named');await waitNotice('지원하지 않는 항목');
  assert.deepEqual(await read(653,340),sourcePixel);
  await selectPreset(name);await p.click('#preset-remove-named');await waitNotice('지웠어요');
  assert.deepEqual(await p.$$eval('#preset-library option',xs=>xs.map(o=>o.value)),['',bad]);
  assert.deepEqual(await read(653,340),sourcePixel);
  await p.select('#ui-language','en');
  assert.equal(await p.$eval('#preset-save-named',e=>e.textContent),'Save to library');
  assert.deepEqual(c.errors,[]);
  console.log('FX-04: named preset persisted across two projects, identical preview and MP4 pixels, validation before mutation, duplicate/delete guards, and English labels');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});

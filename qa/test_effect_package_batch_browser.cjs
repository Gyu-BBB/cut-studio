const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
(async()=>{
 const c=await launch(),p=c.page;
 try {
  const visual=fs.readFileSync(path.resolve(__dirname,'../examples/soft-mono.cutfx.json'),'utf8');
  const audio=fs.readFileSync(path.resolve(__dirname,'../examples/voice-presence.cutfx.json'),'utf8');
  const revision=JSON.stringify({...JSON.parse(visual),name:'Soft Monochrome Revision',
    controls:[{id:'levels',label:'Poster Levels',type:'integer',min:2,max:32,default:8}],
    filters:[{type:'posterize',settings:{levels:{control:'levels'}}}]});
  const missing=JSON.stringify({...JSON.parse(visual),id:'example.unavailable',
    filters:[{type:'futureNativeBlur',settings:{x:{control:'softness'}}}]});
  const third=JSON.stringify({...JSON.parse(visual),id:'example.candidate'});
  const registry=path.join(c.store,'effect-packages-v1.json');
  async function post(route,data,file){
   const r=await fetch(c.info+route,{method:'POST',headers:{'X-Cut-Studio':'local',
    'Content-Type':file?'application/octet-stream':'application/json',...(file?{'X-Filename':file}:{})},
    body:file?data:JSON.stringify(data)});
   assert.ok(r.ok,await r.clone().text());return r.json();
  }
  const base=await post('api/effect-packages',{action:'install',manifest:visual});
  const img=path.join(c.store,'fixture.png');
  execFileSync(ff,['-v','error','-f','lavfi','-i','color=c=red:size=16x16','-frames:v','1','-threads','1',img]);
  const {asset}=await post('api/assets',fs.readFileSync(img),'fixture.png');
  const id='pkg-batch',file=path.join(c.store,'projects',id+'.cutstudio.json');
  await post('api/save',{version:1,id,name:id,width:1280,height:720,fps:30,
    tracks:[{id:'v',name:'Visual',type:'visual'}],assets:[asset],
    clips:[{id:'base',kind:'image',trackId:'v',assetId:asset.id,start:0,duration:.4,
      effects:[{type:'photoGray',enabled:true}]}]});
  const projectOriginal=fs.readFileSync(file), registryOriginal=fs.readFileSync(registry);
  await p.goto(c.info,{waitUntil:'networkidle0'});
  async function page(){
   await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
   await p.reload({waitUntil:'networkidle0'});
   await p.waitForFunction(id=>document.querySelector('#project-name').value===id&&document.querySelector('.tl-clip'),{},id);
   await p.$eval('.tl-clip',n=>n.focus());await p.keyboard.press('Enter');
   await p.click('#effect-packages summary');
  }
  const fixtures={};
  for(const [name,body] of Object.entries({revision,missing,audio,broken:'{',third,duplicate:third,tooBig:' '.repeat(25000),same:visual})){
   fixtures[name]=path.join(c.store,name+'.json');fs.writeFileSync(fixtures[name],body);
  }
  let cancel=true,dialogs=0;
  p.removeAllListeners('dialog');p.on('dialog',d=>{dialogs++;void (cancel?d.dismiss():d.accept());});
  const status=s=>p.waitForFunction(s=>document.querySelector('#project-status').textContent.includes(s),{timeout:8000},s);
  const rows=async names=>{
   await (await p.$('#fxpkg-batch-files')).uploadFile(...names.map(x=>fixtures[x]));
   await p.waitForFunction(n=>document.querySelectorAll('#fxpkg-batch-report li').length===n&&!document.querySelector('#fxpkg-batch-open').disabled,{},names.length);
   return p.$$eval('#fxpkg-batch-report li',els=>els.map(e=>e.dataset.action));
  };
  const selectAll=async()=>{for(const box of await p.$$('#fxpkg-batch-report input[type=checkbox]'))await box.click();};
  await page();
  assert.deepEqual(await rows(['same','third','duplicate','tooBig']),['unchanged','collision','collision','invalid']);
  assert.equal(await p.$$('#fxpkg-batch-report input[type=checkbox]').then(a=>a.length),0);
  assert.deepEqual(fs.readFileSync(registry),registryOriginal);
  assert.deepEqual(await rows(['revision','broken','missing','audio']),['update','invalid','missing','install']);
  assert.match(await p.$eval('#fxpkg-batch-report [data-action=update]',e=>e.textContent),/photoGray, gaussianBlur → posterize/);
  const rejected=await p.$eval('#fxpkg-batch-report [data-action=missing]',e=>[e.textContent,!!e.querySelector('input')]);
  assert.match(rejected[0],/현재 앱에 없는 내장 효과 \(visual-clip\): futureNativeBlur/);
  assert.equal(rejected[1],false);
  await selectAll();
  await p.click('#fxpkg-batch-commit');await p.waitForFunction(()=>!document.querySelector('#fxpkg-batch-open').disabled);
  assert.equal(dialogs,1);assert.deepEqual(fs.readFileSync(registry),registryOriginal);
  await post('api/effect-packages',{action:'set-enabled',id:base.item.id,revision:base.item.revision,enabled:true});
  const stale=fs.readFileSync(registry);
  cancel=false;await p.click('#fxpkg-batch-commit');await status('변경 없이 중단');
  assert.deepEqual(fs.readFileSync(registry),stale);
  assert.deepEqual(await rows(['revision','broken','missing','audio']),['update','invalid','missing','install']);
  await selectAll();await p.click('#fxpkg-batch-commit');await status('설치 / 업데이트: 1 / 1');
  const after=(await post('api/effect-packages',{action:'list'})).items;
  assert.deepEqual(after.map(x=>[x.name,x.contract,x.enabled]),[['Soft Monochrome Revision','visual-clip',false],['Voice Presence','audio-clip',false]]);
  await page();await p.waitForFunction(()=>document.querySelector('#fxpkg-select option[value="example.soft-mono"]')?.textContent.includes('Revision'));
  assert.deepEqual(fs.readFileSync(file),projectOriginal);
  await p.select('#fxpkg-select','example.soft-mono');await p.click('#fxpkg-enable');
  await p.waitForFunction(()=>!document.querySelector('#fxpkg-apply').disabled);
  await p.click('#fxpkg-apply');await status('내장 효과를 추가');
  assert.deepEqual(fs.readFileSync(file),projectOriginal);
  const saved=p.waitForResponse(r=>r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/save');
  await p.click('#project-save');assert.equal((await saved).status(),200);
  const clip=JSON.parse(fs.readFileSync(file)).clips[0];
  assert.deepEqual(clip.effects,[{type:'photoGray',enabled:true},{type:'posterize',enabled:true,levels:8}]);
  assert.deepEqual(c.errors,[]);
  console.log('Missing built-in diagnosis, before-after filter list, stale atomic rollback, selected update + install, and explicit apply + save');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});

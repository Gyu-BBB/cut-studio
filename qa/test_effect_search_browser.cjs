// Mac: node qa/test_effect_search_browser.cjs
const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',w=1280,h=720;
(async()=>{
 const c=await launch(),p=c.page;
 try{
  const img=path.join(c.store,'fx-search.png'),id='fx-search-project';
  execFileSync(ff,['-v','error','-f','lavfi','-i','color=0x202020:size=1280x720,drawbox=x=600:y=300:w=48:h=100:color=0xf0f0f0:t=fill','-frames:v','1','-threads','1',img]);
  const request=async(route,body,file)=>{
   const r=await fetch(c.info+route,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':file?'application/octet-stream':'application/json',...(file?{'X-Filename':file}:{})},body:file?body:JSON.stringify(body)});
   assert.ok(r.ok,await r.clone().text());return r.json();
  };
  const {asset}=await request('api/assets',fs.readFileSync(img),'fx-search.png');
  const doc={version:1,id,name:id,width:w,height:h,fps:30,tracks:[{id:'v',name:'Visual',type:'visual'}],assets:[asset],clips:[
   {id:'chosen',kind:'image',trackId:'v',assetId:asset.id,start:0,duration:.5},
   {id:'untouched',kind:'image',trackId:'v',assetId:asset.id,start:.5,duration:.5}
  ]};
  await request('api/save',doc);
  async function open(){
   await p.waitForFunction(id=>document.querySelector('#project-name').value===id&&document.querySelector('.tl-clip[data-clip-id=chosen]'),{},id);
   await p.$eval('.tl-clip[data-clip-id=chosen]',n=>n.focus());await p.keyboard.press('Enter');
   await p.waitForSelector('#fx-search');
  }
  await p.goto(c.info,{waitUntil:'networkidle0'});
  await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
  await p.reload({waitUntil:'networkidle0'});await open();
  const options=()=>p.$$eval('#fx-type option',nodes=>nodes.map(n=>n.value));
  const filter=async query=>p.$eval('#fx-search',(n,q)=>{n.value=q;n.dispatchEvent(new Event('input',{bubbles:true}));},query);
  assert.ok((await options()).length>=9);
  await filter('하이라이트 글로우');assert.deepEqual(await options(),['highlightGlow']);
  await filter('Highlight GLOW');assert.deepEqual(await options(),['highlightGlow']);
  await filter('bloom');assert.deepEqual(await options(),['highlightGlow']);
  await p.click('#fx-favorite');assert.equal(await p.$eval('#fx-favorite',n=>n.getAttribute('aria-pressed')),'true');
  await filter('녹색 배경');assert.deepEqual(await options(),['chromaKey']);
  await filter('green-screen');assert.deepEqual(await options(),['chromaKey']);
  await filter('아무 효과 없음');assert.equal(await p.$eval('#fx-add',n=>n.disabled),true);
  assert.equal(await p.$eval('#fx-favorite',n=>n.disabled),true);
  await filter('');await p.click('#fx-favorites-only');assert.deepEqual(await options(),['highlightGlow']);
  assert.equal(await p.$('[data-fx-type=highlightGlow]'),null,'search and favorites must not apply effects');
  await p.reload({waitUntil:'networkidle0'});await open();
  await p.click('#fx-favorites-only');assert.deepEqual(await options(),['highlightGlow']);
  const base=async()=>p.$eval('#viewer-canvas',n=>n.getContext('2d').getImageData(653,340,1,1).data[0]);
  await p.waitForFunction(()=>document.querySelector('#viewer-canvas').getContext('2d').getImageData(630,340,1,1).data[0]>190);
  const before=await base();
  await p.click('#fx-add');await p.waitForSelector('[data-fx-type=highlightGlow]');
  await p.waitForFunction(before=>document.querySelector('#viewer-canvas').getContext('2d').getImageData(653,340,1,1).data[0]>before+7,{},before);
  const [save]=await Promise.all([p.waitForResponse(r=>new URL(r.url()).pathname==='/api/save'&&r.request().method()==='POST'),p.click('#project-save')]);
  assert.ok(save.ok());
  const saved=path.join(c.store,'projects',id+'.cutstudio.json');
  const savedDoc=JSON.parse(fs.readFileSync(saved,'utf8'));
  assert.equal(savedDoc.clips.find(x=>x.id==='chosen').effects[0].type,'highlightGlow');
  assert.equal((savedDoc.clips.find(x=>x.id==='untouched').effects||[]).length,0);
  await p.select('#ui-language','en');
  await p.waitForFunction(()=>document.querySelector('#fx-search')?.previousElementSibling.textContent==='Search effects');
  await filter('광선');assert.deepEqual(await options(),['highlightGlow']);
  assert.equal(await p.$eval('#fx-type option',n=>n.textContent),'Highlight glow');
  await p.click('#fx-favorite');await p.click('#fx-favorites-only');
  assert.equal(await p.$eval('#fx-type',n=>n.disabled),true);
  assert.equal(await p.$eval('#fx-search-status',n=>n.textContent),'No matching effects.');
  assert.equal((await p.$$('[data-fx-type=highlightGlow]')).length,1,'favorite removal must not remove applied effect');
  assert.deepEqual(c.errors,[]);
  console.log('PASS Mac Chrome bilingual effect names and aliases, no-result guard, favorites reload/removal, actual preview effect, chosen clip only and project save');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});

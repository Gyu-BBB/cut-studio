// Mac Chrome: node qa/test_command_search_browser.cjs
const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',id='command-search-test';
(async()=>{
 const c=await launch(),p=c.page;
 try{
  const img=path.join(c.store,'palette-source.png');
  execFileSync(ff,['-v','error','-f','lavfi','-i','color=0x202020:size=1280x720,drawbox=x=600:y=300:w=48:h=100:color=0xf0f0f0:t=fill','-frames:v','1','-threads','1',img]);
  const post=async(route,body,file)=>{
   const r=await fetch(c.info+route,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':file?'application/octet-stream':'application/json',...(file?{'X-Filename':file}:{})},body:file?body:JSON.stringify(body)});
   assert.ok(r.ok,await r.clone().text());return r.json();
  };
  const {asset}=await post('api/assets',fs.readFileSync(img),'palette-source.png');
  await post('api/save',{version:1,id,name:id,width:1280,height:720,fps:30,tracks:[{id:'v',name:'Visual',type:'visual'}],assets:[asset],clips:[]});
  await p.goto(c.info,{waitUntil:'networkidle0'});await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
  await p.reload({waitUntil:'networkidle0'});await p.waitForFunction(id=>document.querySelector('#project-name').value===id,{},id);
  const shortcut=async()=>{
   await p.keyboard.down('Control');
   await p.keyboard.down('Shift');
   await p.keyboard.press('P');
   await p.keyboard.up('Shift');
   await p.keyboard.up('Control');
   await p.waitForFunction(()=>document.querySelector('#command-search-dialog').open&&document.activeElement.id==='command-search-input');
  };
  const closeCheck=()=>p.waitForFunction(()=>!document.querySelector('#command-search-dialog').open);
  async function search(query,id){
   await p.keyboard.type(query);
   await p.waitForFunction(id=>document.querySelector('#command-search-list button')?.dataset.commandId===id,{},id);
   assert.equal((await p.$$eval('#command-search-list button',items=>items.length)),1);
  }
  async function run(query,cmd,arrow=false){
   await shortcut();await search(query,cmd);
   if(arrow){
    await p.keyboard.press('ArrowDown');
    assert.equal(await p.evaluate(()=>document.activeElement.dataset.commandId),cmd);
    assert.equal(await p.evaluate(()=>getComputedStyle(document.activeElement).outlineWidth),'2px');
   }
   await p.keyboard.press('Enter');await closeCheck();
  }
  await p.$eval('#command-search-open',b=>b.focus());
  await p.keyboard.press('Enter');await p.waitForFunction(()=>document.activeElement.id==='command-search-input');
  await p.keyboard.type('no-such-command');
  assert.equal(await p.$eval('#command-search-status',n=>n.textContent),'일치하는 명령이 없어요.');
  await p.keyboard.press('Enter');assert.equal(await p.$eval('#command-search-dialog',n=>n.open),true);
  await p.keyboard.press('Escape');await closeCheck();
  await p.waitForFunction(()=>document.activeElement.id==='command-search-open');
  await run('select media palette', 'source:'+asset.id, true);
  await p.waitForFunction(()=>document.querySelector('#source-overlay').open);
  assert.equal(await p.$eval('#source-name',n=>n.textContent),'palette-source.png');
  await p.keyboard.press('Escape');await p.waitForFunction(()=>!document.querySelector('#source-overlay').open);
  await run('add media palette', 'asset:'+asset.id, true);
  await p.waitForSelector('.tl-clip');
  await p.waitForFunction(()=>document.querySelector('#viewer-canvas').getContext('2d').getImageData(630,340,1,1).data[0]>190);
  const read=()=>p.$eval('#viewer-canvas',n=>n.getContext('2d').getImageData(653,340,1,1).data[0]);
  const before=await read();
  await run('bloom', 'effect:highlightGlow');
  await p.waitForSelector('[data-fx-type=highlightGlow]');
  await p.waitForFunction(before=>document.querySelector('#viewer-canvas').getContext('2d').getImageData(653,340,1,1).data[0]>before+7,{},before);
  await shortcut();await search('save project','control:project-save');
  const [save]=await Promise.all([p.waitForResponse(r=>new URL(r.url()).pathname==='/api/save'&&r.request().method()==='POST'),p.keyboard.press('Enter')]);assert.ok(save.ok());
  const saved=JSON.parse(fs.readFileSync(path.join(c.store,'projects',id+'.cutstudio.json'),'utf8'));
  assert.equal(saved.clips.length,1);assert.equal(saved.clips[0].effects[0].type,'highlightGlow');
  await p.select('#ui-language','en');await shortcut();
  assert.equal(await p.$eval('#command-search-heading',n=>n.textContent),'Command search');
  await p.keyboard.press('Escape');await closeCheck();
  assert.deepEqual(c.errors,[]);
  console.log('PASS Mac Chrome keyboard-only command open/search/select media/add/apply effect/save and Escape focus return; bilingual labels and no-result guard');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});

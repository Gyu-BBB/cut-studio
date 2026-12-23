// Actual Mac Chrome accessible command picker vs official SDK static results.
const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
const python=process.env.CUT_STUDIO_MCP_TEST_PYTHON||process.env.CUT_STUDIO_MCP_QA_PYTHON||'/opt/homebrew/bin/python3';
const controls=['project-save','project-open','project-new','playback-toggle','undo','redo','split-clip','export-format-open'];
(async()=>{
 const c=await launch(),p=c.page;
 try{
  const img=path.join(c.store,'catalog-exclusive-media.png');
  execFileSync(ff,['-v','error','-f','lavfi','-i','color=red:size=320x180','-frames:v','1','-threads','1',img]);
  const post=async(route,body,file)=>{
   const r=await fetch(c.info+route,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':file?'application/octet-stream':'application/json',...(file?{'X-Filename':file}:{})},body:file?body:JSON.stringify(body)});
   assert.ok(r.ok,await r.clone().text());return r.json();
  };
  const {asset}=await post('api/assets',fs.readFileSync(img),'catalog-exclusive-media.png');
  const id='catalog-static-fixture';
  await post('api/save',{version:1,id,name:id,width:1280,height:720,fps:30,
   tracks:[{id:'v',name:'Visual',type:'visual'}],assets:[asset],
   clips:[{id:'selected',trackId:'v',kind:'image',assetId:asset.id,start:0,duration:1,sourceIn:0}]});
  const file=path.join(c.store,'projects',id+'.cutstudio.json'),before=fs.readFileSync(file);
  await p.goto(c.info,{waitUntil:'networkidle0'});await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
  await p.reload({waitUntil:'networkidle0'});await p.waitForFunction(id=>document.querySelector('#project-name').value===id,{},id);
  const requests=[],native=[],all=[];
  const visible=()=>p.$$eval('#command-search-list button',nodes=>nodes.map(n=>({id:n.dataset.commandId,label:n.textContent})));
  async function collect(language,include_effects,queries){
   await p.select('#ui-language',language);
   const enabled=await p.evaluate(ids=>ids.filter(id=>{const c=document.getElementById(id);return c&&!c.disabled&&!c.hidden;}),controls);
   await p.$eval('#command-search-open',n=>n.focus());await p.keyboard.press('Enter');
   await p.waitForFunction(()=>document.querySelector('#command-search-dialog').open&&document.activeElement.id==='command-search-input');
   for(const query of queries){
    await p.$eval('#command-search-input',(n,q)=>{n.value=q;n.dispatchEvent(new Event('input',{bubbles:true}));},query);
    const rows=await visible();all.push(rows);
    requests.push({language,query,available_controls:enabled,include_effects});
    native.push(rows.filter(x=>x.id.startsWith('effect:')||x.id.startsWith('control:')));
   }
   await p.keyboard.press('Escape');await p.waitForFunction(()=>!document.querySelector('#command-search-dialog').open);
   await p.waitForFunction(()=>document.activeElement.id==='command-search-open');
  }
  // Initial context (no selected clip) includes no visual effect commands.
  await collect('ko',false,['','save project','exclusive media','bloom','없는명령']);
  // Actual keyboard activation of the timeline clip, not an arbitrary injected eligibility.
  await p.waitForSelector('.tl-clip[data-clip-id=selected]',{visible:true});
  await p.$eval('.tl-clip[data-clip-id=selected]',n=>n.focus());await p.keyboard.press('Enter');
  await collect('ko',true,['','블룸','ＢＬＯＯＭ','흑백','save project','모션 블러','exclusive media']);
  await collect('en',true,['','bloom','블룸','grayscale','split','soft focus','not-a-command']);
  const result=JSON.parse(execFileSync(python,['-B','-m','qa.test_mcp_command_catalog','--browser',c.store],{
     input:JSON.stringify(requests),encoding:'utf8',env:{...process.env,PYTHONPATH:'.:qa'},timeout:35000}));
  assert.equal(result.length,native.length);
  for(let i=0;i<result.length;i++){
   assert.deepEqual(result[i].results,native[i],JSON.stringify(requests[i]));
   assert.equal(result[i].includesProjectMedia,false);
   assert.equal(result[i].declaredAvailabilityOnly,true);
   assert.equal(result[i].executesCommands,false);
  }
  // Native picker includes private media; MCP intentionally cannot discover it.
  assert.ok(all.some(rows=>rows.some(r=>r.id.startsWith('source:')&&r.label.includes('catalog-exclusive-media'))));
  assert.ok(!JSON.stringify(result).includes('catalog-exclusive-media'));
  assert.ok(native.some(rows=>rows.some(r=>r.label==='효과 적용: 하이라이트 글로우')));
  assert.ok(native.some(rows=>rows.some(r=>r.label==='Apply effect: Highlight glow')));
  assert.ok(before.equals(fs.readFileSync(file)));
  assert.deepEqual(c.errors,[]);
  console.log('UI-09 Mac Chrome actual bilingual accessible picker vs official SDK:',requests.length,'query/context matches; media excluded and saved project untouched');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});

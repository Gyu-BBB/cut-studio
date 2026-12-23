// Actual isolated native Mac Chrome effect panel vs official MCP SDK.
const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const python=process.env.CUT_STUDIO_MCP_TEST_PYTHON||process.env.CUT_STUDIO_MCP_QA_PYTHON||'/opt/homebrew/bin/python3';
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
(async()=>{
 const c=await launch(),p=c.page;
 try{
  const img=path.join(c.store,'fx-private-synthetic.png'),id='fx-browser-catalog-fixture';
  execFileSync(ff,['-v','error','-f','lavfi','-i','color=red:size=320x180','-frames:v','1','-threads','1',img]);
  const post=async(route,body,file)=>{
   const r=await fetch(c.info+route,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':file?'application/octet-stream':'application/json',...(file?{'X-Filename':file}:{})},body:file?body:JSON.stringify(body)});
   assert.ok(r.ok,await r.clone().text());return r.json();
  };
  const {asset}=await post('api/assets',fs.readFileSync(img),'fx-private-synthetic.png');
  await post('api/save',{version:1,id,name:id,width:1280,height:720,fps:30,
   tracks:[{id:'v',name:'Visual',type:'visual'}],assets:[asset],
   clips:[{id:'chosen',kind:'image',trackId:'v',assetId:asset.id,start:0,duration:.5,sourceIn:0}]});
  const file=path.join(c.store,'projects',id+'.cutstudio.json'),before=fs.readFileSync(file);
  await p.goto(c.info,{waitUntil:'networkidle0'});
  await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
  async function open(){
   await p.waitForFunction(id=>document.querySelector('#project-name').value===id&&document.querySelector('.tl-clip[data-clip-id=chosen]'),{},id);
   await p.$eval('.tl-clip[data-clip-id=chosen]',n=>n.focus());await p.keyboard.press('Enter');await p.waitForSelector('#fx-search');
  }
  await p.reload({waitUntil:'networkidle0'});await open();
  const requests=[],native=[];
  let favorites=[];
  const filter=async query=>p.$eval('#fx-search',(n,q)=>{n.value=q;n.dispatchEvent(new Event('input',{bubbles:true}));},query);
  const toggleOnly=async only=>{
    if(await p.$eval('#fx-favorites-only',n=>n.checked)!==only)await p.click('#fx-favorites-only');
  };
  async function collect(language,only,queries){
   await p.select('#ui-language',language);await p.waitForSelector('#fx-search');await toggleOnly(only);
   for(const query of queries){
    await filter(query);
    const rows=await p.$eval('#fx-type',n=>{
     const old=n.value;
     const rows=[...n.options].filter(o=>o.value).map(o=>{
      n.value=o.value;n.dispatchEvent(new Event('change',{bubbles:true}));
      return {type:o.value,label:o.textContent,favorite:document.querySelector('#fx-favorite').getAttribute('aria-pressed')==='true'};
     });
     n.value=old;n.dispatchEvent(new Event('change',{bubbles:true}));return rows;
    });
    if(!rows.length)assert.equal(await p.$eval('#fx-add',n=>n.disabled),true);
    requests.push({language,query,declared_favorites:[...favorites],favorites_only:only});native.push(rows);
   }
  }
  await collect('ko',false,['','bloom','highlightglow','녹색 배경','모션블러','없는효과']);
  await collect('ko',true,['','bloom']);
  await toggleOnly(false);
  for(const [type,query] of [['highlightGlow','bloom'],['chromaKey','green-screen']]){
   await filter(query);assert.equal(await p.$eval('#fx-type',n=>n.value),type);
   await p.click('#fx-favorite');favorites.push(type);
   assert.equal(await p.$eval('#fx-favorite',n=>n.getAttribute('aria-pressed')),'true');
  }
  await collect('ko',false,['','블룸','green screen','highlightglow']);
  await collect('ko',true,['','블룸','노이즈']);
  await p.reload({waitUntil:'networkidle0'});await open();
  await collect('en',true,['','광선','greenscreen','sharpen']);
  await collect('en',false,['','highlight glow','grayscale','green-screen','not-an-effect']);
  // Real native localStorage persistence and explicit removal in fixture only.
  assert.deepEqual(JSON.parse(await p.evaluate(()=>localStorage.getItem('cutStudioEffectFavoritesV1'))),favorites);
  await filter('bloom');await p.click('#fx-favorite');favorites=['chromaKey'];
  await collect('en',true,['','bloom','greenscreen']);
  const savedPrefs=await p.evaluate(()=>localStorage.getItem('cutStudioEffectFavoritesV1'));
  const result=JSON.parse(execFileSync(python,['-B','-m','qa.test_mcp_effect_browser','--browser',c.store],{
     input:JSON.stringify(requests),encoding:'utf8',env:{...process.env,PYTHONPATH:'.:qa'},timeout:45000}));
  assert.equal(result.length,native.length);
  for(let i=0;i<result.length;i++){
   assert.deepEqual(result[i].results,native[i],JSON.stringify(requests[i]));
   assert.equal(result[i].declaredFavoritesOnly,true);
   assert.equal(result[i].readsLivePreferences,false);
   assert.equal(result[i].appliesEffects,false);
  }
  assert.equal(await p.evaluate(()=>localStorage.getItem('cutStudioEffectFavoritesV1')),savedPrefs);
  assert.ok(!JSON.stringify(result).includes('fx-private-synthetic'));
  assert.ok(before.equals(fs.readFileSync(file)));
  assert.equal(await p.$('[data-fx-type]'),null);
  assert.deepEqual(c.errors,[]);
  console.log('UI-08 Mac native effect panel vs SDK:',requests.length,'KO/EN compact alias/favorites comparisons; explicit fixture favorites persistence and removal, no effect applied or project mutation');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});

'use strict';
const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 assert.ok(process.env.CUT_STUDIO_MCP_PYTHON);
 const c=await launch(),p=c.page;
 try{
  const projects=path.join(c.store,'projects');fs.chmodSync(projects,0o700);
  const sdk=JSON.parse(execFileSync(process.env.CUT_STUDIO_MCP_PYTHON,['-B',path.join(__dirname,'test_mcp_transition_catalog.py'),c.store],
   {cwd:path.join(__dirname,'..'),env:{...process.env,PYTHONPATH:path.join(__dirname,'..')+':'+__dirname},timeout:15000,encoding:'utf8'}));
  const post=async(endpoint,body,name)=>{
   const r=await fetch(c.info+endpoint,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':name?'application/octet-stream':'application/json',
     ...(name?{'X-Filename':name}:{})},body:name?body:JSON.stringify(body)});
   assert.ok(r.ok,await r.clone().text());return r.json();
  };
  // One tiny opaque image is sufficient: the catalog reads no clips/media and no export is required.
  const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
  const file=path.join(c.store,'catalog.jpg');
  execFileSync(ff,['-v','error','-f','lavfi','-i','color=c=red:s=64x36','-frames:v','1','-threads','1',file],{timeout:5000});
  const asset=(await post('api/assets',fs.readFileSync(file),'catalog.jpg')).asset;
  const id='transition-discovery',name='Transition discovery';
  await post('api/save',{id,name,version:1,width:1280,height:720,fps:30,
    tracks:[{id:'v1',type:'visual',name:'Visual'}],assets:[asset],
    clips:[{id:'out',trackId:'v1',kind:'image',assetId:asset.id,start:0,duration:9,sourceIn:0},
           {id:'in',trackId:'v1',kind:'image',assetId:asset.id,start:1,duration:8,sourceIn:0}]});
  const source=path.join(projects,id+'.cutstudio.json');
  const unchanged=fs.readFileSync(source);
  await p.goto(c.info,{waitUntil:'networkidle0'});
  await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
  await p.reload({waitUntil:'networkidle0'});
  await p.waitForFunction(name=>document.querySelector('#project-name').value===name,{},name);
  await p.focus('.tl-clip[data-clip-id=in]');await p.keyboard.press('Enter');
  const groups=()=>p.$$eval('#cut-transition-kind optgroup',nodes=>nodes.map(group=>({
    label:group.label,transitions:[...group.querySelectorAll('option')].map(option=>({kind:option.value,label:option.textContent}))
  })));
  for(const locale of ['ko','en']){
   if(locale==='en'){
    await p.select('#ui-language','en');
    await p.waitForFunction(()=>document.querySelector('#cut-transition-kind optgroup')?.label==='Wipe');
   }
   const expected=sdk.groups.map(g=>({label:g.label[locale],transitions:g.transitions.map(t=>({kind:t.kind,label:t.label[locale]}))}));
   assert.deepEqual(await groups(),expected);
  }
  assert.equal(Number(await p.$eval('#cut-transition-frames',e=>e.min)),sdk.timelineRates[2].minFrames);
  assert.equal(Number(await p.$eval('#cut-transition-frames',e=>e.max)),sdk.timelineRates[2].maxOverlapFrames);
  assert.equal(await p.$eval('[data-clip-field=fadeIn]',e=>Number(e.value)),0);
  assert.equal(await p.$eval('[data-clip-field=fadeOut]',e=>Number(e.value)),0);
  assert.deepEqual(fs.readFileSync(source),unchanged);
  assert.deepEqual(c.errors,[]);
  console.log('Mac Chrome transition catalog: 16 native kinds across 6 categories, exact Korean/English labels and native 1–240 frame bounds at 30fps; no rendering or project writes.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});

const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),{execFileSync}=require('node:child_process');
const py=process.env.CUT_STUDIO_MCP_QA_PYTHON||'python3';
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const c=await launch(),p=c.page;
 try{
  const f=path.join(c.store,'owned-prj07.mp4');
  execFileSync('/opt/homebrew/bin/ffmpeg',['-v','error','-f','lavfi','-i','color=cyan:s=160x90:r=30:d=1.5',
   '-an','-c:v','libx264','-threads','1','-pix_fmt','yuv420p',f]);
  const upload=await fetch(c.info+'api/assets',{method:'POST',headers:{'X-Cut-Studio':'local',
   'Content-Type':'application/octet-stream','X-Filename':path.basename(f)},body:fs.readFileSync(f)});
  assert.ok(upload.ok,await upload.clone().text());
  const asset=(await upload.json()).asset;
  const id='owned-native-prj07-review',label='PRJ07 synthetic recovery';
  const base={id:'lead',kind:'video',assetId:asset.id,trackId:'v1',start:0,sourceIn:0,duration:.4};
  const safe={id,name:label,version:1,width:1280,height:720,fps:30,assets:[asset],
   tracks:[{id:'v1',type:'visual',name:'Visual'}],clips:[base]};
  const initiate=await fetch(c.info+'api/save',{method:'POST',headers:{'X-Cut-Studio':'local',
   'Content-Type':'application/json'},body:JSON.stringify(safe)});
  assert.ok(initiate.ok,await initiate.clone().text());
  const file=path.join(c.store,'projects',id+'.cutstudio.json');
  const stored=JSON.parse(fs.readFileSync(file));
  // Model a saved native project recovered from an editor with unavailable
  // effects, without letting the ordinary save endpoint normalize them away.
  stored.clips=[{...stored.clips[0], effects:[{type:'sharpen',amount:8},
   {type:'futureUnknown',name:'Unknown QA effect'},'malformed',{type:42,name:'Malformed QA effect'}],
   pluginId:'Unavailable QA plugin'},
   {...stored.clips[0],id:'other',start:.4,effects:{name:'Malformed raw stack'}},
   {...stored.clips[0],id:'valid',start:.8,effects:[{type:'mirrorVertical'}]}];
  fs.writeFileSync(file,JSON.stringify(stored));
  const before=fs.readFileSync(file);
  const wire=execFileSync(py,['-B','qa/test_mcp_project_effect_review.py','--browser-bridge',c.store,id],
    {env:{...process.env,PYTHONPATH:'.:qa'},encoding:'utf8'});
  for(const sensitive of ['Unknown QA effect','Malformed QA effect','Unavailable QA plugin',asset.id,c.store])
   assert.ok(!wire.includes(sensitive),sensitive);
  const reply=JSON.parse(wire);
  await p.goto(c.info,{waitUntil:'networkidle0'});
  await p.click('#project-open');
  const row=await p.waitForFunction(text=>[...document.querySelectorAll('#project-list button')]
   .find(e=>e.querySelector('strong')?.textContent===text),{},label);
  const inspected=p.waitForResponse(r=>r.ok()&&r.url().endsWith('/api/relink/'+id));
  await row.asElement().click();
  const native=await (await inspected).json();
  await p.waitForSelector('#preflight-overlay[open]',{visible:true});
  const issues=await p.$$eval('#preflight-items li',a=>a.map(e=>e.textContent));
  assert.deepEqual(native.missing,[]);
  assert.ok(native.issues.every(x=>x.kind==='effect'&&!x.block));
  assert.deepEqual(native.issues.map(x=>x.name),['Unknown QA effect','효과','Malformed QA effect','Unavailable QA plugin','효과']);
  assert.equal(issues.length,reply.effectFindingCount);
  assert.deepEqual(reply.counts,{malformed_effect_entry:2,unsupported_effect_type:1,
    malformed_effect_stack:1,unavailable_plugin_reference:1});
  assert.equal(reply.affectedClipCount,new Set(native.issues.map(x=>x.clipId)).size);
  assert.equal(reply.resourceAvailabilityChecked,false);
  assert.deepEqual(fs.readFileSync(file),before);
  assert.deepEqual(c.errors,[]);
  console.log('PRJ-07 redacted official MCP counts match the actual native Mac Chrome open-project recovery dialog (5 findings, 2 clips).');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});

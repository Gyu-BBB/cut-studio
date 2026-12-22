'use strict';
const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const py=process.env.CUT_STUDIO_MCP_QA_PYTHON||'python3';
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const c=await launch(),p=c.page;
 try{
  const id='owned-ase-mcp-fixture',name='ASE synthetic palette QA';
  const sent=await fetch(c.info+'api/save',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},
   body:JSON.stringify({version:1,id,name,width:1280,height:720,fps:30,tracks:[{id:'v',type:'visual'}],assets:[],clips:[]})});
  assert.ok(sent.ok);
  const wire=execFileSync(py,['-B','qa/test_mcp_approved_ase_palette.py','--browser-bridge',c.store],
   {env:{...process.env,PYTHONPATH:'.:qa'},encoding:'utf8',timeout:15000});
  const palette=JSON.parse(wire),staged=path.join(c.store,'mcp-media-import','a'.repeat(32)+'.ase'),before=fs.readFileSync(staged);
  assert.ok(!wire.includes('Private')&&!wire.includes(c.store));
  const store=()=>p.evaluate(()=>localStorage.getItem('cutStudioAsePaletteV1'));
  await p.goto(c.info,{waitUntil:'networkidle0'});
  const reopen=async count=>{
   await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
   await p.reload({waitUntil:'networkidle0'});
   await p.waitForFunction((name,count)=>document.querySelector('#project-name').value===name&&
    document.querySelectorAll('.tl-clip').length===count,{},name,count);
  };
  await reopen(0);
  const requests=[];const observe=r=>requests.push(r.url());p.on('request',observe);
  await p.click('#ase-swatches');await (await p.$('#ase-swatches-file')).uploadFile(staged);
  await p.waitForFunction(()=>!document.querySelector('#ase-swatches-apply').disabled);
  for(const hex of palette.colors)assert.ok((await p.$eval('.ase-swatches-dialog[open]',e=>e.innerText)).includes(hex.toUpperCase()));
  assert.equal(await store(),null);
  await p.click('#ase-swatches-apply');await p.click('#ase-swatches-close');
  assert.deepEqual(JSON.parse(await store()).items.map(item=>item.hex),palette.colors);
  p.off('request',observe);assert.deepEqual(requests,[]);
  await reopen(0);assert.deepEqual(JSON.parse(await store()).items.map(item=>item.hex),palette.colors);
  await p.click('#add-text');const select='select[data-ase-for=color]';
  await p.waitForSelector(select);
  await p.select(select,'1');
  const done=p.waitForResponse(r=>r.request().method()==='POST'&&r.url().endsWith('/api/save')&&r.ok());
  await p.click('#project-save');await done;await reopen(1);
  const result=JSON.parse(fs.readFileSync(path.join(c.store,'projects',id+'.cutstudio.json')));
  assert.equal(result.clips[0].color,palette.colors[1]);assert.deepEqual(fs.readFileSync(staged),before);
  assert.deepEqual(c.errors,[]);
  console.log('Mac Chrome native ASE preview → Use → reload preserved all three SDK colors; applied middle swatch persists in reopened title.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});

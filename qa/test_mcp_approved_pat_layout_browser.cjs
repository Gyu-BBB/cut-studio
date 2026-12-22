'use strict';
const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const py=process.env.CUT_STUDIO_MCP_QA_PYTHON||'python3';
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const c=await launch(),p=c.page;
 try{
  const id='owned-pat-mcp-fixture',name='Tiny PAT layout QA';
  const sent=await fetch(c.info+'api/save',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},
   body:JSON.stringify({version:1,id,name,width:1280,height:720,fps:24,tracks:[{id:'v',type:'visual'}],assets:[],clips:[]})});
  assert.ok(sent.ok);
  const wire=execFileSync(py,['-B','qa/test_mcp_approved_pat_layout.py','--browser-bridge',c.store],
   {env:{...process.env,PYTHONPATH:'.:qa'},encoding:'utf8',timeout:15000});
  const layout=JSON.parse(wire),staged=path.join(c.store,'mcp-media-import','c'.repeat(32)+'.pat'),before=fs.readFileSync(staged);
  assert.ok(!wire.includes('PRIVATE')&&!wire.includes(c.store));
  await p.goto(c.info,{waitUntil:'networkidle0'});
  const reopen=async count=>{
   await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
   await p.reload({waitUntil:'networkidle0'});
   await p.waitForFunction((name,count)=>document.querySelector('#project-name').value===name&&
    document.querySelectorAll('.tl-clip').length===count,{},name,count);
  };
  await reopen(0);await p.click('#pat-open');
  await (await p.$('#pat-file')).uploadFile(staged);
  await p.waitForFunction(()=>!document.querySelector('#pat-save').disabled);
  const set=(sel,v)=>p.$eval(sel,(e,v)=>{e.value=String(v);e.dispatchEvent(new Event('input'));},v);
  await set('#pat-scale',layout.scale);await set('#pat-x',layout.columns);await set('#pat-y',layout.rows);
  assert.deepEqual(await p.$eval('#pat-preview',e=>[e.width,e.height]),[layout.outputWidth,layout.outputHeight]);
  const expected=Buffer.alloc(18*8*4);let i=0;
  for(let y=0;y<8;y++)for(let x=0;x<18;x++){
   for(let c=0;c<3;c++)expected[i++]=20+Math.floor(x/2)%3*25+Math.floor(y/2)%2*15+c*37;
   expected[i++]=255;
  }
  const preview=await p.$eval('#pat-preview',e=>[...e.getContext('2d').getImageData(0,0,e.width,e.height).data]);
  assert.deepEqual(Buffer.from(preview),expected);
  await p.click('#pat-save');await p.waitForFunction(()=>!document.querySelector('#pat-dialog').open);
  const save=p.waitForResponse(r=>r.request().method()==='POST'&&r.url().endsWith('/api/save')&&r.ok());
  await p.click('#project-save');await save;await reopen(1);
  const result=JSON.parse(fs.readFileSync(path.join(c.store,'projects',id+'.cutstudio.json')));
  const asset=result.assets.find(a=>a.id===result.clips[0].assetId);
  assert.deepEqual([asset.width,asset.height],[18,8]);
  const raw=execFileSync(ff,['-v','error','-i',path.join(c.store,'media',asset.id+'.png'),
   '-pix_fmt','rgba','-frames:v','1','-threads','1','-f','rawvideo','-'],{timeout:6000});
  assert.deepEqual(raw,expected);
  assert.deepEqual(fs.readFileSync(staged),before);assert.deepEqual(c.errors,[]);
  console.log('Mac Chrome native PAT apply/reopen matches MCP 18x8 layout; all 144 preview and registered PNG RGBA pixels match.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});

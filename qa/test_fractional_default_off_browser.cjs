'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {launch}=require('./test_audio_meter_browser.cjs');

(async()=>{
 delete process.env.CUT_STUDIO_EXPERIMENTAL_FRACTIONAL;
 const c=await launch();
 try{
  await c.page.goto(c.info,{waitUntil:'networkidle0'});
  assert.match(await c.page.title(),/컷 스튜디오|Cut Studio/);
  assert.equal(await c.page.$eval('#fractional-workbench-open',e=>e.hidden),true);
  assert.deepEqual(await (await fetch(c.info+'api/fractional-capability')).json(),{enabled:false});
  for(const route of ['fractional-workbench.html','fractional-workbench.js',
   'api/fractional/projects','api/fractional/projects/0123456789abcdef0123456789abcdef'])
   assert.equal((await fetch(c.info+route)).status,404);
  const r=await fetch(c.info+'api/fractional/new',{method:'POST',headers:{
   'Content-Type':'application/json','X-Cut-Studio':'local'},
   body:JSON.stringify({name:'disabled',width:320,height:180})});
  assert.equal(r.status,404);
  for(const action of ['edl-scan','edl-preview','edl-export','audio-source']){
   const t=await fetch(c.info+'api/fractional/'+action,{method:'POST',headers:{
    'Content-Type':'application/json','X-Cut-Studio':'local'},body:'{}'});
   assert.equal(t.status,404);
  }
  assert.equal(fs.existsSync(path.join(c.store,'fractional-projects-v1')),false);
  assert.deepEqual(c.errors,[]);
  console.log('Default-off app opens in Chrome; experimental HTML, JS, read and write routes return 404 and create no namespace.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});

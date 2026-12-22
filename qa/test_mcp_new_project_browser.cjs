const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const c=await launch(),p=c.page;
 try{
  const projects=path.join(c.store,'projects');
  fs.mkdirSync(projects,{recursive:true,mode:0o700});fs.chmodSync(projects,0o700);
  const before=new Map(fs.readdirSync(projects).map(n=>[n,fs.readFileSync(path.join(projects,n))]));
  const wire=execFileSync(process.env.CUT_STUDIO_MCP_QA_PYTHON||'python3',['-B','qa/test_mcp_new_project.py','--browser-bridge',c.store],
    {env:{...process.env,PYTHONPATH:'.:qa'},encoding:'utf8',timeout:60000});
  const reply=JSON.parse(wire),saved=path.join(projects,reply.projectId+'.cutstudio.json');
  assert.deepEqual(fs.readdirSync(projects).sort(),[...before.keys(),path.basename(saved)].sort());
  for(const [name,data] of before)assert.deepEqual(fs.readFileSync(path.join(projects,name)),data);
  const initial=JSON.parse(fs.readFileSync(saved));
  assert.deepEqual([initial.width,initial.height,initial.fps],[1280,720,30]);
  async function open(){
   await p.goto(c.info,{waitUntil:'networkidle0'});
   await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),reply.projectId);
   await p.reload({waitUntil:'networkidle0'});
   await p.waitForFunction(()=>document.title.includes('새 프로젝트'));
  }
  await open();
  assert.equal(await p.$$eval('.tl-clip',n=>n.length),0);
  await p.click('#add-text');
  const text='Native New Project';
  async function set(k,v){
   const sel='[data-clip-field="'+k+'"]';
   await p.waitForSelector(sel);
   await p.$eval(sel,(e,v)=>{e.value=v;e.dispatchEvent(new Event('change',{bubbles:true}));},v);
  }
  await set('text',text);await set('duration','0.3');
  await p.click('#project-save');
  await p.waitForFunction(()=>!document.querySelector('#project-save').disabled);
  const edited=JSON.parse(fs.readFileSync(saved));
  assert.equal(edited.clips[0].text,text);
  await open();
  await p.waitForSelector('.tl-clip[data-kind=text]');
  await p.click('.tl-clip[data-kind=text]');
  assert.equal(await p.$eval('[data-clip-field=text]',e=>e.value),text);
  await p.click('#project-export');
  await p.waitForSelector('#export-link:not([hidden])',{timeout:25000});
  const file=path.join(c.store,'exports',await p.$eval('#export-link',e=>e.download));
  const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
  const out=execFileSync(ff,['-v','error','-threads','1','-i',file,'-map','0:v:0','-vf','crop=600:160:340:280,scale=60:16',
    '-pix_fmt','gray','-f','rawvideo','-'],{timeout:13000});
  assert.equal(out.length,9*60*16);
  assert.ok(out.some(x=>x>55),'text pixels missing');
  assert.deepEqual(c.errors,[]);
  console.log('PASS real stdio MCP → private native empty 720p30 → Mac Chrome title edit/save/reopen → 9 decoded MP4 frames with visible title.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});

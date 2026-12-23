'use strict';
// Actual local browser UI with a deterministic in-process API stub. No encoder/host.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),http=require('node:http'),os=require('node:os');
const puppeteer=require(process.env.CUT_STUDIO_PUPPETEER||path.join(os.homedir(),'workspace/projects/local-ai-tools/hyperframes/node_modules/puppeteer-core'));
const ROOT=path.resolve(__dirname,'../static'),ID='owned-synthetic',JOB='a'.repeat(32),BIND='b'.repeat(64),REV='c'.repeat(64);
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 let job=null;const calls=[];
 const plan={projectId:ID,revision:REV,binding:BIND,eligible:true,frames:90,segmentCount:3,profile:'experimental-chunked-hevc-v1',pixelIdentical:false};
 const state=n=>({jobId:JOB,binding:BIND,completedSegments:n,segmentCount:3,state:n===3?'ready':'paused',downloadReady:false});
 let failStep=false;
 const server=http.createServer(async(req,res)=>{
  const reply=(status,obj,type='application/json')=>{res.writeHead(status,{'Content-Type':type,'Cache-Control':'no-store'});res.end(type==='application/json'?JSON.stringify(obj):obj);};
  try{
   if(req.method==='GET'){
    const files={'/chunk-export-workbench.html':['chunk-export-workbench.html','text/html'],
      '/chunk-export-workbench.js':['chunk-export-workbench.js','text/javascript'],'/nested-workbench.css':['nested-workbench.css','text/css']};
    const file=files[req.url];if(!file)return reply(404,{});
    return reply(200,fs.readFileSync(path.join(ROOT,file[0])),file[1]);
   }
   assert.equal(req.headers['x-cut-studio'],'local');
   let text='';for await(const chunk of req){text+=chunk;}
   const body=JSON.parse(text),name=req.url.split('/').pop();calls.push([name,body]);
   if(name==='preflight'){
    assert.deepEqual(body,{id:ID});return reply(200,plan);
   }
   if(name==='create'){
    assert.deepEqual(body,{id:ID,revision:REV,binding:BIND,approve:true});assert.equal(job,null);job=state(0);return reply(201,job);
   }
   const ref={jobId:JOB,binding:BIND};
   assert.deepEqual(body,name==='status'?ref:{...ref,approve:true});
   assert.ok(job);
   if(name==='status')return reply(200,job);
   if(name==='step'){
    assert.equal(job.state,'paused');job=state(job.completedSegments+1);
    if(failStep){failStep=false;return reply(500,{});}
    return reply(200,job);
   }
   if(name==='finalize'){assert.equal(job.state,'ready');job={...job,state:'complete',downloadReady:true};return reply(200,job);}
   if(name==='download'){assert.equal(job.state,'complete');return reply(200,Buffer.from('MOCK-NOT-A-VIDEO'),'video/mp4');}
   if(name==='discard'){job=null;return reply(200,{discarded:true});}
   return reply(404,{});
  }catch(error){reply(400,{});}
 });
 await new Promise(r=>server.listen(0,'127.0.0.1',r));
 const origin='http://127.0.0.1:'+server.address().port;
 const folder=fs.mkdtempSync(path.join(os.tmpdir(),'cut-chunk-ui-'));
 let browser;
 try{
  browser=await puppeteer.launch({headless:true,userDataDir:path.join(folder,'chrome'),executablePath:process.env.CHROME_PATH||'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
    args:['--disable-background-networking','--disable-component-update']});
  const p=await browser.newPage(),errors=[],external=[];
  p.on('pageerror',e=>errors.push(e.message));await p.setRequestInterception(true);
  p.on('request',r=>{if(new URL(r.url()).origin===origin||r.url().startsWith('blob:')||r.url()==='about:blank')return r.continue();external.push(r.url());return r.abort();});
  const url=origin+'/chunk-export-workbench.html';
  const disabled=id=>p.$eval('#chunk-'+id,e=>e.disabled);
  async function click(id){await p.click('#chunk-'+id);}
  async function approved(action){
   assert.equal(await disabled(action),true);
   await click(action+'-approve');assert.equal(await disabled(action),false);
   await click(action);
  }
  const count=n=>p.waitForFunction(n=>document.querySelector('#chunk-count').textContent===n+' / 3',{},n);
  await p.goto(url,{waitUntil:'networkidle0'});
  assert.equal(await p.$eval('html',e=>e.lang),'ko');assert.equal(calls.length,0);
  assert.equal(await disabled('create'),true);
  await p.type('#chunk-project',ID);await click('preflight');await p.waitForFunction(()=>document.querySelector('#chunk-plan').textContent.includes('90'));
  assert.equal(calls.at(-1)[0],'preflight');assert.equal(await disabled('create'),true);
  await approved('create');await p.waitForSelector('#chunk-work:not([hidden])');await count(0);
  assert.deepEqual(calls.map(x=>x[0]),['preflight','create']);
  assert.deepEqual(await p.evaluate(()=>JSON.parse(localStorage.getItem('cutStudioExperimentalChunkJobV1'))),{jobId:JOB,binding:BIND});
  assert.equal(await disabled('finalize'),true);assert.equal(await disabled('download'),true);
  await approved('step');await count(1);
  assert.equal(calls.map(x=>x[0]).filter(x=>x==='step').length,1);
  const prior=calls.length;await p.reload({waitUntil:'networkidle0'});
  assert.equal(calls.length,prior);assert.equal(await p.$eval('#chunk-job-id',e=>e.value),JOB);
  assert.equal(await p.$eval('#chunk-work',e=>e.hidden),true);
  await click('reopen');await count(1);assert.equal(calls.at(-1)[0],'status');
  // Simulate a lost response after the backend completed one segment: UI
  // must not guess progress or permit another render until explicit reopen.
  failStep=true;await approved('step');
  await p.waitForFunction(()=>document.querySelector('#chunk-state').textContent.includes('상태 확인 필요'));
  assert.equal(await disabled('step'),true);assert.equal(await disabled('discard'),true);
  await click('reopen');await count(2);
  await approved('step');await count(3);
  assert.equal(await disabled('step'),true);assert.equal(await disabled('download'),true);
  await p.select('#chunk-language','en');
  assert.match(await p.$eval('#chunk-state',e=>e.textContent),/ready to finalize/);
  await approved('finalize');
  await p.waitForFunction(()=>document.querySelector('#chunk-state').textContent.includes('Final file complete'));
  const download=path.join(folder,'downloads');fs.mkdirSync(download);
  const session=await p.createCDPSession();await session.send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:download});
  await approved('download');
  await p.waitForFunction(()=>document.querySelector('#chunk-status').textContent.includes('Requested download'));
  for(let i=0;i<100&&!fs.existsSync(path.join(download,'cut-studio-checkpoint.mp4'));i++)await new Promise(r=>setTimeout(r,50));
  assert.equal(fs.readFileSync(path.join(download,'cut-studio-checkpoint.mp4'),'utf8'),'MOCK-NOT-A-VIDEO');
  await approved('discard');await p.waitForFunction(()=>document.querySelector('#chunk-work').hidden);
  assert.equal(await p.evaluate(()=>localStorage.getItem('cutStudioExperimentalChunkJobV1')),null);
  assert.deepEqual(calls.map(x=>x[0]),['preflight','create','step','status','step','status','step','finalize','download','discard']);
  assert.deepEqual(errors,[]);assert.deepEqual(external,[]);
  console.log('Checkpoint workbench real Chrome interaction with mocked API: explicit approvals, no auto-run, reopen, unknown response recovery, finalize/download/discard, bilingual labels.');
 }finally{if(browser)await browser.close();server.close();fs.rmSync(folder,{recursive:true,force:true});}
})().catch(e=>{console.error(e);process.exitCode=1;});

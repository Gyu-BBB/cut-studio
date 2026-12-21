const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'), fs=require('node:fs'), path=require('node:path'), {execFileSync}=require('node:child_process'), {createHash}=require('node:crypto');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg', probe=process.env.FFPROBE||'/opt/homebrew/bin/ffprobe';
const sha=file=>createHash('sha256').update(fs.readFileSync(file)).digest('hex');
function asset(dir,name,filter,len){
 const file=path.join(dir,name+'.mp4');
 execFileSync(ff,['-v','error','-f','lavfi','-i',filter,'-f','lavfi','-i','sine=frequency=437:sample_rate=48000',
   '-t',String(len),'-c:v','libx264','-threads','2','-preset','ultrafast','-c:a','aac','-movflags','+faststart',file]);
 return file;
}
(async()=>{
 const c=await launch(),p=c.page;
 try{
  const assets=[
   asset(c.store,'01-long','testsrc2=s=1280x720:r=30',27),
   asset(c.store,'02-green','color=lime:s=1280x720:r=30',2),
   asset(c.store,'03-cyan','color=cyan:s=1280x720:r=30',3),
   asset(c.store,'04-unselected','color=black:s=1280x720:r=30',1),
  ];
  await p.goto(c.info,{waitUntil:'networkidle0'});await p.waitForSelector('.tl-clip');
  await p.click('#project-new');await p.select('#new-project-form [name=profile]','1280x720');
  await p.click('#new-project-form button[type=submit]');
  await (await p.$('#media-input')).uploadFile(...assets);
  await p.waitForFunction(()=>document.querySelectorAll('.asset-card').length===4,{timeout:60000});
  const clips=await p.$$eval('.asset-card',els=>els.map(el=>({id:el.dataset.assetId,name:el.querySelector('.asset-name').textContent})));
  assert.deepEqual(clips.map(x=>x.name),assets.map(x=>path.basename(x)));
  const sources=clips.map((x,i)=>{
    const m=JSON.parse(fs.readFileSync(path.join(c.store,'media',x.id+'.json')));
    const file=path.join(c.store,'media',m.filename);assert.equal(sha(file),sha(assets[i]));return file;
  });
  const out=clips.map(x=>path.join(c.store,'media',x.id+'.proxy.mp4'));
  const post=(route,body)=>p.evaluate(async ({route,body})=>{
    const r=await fetch(route,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},body:JSON.stringify(body)});
    return {code:r.status,body:await r.json()};
  },{route,body});
  const start=async()=>{
    const [r]=await Promise.all([
      p.waitForResponse(r=>r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/proxy-batch'),
      p.click('#proxy-batch-start'),
    ]);
    assert.equal(r.status(),202,await r.text());
    return r.json();
  };
  const invalid=await post('/api/proxy-batch',{assetIds:[clips[0].id,clips[0].id]});
  assert.equal(invalid.code,400);assert.equal(out.some(x=>fs.existsSync(x)),false);
  const pick=async indices=>{
    for(const i of indices)await p.click('.asset-card[data-asset-id="'+clips[i].id+'"] .proxy-batch-pick');
  };
  assert.ok(await p.$eval('#proxy-batch-start',e=>e.disabled));
  await pick([0,1,2]);
  const first=await start();
  assert.deepEqual(first.items.map(x=>x.assetId),clips.slice(0,3).map(x=>x.id));
  await p.waitForFunction(()=>{
    const s=document.querySelector('#proxy-batch-status');return s.dataset.running==='1'&&s.dataset.queued==='2';
  },{timeout:5000});
  const existing=await post('/api/proxy',{assetId:clips[1].id});
  assert.deepEqual(existing,{code:200,body:{state:'running'}},'legacy GET/POST understands batch waiting');
  const blocked=await post('/api/shutdown',{});
  assert.equal(blocked.code,400);assert.match(blocked.body.error,/프록시 생성/);
  const other=await post('/api/proxy-batch',{assetIds:[clips[1].id]});
  assert.equal(other.code,400);assert.match(other.body.error,/이미 대기/);
  const [cancelled]=await Promise.all([
    p.waitForResponse(r=>r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/proxy-batch-cancel'),
    p.click('.proxy-queued-cancel[data-asset-id="'+clips[1].id+'"]'),
  ]);
  assert.equal(cancelled.status(),200);
  const firstReport=await cancelled.json();
  assert.equal(firstReport.id,first.id);
  assert.equal(firstReport.items[0].state,'running');
  assert.deepEqual(firstReport.items.slice(1).map(x=>x.state),['cancelled','queued']);
  await p.waitForFunction(()=>document.querySelector('#proxy-batch-status').dataset.state==='complete',{timeout:120000});
  assert.equal(await p.$eval('#proxy-batch-status',e=>e.dataset.cancelled),'1');
  assert.ok(fs.existsSync(out[0]));
  assert.ok(!fs.existsSync(out[1])&&fs.existsSync(out[2])&&!fs.existsSync(out[3]),'cancelled or unselected jobs never published proxies');
  const firstFinal=await p.evaluate(async id=>(await fetch('/api/proxy-batch/'+id)).json(),first.id);
  assert.deepEqual(firstFinal.items.map(x=>x.state),['complete','cancelled','complete']);
  await pick([1]);
  const second=await start();
  assert.deepEqual(second.items.map(x=>x.assetId),[clips[1].id]);
  await p.waitForFunction(()=>{
    const s=document.querySelector('#proxy-batch-status');return s.dataset.state==='complete'&&s.dataset.complete==='1';
  },{timeout:60000});
  assert.ok(!fs.existsSync(out[3]));
  assert.equal(sha(sources[3]),sha(assets[3]));
  const generated=out.slice(0,3).map((f,i)=>{
    const {streams,format}=JSON.parse(execFileSync(probe,['-v','error','-show_streams','-show_format','-of','json',f]));
    const v=streams.find(x=>x.codec_type==='video'),a=streams.find(x=>x.codec_type==='audio');
    assert.equal(v.codec_name,'h264');assert.equal(v.width,960);assert.equal(v.height,540);
    assert.equal(a.codec_name,'aac');assert.ok(Math.abs(Number(format.duration)-[27,2,3][i])<.07);
    execFileSync(ff,['-v','error','-xerror','-i',f,'-f','null','-']);
    assert.equal(sha(sources[i]),sha(assets[i]),'original file unchanged');
    return {v:v.codec_name,a:a.codec_name,w:v.width,h:v.height,d:Number(format.duration)};
  });
  assert.equal(await p.$$eval('.proxy-asset',arr=>arr.filter(x=>x.textContent==='✓').length),3);
  await p.select('#ui-language','en');
  assert.match(await p.$eval('#proxy-batch-start',e=>e.textContent),/selected video proxies/);
  assert.match(await p.$eval('#proxy-batch-status',e=>e.textContent),/done 1/);
  assert.deepEqual(c.errors,[]);
  console.log('PASS Chrome batch proxy, chosen subset, one queued cancellation while the others finish, retry, legacy admission, clean original files:',JSON.stringify({first:firstFinal.items.map(x=>x.state),generated}));
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1});

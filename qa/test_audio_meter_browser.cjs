const fs=require('node:fs'), path=require('node:path'), child=require('node:child_process'), assert=require('node:assert/strict');

const os=require('node:os');
const puppeteer=require(process.env.CUT_STUDIO_PUPPETEER||path.join(os.homedir(),'workspace/projects/local-ai-tools/hyperframes/node_modules/puppeteer-core'));
const app=path.resolve(__dirname,'..');
const restricted=require('./offline_parallel_launch.cjs');
async function launch({verifyNetworkGuard=false,isolatedServerTemp=false}={}){
  const parallel=restricted.scope?await restricted.runParallel():null;
  const store=parallel?.store??fs.mkdtempSync(path.join(os.tmpdir(),'cut-studio-meter-'));
  const serverTemp=isolatedServerTemp?path.join(store,'server-temp'):null;
  if(serverTemp)fs.mkdirSync(serverTemp);
  const server=parallel?.server??child.spawn(process.env.PYTHON||'python3',[path.join(app,'server.py'),'--port','0'],{
    cwd:app, env:{...process.env,CUT_STUDIO_DATA:store,PYTHONDONTWRITEBYTECODE:'1',...(serverTemp?{TMPDIR:serverTemp}:{})},
  });
  if(!parallel)server.stderr.pipe(process.stderr);
  let browser,proxy;
  const externalRequests=new Set();
  const cleanup=async()=>{
    try{if(browser)await browser.close();}
    finally{
      if(proxy)await proxy.close();
      if(parallel)await parallel.stop();
      else{
        if(server.exitCode===null&&server.signalCode===null){
          await new Promise(resolve=>{server.once('close',resolve);server.kill('SIGINT');});
        }
        fs.rmSync(store,{recursive:true,force:true});
      }
    }
    assert.deepEqual([...externalRequests],[], "Editor page attempted to contact a nonlocal origin");
    if(proxy)console.log("QA-04 local reject-only proxy totals (never forwarded): "+JSON.stringify(proxy.denied));
  };
  try{
    const info=parallel?.info??await new Promise((resolve,reject)=>{
      let data='';
      const timer=setTimeout(()=>reject(Error('App startup timed out')),20000);
      server.stdout.on('data',x=>{
        data+=x;
        const m=data.match(/http:\/\/127\.0\.0\.1:\d+\//);
        if(m){clearTimeout(timer);resolve(m[0]);}
      });
      server.once('error',e=>{clearTimeout(timer);reject(e);});
      server.once('exit',()=>{clearTimeout(timer);reject(Error('App exited'));});
    });
    if(parallel){
      assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
      proxy=await restricted.rejectProxy(info);
    }
    browser=await puppeteer.launch({
      executablePath:process.env.CHROME_PATH||'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
      headless:true,userDataDir:path.join(store,'chrome'),
      args:['--disable-background-networking','--disable-component-update',...(proxy?.args??[])]
    });
    if(proxy&&verifyNetworkGuard){
      await restricted.verifyChromeProxy(browser,proxy);
      console.log('QA-04 Chrome reserved-HTTP control reached reject-only proxy (never forwarded).');
    }
    const page=await browser.newPage(),errors=[];
    if(verifyNetworkGuard)assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
    if(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY==='1'){
      await page.setBypassServiceWorker(true);
      await page.setCacheEnabled(false);
      await page.setRequestInterception(true);
      const origin=new URL(info).origin;
      page.on('request',r=>{
        const url=new URL(r.url());
        if(url.origin===origin||url.protocol==='data:'||url.href==='about:blank'){
          return r.continue();
        }
        externalRequests.add(url.protocol+'//'+url.host);
        return r.abort('blockedbyclient');
      });
      if(verifyNetworkGuard){
        // Control requests are observed in this dedicated profile only.
        // .invalid is reserved and the neighboring loopback port is not this app.
        const probes=['https://cut-studio-offline.invalid/probe','http://127.0.0.1:12345/probe'];
        await page.goto(info,{waitUntil:'networkidle0'});
        assert.deepEqual([...externalRequests],[]);
        for(const url of probes){
          const expected=new URL(url).origin;
          await assert.rejects(page.goto(url,{waitUntil:'domcontentloaded',timeout:5000}),/ERR_BLOCKED_BY_CLIENT/);
          assert.ok(externalRequests.delete(expected),'probe did not hit the explicit network interceptor');
        }
      }
    }
    page.on('pageerror',e=>errors.push(e.message));
    page.on('dialog',d=>d.accept());
    await page.setViewport({width:1480,height:920});
    return {page,info,cleanup,errors,store,serverTemp,serverPid:server.pid,emptyStart:!!parallel};
  }catch(e){await cleanup();throw e;}
}

module.exports={launch};
if(require.main===module)(async()=>{
  const c=await launch(),p=c.page;
  try {
    const fixtures=path.join(c.store,'test-fixtures');fs.mkdirSync(fixtures);
    function tone(name,left,right,frequency){
      const rate=16000,count=rate*4, channels=2, bytes=count*channels*2,b=Buffer.alloc(44+bytes);
      b.write('RIFF',0);b.writeUInt32LE(36+bytes,4);b.write('WAVEfmt ',8);b.writeUInt32LE(16,16);b.writeUInt16LE(1,20);b.writeUInt16LE(channels,22);b.writeUInt32LE(rate,24);b.writeUInt32LE(rate*channels*2,28);b.writeUInt16LE(channels*2,32);b.writeUInt16LE(16,34);b.write('data',36);b.writeUInt32LE(bytes,40);
      for(let i=0;i<count;i++){const t=i/rate,k=t>=.65&&t<3.25?Math.sin(2*Math.PI*frequency*t):0;b.writeInt16LE(Math.round(k*left*32767),44+i*4);b.writeInt16LE(Math.round(k*right*32767),46+i*4);}
      const dest=path.join(fixtures,name+'.wav');fs.writeFileSync(dest,b);return dest;
    }
    const a=tone('first-track',.60,.25,360), b=tone('second-track',0,.40,810);
    await p.goto(c.info,{waitUntil:'networkidle0'});
    await p.waitForSelector('#audio-level-meter');
    await p.waitForSelector('.tl-clip');
    await p.click('#project-new'); await p.click('#new-project-form button[type=submit]');
    await p.waitForFunction(()=>!document.querySelector('#new-project-form').closest('dialog')?.open&&document.querySelectorAll('.tl-clip').length===0);
    await (await p.$('#media-input')).uploadFile(a,b);
    await p.waitForFunction(()=>document.querySelectorAll('.asset-card').length===2);
    async function add(name){
      const id=await p.$$eval('.asset-card',(all,name)=>all.find(e=>e.querySelector('.asset-name')?.textContent===name+'.wav')?.dataset.assetId,name);
      assert.ok(id);
      const btn='.asset-card[data-asset-id="'+id+'"] .asset-add';
      await p.$eval(btn,n=>n.focus());await p.keyboard.press('Enter');
      await p.waitForFunction(name=>[...document.querySelectorAll('.tl-clip[data-kind=audio] .tl-clip-label')].some(n=>n.textContent===name+'.wav'),{},name);
    }
    await add('first-track');
    await p.$eval('#add-audio-track',n=>n.focus());await p.keyboard.press('Enter');
    await add('second-track');
    const info=await p.$$eval('.tl-clip[data-kind=audio]',all=>all.map(e=>({id:e.dataset.clipId, track:e.closest('.tl-track').dataset.trackId, label:e.querySelector('.tl-clip-label').textContent})));
    const first=info.find(e=>e.label==='first-track.wav'),second=info.find(e=>e.label==='second-track.wav');
    assert.ok(first&&second&&first.track!==second.track,JSON.stringify(info));
    await p.$eval('#audio-meter-tracks',e=>e.open=true);
    await p.click('#playback-toggle');
    await p.waitForFunction(()=>document.querySelector('#audio-level-meter').dataset.state==='on',{timeout:3000});
    const rows=(sel='.cs-am-program')=>p.$$eval(sel+' .cs-am-row',a=>a.map(e=>[e.dataset.db,e.dataset.clip]));
    assert.deepEqual((await rows()).map(x=>x[0]),['−∞','−∞'],'silence at start');
    const wait = (sel, ch, low, high) => p.waitForFunction((sel,ch,low,high)=>{
      const val=Number(document.querySelector(sel+' [data-channel="'+ch+'"]').dataset.db);return val>=low&&val<=high;
    },{timeout:3000},sel,ch,low,high);
    const track=id=>'.cs-am-track-row[data-track-id="'+id+'"]';
    await wait(track(first.track),'left',-4.8,-4.1);
    await wait(track(first.track),'right',-12.4,-11.7);
    await wait(track(second.track),'right',-8.4,-7.5);
    await wait('.cs-am-program','right',-4.4,-3.3);
    assert.equal((await rows(track(second.track)))[0][0],'−∞');
    const mix=await rows();
    await p.click('#playback-toggle');
    assert.equal(await p.$eval('#audio-level-meter',e=>e.dataset.state),'stop');
    assert.deepEqual(await rows(),[['−∞','false'],['−∞','false']]);
    await p.click('.tl-clip[data-clip-id="'+first.id+'"]');
    const gain='[data-clip-field="volume"]';
    await p.$eval(gain,e=>{e.value='200';e.dispatchEvent(new Event('change',{bubbles:true}));});
    await p.click('#seek-start');await p.click('#playback-toggle');
    await p.waitForFunction(()=>document.querySelector('.cs-am-program [data-channel=left]').dataset.clip==='true',{timeout:3000});
    const clip=await rows();
    assert.ok(Number(clip[0][0])>1&&clip[1][1]==='false',JSON.stringify(clip));
    // Same transport: the authored audio transitions to silence before media ends.
    await p.waitForFunction(()=>document.querySelector('#audio-level-meter').dataset.state==='on'&&
      document.querySelector('.cs-am-program [data-channel=left]').dataset.db==='−∞',{timeout:4500});
    await p.click('#playback-toggle');
    await p.click('#project-new');await p.click('#new-project-form button[type=submit]');
    assert.deepEqual(await rows(),[['−∞','false'],['−∞','false']]);
    assert.equal(await p.$eval('#audio-level-meter',e=>e.dataset.state),'stop');
    assert.equal(await p.$('.cs-am-track-row[data-track-id="'+second.track+'"]'),null);
    await p.select('#ui-language','en');
    assert.equal(await p.$eval('#audio-meter-heading',e=>e.textContent),'Audio levels');
    assert.deepEqual(c.errors,[]);
    console.log('PASS staging Chrome: silence −∞/−∞; first track .6/.25, second 0/.4; actual mix '+JSON.stringify(mix)+'; induced clipping '+JSON.stringify(clip)+'; stop/new project resets, Korean + English.');
  }finally{await c.cleanup();}
})().catch(error=>{console.error(error);process.exitCode=1});

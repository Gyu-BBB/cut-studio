'use strict';
// Actual Mac QA only in an isolated quiet session. Never run concurrently with heavy QA.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process'), crypto=require('node:crypto'),{launch}=require('./test_audio_meter_browser.cjs');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',fp=process.env.FFPROBE||'/opt/homebrew/bin/ffprobe';
const sha=b=>crypto.createHash('sha256').update(b).digest('hex');
const post=(c,id,mode='h264Hardware')=>c.page.evaluate(async ({id,mode})=>{const r=await fetch('/api/hardware-proxy',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},body:JSON.stringify({assetId:id,mode})});return {status:r.status,body:await r.json()};},{id,mode});
function proof(file,w,h,n,label){
  const info=JSON.parse(execFileSync(fp,['-v','error','-show_streams','-show_frames','-select_streams','v:0','-of','json',file],{encoding:'utf8'}));
  const s=info.streams[0];assert.deepEqual([s.codec_name,s.codec_tag_string,s.pix_fmt,s.width,s.height,Number(s.nb_frames)],['h264','avc1','yuv420p',w,h,n],label+' stream');
  assert.equal(info.frames.length,n,label+' frame count');assert.ok(info.frames.every((f,i)=>Math.abs(Number(f.best_effort_timestamp_time)-i/30)<1e-5),label+' frame PTS');
  const center=[...execFileSync(ff,['-v','error','-i',file,'-frames:v','1','-vf',`crop=2:2:${w/2}:${h/2},format=rgb24`,'-f','rawvideo','-']).subarray(0,3)];
  const a=JSON.parse(execFileSync(fp,['-v','error','-select_streams','a:0','-show_streams','-of','json',file],{encoding:'utf8'})).streams[0];
  assert.deepEqual([a.codec_name,a.sample_rate,a.channels],['aac','48000',2]);
  return {center,pcm:execFileSync(ff,['-v','error','-i',file,'-vn','-f','s16le','-'])};
}
(async()=>{
  assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
  let c;try{
    c=await launch();const p=c.page,src=path.join(c.store,'source.mp4');
    execFileSync(ff,['-v','error','-f','lavfi','-i','color=0x674ab4:s=1280x720:r=30:d=0.6','-f','lavfi','-i','sine=frequency=440:sample_rate=48000:duration=0.6','-c:v','libx264','-pix_fmt','yuv420p','-threads','1','-c:a','aac','-ac','2','-movflags','+faststart',src]);
    const original=fs.readFileSync(src);proof(src,1280,720,18,'independent source');
    await p.goto(c.info,{waitUntil:'networkidle0'});
    // Capture the actual fetch response before DevTools can evict uploaded
    // request/response data from its inspector cache; preserve the UI call.
    await p.evaluate(()=>{
      const fetchOriginal=window.fetch.bind(window);
      window.fetch=async (...args)=>{
        const response=await fetchOriginal(...args);
        if(new URL(args[0],location.href).pathname==='/api/assets'&&args[1]?.method==='POST')
          window.__hardwareProxyUploaded={status:response.status,body:await response.clone().json()};
        return response;
      };
    });
    await (await p.$('#media-input')).uploadFile(src);
    await p.waitForFunction(()=>window.__hardwareProxyUploaded);
    const upload=await p.evaluate(()=>window.__hardwareProxyUploaded);assert.equal(upload.status,201,JSON.stringify(upload.body));
    const {asset}=upload.body,id=asset.id;
    assert.match(id,/^[A-Za-z0-9_-]{1,64}$/);assert.deepEqual([asset.width,asset.height,asset.duration],[1280,720,.6]);
    const card='.asset-card[data-asset-id="'+id+'"]';
    await p.waitForSelector(card+' .hardware-proxy-asset');
    const local=path.join(c.store,'media',id+'.mp4'),software=path.join(c.store,'media',id+'.proxy.mp4');
    const registered=JSON.parse(fs.readFileSync(path.join(c.store,'media',id+'.json'),'utf8'));
    assert.equal(registered.id,id);assert.equal(registered.filename,id+'.mp4');assert.deepEqual(fs.readFileSync(local),original);
    assert.ok(!fs.existsSync(software),'fresh exact asset must have no prior proxy');
    const requestFor=(r,route)=>new URL(r.url()).pathname===route&&r.request().method()==='POST';
    const legacy=p.waitForResponse(r=>requestFor(r,'/api/proxy'));
    await p.click(card+' .proxy-asset');const legacyResponse=await legacy;
    assert.equal(JSON.parse(legacyResponse.request().postData()).assetId,id,'software request asset');
    assert.equal(legacyResponse.status(),200,await legacyResponse.text());
    await p.waitForFunction(card=>document.querySelector(card+' .proxy-asset')?.textContent==='✓',{timeout:45000},card);
    const legacyStatus=await fetch(c.info+'api/proxy/'+id).then(r=>r.json());
    assert.deepEqual(legacyStatus,{state:'complete',proxyUrl:'/proxy/'+id});
    const old=fs.readFileSync(software),legacyServed=Buffer.from(await fetch(new URL(legacyStatus.proxyUrl,c.info)).then(r=>r.arrayBuffer()));
    assert.deepEqual(legacyServed,old,'legacy served exact cache');
    const b=proof(software,960,540,18,'legacy software proxy');
    const pending=p.waitForResponse(r=>requestFor(r,'/api/hardware-proxy'),{timeout:45000});
    await p.click(card+' .hardware-proxy-asset');const response=await pending;
    assert.deepEqual(JSON.parse(response.request().postData()),{assetId:id,mode:'h264Hardware'},'hardware request asset');
    assert.equal(response.status(),200,await response.text());
    const result=await response.json();assert.equal(result.encoder,'h264_videotoolbox');assert.equal(result.hardwareOnly,true);assert.equal(result.cacheReused,false);assert.equal(result.sourceSha256,sha(original));
    await p.waitForFunction(card=>document.querySelector(card+' .hardware-proxy-asset')?.getAttribute('aria-pressed')==='true',{},card);
    const served=Buffer.from(await fetch(new URL(result.hardwareProxyUrl,c.info)).then(async r=>{assert.equal(r.status,200);return r.arrayBuffer();}));
    assert.equal(sha(served),result.outputSha256);const hw=path.join(c.store,'hw-proof.mp4');fs.writeFileSync(hw,served);
    const a=proof(hw,960,540,18,'hardware proxy');
    assert.ok(a.center.every((x,i)=>Math.abs(x-b.center[i])<=6));assert.deepEqual(a.pcm,b.pcm);
    await p.click(card+' .asset-info');await p.waitForFunction(url=>[...document.querySelectorAll('video')].some(x=>x.src.endsWith(url)&&x.readyState>=2),{},result.hardwareProxyUrl);
    await p.click('#source-close');await p.waitForFunction(()=>!document.querySelector('#source-overlay').open);
    await p.click(card+' .hardware-proxy-asset');await p.waitForFunction(card=>document.querySelector(card+' .hardware-proxy-asset')?.getAttribute('aria-pressed')==='false',{},card);
    const reused=await post(c,id);assert.equal(reused.status,200);assert.equal(reused.body.cacheReused,true);assert.equal(reused.body.hardwareProxyUrl,result.hardwareProxyUrl);
    assert.deepEqual(fs.readFileSync(software),old);assert.deepEqual(fs.readFileSync(local),original);
    assert.equal((await post(c,id,'auto')).status,400);
    // Same-size source/output tampering refuses serving, never silently repairs cache.
    const bad=Buffer.from(original);bad[bad.length-10]^=1;fs.writeFileSync(local,bad);
    assert.notEqual((await fetch(new URL(result.hardwareProxyUrl,c.info))).status,200);fs.writeFileSync(local,original);
    const cache=path.join(c.store,'media','.hardware-proxy-v1'),key=result.hardwareProxyUrl.split('/').pop();const video=path.join(cache,id+'.'+key+'.mp4');
    const receipt=JSON.parse(fs.readFileSync(path.join(cache,id+'.'+key+'.json'),'utf8'));assert.equal(receipt.sourceSha256,sha(original));assert.equal(receipt.outputSha256,sha(served));assert.deepEqual(receipt.clock,{frames:18,audioChannels:2});
    const corrupt=Buffer.from(served);corrupt[corrupt.length-10]^=1;fs.writeFileSync(video,corrupt);
    assert.notEqual((await fetch(new URL(result.hardwareProxyUrl,c.info))).status,200);
    assert.equal((await post(c,id)).status,400);assert.deepEqual(fs.readFileSync(video),corrupt);assert.deepEqual(fs.readFileSync(software),old);
    console.log('Native separate H.264 VT proxy: exact uploaded asset, source/legacy/hardware each 18 frames, real clock, PCM, RGB, explicit selection/reuse, original/software preserved, source/output tamper refused.');
  }finally{if(c)await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});

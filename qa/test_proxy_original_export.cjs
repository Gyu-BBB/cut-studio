const assert=require('node:assert/strict'), fs=require('node:fs'), path=require('node:path'),
  {execFileSync}=require('node:child_process'), {createHash}=require('node:crypto');
const {launch}=require('./test_audio_meter_browser.cjs');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg', probe=process.env.FFPROBE||'/opt/homebrew/bin/ffprobe';
const sha=data=>createHash('sha256').update(data).digest('hex');
const run=(prog,args)=>execFileSync(prog,args,{maxBuffer:12*1024*1024});
const sampleColor=(rgb,k)=>({
 red: rgb[0]>235&&rgb[1]<20&&rgb[2]<20,
 lime: rgb[0]<20&&rgb[1]>235&&rgb[2]<20,
 cyan: rgb[0]<20&&rgb[1]>235&&rgb[2]>235,
})[k];
function makeVideo(file,picture,hz,size='1280x720'){
 run(ff,['-v','error','-y','-f','lavfi','-i',picture.replace('{size}',size),
   '-f','lavfi','-i','aevalsrc=0.24*sin(2*PI*'+hz+'*t)|0.24*sin(2*PI*'+hz+'*t):s=48000',
   '-t','3.2','-c:v','libx264','-threads','2','-preset','ultrafast','-pix_fmt','yuv420p',
   '-c:a','aac','-b:a','128k','-movflags','+faststart',file]);
}
function ffprobe(file){
 const streams=JSON.parse(run(probe,['-v','error','-count_frames','-show_streams','-of','json',file])).streams;
 return {v:streams.find(x=>x.codec_type==='video'),a:streams.find(x=>x.codec_type==='audio')};
}
function magnitude(raw,f){
 let sin=0,cos=0;
 for(let i=0;i<raw.length/4;i++){const v=raw.readFloatLE(i*4),theta=i*2*Math.PI*f/8000;sin+=v*Math.sin(theta);cos+=v*Math.cos(theta);}
 return Math.hypot(sin,cos)*8/raw.length;
}
function measure(file,t,frames){
 const {v,a}=ffprobe(file);
 assert.equal(v.codec_name,'h264');assert.equal(a.codec_name,'aac');
 assert.equal(v.width,1280);assert.equal(v.height,720);assert.equal(v.avg_frame_rate,'30/1');
 assert.equal(Number(v.nb_read_frames),frames);assert.equal(Number(v.start_time),0);
 assert.ok(Math.abs(Number(v.duration)-frames/30)<1e-5);
 assert.equal(Number(a.start_time),0);
 assert.ok(Math.abs(Number(a.duration)-frames/30)<.03);
 const fullPcm=run(ff,['-v','error','-i',file,'-vn','-ac','1','-ar','8000','-f','f32le','-']);
 const audio=fullPcm.subarray(Math.round(.04*8000)*4,Math.round(.35*8000)*4);
 const originalAmp=magnitude(audio,431),proxyAmp=magnitude(audio,913);
 assert.ok(originalAmp>.16&&proxyAmp<.01,JSON.stringify({originalAmp,proxyAmp}));
 const px=t.map(at=>[...run(ff,['-v','error','-ss',String(at),'-i',file,'-frames:v','1',
   '-vf','crop=2:2:640:360,format=rgb24','-f','rawvideo','-']).subarray(0,3)]);
 assert.ok(sampleColor(px[0],'red')&&sampleColor(px[1],'cyan'),JSON.stringify(px));
 const vHash=sha(run(ff,['-v','error','-i',file,'-map','0:v:0','-f','framemd5','-']));
 return {vHash,aHash:sha(fullPcm),frames:+v.nb_read_frames,seconds:+v.duration,px,originalAmp,proxyAmp};
}
(async()=>{
 const c=await launch(),p=c.page;
 try{
  const input=path.join(c.store,'original-431.mp4');
  makeVideo(input,"color=red:s={size}:r=30,drawbox=x=0:y=0:w=iw:h=ih:color=cyan:t=fill:enable='gte(t,1.5)'",431);
  const cdp=await p.createCDPSession();await cdp.send('Network.enable');await cdp.send('Network.setCacheDisabled',{cacheDisabled:true});
  await p.evaluateOnNewDocument(()=>{
   const make=AudioContext.prototype.createMediaElementSource;
   window.mediaSourceAudits=[];
   AudioContext.prototype.createMediaElementSource=function(media){
    const node=make.call(this,media), a=this.createAnalyser();
    a.fftSize=4096;node.connect(a);
    window.mediaSourceAudits.push({media,a,sampleRate:this.sampleRate});
    return node;
   };
  });
  await p.goto(c.info,{waitUntil:'networkidle0'});await p.waitForSelector('.tl-clip');
  await p.click('#project-new');await p.select('#new-project-form [name=profile]','1280x720');await p.click('#new-project-form button[type=submit]');
  await p.waitForFunction(()=>!document.querySelector('#new-overlay').open);
  const uploading=p.waitForResponse(r=>r.url().endsWith('/api/assets')&&r.request().method()==='POST');
  await (await p.$('#media-input')).uploadFile(input);
  const uploaded=await uploading;
  assert.equal(uploaded.status(),201);
  const uploadedCard=await p.waitForFunction(name=>[...document.querySelectorAll('.asset-card')]
    .find(e=>e.querySelector('.asset-name')?.textContent===name)?.dataset.assetId,{},path.basename(input));
  const id=await uploadedCard.jsonValue();
  const card='.asset-card[data-asset-id="'+id+'"]';
  await p.waitForSelector(card+' .asset-add',{visible:true});
  async function clickCardButton(selector){
   const hit=await p.$eval(selector,e=>{
    e.scrollIntoView({block:'nearest',inline:'nearest'});
    const r=e.getBoundingClientRect();
    const target=document.elementFromPoint(r.x+r.width/2,r.y+r.height/2);
    return target===e||e.contains(target);
   });
   assert.ok(hit,'Clickable media card button is covered: '+selector);
   await p.click(selector);
  }
  await clickCardButton(card+' .asset-add');
  await p.waitForSelector('.tl-clip[data-kind=video]');

  const edit=async(k,v)=>p.$eval('[data-clip-field="'+k+'"]',(e,v)=>{e.value=String(v);e.dispatchEvent(new Event('change',{bubbles:true}));},v);
  await edit('duration',2);await edit('sourceIn',.5);
  assert.equal(await p.$eval('[data-clip-field=sourceIn]',e=>+e.value),.5);
  await clickCardButton(card+' .proxy-asset');
  await p.waitForFunction(card=>document.querySelector(card+' .proxy-asset')?.textContent==='✓',{timeout:25000},card);
  const generated=path.join(c.store,'media',id+'.proxy.mp4');
  const actual=ffprobe(generated);
  assert.equal(actual.v.width,960);assert.equal(actual.v.height,540);assert.equal(actual.a.codec_name,'aac');
  // Make substitution audibly and visibly detectable without touching a real project.
  // Only replace the proxy in this per-test isolated root; the original is kept byte-for-byte.
  const different=path.join(c.store,'test-proxy-913.mp4');
  makeVideo(different,'color=lime:s={size}:r=30',913,'960x540');
  fs.renameSync(different,generated);
  const originalName=JSON.parse(fs.readFileSync(path.join(c.store,'media',id+'.json'))).filename;
  const original=path.join(c.store,'media',originalName);
  assert.equal(sha(fs.readFileSync(original)),sha(fs.readFileSync(input)));
  const seek=async t=>{
    const xy=await p.$eval('.tl-ruler .tl-line',(e,t)=>{
      const r=e.getBoundingClientRect();return [r.left+t*Number(document.querySelector('#timeline-zoom').value),r.top+r.height/2];
    },t);await p.mouse.click(...xy);
  };
  const preview=async(pathPrefix,pixel,hz)=>{
    await seek(.1);await p.click('#playback-toggle');
    const view=await p.waitForFunction((prefix,pixel,hz)=>{
      const m=window.mediaSourceAudits.findLast(x=>x.media.src&&new URL(x.media.src).pathname.startsWith(prefix));
      if(!m||m.media.paused||m.media.currentTime<.65)return false;
      const c=document.querySelector('#viewer-canvas'), px=[...c.getContext('2d').getImageData(c.width/2,c.height/2,1,1).data].slice(0,3);
      window.lastProxyCanvas={px,pixel,time:m.media.currentTime};
      if(pixel==='red'?px[0]<185||px[1]>55||px[2]>55:px[0]>55||px[1]<185||px[2]>55)return false;
      const buf=new Float32Array(m.a.fftSize);m.a.getFloatTimeDomainData(buf);
      const mag=f=>{
        let s=0, co=0;for(let i=0;i<buf.length;i++){const t=i*2*Math.PI*f/m.sampleRate;s+=buf[i]*Math.sin(t);co+=buf[i]*Math.cos(t);}
        return Math.hypot(s,co)*2/buf.length;
      };
      const amp=mag(hz),other=mag(hz===431?913:431);
      window.lastProxyDebug={px,amp,other,hz,sampleRate:m.sampleRate,url:m.media.src,time:m.media.currentTime,muted:m.media.muted};
      return amp>.1&&other<.03?{px,amp,other,src:new URL(m.media.src).pathname,width:m.media.videoWidth,time:m.media.currentTime}:false;
    },{timeout:5000},pathPrefix,pixel,hz).then(x=>x.jsonValue()).catch(async e=>{
      console.error(await p.evaluate(()=>({last:window.lastProxyDebug, canvas:window.lastProxyCanvas, media:window.mediaSourceAudits.map(x=>({
        src:x.media.src,time:x.media.currentTime,paused:x.media.paused,width:x.media.videoWidth,error:x.media.error?.message,
      })), status:document.querySelector('#project-status')?.textContent,
      time:document.querySelector('#playhead-time')?.textContent, clips:[...document.querySelectorAll('.tl-clip')].map(e=>e.style.width)})));
      throw e;
    });
    assert.equal(view.width,pathPrefix==='/media/'?1280:960);
    await p.click('#playback-toggle');
    return view;
  };
  const mark=async(k,t)=>{await seek(t);await p.click('#sequence-marks');await p.click('#range-'+k);await p.click('#marks-close');};
  await mark('in',.9);await mark('out',1.4);
  const output=async range=>{
    if(range)await p.click('#sequence-marks');
    const route=range?'/api/render-range':'/api/render';
    const receipt=p.waitForResponse(r=>r.request().method()==='POST'&&new URL(r.url()).pathname===route);
    const old=await p.$eval('#export-link',e=>e.getAttribute('href'));
    await p.click(range?'#range-export':'#project-export');
    const r=await receipt;assert.equal(r.status(),202,await r.text());
    const job=await r.json();assert.equal(job.encodingRoute.encoder,'libx264');
    await p.waitForFunction(previous=>{
      const a=document.querySelector('#export-link');
      return !a.hidden&&a.getAttribute('href')!==previous||document.querySelector('#project-status').dataset.state==='error';
    },{timeout:30000},old);
    if(await p.$eval('#export-link',e=>e.hidden))throw Error(await p.$eval('#export-status',e=>e.textContent));
    const file=path.join(c.store,'exports',await p.$eval('#export-link',e=>e.download));
    return (range?measure(file,[0,.4],15):measure(file,[.9,1.1],60));
  };
  const off=await preview('/media/','red',431),fullOff=await output(false),rangeOff=await output(true);
  await p.click('#proxy-mode');
  const on=await preview('/proxy/','lime',913),fullOn=await output(false),rangeOn=await output(true);
  assert.deepEqual(fullOn,fullOff);assert.deepEqual(rangeOn,rangeOff);
  await p.click('#project-save');await p.waitForFunction(()=>document.querySelector('#project-status').textContent.includes('저장했어요'));
  const pid=await p.evaluate(()=>localStorage.getItem('cutStudioLast'));
  const doc=JSON.parse(fs.readFileSync(path.join(c.store,'projects',pid+'.cutstudio.json')));
  assert.equal(doc.assets[0].proxyUrl,'/proxy/'+id);
  await p.reload({waitUntil:'networkidle0'});await p.waitForSelector('.tl-clip[data-kind=video]');
  assert.ok(await p.$eval('#proxy-mode',e=>e.checked));
  const onReopen=await preview('/proxy/','lime',913);
  await p.click('#proxy-mode');const again=await preview('/media/','red',431);
  const stash=path.join(c.store,'original-stash.mp4'),before=fs.readdirSync(path.join(c.store,'exports')).length;
  fs.renameSync(original,stash);
  try{
    assert.ok(fs.existsSync(generated));
    for(const route of ['/api/render','/api/render-range']){
      const rejected=await p.evaluate(async ({route,doc})=>{
        const r=await fetch(route,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},
          body:JSON.stringify({...doc,exportFormat:'mp4'})});
        return {status:r.status,body:await r.json()};
      },{route,doc});
      assert.equal(rejected.status,400);assert.match(rejected.body.error,/보관함에 없는 파일/);
    }
    assert.equal(fs.readdirSync(path.join(c.store,'exports')).length,before);
  }finally{fs.renameSync(stash,original);}
  assert.equal(sha(fs.readFileSync(original)),sha(fs.readFileSync(input)));
  assert.deepEqual(c.errors,[]);
  console.log('PASS Chrome proxy playback and original-only full/range H.264/AAC decoded parity + missing-source refusal',
              JSON.stringify({off,on,onReopen,again,fullOff,rangeOff}));
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1});

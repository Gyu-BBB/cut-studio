const fs=require('node:fs'),path=require('node:path'),{execFileSync}=require('node:child_process'),assert=require('node:assert/strict');
const {launch}=require('./test_audio_meter_browser.cjs');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg', probe=process.env.FFPROBE||'/opt/homebrew/bin/ffprobe';
const luminance=[0,18,100,300,600,1000], w=384,h=96;
function st2084(nits){
  const m1=2610/16384,m2=2523/32,c1=3424/4096,c2=2413/128,c3=2392/128;
  const y=(nits/10000)**m1;
  return ((c1+c2*y)/(1+c3*y))**m2;
}
function expected(nits){
  const x=nits/100,j=.3,p=10,a=-j*j*(p-1)/(j*j-2*j+p),b=(j*j-2*j*p+p)/(p-1);
  const y=x<=j?x:(b*b+2*b*j+j*j)/(b-a)*(x+a)/(x+b);
  return Math.round(16+219*y**(1/2.4));
}
function video(f, transfer){
  const raw=Buffer.alloc(w*h*3);
  for(let i=0;i<w*h;i++)raw.writeUInt16LE(Math.round(64+876*st2084(luminance[Math.floor((i%w)/64)])),i*2);
  for(let i=w*h;i<w*h*1.5;i++)raw.writeUInt16LE(512,i*2);
  execFileSync(ff,['-v','error','-f','rawvideo','-pix_fmt','yuv420p10le','-s',w+'x'+h,'-r','30','-i','pipe:0',
    '-f','lavfi','-i','sine=frequency=430:sample_rate=48000','-t','0.5','-c:v','libx265','-x265-params',`log-level=error:lossless=1:colorprim=9:transfer=${transfer==='smpte2084'?16:18}:colormatrix=9`,
    '-color_range','tv','-color_primaries','bt2020','-color_trc',transfer,'-colorspace','bt2020nc','-tag:v','hvc1','-c:a','aac',f],{input:Buffer.concat(Array(15).fill(raw))});
}
function streams(f){return JSON.parse(execFileSync(probe,['-v','error','-show_streams','-of','json',f])).streams;}
function chart(file,W,H){
  const y=execFileSync(ff,['-v','error','-i',file,'-frames:v','1','-vf','extractplanes=y','-f','rawvideo','-']);
  return luminance.map((_,i)=>y[Math.floor(H/2)*W+Math.floor((i+.5)*W/6)]);
}
(async()=>{
 const c=await launch(), p=c.page;
 try {
  const source=path.join(c.store,'pq.mp4'), hlg=path.join(c.store,'hlg.mp4');
  video(source,'smpte2084');video(hlg,'arib-std-b67');
  const original=fs.readFileSync(source);
  assert.deepEqual(['color_primaries','color_transfer','color_space','color_range','pix_fmt'].map(k=>streams(source)[0][k]),['bt2020','smpte2084','bt2020nc','tv','yuv420p10le']);
  await p.goto(c.info,{waitUntil:'networkidle0'});await p.waitForSelector('.tl-clip');
  await p.click('#project-new');await p.select('#new-project-form [name=profile]','1280x720');await p.click('#new-project-form button[type=submit]');
  async function upload(selector, file, status) {
    const response=p.waitForResponse(r=>r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/assets');
    await (await p.$(selector)).uploadFile(file);const r=await response;
    assert.equal(r.status(),status);return await p.$eval("#project-status",e=>e.textContent);
  }
  assert.match(JSON.stringify(await upload('#media-input',source,400)),/HDR은 일반/);
  assert.match(JSON.stringify(await upload('#media-pq-input',hlg,400)),/BT.2020 PQ/);
  assert.equal(await p.$$eval('.asset-card',items=>items.length),0);
  const chooser=p.waitForFileChooser();await p.click('#import-pq-sdr');
  const response=p.waitForResponse(r=>r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/assets');
  await (await chooser).accept([source]);const r=await response;assert.equal(r.status(),201,await p.$eval('#project-status',e=>e.textContent));
  await p.waitForSelector('.asset-card');
  const id=await p.$eval('.asset-card',e=>e.dataset.assetId), asset=JSON.parse(fs.readFileSync(path.join(c.store,'media',id+'.json'))),stored=asset;
  const derived=path.join(c.store,'media',stored.filename);
  assert.deepEqual(fs.readFileSync(source),original);
  assert.deepEqual(asset.colorConversion.input,{color_primaries:'bt2020',color_transfer:'smpte2084',color_space:'bt2020nc',color_range:'tv',pix_fmt:'yuv420p10le'});
  assert.equal(asset.previewUrl,undefined);
  const vt=streams(derived)[0];assert.deepEqual(['color_primaries','color_transfer','color_space','color_range','pix_fmt'].map(k=>vt[k]),['bt709','bt709','bt709','tv','yuv420p']);
  const srcSamples=chart(derived,w,h), expectedY=luminance.map(expected);
  srcSamples.forEach((v,i)=>assert.ok(Math.abs(v-expectedY[i])<=4,JSON.stringify({srcSamples,expectedY})));
  assert.ok(srcSamples[3]<srcSamples[4]&&srcSamples[4]<srcSamples[5]&&srcSamples[5]<=235);
  const audio=(f)=>execFileSync(ff,['-v','error','-i',f,'-vn','-f','s16le','-']);
  assert.deepEqual(audio(derived),audio(source));
  await p.click('.asset-info');await p.waitForFunction(()=>document.querySelector('#source-screen video')?.readyState>=2);
  await p.click('#source-metadata summary');const info=await p.$eval('#source-metadata-values',e=>e.innerText);
  assert.match(info,/smpte2084/);assert.match(info,/bt709/);assert.match(info,/Möbius/);
  const samples=await p.$eval('#source-screen video',async e=>{
    await Promise.race([new Promise(resolve=>{e.addEventListener('seeked',resolve,{once:true});e.currentTime=.18;}),new Promise(resolve=>setTimeout(resolve,800))]);
    const c=document.createElement('canvas');c.width=e.videoWidth;c.height=e.videoHeight;
    const ctx=c.getContext('2d');ctx.drawImage(e,0,0);return Array.from({length:6},(_,i)=>ctx.getImageData(32+i*64,48,1,1).data[0]);
  });
  assert.ok(samples[2]<samples[3]&&samples[3]<samples[4]&&samples[4]<samples[5],JSON.stringify(samples));
  await p.click('#source-close');await p.click('.asset-add');await p.waitForSelector('.tl-clip[data-kind=video]');
  await p.click('#project-save');await p.waitForFunction(()=>document.querySelector('#project-status').textContent.includes('저장했어요'));
  await p.click("#project-export");
  await p.waitForFunction(()=>!document.querySelector('#export-link').hidden,{timeout:30000});
  const out=path.join(c.store,'exports',await p.$eval('#export-link',e=>e.download));
  const outY=chart(out,1280,720);
  outY.forEach((v,i)=>assert.ok(Math.abs(v-srcSamples[i])<=5,JSON.stringify({outY,srcSamples})));
  assert.ok(!['smpte2084','arib-std-b67'].includes(streams(out)[0].color_transfer));
  assert.match(JSON.stringify(await upload('#media-pq-input',derived,400)),/BT.2020 PQ/);
  await upload('#media-input',derived,201);
  await p.waitForFunction(()=>document.querySelectorAll('.asset-card').length===2);
  const last=await p.$$eval('.asset-card',es=>es[1].dataset.assetId);
  const sdr=JSON.parse(fs.readFileSync(path.join(c.store,'media',last+'.json')));
  assert.equal(sdr.colorConversion,undefined);
  assert.deepEqual(fs.readFileSync(path.join(c.store,'media',sdr.filename)),fs.readFileSync(derived));
  console.log({expectedY,srcSamples,browserRGB:samples,outY,outputTransfer:streams(out)[0].color_transfer||'untagged'});
  assert.deepEqual(c.errors,[]);
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});

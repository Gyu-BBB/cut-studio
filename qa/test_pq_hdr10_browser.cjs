'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process'),{launch}=require('./test_audio_meter_browser.cjs');
const ff='/opt/homebrew/bin/ffmpeg',fp='/opt/homebrew/bin/ffprobe';
const w=512,h=64,nitCases={1000:[0,18,100,330,600,780,900,1000],4000:[0,18,100,330,1000,1400,2200,4000]},modes=[
 ['P3-D65','G(13250,34500)B(7500,3000)R(34000,16000)'],
 ['BT.2020-D65','G(8500,39850)B(6550,2300)R(35400,14600)'],
];
function st2084(n){
 const y=(n/10000)**(2610/16384);
 return ((3424/4096+2413/128*y)/(1+2392/128*y))**(2523/32);
}
function oracle(n,peak){
 const x=n/100,j=.3,p=peak/100,a=-j*j*(p-1)/(j*j-2*j+p),b=(j*j-2*j*p+p)/(p-1);
 return Math.round(16+219*Math.min(1,x<=j?x:(b+j)**2/(b-a)*(x+a)/(x+b))**(1/2.4));
}
function chart(file,primaries,{white='15635,16450',peak=1000,cll=peak,fall=400},land=nitCases[peak]||nitCases[1000]){
 const raw=Buffer.alloc(w*h*3);
 for(let i=0;i<w*h;i++)raw.writeUInt16LE(Math.round(64+876*st2084(land[Math.floor(i%w/64)])),i*2);
 for(let i=w*h;i<w*h*1.5;i++)raw.writeUInt16LE(512,i*2);
 const md=primaries+'WP('+white+')L('+peak*10000+',50)';
 execFileSync(ff,['-v','error','-f','rawvideo','-pix_fmt','yuv420p10le','-s',w+'x'+h,'-r','30','-i','pipe:0',
  '-f','lavfi','-i','sine=frequency=290:sample_rate=48000:d=0.2',
  '-t','0.2','-c:v','libx265','-threads','1','-x265-params',
  'pools=1:frame-threads=1:log-level=error:lossless=1:hdr10=1:master-display='+md+':max-cll='+cll+','+fall+':colorprim=9:transfer=16:colormatrix=9',
  '-tag:v','hvc1','-color_range','tv','-color_primaries','bt2020','-color_trc','smpte2084','-colorspace','bt2020nc',
  '-c:a','aac','-movflags','+write_colr+faststart',file],{input:Buffer.concat(Array(6).fill(raw))});
}
const pcm=f=>execFileSync(ff,['-v','error','-i',f,'-vn','-f','s16le','-']);
const info=(f,args)=>JSON.parse(execFileSync(fp,['-v','error',...args,'-of','json',f]));
(async()=>{
 const c=await launch(),p=c.page;
 try{
  await p.goto(c.info,{waitUntil:'networkidle0'});await p.click('#project-new');
  await p.select('#new-project-form [name=profile]','1280x720');await p.click('#new-project-form button[type=submit]');
  const download=path.join(c.store,'dl');fs.mkdirSync(download);
  await (await p.createCDPSession()).send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:download});
  const media=path.join(c.store,'media');
  const post=async(file,expected)=>{
   const r=p.waitForResponse(r=>r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/assets');
   await (await p.$('#media-pq-input')).uploadFile(file);
   const response=await r;
   assert.equal(response.status(),expected,await p.$eval('#project-status',e=>e.textContent));
  };
  for(const [label,primaries] of modes)for(const peak of [1000,4000]){
   const land=nitCases[peak],base=label+'-'+peak,fall=Math.ceil(land.reduce((n,v)=>n+v,0)/land.length);
   const src=path.join(c.store,base+'.mp4');chart(src,primaries,{peak,fall});
   const source=fs.readFileSync(src), input=info(src,['-select_streams','v:0','-show_frames']);
   for(const f of input.frames){
    assert.ok(f.side_data_list?.some(s=>s.side_data_type==='Mastering display metadata'&&s.max_luminance===String(peak*10000)+'/10000'));
    assert.ok(f.side_data_list?.some(s=>s.side_data_type==='Content light level metadata'&&s.max_content===peak&&s.max_average===fall));
   }
   await post(src,201);
   const name=base+' [SDR].mp4', sel='.asset-card';
   await p.waitForFunction((sel,n)=>[...document.querySelectorAll(sel)].some(e=>e.querySelector('.asset-name').textContent===n),{},sel,name);
   const id=await p.$$eval(sel,(es,n)=>es.find(e=>e.querySelector('.asset-name').textContent===n).dataset.assetId,name);
   const meta=JSON.parse(fs.readFileSync(path.join(media,id+'.json')));
   assert.deepEqual(meta.colorConversion.mastering,{primaries:label,minimumNits:.005,peakNits:peak,maxContentNits:peak,maxAverageNits:fall});
   assert.equal(meta.colorConversion.referencePeakNits,peak);
   const stored=path.join(media,meta.filename), out=info(stored,['-select_streams','v:0','-show_streams','-show_frames']);
   assert.deepEqual(out.frames.map(f=>f.best_effort_timestamp),input.frames.map(f=>f.best_effort_timestamp));
   for(const f of [out.streams[0],...out.frames]){
    assert.deepEqual([f.color_primaries,f.color_transfer,f.color_space,f.color_range,f.pix_fmt],['bt709','bt709','bt709','tv','yuv420p']);
    assert.ok(!f.side_data_list?.some(s=>/mastering|content light|dolby/i.test(s.side_data_type)));
   }
   const pixels=execFileSync(ff,['-v','error','-i',stored,'-frames:v','1','-pix_fmt','yuv420p','-f','rawvideo','-']);
   const values=land.map((_,i)=>pixels[32*w+i*64+32]), worst=Math.max(...values.map((x,i)=>Math.abs(x-oracle(land[i],peak))));
   assert.ok(worst<=3,JSON.stringify({values,worst}));
   if(peak===4000){
    const bright=values.slice(4);
    assert.ok(bright.every((v,i)=>i===0||v>bright[i-1]),JSON.stringify(bright));
    // The 1000-nit map would clip the 1000..4000 chart together at SDR white.
    assert.ok(bright[0]<=232&&bright.at(-1)>=234);
   }
   assert.deepEqual(pcm(stored),pcm(src));
   await p.$eval('[data-asset-id="'+id+'"] .asset-info',e=>e.click());
   await p.click('#source-metadata summary');
   const words=await p.$eval('#source-metadata-values',e=>e.innerText);
   assert.ok(words.includes('PQ '+peak+'니트 기준')&&words.includes('최대 '+peak+'니트 · MaxCLL '+peak+' · MaxFALL '+fall),words);
   await p.click('.source-download-pq-sdr');
   for(let i=0;i<80&&!fs.existsSync(path.join(download,name));i++)await new Promise(r=>setTimeout(r,60));
   assert.deepEqual(fs.readFileSync(path.join(download,name)),fs.readFileSync(stored));
   await p.click('#source-close');
   assert.deepEqual(fs.readFileSync(src),source);
   console.log(base,JSON.stringify({values,worst}));
  }
  const old=fs.readdirSync(media).sort();
  for(const [name,options] of [['other-peak',{peak:2000}],['above-peak',{peak:4000,cll:4100}],['higher-cll',{cll:1200}],['wrong-white',{white:'15640,16450'}]]){
   const src=path.join(c.store,name+'.mp4');chart(src,modes[0][1],options);
   await post(src,400);
   await p.waitForFunction(()=>document.querySelector('#project-status').textContent.includes('정적 HEVC 태그만'));
  }
  assert.deepEqual(fs.readdirSync(media).sort(),old);
  assert.deepEqual(c.errors,[]);
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});

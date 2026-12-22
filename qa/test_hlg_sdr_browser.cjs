'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process'),{launch}=require('./test_audio_meter_browser.cjs');
const ff='/opt/homebrew/bin/ffmpeg',probe='/opt/homebrew/bin/ffprobe',py='/opt/homebrew/bin/python3';
const w=512,h=96,patches=[
 [64,512,512],[240,512,512],[502,512,512],[760,512,512],[940,512,512],
 [400,515,650],[492,600,410],[602,400,660]
];
const keys=['color_primaries','color_transfer','color_space','color_range','pix_fmt'];
const SDR=['bt709','bt709','bt709','tv','yuv420p'],HLG=['bt2020','arib-std-b67','bt2020nc','tv','yuv420p10le'];
function oracle([y,u,v],approximate=false){
  // Independently apply BT.2020 non-constant YUV, BT.2100 reference EOTF,
  // D65 linear gamut matrix, the declared Mobius curve and BT.1886 inverse.
  const limited=(y-64)/876, cb=(u-512)/896, cr=(v-512)/896;
  const r=limited+1.4746*cr,b=limited+1.8814*cb,g=(limited-.2627*r-.0593*b)/.678;
  const l=[r,g,b].map(e=>{const t=Math.max(0,e);return t<=.5?t*t/3:(Math.exp((t-.55991073)/.17883277)+.28466892)/12;});
  const multiplier=(.2627*l[0]+.678*l[1]+.0593*l[2])**.2;
  const ref=l.map(v=>approximate?10*v**1.2:10*v*multiplier);
  const rgb=[[1.660491,-.587641,-.072850],[-.124550,1.132900,-.008349],[-.018151,-.100579,1.118730]].map(
    row=>row.reduce((sum,co,i)=>sum+co*ref[i],0));
  const signal=Math.max(.000001,...rgb),j=.3,p=10,a=-j*j*(p-1)/(j*j-2*j+p),bb=(j*j-2*j*p+p)/(p-1);
  const mapped=signal<=j?signal:(bb+j)**2/(bb-a)*(signal+a)/(signal+bb);
  const [rr,gg,blue]=rgb.map(c=>Math.max(0,c*mapped/signal)**(1/2.4));
  const luma=.2126*rr+.7152*gg+.0722*blue;
  const clamp=(n,a,b)=>Math.round(Math.max(a,Math.min(b,n)));
  return [clamp(16+219*luma,16,235),clamp(128+224*(blue-luma)/1.8556,16,240),clamp(128+224*(rr-luma)/1.5748,16,240)];
}
function chart(f){
 const y=new Uint16Array(w*h),u=new Uint16Array(w*h/4),v=new Uint16Array(w*h/4);
 for(let i=0;i<y.length;i++)y[i]=patches[Math.floor((i%w)/64)][0];
 for(let i=0;i<u.length;i++){const patch=patches[Math.floor((i%(w/2))/32)];u[i]=patch[1];v[i]=patch[2];}
 const buf=Buffer.concat([y,u,v].map(a=>Buffer.from(a.buffer)));
 execFileSync(ff,['-v','error','-f','rawvideo','-pix_fmt','yuv420p10le','-s',w+'x'+h,'-r','30','-i','pipe:0',
    '-f','lavfi','-i','sine=frequency=347:sample_rate=48000','-t','0.2','-c:v','libx265',
    '-x265-params','log-level=error:pools=1:frame-threads=1:lossless=1:colorprim=9:transfer=18:colormatrix=9',
    '-color_range','tv','-color_primaries','bt2020','-color_trc','arib-std-b67','-colorspace','bt2020nc',
    '-tag:v','hvc1','-c:a','aac',f],{input:Buffer.concat(Array(6).fill(buf))});
}
const stream=(f)=>JSON.parse(execFileSync(probe,['-v','error','-show_streams','-of','json',f])).streams[0];
const audio=(f)=>execFileSync(ff,['-v','error','-i',f,'-vn','-f','s16le','-']);
(async()=>{
 const c=await launch(),p=c.page;
 try{
  const source=path.join(c.store,'hlg-chart.mp4');chart(source);
  const before=fs.readFileSync(source);
  assert.deepEqual(keys.map(k=>stream(source)[k]),HLG);
  await p.goto(c.info,{waitUntil:'networkidle0'});
  await p.click('#project-new');await p.select('#new-project-form [name=profile]','1280x720');
  await p.click('#new-project-form button[type=submit]');
  async function upload(selector,expectedStatus){
    const posted=p.waitForResponse(r=>r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/assets');
    await (await p.$(selector)).uploadFile(source);
    const r=await posted;assert.equal(r.status(),expectedStatus);
  }
  await upload('#media-input',400);
  await p.waitForFunction(()=>document.querySelector('#project-status').dataset.state==='error');
  assert.match(await p.$eval('#project-status',e=>e.textContent),/HDR은 일반/);
  const selection=p.waitForFileChooser();
  const posted=p.waitForResponse(r=>r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/assets');
  await p.click('#import-hlg-sdr');await (await selection).accept([source]);
  const response=await posted;
  assert.equal(response.status(),201,await p.$eval('#project-status',e=>e.textContent));
  await p.waitForSelector('.asset-card');
  const aid=await p.$eval('.asset-card',e=>e.dataset.assetId);
  const asset=JSON.parse(fs.readFileSync(path.join(c.store,'media',aid+'.json')));
  assert.deepEqual(keys.map(k=>asset.colorConversion.input[k]),HLG);
  assert.equal(asset.colorConversion.mode,'hlg-bt2020-reference-to-sdr-bt709-mobius-v1');
  const record=JSON.parse(fs.readFileSync(path.join(c.store,'media',asset.id+'.json')));
  const copy=path.join(c.store,'media',record.filename);
  assert.deepEqual(keys.map(k=>stream(copy)[k]),SDR);
  assert.equal(stream(copy).side_data_list,undefined);
  const samples=pixels=>patches.map((_,i)=>{
    const x=i*64+32,y=48;
    return [pixels[y*w+x],pixels[w*h+(y/2)*(w/2)+x/2],pixels[w*h*1.25+(y/2)*(w/2)+x/2]];
  });
  const got=samples(execFileSync(ff,['-v','error','-i',copy,'-frames:v','1','-pix_fmt','yuv420p','-f','rawvideo','-']));
  const filter=execFileSync(py,['-B','-c','import hdr_color;print(hdr_color.HLG_FILTER)']).toString().trim();
  const transformed=samples(execFileSync(ff,['-v','error','-filter_threads','1','-i',source,'-vf',filter,
    '-frames:v','1','-pix_fmt','yuv420p','-f','rawvideo','-']));
  const input=execFileSync(ff,['-v','error','-i',source,'-frames:v','1','-pix_fmt','yuv420p10le','-f','rawvideo','-']);
  const decoded=patches.map((p,i)=>{
    const x=i*64+32,y=48;
    return [input.readUInt16LE((w*y+x)*2),input.readUInt16LE((w*h+(y/2)*(w/2)+x/2)*2),
      input.readUInt16LE((w*h*1.25+(y/2)*(w/2)+x/2)*2)];
  });
  assert.deepEqual(decoded.slice(0,5),patches.slice(0,5));
  const expected=decoded.map(p=>oracle(p)),wrong=decoded.map(p=>oracle(p,true));
  const err=(one,two)=>Math.max(...one.flatMap((rgb,i)=>rgb.map((v,k)=>Math.abs(v-two[i][k]))));
  assert.ok(err(transformed,expected)<=2&&err(transformed,wrong)>=10&&err(got,transformed)<=3,
    JSON.stringify({decoded,got,transformed,expected,wrong}));
  assert.ok(got.slice(0,5).every(([y],i)=>i===0||y>got[i-1][0]));
  assert.deepEqual(audio(copy),audio(source));
  assert.deepEqual(fs.readFileSync(source),before);
  await p.waitForSelector('.asset-card[data-asset-id="'+aid+'"] .asset-info');
  await p.$eval('.asset-card[data-asset-id="'+aid+'"] .asset-info',b=>b.click());
  const opened=await p.$eval('#source-overlay',d=>({open:d.open,data:d.querySelector('#source-screen')?.innerHTML}));
  assert.ok(opened.open,JSON.stringify({opened,errors:c.errors}));
  await p.waitForSelector('#source-screen video',{timeout:5000});
  const mediaState=await p.$eval('#source-screen video',async v=>{
    v.preload='auto';v.muted=true;
    await Promise.race([v.play().catch(()=>{}),new Promise(r=>setTimeout(r,2500))]);
    v.pause();return {ready:v.readyState,src:v.currentSrc,error:v.error?.message,network:v.networkState,duration:v.duration};
  });
  assert.ok(mediaState.ready>=2,JSON.stringify(mediaState));
  await p.click('#source-metadata summary');
  const info=await p.$eval('#source-metadata-values',e=>e.innerText);
  assert.match(info,/arib-std-b67/);assert.match(info,/HLG 기준 화면/);assert.match(info,/bt709/);
  const display=await p.$eval('#source-screen video',e=>{
    const c=document.createElement('canvas');c.width=e.videoWidth;c.height=e.videoHeight;
    const ctx=c.getContext('2d');ctx.drawImage(e,0,0);return Array.from({length:5},(_,i)=>ctx.getImageData(i*64+32,48,1,1).data[0]);
  });
  assert.ok(display.every((v,i)=>i===0||v>display[i-1]));
  const dir=path.join(c.store,'downloads');fs.mkdirSync(dir);
  const cdp=await p.createCDPSession();await cdp.send('Page.setDownloadBehavior',{behavior:'allow',downloadPath:dir});
  await p.click('.source-download-hlg-sdr');
  for(let i=0;i<100&&!fs.existsSync(path.join(dir,asset.name));i++)await new Promise(r=>setTimeout(r,75));
  assert.deepEqual(fs.readFileSync(path.join(dir,asset.name)),fs.readFileSync(copy));
  assert.deepEqual(c.errors,[]);
  console.log('HLG chart and source provenance, reference vs approximate errors:',{got,expected,wrong,worst:err(got,expected),filterWorst:err(transformed,expected),approximate:err(transformed,wrong),display});
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});

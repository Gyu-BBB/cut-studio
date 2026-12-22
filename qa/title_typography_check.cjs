const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const {launch}=require('./test_audio_meter_browser.cjs');
const width=1280,height=720;
const ffmpeg=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
const wait=ms=>new Promise(r=>setTimeout(r,ms));
function bands(file,isStill){
 const p=execFileSync(ffmpeg,['-v','error','-i',file,'-frames:v','1','-pix_fmt','rgba','-f','rawvideo','-'],{maxBuffer:width*height*4+4096});
 assert.equal(p.length,width*height*4);
 let ranges=[];
 for(let y=0;y<height;y++){
  let min=width,max=0,count=0;
  for(let x=0;x<width;x++){
   const i=(y*width+x)*4;
   if(isStill?p[i+3]>128:p[i]>128){count++;min=Math.min(min,x);max=Math.max(max,x);}
  }
  if(!count)continue;
  if(!ranges.length||ranges.at(-1).bottom<y-5)ranges.push({left:min,right:max,top:y,bottom:y,count:0});
  const r=ranges.at(-1);
  r.left=Math.min(r.left,min);r.right=Math.max(r.right,max);r.bottom=y;r.count+=count;
 }
 return ranges;
}
(async()=>{
 const c=await launch(),p=c.page,downloads=path.join(c.store,'download');
 fs.mkdirSync(downloads);
 try{
  const session=await p.createCDPSession();
  await session.send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:downloads});
  const getFile=async(suffix)=>{
   for(let i=0;i<160;i++){
    const f=fs.readdirSync(downloads).find(f=>f.endsWith(suffix));if(f)return path.join(downloads,f);
    await wait(100);
   }
   throw new Error('No '+suffix+' download: '+await p.$eval('#export-status',e=>e.textContent));
  };
  const field=k=>'[data-clip-field="'+k+'"]';
  const set=(k,v)=>p.$eval(field(k),(e,v)=>{e.value=v;e.dispatchEvent(new Event('change',{bubbles:true}));},v);
  await p.goto(c.info);
  await p.waitForFunction(()=>document.title.includes('첫 편집'));
  await p.click('#project-new');await p.waitForSelector('#new-overlay[open]');
  await p.type('#new-project-form [name=name]','Title QA');
  await p.select('#new-project-form [name=profile]','1280x720');
  await p.click('#new-project-form button[type=submit]');
  await p.click('#add-text');await p.waitForSelector(field('text'));
  assert.match(await p.$eval(field('fontFamily'),e=>e.parentNode.textContent),/제목 글꼴/);
  assert.deepEqual(await p.$$eval(field('fontFamily')+' option',o=>o.map(e=>e.value)),['Apple SD Gothic Neo','AppleGothic','AppleMyungjo','Arial','Georgia','Times New Roman']);
  await set('text','한글 Title %{}\n짧은 글');
  await set('fontSize','70');
  await set('duration','0.5');
  await set('fontFamily','AppleMyungjo');
  await set('lineSpacing','42');
  const compare=async align=>{
    await set('textAlign',align);
    await p.click('#export-frame-png');const png=await getFile('.png');
    await p.click('#project-export');await p.waitForSelector('#export-link:not([hidden])',{timeout:25000});
    await p.click('#export-link');const mp4=await getFile('.mp4');
    const a=bands(png,true),b=bands(mp4,false);
    console.log(align,a,b);
    assert.equal(a.length,2);assert.equal(b.length,2);
    for(let i=0;i<2;i++){
      for(const k of ['left','right','top','bottom'])assert.ok(Math.abs(a[i][k]-b[i][k])<=20,align+' '+k+' '+JSON.stringify([a,b]));
      for(const sample of [a,b]){
       const r=sample[i],anchor=align==='left'?r.left:align==='right'?r.right:(r.left+r.right)/2;
       assert.ok(Math.abs(anchor-640)<=18,align+' anchor '+JSON.stringify(r));
       assert.ok(r.count>400);
      }
    }
    for(const sample of [a,b])assert.ok(sample[1].top-sample[0].top>=100);
    fs.unlinkSync(png);fs.unlinkSync(mp4);
    return a;
  };
  await compare('left');await compare('right');const serif=await compare('center');
  await set('fontFamily','AppleGothic');const sans=await compare('center');
  assert.notDeepEqual(sans,serif,'font selection changes glyph rendering');
  await set('fontFamily','AppleMyungjo');await set('textAlign','right');
  const saved=p.waitForResponse(r=>r.url().endsWith('/api/save')&&r.ok());
  await p.click('#project-save');await saved;
  const {projects}=await fetch(c.info+'api/projects').then(r=>r.json());
  const {project}=await fetch(c.info+'api/project/'+projects.find(x=>x.name==='Title QA').id).then(r=>r.json());
  assert.deepEqual([project.clips[0].fontFamily,project.clips[0].textAlign,project.clips[0].lineSpacing],['AppleMyungjo','right',42]);
  await p.reload();await p.waitForFunction(()=>document.title.includes('Title QA'));
  await p.click('.tl-clip[data-kind=text]');await p.waitForSelector(field('fontFamily'));
  await p.select('#ui-language','en');
  assert.match(await p.$eval(field('textAlign'),e=>e.parentNode.textContent),/Title alignment/);
  assert.deepEqual(await p.evaluate(()=>['fontFamily','textAlign','lineSpacing'].map(k=>document.querySelector('[data-clip-field="'+k+'"]').value)),['AppleMyungjo','right','42']);
  assert.deepEqual(c.errors,[]);
  console.log('PASS: real Chrome live title editor, KR/EN, save/reopen, downloaded PNG and decoded FFmpeg MP4 preserve font, left/center/right and line spacing.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});

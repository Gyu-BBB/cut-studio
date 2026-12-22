const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const {launch}=require('./test_audio_meter_browser.cjs');
const w=1280,h=720;
function inspect(file){
  const frame=[5,6,17,18,29,30,41,42], select='select='+frame.map(n=>'eq(n\\,'+n+')').join('+');
  const bytes=execFileSync('/opt/homebrew/bin/ffmpeg',['-v','error','-i',file,'-an','-vf',select,'-fps_mode','vfr','-pix_fmt','rgba','-f','rawvideo','-'],{maxBuffer:32*1024*1024});
  assert.equal(bytes.length,frame.length*w*h*4);
  return frame.map((f,i)=>{
    let count=0,xmin=w,ymin=h,xmax=0,ymax=0;const rows=new Set();
    for(let y=0;y<h;y++)for(let x=0;x<w;x++){
      const j=(i*w*h+y*w+x)*4;
      if(bytes[j+1]>120&&bytes[j]<90&&bytes[j+2]<90){count++;rows.add(y);xmin=Math.min(xmin,x);ymin=Math.min(ymin,y);xmax=Math.max(xmax,x);ymax=Math.max(ymax,y);}
    }
    const bands=[...rows].filter((y,j,a)=>!j||y-a[j-1]>10).length;
    return {f,count,xmin,xmax,ymin,ymax,bands};
  });
}
(async()=>{
 const c=await launch(),p=c.page, downloads=path.join(c.store,'download');
 fs.mkdirSync(downloads);
 try{
  const cd=await p.createCDPSession();await cd.send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:downloads});
  const download=async ext=>{for(let i=0;i<150;i++){const f=fs.readdirSync(downloads).find(f=>f.endsWith(ext));if(f)return path.join(downloads,f);await new Promise(r=>setTimeout(r,100));}throw Error('Missing '+ext);};
  const srt='1\n00:00:00,250 --> 00:00:00,750\n한글 자막\n\n2\n00:00:01,250 --> 00:00:01,750\nEnglish subtitle\n';
  const file=path.join(c.store,'bilingual.srt');fs.writeFileSync(file,srt,'utf8');
  await p.goto(c.info);await p.waitForFunction(()=>document.title.includes('첫 편집'));
  await p.click('#project-new');await p.waitForSelector('#new-overlay[open]');
  await p.type('#new-project-form [name=name]','Caption Style QA');
  await p.select('#new-project-form [name=profile]','1280x720');
  await p.select('#new-project-form [name=fps]','24');
  await p.click('#new-project-form button[type=submit]');
  await p.click('#add-text');await p.waitForSelector('.tl-clip[data-kind=text]');
  const picker=await p.$('#srt-file');await picker.uploadFile(file);
  await p.waitForFunction(()=>document.querySelectorAll('.tl-clip[data-kind=text]').length===3);
  await p.$$eval('.tl-clip[data-kind=text]',items=>items.find(e=>e.textContent.includes('한글 자막')).click());
  await p.waitForSelector('[data-clip-field=text]');
  const firstCue='한글 자막\n둘째 줄', editedSrt=srt.replace('한글 자막',firstCue);
  await p.$eval('[data-clip-field=text]',(e,v)=>{e.value=v;e.dispatchEvent(new Event('change',{bubbles:true}));},firstCue);
  const open=async()=>{await p.click('#srt-menu summary');await p.click('#srt-track-style');await p.waitForSelector('#caption-style-dialog[open]');};
  await open();
  assert.match(await p.$eval('#caption-style-title',e=>e.textContent),/자막 트랙 스타일/);
  assert.equal(await p.$$eval('#caption-style-form [name=track] option',o=>o.length),1);
  const set=async (k,v)=>p.$eval('#caption-style-form [name='+k+']',(e,v)=>{e.value=v;},v);
  await set('size','64');await set('horizontal','60');await set('vertical','30');await set('color','#00ff00');await set('spacing','17');await set('align','left');
  await p.click('#caption-style-form button[type=submit]');
  await p.waitForFunction(()=>!document.querySelector('#caption-style-dialog').open);
  // A single undo must restore both cues at once; redo must restore the style.
  await p.click('#undo');await open();assert.equal(await p.$eval('#caption-style-form [name=color]',x=>x.value),'#ffffff');
  await p.keyboard.press('Escape');await p.click('#redo');
  const saved=p.waitForResponse(r=>r.url().endsWith('/api/save')&&r.ok());
  await p.click('#project-save');await saved;
  const {projects}=await fetch(c.info+'api/projects').then(r=>r.json());
  const id=projects.find(x=>x.name==='Caption Style QA').id;
  const {project}=await fetch(c.info+'api/project/'+id).then(r=>r.json());
  const t=project.tracks.find(x=>x.role==='caption');
  const cues=project.clips.filter(c=>c.trackId===t.id);
  assert.deepEqual(cues.map(c=>[c.start,c.duration,c.text]),[[.25,.5,firstCue],[1.25,.5,'English subtitle']]);
  for(const cue of cues)assert.deepEqual([cue.x,cue.y,cue.color,cue.fontSize,cue.textAlign,cue.lineSpacing],[.6,.3,'#00ff00',64,'left',17]);
  assert.notEqual(project.clips.find(x=>x.trackId!==t.id).color,'#00ff00','ordinary title excluded');
  await p.reload();await p.waitForFunction(()=>document.title.includes('Caption Style QA'));
  await p.select('#ui-language','en');await open();
  assert.equal(await p.$eval('#caption-style-title',e=>e.textContent),'Caption track style');
  assert.deepEqual(await p.evaluate(()=>['size','horizontal','vertical','color','spacing','align'].map(k=>document.querySelector('#caption-style-form [name='+k+']').value)),['64','60','30','#00ff00','17','left']);
  await p.keyboard.press('Escape');await p.click('#srt-menu summary');await p.click('#srt-export');
  assert.equal(fs.readFileSync(await download('.srt'),'utf8'),editedSrt);
  await p.click('#project-export');await p.waitForSelector('#export-link:not([hidden])',{timeout:25000});
  await p.click('#export-link');const bounds=inspect(await download('.mp4'));
  assert.deepEqual(bounds.map(a=>a.count>200),[false,true,true,false,false,true,true,false]);
  for(const b of bounds.filter(x=>x.count>200)){
    assert.ok(Math.abs(b.xmin-768)<=15,JSON.stringify(b));
    assert.ok(b.ymin>120&&b.ymax<300,JSON.stringify(b));
  }
  assert.deepEqual(bounds.map(x=>x.bands),[0,2,2,0,0,1,1,0]);
  assert.deepEqual(c.errors,[]);
  console.log('GFX-18: real Mac Chrome track style, title isolation, one undo/redo, Korean/English, save/reopen, exact plain SRT and decoded MP4 at all cue edges:',JSON.stringify(bounds));
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});

const assert=require('node:assert/strict'), fs=require('node:fs'), path=require('node:path');
const {execFileSync}=require('node:child_process');
const {launch}=require('./test_audio_meter_browser.cjs');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
const probe=process.env.FFPROBE||'/opt/homebrew/bin/ffprobe';
function source(dir,ext){
  const mov=ext==='mov', name=path.join(dir,'source.'+ext);
  const args=['-v','error','-f','lavfi','-i',`color=${mov?'red':'blue'}:s=320x240:r=${mov?'30000/1001':'25'}`,
   '-f','lavfi','-i',`anullsrc=cl=${mov?'stereo':'mono'}:r=48000`,'-t','0.8','-c:v',mov?'prores_ks':'mpeg2video',
   '-pix_fmt',mov?'yuv422p10le':'yuv422p','-threads','2','-c:a','pcm_s16le','-timecode',mov?'01:02:03;04':'10:11:12:13'];
  args.push(...(mov?['-movflags','use_metadata_tags','-metadata','reel_name=ROLL-MOV','-metadata',
    'com.apple.quicktime.make=Test Maker','-metadata','com.apple.quicktime.model=Test Camera','-metadata','comment=NOT A PUBLIC TAG']:
    ['-metadata','material_package_name=PKG-MXF']));
  execFileSync(ff,[...args,name]); return name;
}
(async()=>{
 const c=await launch(),p=c.page;
 try{
  const mov=source(c.store,'mov'), mxf=source(c.store,'mxf');
  const expectations=[
    {timecode:'01:02:03;04',label:'ROLL-MOV',channels:2,metadata:{reel:'ROLL-MOV',cameraMake:'Test Maker',cameraModel:'Test Camera'}},
    {timecode:'10:11:12:13',label:'PKG-MXF',channels:1,metadata:{materialPackage:'PKG-MXF'}},
  ];
  await p.goto(c.info,{waitUntil:'networkidle0'});await p.waitForSelector('.tl-clip');
  await p.click('#project-new');
  await p.$eval('#new-project-form [name=name]',e=>e.value='Metadata Test');
  await p.select('#new-project-form [name=profile]','1280x720');
  await p.click('#new-project-form button[type=submit]');
  await p.waitForSelector('#new-overlay[open]',{hidden:true});
  await (await p.$('#media-input')).uploadFile(mov,mxf);
  await p.waitForFunction(()=>document.querySelectorAll('.asset-card').length===2,{timeout:30000});
  async function verify(i,lang){
    const e=expectations[i], card=`.asset-card:nth-child(${i+1})`;
    const id=await p.$eval(card,n=>n.dataset.assetId);
    const record=JSON.parse(fs.readFileSync(path.join(c.store,'media',id+'.json')));
    assert.deepEqual(record.sourceMetadata,{
      timecode:e.timecode,...e.metadata,audio:[{index:1,channels:e.channels,layout:i===0?'stereo':'',codec:'pcm_s16le'}]
    });
    const original=path.join(c.store,'media',record.filename);
    assert.deepEqual(fs.readFileSync(original),fs.readFileSync(i===0?mov:mxf));
    const info=JSON.parse(execFileSync(probe,['-v','error','-show_streams','-show_format','-of','json',original]));
    assert.equal(info.format.tags.timecode,e.timecode);
    assert.equal(info.streams.find(s=>s.codec_type==='audio').channels,record.sourceMetadata.audio[0].channels);
    assert.equal(record.sourceMetadata.comment,undefined);
    await p.$eval(card+' .asset-info',n=>n.focus());await p.keyboard.press('Enter');
    await p.waitForFunction(()=>document.querySelector('#source-screen video')?.readyState>=2);
    await p.click('#source-metadata summary');
    const values=await p.$eval('#source-metadata-values',n=>n.innerText);
    assert.ok(values.includes(e.timecode)&&values.includes(e.label),values);
    assert.ok(values.includes(lang==='en'?'Source start timecode':'원본 시작 타임코드'),values);
    assert.ok(values.includes(lang==='en'?`${e.channels} channels`:`${e.channels}채널`),values);
    if(!i)assert.ok(values.includes('Test Maker')&&values.includes('Test Camera'),values);
    await p.$eval('#source-close',n=>n.focus());await p.keyboard.press('Enter');
    await p.waitForSelector('#source-overlay[open]',{hidden:true});
    return id;
  }
  const ids=[await verify(0,'ko'),await verify(1,'ko')];
  await p.$eval(`.asset-card[data-asset-id="${ids[0]}"] .asset-add`,n=>n.focus());await p.keyboard.press("Enter");
  const [x,y]=await p.$eval('.tl-ruler .tl-line',node=>{
    const r=node.getBoundingClientRect();return [r.left+Number(document.querySelector('#timeline-zoom').value)*.76,r.top+r.height/2];
  });
  await p.mouse.click(x,y);
  await p.$eval(`.asset-card[data-asset-id="${ids[1]}"] .asset-add`,n=>n.focus());await p.keyboard.press("Enter");
  await p.waitForFunction(()=>document.querySelectorAll('.tl-clip[data-kind=video]').length===2);
  await p.click('#project-save');
  await p.waitForFunction(()=>document.querySelector('#project-status').textContent.includes('저장했어요'));
  const saved=fs.readdirSync(path.join(c.store,'projects')).map(f=>JSON.parse(fs.readFileSync(path.join(c.store,'projects',f))))
   .find(project=>project.assets?.some(asset=>asset.id===ids[0]));
  assert.deepEqual(saved.assets.map(a=>a.sourceMetadata.timecode),expectations.map(e=>e.timecode));
  assert.ok(!JSON.stringify(saved).includes('NOT A PUBLIC TAG'));
  await p.reload({waitUntil:'networkidle0'}); await p.waitForSelector('#project-open');
  await p.click('#project-open');
  await p.waitForSelector('#project-list button');
  await p.$$eval('#project-list button',els=>els.find(x=>x.textContent.includes('Metadata Test')).click());
  await p.waitForFunction(()=>!document.querySelector('#open-overlay').open&&document.querySelectorAll('.asset-card').length===2);
  await p.select('#ui-language','en');
  assert.deepEqual([await verify(0,'en'),await verify(1,'en')],ids);
  await p.click('#project-export');
  await p.waitForSelector('#export-link:not([hidden])',{timeout:30000});
  const output=path.join(c.store,'exports',await p.$eval('#export-link',e=>e.download));
  const colors=['red','blue'].map((_,i)=>[...execFileSync(ff,['-v','error','-ss',i?'1.0':'0.2',
    '-i',output,'-frames:v','1','-vf','crop=2:2:640:360,format=rgb24','-f','rawvideo','-']).subarray(0,3)]);
  assert.ok(colors[0][0]>220&&colors[0][2]<20&&colors[1][2]>220&&colors[1][0]<20,JSON.stringify(colors));
  assert.deepEqual(c.errors,[]);
  console.log('MOV and MXF original source metadata, preview, save/reopen, and Korean/English UI verified');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});

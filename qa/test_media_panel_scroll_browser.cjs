const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');

const {execFileSync}=require('node:child_process');
const selector=id=>id[0]==='.'?id:'#'+id;
const actions=['aaf-export','aaf-relink','aaf-inspect'];
const pause=ms=>new Promise(resolve=>setTimeout(resolve,ms));
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const c=await launch(),p=c.page;
 try{
  await p.goto(c.info,{waitUntil:'networkidle0'});
  await p.waitForSelector('#media-bin-search');
  assert.deepEqual(await p.evaluate(()=>[innerWidth,innerHeight,document.documentElement.lang,
   document.querySelector('#ui-language').value]),[1480,920,'ko','ko']);
  assert.equal(await p.$eval('#aaf-inspect-open',e=>e.textContent),'AAF 구조 검사');
  const panel='.media-pane-scroll';
  const hit=id=>p.$eval(selector(id),e=>{
    const b=e.getBoundingClientRect(), x=b.left+b.width/2, y=b.top+b.height/2;
    return e.contains(document.elementFromPoint(x,y));
  });
  const geometry=()=>p.evaluate(()=>{
    const pane=document.querySelector('.media-pane-scroll'), bounds=pane.getBoundingClientRect(),
     foot=document.querySelector('.media-foot').getBoundingClientRect(),
     timeline=document.querySelector('.timeline-panel').getBoundingClientRect();
    return {bounds:{left:bounds.left,right:bounds.right,top:bounds.top,bottom:bounds.bottom},
      content:pane.scrollHeight,height:pane.clientHeight,foot:foot.bottom,timeline:timeline.top};
  });
  async function keyboard(){
   const seen=new Set(),visited=[];
   await p.focus('#media-input');
   for(let n=0;n<40&&seen.size<actions.length;n++){
    await p.keyboard.press('Tab');
    const id=await p.evaluate(()=>document.activeElement.id);
    visited.push(id);
    const action=actions.find(t=>id===t+'-open');
    if(!action)continue;
    assert.ok(await hit(id),id+' focused but covered by other panels');
    await p.keyboard.press('Enter');
    await p.waitForSelector('#'+action+'-dialog[open]');
    await p.keyboard.press('Escape');
    await p.waitForFunction(a=>document.querySelector('#'+a+'-dialog').open===false,{},action);
    assert.equal(await p.evaluate(()=>document.activeElement.id),id);
    seen.add(action);
   }
   assert.deepEqual([...seen],actions,'All AAF controls appear in normal tab order: '+visited.join(','));
  }
  async function wheelTo(id){
   let moves=0;
   while(!await hit(id)&&moves<16){
    const g=await geometry();
    const target=await p.$eval(selector(id),e=>e.getBoundingClientRect().top);
    await p.mouse.move((g.bounds.left+g.bounds.right)/2,(g.bounds.top+g.bounds.bottom)/2);
    await p.mouse.wheel({deltaY:target<g.bounds.top?-80:80});
    moves++;await pause(100);
   }
   assert.ok(await hit(id),id+' unreachable by wheel');
   return moves;
  }
  async function mouse(){
   let moves=0;
   await p.$eval(panel,e=>e.scrollTop=0);
   for(const action of actions){
    moves+=await wheelTo(action+'-open');
    await p.click('#'+action+'-open');
    await p.waitForSelector('#'+action+'-dialog[open]');
    await p.click('#'+action+'-close');
   }
   return moves;
  }
  const before=await geometry();
  assert.ok(before.bounds.bottom<=before.foot+1&&before.foot<=before.timeline+1,before);
  await keyboard();
  await mouse();

  // Real asset ingestion keeps a separate scroll container from hiding the
  // search/list below the controls. Files are generated here, not user media.
  const image=execFileSync(process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',
   ['-v','error','-nostdin','-f','lavfi','-i','color=red:s=32x32','-frames:v','1',
    '-threads','1','-c:v','png','-f','image2pipe','pipe:1'],{timeout:5000});
  const files=[];
  for(let i=0;i<10;i++){
   const dest=path.join(c.store,'local-scroll-picture-'+i+'.png');
   fs.writeFileSync(dest,image);files.push(dest);
  }
  await (await p.$('#media-input')).uploadFile(...files);
  await p.waitForFunction(()=>document.querySelectorAll('#asset-list .asset-card').length>=10,{timeout:10000});
  const countBeforeSearch=await p.$$eval('#asset-list .asset-card',cards=>cards.length);
  assert.ok(countBeforeSearch>=10);
  assert.ok(await wheelTo('.asset-card:last-child .asset-add')>0,'Actual wheel needed to reach the last asset');
  await p.$eval(panel,e=>e.scrollTop=0);
  await wheelTo('media-bin-search');
  await p.click('#media-bin-search');
  await p.type('#media-bin-search','picture-9');
  await p.waitForFunction(()=>document.querySelectorAll('#asset-list .asset-card').length===1);
  assert.match(await p.$eval('#asset-list .asset-name',e=>e.textContent),/picture-9/);

  // Simulate a short desktop or larger timeline without changing layout.
  await p.setViewport({width:1480,height:640});
  await p.$eval(panel,e=>e.scrollTop=0);
  const short=await geometry();
  assert.ok(short.bounds.bottom<=short.timeline&&short.height<short.content,short);
  assert.equal(await hit('aaf-inspect-open'),false,'Short pane exercises controls initially clipped in its own scroll area');
  await keyboard();
  assert.ok(await mouse()>0,'Actual wheel scrolling was needed');
  assert.equal(await p.evaluate(()=>document.documentElement.lang),'ko');
  assert.deepEqual(c.errors,[]);
  console.log('PASS Mac Chrome 1480×920 and 1480×640: Korean default, full AAF keyboard/wheel access, no timeline overlap, real asset import and search.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});

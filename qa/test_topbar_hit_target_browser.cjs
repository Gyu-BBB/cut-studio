const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict');
(async()=>{
 const c=await launch(),p=c.page;
 try{
  await p.goto(c.info,{waitUntil:'networkidle0'});
  let cases=0;
  for(const width of [640,800,1024,1280,1480,1920]){
   await p.setViewport({width,height:920});
   for(const language of ['ko','en']){
    await p.select('#ui-language',language);
    const snapshot=await p.evaluate(()=>{
      const top=document.querySelector('.topbar'),r=top.getBoundingClientRect();
      const selectors=['#project-name','#project-new','#project-open','#project-save','#project-export','#ui-language'];
      const hits=selectors.map(s=>{const el=document.querySelector(s),b=el.getBoundingClientRect(),target=document.elementFromPoint(b.x+b.width/2,b.y+b.height/2);return {selector:s,hit:el===target||el.contains(target),inside:b.left>=0&&b.right<=innerWidth+1&&b.top>=r.top&&b.bottom<=r.bottom+1};});
      return {fits:r.width<=innerWidth+1&&top.scrollWidth<=innerWidth+1,hits};
    });
    assert.equal(snapshot.fits,true,JSON.stringify({width,language,snapshot}));
    assert.ok(snapshot.hits.every(x=>x.hit&&x.inside),JSON.stringify({width,language,snapshot}));
    await p.click('#project-name');
    assert.equal(await p.evaluate(()=>document.activeElement?.id),'project-name');
    assert.equal(await p.$('dialog[open]'),null);
    // The non-clipping wrapping layout must preserve XML dropdown hit targets.
    await p.click('#exchange-menu summary');
    assert.equal(await p.$eval('#exchange-menu',n=>n.open),true);
    assert.equal(await p.$eval('#exchange-menu button',n=>{const r=n.getBoundingClientRect(),hit=document.elementFromPoint(r.x+r.width/2,r.y+r.height/2);return n===hit||n.contains(hit);}),true);
    await p.click('#exchange-menu summary');
    cases++;
   }
  }
  assert.deepEqual(c.errors,[]);
  console.log('PASS actual Mac desktop native title/new/open/save/export/language hit-targets; XML dropdown remains clickable:',cases,'width/language pairs');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});

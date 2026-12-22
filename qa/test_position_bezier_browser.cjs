// Mac: CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_position_bezier_browser.cjs
const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'), fs=require('node:fs'), path=require('node:path');
const {execFileSync}=require('node:child_process');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg', w=1280, h=720;
function center(row,channels){
 const hits=[];
 for(let x=0;x<w;x++)if(row[x*channels]>160&&row[x*channels+1]<100&&row[x*channels+2]<100)hits.push(x);
 assert.ok(hits.length>=8);
 return (hits[0]+hits.at(-1))/2;
}
(async()=>{
 const c=await launch(),p=c.page;
 try{
  const img=path.join(c.store,'marker.png');
  execFileSync(ff,['-v','error','-f','lavfi','-i','color=red:s=32x32','-frames:v','1','-threads','1',img]);
  const post=async(route,body,file)=>{
   const r=await fetch(c.info+route,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':file?'application/octet-stream':'application/json',...(file?{'X-Filename':file}:{})},body:file?body:JSON.stringify(body)});
   assert.ok(r.ok,await r.clone().text());return r.json();
  };
  const {asset}=await post('api/assets',fs.readFileSync(img),'marker.png');
  const clip={id:'clip',kind:'image',trackId:'v',assetId:asset.id,start:0,duration:.5,scale:.1,motionKeys:[{t:0,x:.25,y:.5,ease:'linear'},{t:.8,x:.75,y:.5,ease:'linear'}]};
  const id='bezier-test';
  await post('api/save',{version:1,id,name:id,width:w,height:h,fps:30,tracks:[{id:'v',name:'Visual',type:'visual'}],assets:[asset],clips:[clip]});
  await p.goto(c.info,{waitUntil:'networkidle0'});await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
  const load=async()=>{await p.reload({waitUntil:'networkidle0'});await p.waitForSelector('.tl-clip');await p.$eval('.tl-clip',n=>n.focus());await p.keyboard.press('Enter');await p.waitForSelector('[data-motion-ease="0"]');};
  await load();
  const seek=async frame=>{
   const xy=await p.$eval('.tl-ruler .tl-line',(e,t)=>{const r=e.getBoundingClientRect();return [r.left+t*Number(document.querySelector('#timeline-zoom').value),r.top+r.height/2];},frame/30);
   await p.mouse.click(...xy);
  };
  const set=async(field,value)=>p.$eval('[data-bezier-field="'+field+'"]',(n,v)=>{n.value=String(v);n.dispatchEvent(new Event('change',{bubbles:true}));},value);
  const near=(actual,want,tolerance=3)=>assert.ok(Math.abs(actual-want)<=tolerance,JSON.stringify({actual,want,tolerance}));
  const preview=async(frame,want)=>{
   await seek(frame);
   await p.waitForFunction(x=>{const d=document.querySelector('#viewer-canvas').getContext('2d').getImageData(x,360,1,1).data;return d[0]>160&&d[1]<100&&d[2]<100;},{timeout:8000},want);
   return center(await p.evaluate(()=>Array.from(document.querySelector('#viewer-canvas').getContext('2d').getImageData(0,360,1280,1).data)),4);
  };
  const exportVideo=async()=>{
   const before=await p.$eval('#export-link',e=>e.getAttribute('href'));
   await p.click('#project-export');
   await p.waitForFunction(old=>{const e=document.querySelector('#export-link');return !e.hidden&&e.getAttribute('href')!==old;},{timeout:30000},before);
   const file=path.join(c.store,'exports',await p.$eval('#export-link',e=>e.download));
   const rows=execFileSync(ff,['-v','error','-i',file,'-vf','format=rgb24,crop=1280:1:0:360','-threads','1','-f','rawvideo','-']);
   assert.equal(rows.length,15*w*3);
   return [0,6,12].map(frame=>center(rows.subarray(frame*w*3,(frame+1)*w*3),3));
  };
  await p.select('[data-motion-ease="0"]','bezier');
  const reports=[];
  for(const [a,b,want] of [[0,0,400],[100,100,880]]){
   // Set the currently lower/upper bound first to preserve their ordering.
   if(a===0){await set('bezier1',a);await set('bezier2',b);}
   else{await set('bezier2',b);await set('bezier1',a);}
   assert.equal(await p.$$eval('#motion-keyframes svg circle',nodes=>nodes.length),2);
   const pv=[await preview(0,320),await preview(6,want),await preview(12,960)];
   const saved=p.waitForResponse(r=>r.ok()&&r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/save');
   await p.click('#project-save');await saved;
   const restored=JSON.parse(fs.readFileSync(path.join(c.store,'projects',id+'.cutstudio.json')));
   assert.deepEqual(restored.clips[0].motionKeys[0],{t:0,x:.25,y:.5,ease:'bezier',bezier1:a/100,bezier2:b/100});
   const ff=await exportVideo();
   [320,want,960].forEach((x,i)=>{near(pv[i],x);near(ff[i],x);near(ff[i],pv[i]);});
   reports.push({pv,ff});
  }
  await load();assert.equal(await p.$eval('[data-bezier-field="bezier1"]',n=>n.value),'100');
  const splitError=await p.evaluate(rows=>{
   const m=window.CutStudioMotion,u=.43,[head,tail]=m.split(rows,u);
   return Math.max(...Array.from({length:101},(_,i)=>{const t=i/100,actual=t<u?m.sample(head,t/u):m.sample(tail,(t-u)/(1-u));return Math.abs(actual.x-m.sample(rows,t).x);}));
  },[{t:0,x:.25,y:.5,ease:'bezier',bezier1:.15,bezier2:.76},{t:.8,x:.75,y:.5,ease:'linear'}]);
  assert.ok(splitError<1e-7,splitError);
  assert.deepEqual(c.errors,[]);
  console.log('MOT-07 partial fixed-time position Bézier; persisted and decoded coordinates:',JSON.stringify(reports));
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});

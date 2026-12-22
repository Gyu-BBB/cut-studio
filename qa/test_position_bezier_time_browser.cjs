// Mac: CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_position_bezier_time_browser.cjs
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
   return [0,3,6,9,12].map(frame=>center(rows.subarray(frame*w*3,(frame+1)*w*3),3));
  };
  await p.select('[data-motion-ease="0"]','bezier');
  const reports=[];
  const frames=[0,3,6,9,12];
  for(const x of [0,100]){
   // Identical 20%/80% vertical controls. For [0,0], X(t)=t³;
   // for [1,1], X(t)=1-(1-t)³. Use analytic roots as reference.
   if(!x){await set('bezierTime1',0);await set('bezierTime2',0);}
   else{await set('bezierTime2',100);await set('bezierTime1',100);}
   const want=frames.map(f=>{
    const p=x?1-Math.cbrt(1-f/12):Math.cbrt(f/12);
    const y=3*.2*p*(1-p)**2+3*.8*p*p*(1-p)+p**3;
    return Math.round(w*(.25+.5*y));
   });
   const graph=await p.$$eval('#motion-keyframes svg circle',points=>points.map(n=>[Number(n.getAttribute('cx')),Number(n.getAttribute('cy'))]));
   assert.deepEqual(graph,[[x?95:5,45],[x?95:5,15]]);
   const pv=[];
   for(const [i,frame] of frames.entries())pv.push(await preview(frame,want[i]));
   const saved=p.waitForResponse(r=>r.ok()&&r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/save');
   await p.click('#project-save');await saved;
   const restored=JSON.parse(fs.readFileSync(path.join(c.store,'projects',id+'.cutstudio.json')));
   assert.deepEqual(restored.clips[0].motionKeys[0],{t:0,x:.25,y:.5,ease:'bezier',bezier1:.2,bezier2:.8,bezierTime1:x/100,bezierTime2:x/100});
   await load();
   assert.equal(await p.$eval('[data-bezier-field="bezierTime1"]',n=>n.value),String(x));
   assert.equal(await p.$eval('[data-bezier-field="bezierTime2"]',n=>n.value),String(x));
   const actual=await exportVideo();
   want.forEach((position,i)=>{near(pv[i],position);near(actual[i],position);near(actual[i],pv[i]);});
   reports.push({x,pv,actual,want});
  }
  assert.ok(reports[0].actual[2]-reports[1].actual[2]>300);
  const splitError=await p.evaluate(rows=>{
   const m=window.CutStudioMotion;
   return Math.max(...[.37,.43,.8].flatMap(u=>{
    const [head,tail]=m.split(rows,u);
    return Array.from({length:101},(_,i)=>{const t=i/100,actual=t<u?m.sample(head,t/u):m.sample(tail,(t-u)/(1-u));return Math.abs(actual.x-m.sample(rows,t).x);});
   }));
  },[{t:0,x:.25,y:.5,ease:'bezier',bezier1:.15,bezier2:.76,bezierTime1:.05,bezierTime2:.38},
     {t:.8,x:.75,y:.5,ease:'bezier',bezier1:.4,bezier2:.5,bezierTime1:.45,bezierTime2:.92},
     {t:1,x:.80,y:.5,ease:'linear'}]);
  assert.ok(splitError<1e-7,splitError);
  assert.deepEqual(c.errors,[]);
  console.log('MOT-07 editable position Bézier time; persisted and decoded coordinates:',JSON.stringify({reports,splitError}));
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});

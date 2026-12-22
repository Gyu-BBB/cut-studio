// Mac: node qa/test_highlight_glow_browser.cjs
const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',py=process.env.PYTHON||'python3',w=1280,h=720;
const coords=[[620,360],[648,360],[652,360],[658,360],[666,360],[680,360],[200,100],[210,120],[95,45],[104,45]];
const raw=Buffer.alloc(w*h*4);
for(let y=0;y<h;y++)for(let x=0;x<w;x++){
 const v=(x<100&&y<100)?255:(600<=x&&x<648&&320<=y&&y<400)?210:(190<=x&&x<220&&90<=y&&y<140)?110:26;
 raw.set([v,v,v,x<100&&y<100?0:255],(y*w+x)*4);
}
const decode=dest=>{
 const bytes=execFileSync(ff,['-v','error','-i',dest,'-frames:v','1','-pix_fmt','rgba','-f','rawvideo','-'],{maxBuffer:8*1024*1024});
 return coords.map(([x,y])=>[...bytes.subarray((y*w+x)*4,(y*w+x)*4+4)]);
};
(async()=>{
 const c=await launch(),p=c.page;
 try{
  const img=path.join(c.store,'glow.png'),vid=path.join(c.store,'glow.mp4');
  execFileSync(ff,['-v','error','-f','rawvideo','-pixel_format','rgba','-video_size',w+'x'+h,'-i','-','-frames:v','1','-c:v','png','-threads','1',img],{input:raw});
  execFileSync(ff,['-v','error','-loop','1','-i',img,'-t','0.2','-r','30','-pix_fmt','yuv420p','-c:v','libx264','-crf','12',vid]);
  const post=async(route,data,filename)=>{
   const r=await fetch(c.info+route,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':filename?'application/octet-stream':'application/json',...(filename?{'X-Filename':filename}:{})},body:filename?data:JSON.stringify(data)});
   return {ok:r.ok,body:await r.json(),status:r.status};
  };
  const docs=[];
  for(const [kind,file] of [['image',img],['video',vid]]){
   const r=await post('api/assets',fs.readFileSync(file),path.basename(file));assert.ok(r.ok,JSON.stringify(r.body));
   const a=r.body.asset,d={version:1,id:'glow-'+kind,name:'Glow '+kind,width:w,height:h,fps:30,tracks:[{id:'visual',name:'Visual',type:'visual'}],assets:[a],clips:[{id:'clip',kind,assetId:a.id,trackId:'visual',start:0,duration:.16}],exportRange:{in:0,out:1/30}};
   assert.ok((await post('api/save',d)).ok);docs.push(d);
  }
  await p.goto(c.info,{waitUntil:'networkidle0'});
  async function open(d){
   await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),d.id);
   await p.reload({waitUntil:'networkidle0'});
   await p.waitForFunction(name=>document.querySelector('#project-name').value===name&&document.querySelector('.tl-clip'),{},d.name);
   await p.$eval('.tl-clip',n=>n.focus());await p.keyboard.press('Enter');
   await wait(620,360,v=>v>195);
  }
  const values=()=>p.evaluate(coords=>{const ctx=document.querySelector('#viewer-canvas').getContext('2d');return coords.map(([x,y])=>[...ctx.getImageData(x,y,1,1).data]);},coords);
  const wait=(x,y,cond)=>p.waitForFunction((x,y,source)=>new Function('v','return ('+source+')(v)')(document.querySelector('#viewer-canvas').getContext('2d').getImageData(x,y,1,1).data[0]),{timeout:12000},x,y,String(cond));
  const change=(key,value)=>p.$eval('[data-fx-type=highlightGlow] [data-fx-field='+key+']',(n,val)=>{n.value=val;n.dispatchEvent(new Event('change',{bubbles:true}));},String(value));
  async function render(button){
   const old=await p.$eval('#export-link',n=>n.getAttribute('href'));
   await p.click(button);
   await p.waitForFunction(old=>{const n=document.querySelector('#export-link');return !n.hidden&&n.getAttribute('href')!==old||document.querySelector('#project-status').dataset.state==='error';},{timeout:35000},old);
   if(await p.$eval('#export-link',n=>n.hidden))throw Error(await p.$eval('#project-status',n=>n.textContent));
   return path.join(c.store,'exports',await p.$eval('#export-link',n=>n.download));
  }
  async function add(){await p.select('#fx-type','highlightGlow');await p.click('#fx-add');await wait(652,360,v=>v>33);}
  await open(docs[0]);const base=await values();await add();
  const short=await values();
  await change('glowRadius',16);await wait(666,360,v=>v>28);
  const wide=await values();assert.ok(wide[4][0]>short[4][0]+2&&wide[5][0]<30&&wide[7][0]===base[7][0],JSON.stringify({base,short,wide}));
  await change('glowStrength',125);await p.waitForFunction(target=>document.querySelector('#viewer-canvas').getContext('2d').getImageData(652,360,1,1).data[0]>target,{timeout:7000},wide[2][0]+3);
  const strong=await values();assert.ok(strong[2][0]>wide[2][0]+3,JSON.stringify({wide,strong}));
  await change('glowThreshold',100);await wait(652,360,v=>v<30);
  await change('glowThreshold',65);await wait(652,360,v=>v>40);
  await p.click('#project-save');await p.waitForFunction(()=>/저장했어요|saved/i.test(document.querySelector('#project-status').textContent));
  const saved=JSON.parse(fs.readFileSync(path.join(c.store,'projects',docs[0].id+'.cutstudio.json')));
  assert.deepEqual(saved.clips[0].effects[0],{type:'highlightGlow',enabled:true,glowThreshold:65,glowRadius:16,glowStrength:125});
  assert.equal((await post('api/exchange/edl/export',saved)).status,400);
  await open(docs[0]);assert.equal(await p.$eval('[data-fx-field=glowRadius]',n=>n.value),'16');await wait(652,360,v=>v>40);
  await p.click('#sequence-marks');const zip=await render('#range-png-sequence'),png=path.join(c.store,'glow-out.png');
  execFileSync(py,['-c','import sys,pathlib,zipfile; pathlib.Path(sys.argv[2]).write_bytes(zipfile.ZipFile(sys.argv[1]).read("frame_00000000.png"))',zip,png]);
  const result=decode(png),preview=await values();
  assert.ok(result[4][0]>28&&result[5][0]<30&&result[7][0]===base[7][0]&&result[8][3]===0&&result[9][0]===26&&result.every((a,i)=>i===8||Math.abs(a[0]-preview[i][0])<=5),JSON.stringify({result,preview}));
  await p.click('[data-fx-type=highlightGlow] .fx-enabled');await wait(652,360,v=>v<30);
  await open(docs[1]);await add();
  await p.select('#ui-language','en');
  assert.equal(await p.$eval('[data-fx-type=highlightGlow] legend',n=>n.textContent),'Highlight glow');
  const out=decode(await render('#project-export')),vp=await values();
  assert.ok(out[2][0]>32&&out[5][0]<31&&out.every((x,i)=>i>=8||Math.abs(x[0]-vp[i][0])<=8),JSON.stringify({out,vp}));
  assert.deepEqual(c.errors,[]);
  console.log('Glow preview/PNG/MP4 verified',JSON.stringify({base,short,wide,strong,result,out}));
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});

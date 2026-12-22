const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',W=720,H=720,FPS=24;
const points=[[274,360],[317,360],[360,360],[5,360]];
const targets=[false,true,false,false],plain=[true,false,true,false];
const active=colors=>colors.map(([r,g,b])=>r>74&&r>g*1.55&&r>b*1.55);
(async()=>{
 const c=await launch(),p=c.page;
 try{
 const post=async(route,d,filename)=>{
  const r=await fetch(c.info+route,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':filename?'application/octet-stream':'application/json',...(filename?{'X-Filename':filename}:{})},body:filename?d:JSON.stringify(d)});
  return {status:r.status,d:await r.json()};
 };
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 assert.ok(process.env.CUT_STUDIO_MCP_PYTHON);
 const pdir=path.join(c.store,'projects');fs.chmodSync(pdir,0o700);
 const assets=[],originals=[];
 for(const [name,x,bg] of [['old.jpg',114,'0x263040'],['new.jpg',150,'0x273941']]){
  const image=path.join(c.store,name);
  execFileSync(ff,['-v','error','-f','lavfi','-i','color='+bg+':s=300x300','-vf','drawbox=x='+x+':y=143:w=12:h=14:c=0xff130c:t=fill','-frames:v','1','-threads','1','-update','1',image]);
  const result=await post('api/assets',fs.readFileSync(image),name);assert.equal(result.status,201);assets.push(result.d.asset);originals.push([result.d.asset.id,fs.readFileSync(image)]);
 }
 const id='motion-match-source', tracks=[{id:'v1',name:'Visual',type:'visual'}];
 // At half overlap centers are x=288 and x=374 in the original shots; aligned x=331.
 const adjusted=points.map(([x,y],i)=>[x+(i<3?14:0),y]);
 const old={id:'old',kind:'image',assetId:assets[0].id,trackId:'v1',start:0,duration:1,sourceIn:0},
       ne={id:'new',kind:'image',assetId:assets[1].id,trackId:'v1',start:.5,duration:1,sourceIn:0,fadeIn:.5};
 const project={version:1,id,name:'PRIVATE_SYNTHETIC_MATCH',width:W,height:H,fps:FPS,tracks,assets,clips:[old,ne]};
 const initial=await post('api/save',project);assert.ok(initial.status<300,JSON.stringify(initial));
 await p.goto(c.info,{waitUntil:'networkidle0'});
 const open=async(id)=>{
  await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
  await p.reload({waitUntil:'networkidle0'});await p.waitForSelector('.tl-clip[data-clip-id=new]');
  await p.focus('.tl-clip[data-clip-id=new]');await p.keyboard.press('Enter');
 };
 const seek=async n=>{
  const xy=await p.$eval('.tl-ruler .tl-line',(e,t)=>{const r=e.getBoundingClientRect(),z=Number(document.querySelector('#timeline-zoom').value);return [r.left+t*z,r.top+r.height/2];},n/FPS);
  await p.mouse.click(...xy);
 };
 const preview=expected=>p.waitForFunction((s,e)=>{const z=document.querySelector('#viewer-canvas').getContext('2d');
    return s.every(([x,y],i)=>{const [r,g,b]=z.getImageData(x,y,1,1).data;return (r>74&&r>g*1.55&&r>b*1.55)===e[i];});
 },{timeout:10000},adjusted,expected);
 const output=async()=>{
  const old=await p.$eval('#export-link',n=>n.getAttribute('href'));
  await p.click('#project-export');
  await p.waitForFunction(old=>{const n=document.querySelector('#export-link');return !n.hidden&&n.getAttribute('href')!==old||document.querySelector('#project-status').dataset.state==='error';},{timeout:35000},old);
  if(await p.$eval('#export-link',n=>n.getAttribute('href'))===old)throw Error(await p.$eval('#project-status',n=>n.textContent));
  return path.join(c.store,'exports',await p.$eval('#export-link',n=>n.download));
 };
 const decode=(file,n)=>{
  const rgb=execFileSync(ff,['-v','error','-ss',(n/FPS).toFixed(10),'-i',file,'-frames:v','1','-pix_fmt','rgb24','-f','rawvideo','pipe:1'],{maxBuffer:W*H*4});
  assert.equal(rgb.length,W*H*3);
  return adjusted.map(([x,y])=>Array.from(rgb.subarray(3*(y*W+x),3*(y*W+x)+3)));
 };
 const save=async()=>{await p.click('#project-save');await p.waitForFunction(()=>/저장했어요|saved/i.test(document.querySelector('#project-status').textContent));};
 await open(id);await seek(18);await preview(plain);
 const dissolve=await output();assert.deepEqual(active(decode(dissolve,18)),plain);
 const clean=await post('api/save',{...project,clips:[old,{...ne,fadeIn:0}]});assert.ok(clean.status<300);
 const savedId=key=>path.join(pdir,key+'.cutstudio.json');
 const unchanged=fs.readFileSync(savedId(id));
 const initialClean=JSON.parse(unchanged.toString('utf8'));
 const sdk=JSON.parse(execFileSync(process.env.CUT_STUDIO_MCP_PYTHON,['-B',path.join(__dirname,'test_mcp_approved_motion_match_copy.py'),c.store],
   {cwd:path.join(__dirname,'..'),env:{...process.env,PYTHONPATH:path.join(__dirname,'..')+':'+__dirname},timeout:18000,encoding:'utf8'}));
 const approved=JSON.parse(fs.readFileSync(savedId(sdk.projectId),'utf8'));
 assert.deepEqual(approved,{...initialClean,id:sdk.projectId,clips:[initialClean.clips[0],{...initialClean.clips[1],
  fadeIn:0,transition:{kind:'matchMove',fromId:'old',duration:.5,dx:.12,dy:0}}]});
 const mid='manual-motion-match';
 await post('api/save',{...initialClean,id:mid,name:'Manual motion match'});
 await open(mid);await p.select('#cut-transition-kind','matchMove');
 await p.$eval('#cut-motion-x',n=>{n.value='12';});await p.$eval('#cut-motion-y',n=>{n.value='0';});
 await p.$eval('#cut-transition-apply',n=>n.click());await save();
 const manual=JSON.parse(fs.readFileSync(savedId(mid)));
 assert.deepEqual(manual,{...approved,id:mid,name:'Manual motion match'});
 await open(mid);await seek(18);await preview(targets);const manualFile=await output();
 await open(sdk.projectId);await seek(18);await preview(targets);const approvedFile=await output();
 const hashes=file=>execFileSync(ff,['-v','error','-threads','1','-i',file,'-an','-c:v','rawvideo','-pix_fmt','rgb24','-threads','1','-f','framehash','-'],{timeout:15000});
 const expectedHashes=hashes(manualFile);
 assert.equal(expectedHashes.toString().split(/\r?\n/).filter(l=>l&&!l.startsWith('#')).length,36);
 assert.deepEqual(hashes(approvedFile),expectedHashes);
 const middle=decode(approvedFile,18);
 assert.deepEqual(active(middle),targets);assert.ok(middle[1][0]>190&&middle[3][0]>20,JSON.stringify(middle));
 assert.deepEqual(active(decode(approvedFile,11)),[true,false,false,false]);
 assert.deepEqual(active(decode(approvedFile,26)),[false,false,true,false]);
 assert.deepEqual(fs.readFileSync(savedId(id)),unchanged);
 for(const [aid,bytes] of originals)assert.deepEqual(fs.readFileSync(path.join(c.store,'media',aid+'.jpg')),bytes);
 assert.deepEqual(c.errors,[]);
 console.log('FX-19: Mac Chrome manual motion match and SDK copy reopen with one aligned midpoint landmark versus two unwarped ghosts; all 36 decoded RGB frame hashes match, endpoints and edge extension independently pass.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});

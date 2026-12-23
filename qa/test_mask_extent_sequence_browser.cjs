'use strict';
const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
(async()=>{
 process.env.CUT_STUDIO_EXPERIMENTAL_MASK_EXTENT='1';
 const c=await launch(),p=c.page,py=process.env.CUT_STUDIO_MCP_PYTHON||'/opt/homebrew/bin/python3';
 const ff='/opt/homebrew/bin/ffmpeg',W=32,H=24;
 const run=(script,...args)=>execFileSync(py,['-B','-c',script,...args],{encoding:'utf8',env:{...process.env,PYTHONPATH:'.:qa'}});
 try{
  const source=path.join(c.store,'fixture.png'),video=path.join(c.store,'fixture.mp4');
  run("from native_tone import encode;from pathlib import Path;import sys;w,h=32,24;data=bytes(v for y in range(h) for x in range(w) for v in (x*7,y*10,(x+y)*4,(x*13+y*17)%256));Path(sys.argv[1]).write_bytes(encode(w,h,None,data))",source);
  const rgb=Buffer.alloc(8*W*H*3);for(let f=0;f<8;f++)for(let y=0;y<H;y++)for(let x=0;x<W;x++){const off=((f*H+y)*W+x)*3;rgb[off]=f*30;rgb[off+1]=x*7;rgb[off+2]=y*10;}
  execFileSync(ff,['-v','error','-nostdin','-f','rawvideo','-pixel_format','rgb24','-video_size',W+'x'+H,'-framerate','30','-i','pipe:0','-threads','1','-c:v','libx264','-pix_fmt','yuv420p','-frames:v','8','-movflags','+faststart',video],{input:rgb});
  const before=await fetch(c.info+'api/projects').then(r=>r.json());
  const old=[source,video].map(f=>fs.readFileSync(f));
  await p.goto(c.info+'mask-extent-workbench.html',{waitUntil:'networkidle0'});
  const ready=id=>p.waitForFunction(id=>!document.getElementById('extent-'+id).disabled,{},id);
  const set=(id,val)=>p.$eval('#extent-'+id,(e,v)=>{e.value=v;e.dispatchEvent(new Event('input',{bubbles:true}));e.dispatchEvent(new Event('change',{bubbles:true}));},String(val));
  const click=id=>p.click('#extent-'+id);
  const edit=(frame,field,val)=>p.$eval('tr[data-key-frame="'+frame+'"] input[data-field="'+field+'"]',(n,v)=>{n.value=v;n.dispatchEvent(new Event('change',{bubbles:true}));},String(val));
  const post=body=>fetch(c.info+'api/mask-extent/export-sequence',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},body:JSON.stringify(body)});
  const client=await p.createCDPSession();
  for(const [fixture,shape,offset] of [[source,'rectangle',0],[video,'ellipse',2]]){
   await (await p.$('#extent-file')).uploadFile(fixture);await ready('register');await click('register');await ready('create');
   await set('source-in',offset);await set('duration',3);await click('create');await ready('export');
   await set('shape',shape);await edit(0,'width',.25);await edit(0,'height',.75);await edit(2,'width',.75);await edit(2,'height',.25);
   assert.equal(await p.$eval('#extent-export',n=>n.disabled),true);
   await click('save');await ready('export');
   const id=await p.$eval('#extent-id',n=>n.value),loaded=(await fetch(c.info+'api/mask-extent/projects/'+id).then(r=>r.json())).project;
   const request={projectId:id,expectedRevision:loaded.revision,approve:true};
   for(const bad of [{...request,approve:false},{...request,path:'/arbitrary'},{...request,expectedRevision:loaded.revision-1}]){
     const reply=await post(bad);assert.equal(reply.status,400);assert.equal((await reply.json()).error.startsWith('MASK_EXTENT'),true);
   }
   const downloads=fs.mkdtempSync(path.join(c.store,'extent-download-'));await client.send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:downloads});
   const returned=p.waitForResponse(r=>r.url().endsWith('/api/mask-extent/export-sequence')&&r.status()===200);
   await click('export');const response=await returned;assert.equal(response.headers()['content-type'],'application/zip');assert.match(response.headers()['content-disposition'],/mask-extent-sequence.zip/);
   let name;for(let i=0;i<120&&!name;i++){name=fs.readdirSync(downloads).find(n=>n.endsWith('.zip'));if(!name)await new Promise(r=>setTimeout(r,50));}assert.ok(name);
   const zip=path.join(downloads,name);
   // Independent integer oracle from original source frames, no renderer geometry calls.
   run(`import sys,subprocess
from zipfile import ZipFile
from native_tone import decode
from pathlib import Path
w,h=32,24;stride=w*h*4;src=Path(sys.argv[2]);shape=sys.argv[3];offset=int(sys.argv[4])
raw=decode(src.read_bytes())[3] if src.suffix=='.png' else subprocess.check_output(['/opt/homebrew/bin/ffmpeg','-v','error','-threads','1','-i',str(src),'-threads','1','-pix_fmt','rgba','-f','rawvideo','pipe:1'],timeout=8)
with ZipFile(sys.argv[1]) as z:
 assert z.namelist()==[f'frame_{i:08d}.png' for i in range(3)]
 for i,(bw,bh) in enumerate(((8,18),(16,12),(24,6))):
  frame=raw if src.suffix=='.png' else raw[(i+offset)*stride:(i+offset+1)*stride]
  expected=bytearray(stride)
  for y in range(h):
   for x in range(w):
    dx,dy=2*x+1-w,2*y+1-h
    inside=abs(dx)<=bw and abs(dy)<=bh if shape=='rectangle' else dx*dx*bh*bh+dy*dy*bw*bw<=bw*bw*bh*bh
    if inside:
     j=(y*w+x)*4;expected[j:j+4]=frame[j:j+4]
  assert decode(z.read(f'frame_{i:08d}.png'))[3]==bytes(expected)
`,zip,fixture,shape,String(offset));
   assert.equal((await fetch(c.info+'api/mask-extent/projects/'+id).then(r=>r.json())).project.revision,loaded.revision);
   assert.equal(fs.readdirSync(c.store).filter(n=>n.startsWith('cut-mask-extent-')).length,0);
   await ready('export');
  }
  assert.deepEqual(await fetch(c.info+'api/projects').then(r=>r.json()),before);
  [source,video].forEach((f,i)=>assert.ok(fs.readFileSync(f).equals(old[i])));assert.deepEqual(c.errors,[]);
  console.log('PASS actual Mac protected UI transparent PNG ZIP download: static alpha and selected silent video, exact full-RGBA independent pixel oracle, stale/approval/path refused, no persistent render or ordinary writes');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1});

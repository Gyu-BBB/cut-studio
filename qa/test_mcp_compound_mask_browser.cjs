'use strict';
const {launch}=require('./test_audio_meter_browser.cjs');
const {execFileSync}=require('node:child_process'),fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',W=720,H=720;
const points=[[200,360],[360,360],[520,360],[30,360],[360,135],[360,180]];
const A=[[62,50,62,32,62,68],[37,83,51,83,23,83],[12,50,12,68,12,32],[37,17,23,17,51,17]];
const B=A.map(row=>row.map((v,i)=>v+(i%2===0?26:0)));
const paths=[A,B],want=[0,128,0,0,0,128];
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const py=process.env.CUT_STUDIO_MCP_PYTHON;assert.ok(py);
 const c=await launch(),p=c.page;
 try{
  const pdir=path.join(c.store,'projects');fs.chmodSync(pdir,0o700);
  const raw=Buffer.alloc(W*H*4);
  for(let y=0;y<H;y++)for(let x=0;x<W;x++)raw.set([255,0,0,x>=330&&x<390?128:255],(y*W+x)*4);
  const img=path.join(c.store,'alpha.png');
  execFileSync(ff,['-v','error','-f','rawvideo','-pixel_format','rgba','-video_size',W+'x'+H,'-i','-','-frames:v','1','-c:v','png','-threads','1',img],{input:raw,timeout:5000});
  const post=async(route,body,name)=>{
   const r=await fetch(c.info+route,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':name?'application/octet-stream':'application/json',...(name?{'X-Filename':name}:{})},body:name?body:JSON.stringify(body)});
   assert.ok(r.ok,await r.clone().text());return r.json();
  };
  const bytes=fs.readFileSync(img),asset=(await post('api/assets',bytes,'alpha.png')).asset;
  const id='compound-source',manualId='compound-manual';
  const project={id,name:'PRIVATE_SYNTHETIC_COMPOUND_INTERSECTION',version:1,width:W,height:H,fps:30,
   tracks:[{id:'v1',name:'Visual',type:'visual'}],assets:[asset],
   clips:[{id:'target',trackId:'v1',kind:'image',assetId:asset.id,start:0,duration:2/30,sourceIn:0}],exportRange:{in:0,out:1/30}};
  const {project:initial}=await post('api/save',project);
  const savedId=key=>path.join(pdir,key+'.cutstudio.json'),original=fs.readFileSync(savedId(id));
  const receipt=JSON.parse(execFileSync(py,['-B',path.join(__dirname,'test_mcp_approved_compound_mask_add_copy.py'),c.store],
   {cwd:path.join(__dirname,'..'),env:{...process.env,PYTHONPATH:path.join(__dirname,'..')+':'+__dirname},timeout:20000,encoding:'utf8'}));
  const sdk=JSON.parse(fs.readFileSync(savedId(receipt.projectId)));
  const expectedMask={op:'intersect',paths:paths.map(p=>p.map(r=>r.map(v=>v/100)))};
  assert.deepEqual(sdk,{...initial,id:receipt.projectId,clips:[{...initial.clips[0],maskCompound:expectedMask}]});
  await post('api/save',{...initial,id:manualId,name:'Manual compound mask'});
  await p.goto(c.info,{waitUntil:'networkidle0'});
  async function open(key){
   await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),key);await p.reload({waitUntil:'networkidle0'});
   await p.waitForSelector('.tl-clip[data-clip-id=target]');await p.focus('.tl-clip[data-clip-id=target]');await p.keyboard.press('Enter');
  }
  async function preview(expected){
   await p.waitForFunction((where,want)=>{
    const canvas=document.querySelector('#viewer-canvas').getContext('2d');
    return where.every(([x,y],i)=>Math.abs(canvas.getImageData(x,y,1,1).data[0]-want[i])<4);
   },{timeout:9000},points,expected);
  }
  async function exportOne(key){
   const old=await p.$eval('#export-link',n=>n.getAttribute('href'));
   await p.click('#sequence-marks');await p.click('#range-png-sequence');
   await p.waitForFunction(old=>{const n=document.querySelector('#export-link');return !n.hidden&&n.getAttribute('href')!==old||document.querySelector('#project-status').dataset.state==='error';},{timeout:22000},old);
   if(await p.$eval('#export-link',n=>n.hidden))throw Error(await p.$eval('#project-status',n=>n.textContent));
   const zip=path.join(c.store,'exports',await p.$eval('#export-link',n=>n.download)),png=path.join(c.store,key+'.png');
   execFileSync(py,['-c','import sys,pathlib,zipfile; pathlib.Path(sys.argv[2]).write_bytes(zipfile.ZipFile(sys.argv[1]).read("frame_00000000.png"))',zip,png]);
   return execFileSync(ff,['-v','error','-threads','1','-i',png,'-frames:v','1','-threads','1','-f','rawvideo','-pix_fmt','rgba','-'],{maxBuffer:W*H*5,timeout:8000});
  }
  await open(manualId);await preview([255,128,255,255,128,128]);
  await p.click('#compound-mask-editor summary');
  for(const [suffix,rows] of [['a',A],['b',B]]){
   await p.$eval('#compound-mask-'+suffix,(e,text)=>{e.value=text;e.dispatchEvent(new Event('input',{bubbles:true}));},
    rows.map(r=>r.join(' ')).join('\n'));
  }
  await p.select('#compound-mask-op','intersect');await p.click('#compound-mask-apply');
  const save=p.waitForResponse(r=>r.ok()&&r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/save');
  await p.click('#project-save');await save;
  const manual=JSON.parse(fs.readFileSync(savedId(manualId)));
  assert.deepEqual(manual,{...sdk,id:manualId,name:'Manual compound mask'});
  await open(manualId);await preview(want);const manualOutput=await exportOne('manual');
  await open(receipt.projectId);await preview(want);const sdkOutput=await exportOne('mcp');
  assert.deepEqual(sdkOutput,manualOutput);
  assert.deepEqual(points.map(([x,y])=>sdkOutput[(y*W+x)*4+3]),want);
  assert.deepEqual(fs.readFileSync(savedId(id)),original);
  assert.deepEqual(fs.readFileSync(path.join(c.store,'media',asset.id+'.png')),bytes);
  assert.deepEqual(c.errors,[]);
  console.log('Mac Chrome manual and approved compound intersection match every decoded RGBA byte across a 720×720 PNG; six independent alpha witnesses and original bytes verified.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});

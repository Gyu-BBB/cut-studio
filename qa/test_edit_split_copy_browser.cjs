const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),{execFileSync}=require('node:child_process');
const {launch}=require('./test_audio_meter_browser.cjs');
const bridge=[
 'import json, sys',
 'from edit_preflight import snapshot_revision, preview_split',
 'from edit_split_copy import split_copy',
 'from server import validate',
 'project=json.load(sys.stdin)',
 'cid,frame,copy_id,clip_id=sys.argv[1:]',
 'req={"projectId":project["id"],"clipId":cid,"atFrame":int(frame),"expectedRevision":snapshot_revision(project)}',
 'preview=preview_split(project,req)',
 'out=split_copy(project,req,new_project_id=copy_id,right_clip_id=clip_id)',
 'assert out["ok"],out',
 'assert validate(out["project"])==out["project"],"Native validation changed the candidate."',
 'assert out["before"]==preview["before"] and out["changes"]==[preview["changes"][0],preview["changes"][1]|{"clipId":clip_id}]',
 'print(json.dumps(out,ensure_ascii=False,allow_nan=False))'
].join('\n');
(async()=>{
 const c=await launch(),p=c.page;
 try{
  await p.goto(c.info,{waitUntil:'networkidle0'});await p.waitForSelector('.tl-clip[data-clip-id=c1]');
  const originalPath=path.join(c.store,'projects','first-cut.cutstudio.json'), raw=fs.readFileSync(originalPath), base=JSON.parse(raw);
  const count=()=>p.$$eval('.tl-clip',els=>els.length);
  assert.equal(await count(),base.clips.length);
  const check=(cid,frame,copyId,clipId)=>JSON.parse(execFileSync(process.env.PYTHON||'python3',
    ['-B','-c',bridge,cid,String(frame),copyId,clipId],{
      cwd:path.resolve(__dirname,'..'),env:{...process.env,CUT_STUDIO_DATA:c.store,PYTHONDONTWRITEBYTECODE:'1'},input:raw,
      encoding:'utf8'
    }));
  const video=check('c1',45,'qa-video-copy','qa-video-right');
  const audio=check('m1',225,'qa-audio-copy','qa-audio-right');
  for(const out of [video,audio]){
   assert.equal(out.sourceProjectId,base.id);
   assert.equal(out.project.clips.length,base.clips.length+1);
   assert.deepEqual(out.project.assets,base.assets);
   assert.deepEqual(out.project.tracks,base.tracks);
   assert.equal(fs.existsSync(path.join(c.store,'projects',out.projectId+'.cutstudio.json')),false,
     'the pure function must not have produced a file');
   assert.deepEqual(fs.readFileSync(originalPath),raw);
   // Explicit write into this throwaway app only, via the OLD native test
   // harness endpoint. This is not a split-copy endpoint or tool.
   const res=await p.evaluate(async project=>{
    const res=await fetch('/api/save',{method:'POST',headers:{'Content-Type':'application/json','X-Cut-Studio':'local'},body:JSON.stringify(project)});
    return [res.status,await res.json()];
   },out.project);
   assert.equal(res[0],200,JSON.stringify(res[1]));
   assert.deepEqual(res[1].project,out.project,'existing app writer must retain the exact candidate');
  }
  async function open(id){
   const order=await p.evaluate(()=>fetch('/api/projects').then(r=>r.json()).then(r=>r.projects.map(x=>x.id)));
   const ix=order.indexOf(id);assert.ok(ix>=0,id);
   await p.click('#project-open');await p.waitForSelector('#open-overlay[open]');
   await p.$$eval('#project-list .project-open-item',(a,i)=>a[i].click(),ix);
   await p.waitForFunction(id=>localStorage.getItem('cutStudioLast')===id&&!document.querySelector('#open-overlay').open,{timeout:6500},id);
  }
  await open(video.projectId);
  await p.waitForSelector('.tl-clip[data-clip-id=qa-video-right][data-kind=video]');
  assert.equal(await count(),base.clips.length+1);
  await open(audio.projectId);
  await p.waitForSelector('.tl-clip[data-clip-id=qa-audio-right][data-kind=audio]');
  assert.equal(await count(),base.clips.length+1);
  await open(base.id);assert.equal(await count(),base.clips.length);
  assert.equal(await p.$('.tl-clip[data-clip-id=qa-video-right]'),null);
  assert.deepEqual(fs.readFileSync(originalPath),raw,'source file bytes changed unexpectedly');
  assert.deepEqual(c.errors,[]);
  console.log('PASS native validation + isolated Mac Chrome: video and audio copies open with exact split metadata; pure generator wrote neither file, original bytes unaffected.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1});

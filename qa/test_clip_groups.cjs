'use strict';
const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const g=require('../static/clip-groups.js'),batch=require('../static/clip-batch-move.js');
const clone=p=>JSON.parse(JSON.stringify(p));
function fixture(fps=30){
 const clip=(id,kind,trackId,start,length,extra={})=>({id,kind,trackId,start:start/fps,duration:length/fps,sourceIn:3/fps,assetId:id,...extra});
 return {version:1,id:'p',fps,tracks:[{id:'v',type:'visual'},{id:'a',type:'audio'},{id:'v2',type:'visual'}],
  clips:[clip('v1','video','v',10,5,{assetId:'shared',audioDetached:true,avPeerId:'a1'}),
    clip('a1','audio','a',10,5,{assetId:'shared',audioFromVideo:true,avOriginId:'v1',avPeerId:'v1'}),
    clip('i1','image','v',20,5,{sourceIn:0,opacity:.7}),clip('t1','text','v2',11,4,{sourceIn:0,text:'title',assetId:null}),
    clip('other','image','v',45,5,{sourceIn:0}),clip('sound','audio','a',40,5)]};
}
test('persistent group includes reciprocal AV closure, canonical members, move selected one and dissolve',()=>{
 for(const fps of [24,25,30,50,60]){
  const p=fixture(fps),before=clone(p);assert.equal(g.valid(p),true);
  const created=g.create(p,['v1','i1'],'group-1');assert.deepEqual(created.memberIds,['a1','i1','v1']);assert.deepEqual(p,before);
  g.applyMetadata(p,created);assert.equal(p.version,2);assert.equal(g.valid(p),true);
  assert.deepEqual(g.selectedIds(p,'i1'),['a1','i1','v1']);
  assert.deepEqual(p.clipGroups[0].members.map(m=>[m.clipId,m.offsetFrames,m.durationFrames,m.sourceInFrame]),[['a1',0,5,3],['i1',10,5,0],['v1',0,5,3]]);
  const saved=clone(p);assert.equal(g.valid(saved),true);
  const move=g.move(saved,['i1'],15,60,batch.plan);assert.deepEqual(move.changes.map(c=>[c.id,c.afterFrame,!!c.groupAdded]),[['v1',25,true],['a1',25,true],['i1',35,false]]);
  for(const patch of move.changes)saved.clips.find(c=>c.id===patch.id).start=patch.start;
  assert.equal(g.valid(saved),true);assert.equal(g.preserved(p,saved),false);
  assert.deepEqual(saved.clipGroups,p.clipGroups);assert.equal(saved.clips[4].start,p.clips[4].start);
  const dissolved=g.dissolve(saved,'group-1');g.applyMetadata(saved,dissolved);
  assert.equal(saved.version,2);assert.deepEqual(saved.clipGroups,[]);assert.equal(g.valid(saved),true);
 }
});
test('reject overlaps, partial/changed linked membership, locked tracks, stale unsupported edits',()=>{
 const p=fixture();g.applyMetadata(p,g.create(p,['v1','i1'],'group-1'));const baseline=clone(p);
 assert.deepEqual(g.create(p,['v1','t1'],'new'),{error:'already'});
 const q=clone(p);q.tracks[1].locked=true;assert.equal(g.valid(q),true);
 assert.deepEqual(g.dissolve(q,'group-1'),{error:'locked'});
 assert.deepEqual(g.move(q,['v1'],1,60,batch.plan),{error:'locked'});
 assert.deepEqual(g.move(p,['i1'],21,60,batch.plan),{error:'overlap'});
 for(const edit of [x=>x.clips.splice(0,1),x=>x.clips[0].start=11/30,x=>x.clips[0].duration=4/30,x=>x.clips[0].trackId='v2',
    x=>x.clips[1].avPeerId='bad',x=>x.clipGroups[0].members.pop(),x=>x.clipGroups[0].members.reverse(),x=>x.clipGroups[0].members[0].offsetFrames=1,
    x=>x.clips[4].start=21/30,x=>x.clips[4].transition={fromId:'i1'},x=>x.tracks[0].psdRaster={}]) {
   const v=clone(p);edit(v);assert.equal(g.valid(v),false);assert.equal(g.preserved(p,v),false);
 }
 const v=clone(p);v.clips[2].opacity=.2;assert.equal(g.valid(v),true);assert.equal(g.preserved(p,v),false);
 const ordinary=clone(p);ordinary.clips[3].opacity=.3;assert.equal(g.preserved(p,ordinary),true);
 const locked=clone(p);locked.tracks[0].locked=true;assert.equal(g.preserved(p,locked),true);
 assert.deepEqual(p,baseline);
});
test('source wiring explicitly protects native group state and old version',()=>{
 const editor=fs.readFileSync(path.join(__dirname,'../static/editor.js'),'utf8'),server=fs.readFileSync(path.join(__dirname,'../server.py'),'utf8');
 assert.match(editor,/if\(groupOf\(c\)\)\{notify\(groupNotice\(\),true\);return true;\}/);
 assert.match(editor,/groups\.preserved\(before\.project,project\)/);
 assert.match(editor,/planSelection:\(p,ids,delta,maxFrame\)=>groups\.move/);
 assert.match(editor,/groupSaveRevision/);
 assert.match(server,/allow_clip_groups=False/);assert.match(server,/X-Cut-Group-Revision/);
 assert.match(server,/if d\.get\('version'\)!=clip_groups\.VERSION and sequences\.KEY not in d:raise ValueError\(clip_groups\.UNSUPPORTED\)/);
 assert.match(server,/if self\.path=='\/api\/clip-groups\/ordinary-copy'/);
});

test('prepared delayed save and GET mock: same-ID reload is a different group save session',async()=>{
 const vm=require('node:vm');
 const source=fs.readFileSync(path.join(__dirname,'../static/editor.js'),'utf8');
 const block=source.slice(source.indexOf('  async function save() {'),source.indexOf('  function commitFocusedInlineEdit(){'));
 function deferred(){let resolve,reject;const promise=new Promise((a,b)=>{resolve=a;reject=b;});return {promise,resolve,reject};}
 function harness(){
   const pending=[],notices=[],button={disabled:false};
   const context=vm.createContext({pending,notices,button,console,JSON,groups:{VERSION:2},
     dirtyGuard:{transition:(_state,event)=>({dirty:event})},localStorage:{setItem(){}},
     $:id=>id==='project-save'?button:null,clone:p=>JSON.parse(JSON.stringify(p)),
     json:(path,payload)=>{const d=deferred();pending.push({path,payload,token:null,...d});return d.promise;},
     api:(path,payload,headers)=>{const d=deferred();pending.push({path,payload:JSON.parse(payload),token:headers['X-Cut-Group-Revision'],...d});return d.promise;},
     stop(){},clearCurveAudition(){},releaseAll(){},renderAll(){},discardOwnDraft(){},cancelWheelZoom(){},
     endDrag(){},features:{emit(){}},subclipText:ko=>ko,setTimeout,
     notify:m=>notices.push(m),alertError:e=>notices.push(e.message),groupNotice:()=> 'group-refused'});
   vm.runInContext(`let zoomExtentAnchor=0,project={id:'same',version:2,clipGroups:[{id:'old'}],tracks:[]},projectGeneration=1,groupSaveRevision='a'.repeat(64),subclipSaveRevision=null,drag=null,revision=5,dirty='edit',saving=false,past=[],future=[],capturedRevision=-1,selected=null,playhead=0,activeTrack=null; function changed(){revision++;}
   ${block}
   globalThis.actions={save,loadProject,edit:()=>{project.clipGroups=[{id:'local'}];revision++;},state:()=>({project,groupSaveRevision,projectGeneration,revision,dirty,saving})};`,context);
   return {actions:context.actions,pending,notices};
 }
 // Delayed GET response arrives while old same-ID v2 save is pending.
 const h=harness(),saving=h.actions.save(),get=deferred();
 const reopen=get.promise.then(r=>h.actions.loadProject(r.project,r.groupRevision));
 get.resolve({project:{id:'same',version:2,clipGroups:[{id:'new-load'}],tracks:[]},groupRevision:'b'.repeat(64)});await reopen;
 h.pending[0].resolve({project:{id:'same',version:2,clipGroups:[{id:'old-saved'}],tracks:[]},groupRevision:'c'.repeat(64)});
 await saving;
 assert.equal(h.actions.state().groupSaveRevision,'b'.repeat(64));assert.equal(h.actions.state().project.clipGroups[0].id,'new-load');
 assert.equal(h.actions.state().dirty,'open_success');assert.equal(h.notices.length,0);
 // Reopened same-ID v1 must not be forced into empty v2 by old response.
 const j=harness(),old=j.actions.save();
 j.actions.loadProject({id:'same',version:1,tracks:[]},null);
 j.pending[0].resolve({project:{id:'same',version:2,clipGroups:[{id:'old-saved'}],tracks:[]},groupRevision:'c'.repeat(64)});
 await old;assert.equal(j.actions.state().project.version,1);assert.equal(j.actions.state().groupSaveRevision,null);assert.equal(j.notices.length,0);
 // Old failure also cannot change newer project dirty state or display stale error.
 const k=harness(),failed=k.actions.save();k.actions.loadProject({id:'same',version:2,clipGroups:[],tracks:[]},'d'.repeat(64));
 k.pending[0].reject(Error('old-save-failed'));await failed;assert.equal(k.actions.state().dirty,'open_success');assert.equal(k.notices.length,0);
 // Save completion before delayed GET: its loaded stale revision is not replaced.
 const l=harness(),first=l.actions.save(),laterGet=deferred(),later=laterGet.promise.then(r=>l.actions.loadProject(r.project,r.groupRevision));
 l.pending[0].resolve({project:{id:'same',version:2,clipGroups:[{id:'saved'}],tracks:[]},groupRevision:'e'.repeat(64)});await first;
 laterGet.resolve({project:{id:'same',version:2,clipGroups:[{id:'old-get'}],tracks:[]},groupRevision:'a'.repeat(64)});await later;
 const next=l.actions.save();assert.equal(l.pending[1].token,'a'.repeat(64));l.pending[1].reject(Error('stale-server-token'));await next;
 assert.equal(l.actions.state().project.clipGroups[0].id,'old-get');assert.equal(l.actions.state().dirty,'save_failed');
 // Same session concurrent local edit: adopt actual committed server token
 // but do not replace the newer unsaved graph.
 const m=harness(),save=m.actions.save();m.actions.edit();
 m.pending[0].resolve({project:{id:'same',version:2,clipGroups:[{id:'saved'}],tracks:[]},groupRevision:'f'.repeat(64)});await save;
 assert.equal(m.actions.state().groupSaveRevision,'f'.repeat(64));assert.equal(m.actions.state().project.clipGroups[0].id,'local');
 assert.equal(m.actions.state().dirty,'save_stale');
});

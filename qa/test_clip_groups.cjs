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
 assert.match(server,/if d\.get\('version'\)!=clip_groups\.VERSION:raise ValueError\(clip_groups\.UNSUPPORTED\)/);
 assert.match(server,/if self\.path=='\/api\/clip-groups\/ordinary-copy'/);
});

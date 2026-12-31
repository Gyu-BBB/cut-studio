// Batch move, duplicate, delete and ripple delete, and what they do to clip groups. No browser needed.
const assert=require('node:assert/strict');
const batch=require('../static/clip-batch-move.js'),groups=require('../static/clip-groups.js');

const fps=30,maxFrame=1800*fps;
const track=(id,type='visual',more={})=>({id,name:id,type,muted:false,...more});
const clip=(id,trackId,start,length,more={})=>({id,trackId,kind:trackId[0]==='a'?'audio':'video',assetId:'asset',start:start/fps,duration:length/fps,sourceIn:0,...more});
const copy=value=>JSON.parse(JSON.stringify(value));
const at=(project,...ids)=>ids.map(id=>{const c=project.clips.find(c=>c.id===id);return c?[c.trackId,Math.round(c.start*fps),Math.round(c.duration*fps)].join(' '):null;});
const nothing=new Set();
let serial=0;
const newId=()=>'new'+String(++serial).padStart(3,'0');
// Plans, applies to a copy and proves that planning alone wrote nothing.
function edit(project,planner,args){
  const before=JSON.stringify(project),plan=planner(project,{maxFrame,edited:nothing,newId,...args}),after=copy(project);
  assert.equal(JSON.stringify(project),before);
  if(!plan.error)batch.apply(after,plan);
  return {plan,after};
}
const refused=(project,planner,args,error,id)=>{
  const {plan,after}=edit(project,planner,args);
  assert.equal(plan.error,error);if(id)assert.equal(plan.id,id);
  assert.deepEqual(after,project);
};

// Three tracks, five clips and a transition between two of them.
const project={version:1,fps,assets:[{id:'asset',kind:'video',duration:600}],
  tracks:[track('v1'),track('v2'),track('v3')],
  clips:[clip('a','v1',0,40),clip('b','v1',30,40,{transition:{kind:'dissolve',fromId:'a',duration:10/fps}}),
    clip('c','v2',20,30),clip('d','v2',110,30),clip('e','v3',10,20)]};
const lockedTrack=id=>({...copy(project),tracks:project.tracks.map(t=>({...t,locked:t.id===id}))});

{ // Moving: distances, tracks and the transition stay; clips that are not selected do not change.
  const {plan,after}=edit(project,batch.planMove,{ids:['a','b','c'],delta:25});
  assert.deepEqual(plan.changes.map(c=>[c.id,c.beforeFrame,c.afterFrame]),[['a',0,25],['b',30,55],['c',20,45]]);
  assert.deepEqual(at(after,'a','b','c','d','e'),['v1 25 40','v1 55 40','v2 45 30','v2 110 30','v3 10 20']);
  assert.deepEqual(after.clips[1].transition,project.clips[1].transition);
  assert.equal(batch.joined(batch.layout(after)).length,1);
  // Undo is the snapshot taken before; redo is the same plan again.
  const again=edit(project,batch.planMove,{ids:['a','b','c'],delta:25});
  assert.deepEqual(again.after,after);
}
{ // One collision, a locked track or a border refuses the whole edit.
  refused(project,batch.planMove,{ids:['a','b','c'],delta:70},'overlap','d');
  refused(project,batch.planMove,{ids:['b','c'],delta:5},'transition','b');
  refused(project,batch.planMove,{ids:['a','b'],delta:-1},'range');
  refused(project,batch.planMove,{ids:['a','b'],delta:maxFrame},'range');
  refused(project,batch.planMove,{ids:['a','gone'],delta:1},'selection','gone');
  refused(lockedTrack('v2'),batch.planMove,{ids:['a','b','c'],delta:25},'locked','c');
  assert.equal(batch.planMove(project,{ids:['a','b','c'],delta:70,maxFrame}).rows.length,3,'a drag can still show the attempt');
}
{ // Changing tracks keeps the distance in tracks as well.
  const {after}=edit(project,batch.planMove,{ids:['a','b','d'],delta:50,lane:1,lead:'a'});
  assert.deepEqual(at(after,'a','b','c','d','e'),['v2 50 40','v2 80 40','v2 20 30','v3 160 30','v3 10 20']);
  assert.equal(batch.joined(batch.layout(after)).length,1);
  refused(project,batch.planMove,{ids:['a','b','e'],delta:200,lane:1,lead:'a'},'lane','e');
  refused(lockedTrack('v2'),batch.planMove,{ids:['a','b'],delta:200,lane:1,lead:'a'},'lockedLane');
  // A single free clip follows the mouse rules: it may land on another clip but not leave its transition.
  assert.deepEqual(at(edit(project,batch.planMove,{ids:['c'],delta:80,free:true}).after,'c'),['v2 100 30']);
  refused(project,batch.planMove,{ids:['b'],delta:100,lane:1,free:true},'transitionLane','b');
}
{ // The dialog passes its arguments like the strict planner and gets the same tolerant rules.
  const args={clips:project.clips,tracks:project.tracks,fps,maxFrame,ids:['a','b'],delta:3};
  assert.deepEqual(batch.planKeeping(args).changes.map(c=>c.afterFrame),[3,33]);
  assert.equal(batch.planKeeping({...args,delta:0}).error,'offset');assert.equal(batch.planKeeping({...args,delta:NaN}).error,'offset');
  assert.equal(batch.plan(args).error,'transition');
}
{ // Duplicating: new IDs, same distances and tracks, and a transition between the copies.
  const {plan,after}=edit(project,batch.planDuplicate,{ids:['a','b','c'],at:200}),names=new Map(plan.pairs);
  assert.deepEqual(after.clips.slice(0,5),project.clips);
  assert.deepEqual(at(after,...['a','b','c'].map(id=>names.get(id))),['v1 200 40','v1 230 40','v2 220 30']);
  assert.equal(after.clips.find(c=>c.id===names.get('b')).transition.fromId,names.get('a'));
  assert.equal(batch.joined(batch.layout(after)).length,2);
  // Only the later clip of the transition is copied: the copy has none.
  const half=edit(project,batch.planDuplicate,{ids:['b']});
  assert.equal(Object.hasOwn(half.after.clips.at(-1),'transition'),false);assert.equal(half.after.clips[1].transition.fromId,'a');
  assert.deepEqual(at(half.after,half.plan.pairs[0][1]),['v1 70 40']);
  // The copies of c and d would start right behind d; a copy onto another clip is refused as a whole.
  assert.deepEqual(edit(project,batch.planDuplicate,{ids:['c','d']}).plan.added.map(c=>Math.round(c.start*fps)),[140,230]);
  refused(project,batch.planDuplicate,{ids:['a','c'],at:90},'copyOverlap','d');
  refused(project,batch.planDuplicate,{ids:['a'],at:maxFrame-10},'range');
  const full={...project,clips:Array.from({length:179},(_,i)=>clip('x'+i,'v1',i*10,10))};
  refused(full,batch.planDuplicate,{ids:['x0','x1'],at:5000},'limit');
}
{ // Deleting: selected clips and transitions only; a transition without its first clip goes too.
  assert.deepEqual(at(edit(project,batch.planDelete,{ids:['a','c','e']}).after,'a','b','c','d','e'),[null,'v1 30 40',null,'v2 110 30',null]);
  assert.equal(Object.hasOwn(edit(project,batch.planDelete,{ids:['a']}).after.clips[0],'transition'),false);
  const only=edit(project,batch.planDelete,{transitions:['b']}).after;
  assert.equal(only.clips.length,5);assert.equal(Object.hasOwn(only.clips[1],'transition'),false);
  refused(lockedTrack('v2'),batch.planDelete,{ids:['a','c']},'locked','c');
  refused(lockedTrack('v1'),batch.planDelete,{transitions:['b']},'locked','b');
  refused(project,batch.planDelete,{ids:[]},'empty');refused(project,batch.planDelete,{transitions:['c']},'selection','c');
}
{ // Ripple delete closes exactly the removed time on each track and leaves the other tracks alone.
  const row={...copy(project),clips:[clip('p','v1',10,20),clip('q','v1',35,10),clip('r','v1',50,20),clip('s','v1',77,5),clip('t','v2',60,10),clip('u','v3',60,10)]};
  assert.deepEqual(at(edit(row,batch.planRippleDelete,{ids:['q']}).after,'p','q','r','s','t'),['v1 10 20',null,'v1 40 20','v1 67 5','v2 60 10']);
  assert.deepEqual(at(edit(row,batch.planRippleDelete,{ids:['p','r']}).after,'q','s','t'),['v1 15 10','v1 37 5','v2 60 10']);
  // A track that ripples in sync follows, and refuses when one of its clips crosses the edit.
  row.tracks[1].syncRipple=true;
  assert.deepEqual(at(edit(row,batch.planRippleDelete,{ids:['q']}).after,'r','s','t','u'),['v1 40 20','v1 67 5','v2 50 10','v3 60 10']);
  refused({...row,clips:[...row.clips,clip('w','v2',30,8)]},batch.planRippleDelete,{ids:['q']},'sync','w');
  row.tracks[1].locked=true;refused(row,batch.planRippleDelete,{ids:['q']},'locked','t');
  // A clip that overlaps the removed range refuses the edit.
  refused(project,batch.planRippleDelete,{ids:['a']},'rippleOverlap','b');
}

// A picture, its linked sound and a title, joined into one group.
const pair={version:1,fps,assets:[{id:'asset',kind:'video',duration:600}],
  tracks:[track('v1'),track('v2'),track('a1','audio')],
  clips:[clip('pic','v1',10,30,{audioDetached:true,avPeerId:'snd'}),clip('snd','a1',10,30,{audioFromVideo:true,avOriginId:'pic',avPeerId:'pic'}),
    clip('ttl','v2',15,20,{kind:'text',assetId:null}),clip('far','v1',90,30,{transition:null})]};
const grouped=(()=>{
  const p=copy(pair),made=groups.create(p,['pic','ttl'],'g1');
  assert.deepEqual(made.memberIds,['pic','snd','ttl'],'the linked sound joins the group');
  groups.applyMetadata(p,made);
  assert.ok(groups.valid(p));assert.equal(Object.hasOwn(p.clips[3],'transition'),false,'an emptied field is dropped');
  return p;
})();
const edited=(p,planner,args,finish=()=>{})=>{const {plan,after}=edit(p,planner,args);assert.equal(plan.error,undefined);finish(after,plan);groups.refresh(after);assert.ok(groups.valid(after));return {plan,after};};
{ // Reselect, move, duplicate, save and dissolve.
  assert.deepEqual(groups.selectedIds(grouped,'ttl'),['pic','snd','ttl']);
  const ids=groups.selectedIds(grouped,'pic'),moved=edited(grouped,batch.planMove,{ids,delta:12}).after;
  assert.deepEqual(at(moved,...ids),['v1 22 30','a1 22 30','v2 27 20']);
  assert.deepEqual(moved.clipGroups,grouped.clipGroups,'offsets inside the group stay the same');
  const doubled=edited(moved,batch.planDuplicate,{ids,at:200},(p,plan)=>groups.copyGroups(p,plan.pairs,newId));
  assert.equal(doubled.after.clipGroups.length,2);
  const names=new Map(doubled.plan.pairs),fresh=doubled.after.clipGroups.find(g=>g.id!=='g1');
  assert.deepEqual(fresh.members.map(m=>m.clipId).sort(),[...names.values()].sort());
  const [pic,snd]=['pic','snd'].map(id=>doubled.after.clips.find(c=>c.id===names.get(id)));
  assert.deepEqual([pic.avPeerId,snd.avPeerId,snd.avOriginId],[snd.id,pic.id,pic.id]);
  const reopened=copy(doubled.after);
  assert.ok(groups.valid(reopened));
  groups.applyMetadata(reopened,groups.dissolve(reopened,'g1'));
  assert.equal(reopened.clipGroups.length,1);assert.deepEqual(reopened.clips,doubled.after.clips);
  // Moving a whole group to another track keeps it a group.
  const titleUp=copy(grouped);titleUp.tracks.push(track('v3'));
  refused(titleUp,batch.planMove,{ids,delta:0,lane:1,lead:'pic'},'linkedLane','pic');
}
{ // A locked track or half of a group or link refuses; nothing moves.
  const shut=copy(grouped);shut.tracks[2].locked=true;
  refused(shut,batch.planMove,{ids:['pic','snd','ttl'],delta:5},'locked','snd');refused(shut,batch.planDelete,{ids:['pic','snd','ttl']},'locked','snd');
  refused(shut,batch.planDuplicate,{ids:['pic','snd','ttl'],at:300},'locked','snd');
  assert.equal(groups.dissolve(shut,'g1').error,'locked');
  refused(grouped,batch.planMove,{ids:['ttl'],delta:5},'group');refused(grouped,batch.planDelete,{ids:['ttl']},'group');
  refused(pair,batch.planDelete,{ids:['pic']},'linkedPair','pic');
}
{ // One opened member may change; its group follows, every other member and group must stay.
  const {after}=edit(grouped,batch.planMove,{ids:['ttl'],delta:5,edited:new Set(['ttl'])});
  groups.refresh(after);
  assert.ok(groups.valid(after));assert.equal(after.clipGroups[0].members.find(m=>m.clipId==='ttl').offsetFrames,10);
  assert.ok(groups.onlyChanged(grouped,after,'ttl'));assert.equal(groups.onlyChanged(grouped,after,'pic'),false);assert.equal(groups.onlyChanged(grouped,after,null),false);
  assert.equal(groups.preserved(grouped,after),false);
  // Without the linked pair only the title is left, which is no longer a group.
  const gone=edited(grouped,batch.planDelete,{ids:['pic','snd'],edited:new Set(['pic'])}).after;
  assert.deepEqual(gone.clipGroups,[]);
}
{ // A refusal to group names what is in the way.
  const busy=copy(pair);busy.clips[3].transition={kind:'dissolve',fromId:'pic',duration:.5};
  const made=groups.create(busy,['pic','ttl'],'g1');
  assert.equal(made.error,'special');
  assert.match(groups.reason(busy,made.error,0),/전환·크로스페이드/);assert.match(groups.reason(busy,made.error,1),/transitions or crossfades/);
  assert.equal(groups.create({...copy(pair),version:3},['pic','ttl'],'g1').error,'special');
}
for(const code of ['overlap','locked','range','transition','sync','single','linked','stale'])for(const words of batch.explain(code))assert.ok(words.length>5);
console.log('PASS batch move, duplicate, delete, ripple delete and clip groups');

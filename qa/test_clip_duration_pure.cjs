// Length of several clips at once: shared and individual limits, ripple with unchanged gaps, refusals.
const assert=require('node:assert/strict');
const {planLengths}=require('../static/clip-duration.js');
const batch=require('../static/clip-batch-move.js'),groups=require('../static/clip-groups.js');

const fps=30,maxFrame=1800*fps;
const track=(id,type='visual',more={})=>({id,name:id,type,muted:false,...more});
const clip=(id,trackId,start,length,more={})=>({id,trackId,kind:trackId[0]==='a'?'audio':'video',assetId:'asset',start:start/fps,duration:length/fps,sourceIn:0,...more});
const copy=value=>JSON.parse(JSON.stringify(value));
const at=(project,...ids)=>ids.map(id=>{const c=project.clips.find(c=>c.id===id);return [Math.round(c.start*fps),Math.round(c.duration*fps)];});
const run=(project,args)=>{
  const before=JSON.stringify(project),plan=planLengths(project,{mode:'set',limit:'common',maxFrame,...args}),after=copy(project);
  assert.equal(JSON.stringify(project),before);
  if(!plan.error)batch.apply(after,plan);
  return {plan,after};
};

// a and b on v1, c on v2. a can grow to 40 (b follows), b to 100 (end of its source), c to 60 (d follows).
const project={version:1,fps,assets:[{id:'asset',kind:'video',duration:100/fps}],tracks:[track('v1'),track('v2'),track('v3')],
  clips:[clip('a','v1',10,20),clip('b','v1',50,30),clip('c','v2',0,25),clip('d','v2',60,10),clip('t','v3',0,50,{kind:'text',assetId:null})]};
const ids=['a','b','c'];
{ // Growing: everybody stops at the tightest limit, or each clip at its own.
  const shared=run(project,{ids,frames:200});
  assert.deepEqual(at(shared.after,...ids),[[10,40],[50,40],[0,40]]);
  assert.deepEqual(shared.plan.report.map(r=>[r.from,r.to,r.reason]),[[20,40,'next'],[30,40,'shared'],[25,40,'shared']]);
  const own=run(project,{ids,frames:200,limit:'individual'});
  assert.deepEqual(at(own.after,...ids),[[10,40],[50,100],[0,60]]);
  assert.deepEqual(own.plan.report.map(r=>r.reason),['next','source','next']);
  // The same by adding frames: the shared amount is the smallest room, 20 frames.
  assert.deepEqual(at(run(project,{ids,mode:'change',frames:50}).after,...ids),[[10,40],[50,50],[0,45]]);
  assert.deepEqual(at(run(project,{ids,mode:'change',frames:50,limit:'individual'}).after,...ids),[[10,40],[50,80],[0,60]]);
  assert.deepEqual(at(run(project,{ids,mode:'change',frames:7}).after,...ids),[[10,27],[50,37],[0,32]]);
  for(const {after} of [shared,own])assert.deepEqual(at(after,'d','t'),[[60,10],[0,50]],'other clips stay');
}
{ // Shrinking leaves every start, so the gaps stay open; no clip gets shorter than one frame.
  assert.deepEqual(at(run(project,{ids,frames:5}).after,...ids,'d'),[[10,5],[50,5],[0,5],[60,10]]);
  assert.deepEqual(at(run(project,{ids,mode:'change',frames:-24}).after,...ids),[[10,1],[50,11],[0,6]]);
  assert.deepEqual(at(run(project,{ids,mode:'change',frames:-24,limit:'individual'}).after,...ids),[[10,1],[50,6],[0,1]]);
  assert.deepEqual(run(project,{ids,mode:'change',frames:-24}).plan.report.map(r=>r.reason),['minimum','shared','shared']);
  // Fades never get longer than half of the clip.
  const faded=copy(project);faded.clips[1].fadeIn=.5;
  assert.equal(run(faded,{ids:['b'],frames:10}).after.clips[1].fadeIn,5/fps);
}

// Four clips on one track with three different gaps (5, 12 and 31 frames), another track and a locked one.
const row={version:1,fps,assets:[{id:'asset',kind:'video',duration:600}],tracks:[track('v1'),track('v2'),track('v3','visual',{locked:true})],
  clips:[clip('p','v1',8,20),clip('q','v1',33,20),clip('r','v1',65,20),clip('s','v1',116,20),clip('o','v2',30,60),clip('k','v3',40,15)]};
const gaps=p=>['p','q','r','s'].map(id=>at(p,id)[0]).map(([start],i,all)=>i?start-all[i-1][0]-all[i-1][1]:start);
{ // Ripple: the first start and all gaps stay, later clips follow, other and locked tracks do not move.
  for(const [args,lengths] of [[{ids:['p','q','r'],frames:45},[45,45,45,20]],[{ids:['p','q','r'],frames:6},[6,6,6,20]],
    [{ids:['q','s'],mode:'change',frames:9},[20,29,20,29]],[{ids:['p','r'],mode:'change',frames:-13},[7,20,7,20]]]){
    const {after}=run(row,{ripple:true,...args});
    assert.deepEqual(gaps(after),[8,5,12,31]);assert.deepEqual(['p','q','r','s'].map(id=>at(after,id)[0][1]),lengths);
    assert.deepEqual(at(after,'o','k'),[[30,60],[40,15]]);
  }
  assert.equal(run(row,{ids:['p','k'],frames:9,ripple:true}).plan.error,'locked');
  const title={...row,clips:row.clips.map(c=>c.id==='p'?{...c,kind:'text',assetId:null}:c)};
  assert.equal(run(title,{ids:['p'],mode:'change',frames:maxFrame,ripple:true}).plan.error,'range','followers would pass the end');
}
{ // A track that ripples in sync follows the edited track, or refuses.
  const sync=copy(row);sync.tracks[1].syncRipple=true;
  assert.equal(run(sync,{ids:['p'],frames:30,ripple:true}).plan.error,undefined);assert.deepEqual(at(run(sync,{ids:['p'],frames:30,ripple:true}).after,'o'),[[40,60]]);
  assert.deepEqual([run(sync,{ids:['q'],frames:30,ripple:true}).plan].map(p=>[p.error,p.id]),[['sync','o']]);
  sync.tracks[1].locked=true;assert.equal(run(sync,{ids:['p'],frames:30,ripple:true}).plan.error,'locked');
}
{ // Transitions: ripple keeps the overlap; without it the first clip of a transition cannot change.
  const joined={...copy(row),clips:[clip('p','v1',8,20),clip('q','v1',22,20,{transition:{kind:'dissolve',fromId:'p',duration:.2}}),clip('r','v1',65,20)]};
  assert.deepEqual(at(run(joined,{ids:['p','q'],frames:50,ripple:true}).after,'p','q','r'),[[8,50],[52,50],[125,20]]);
  assert.equal(batch.joined(batch.layout(run(joined,{ids:['p','q'],frames:50,ripple:true}).after)).length,1);
  assert.deepEqual([run(joined,{ids:['p','q'],frames:50}).plan].map(p=>[p.error,p.id]),[['transition','p']]);
  assert.deepEqual(at(run(joined,{ids:['q'],frames:2}).after,'q'),[[22,7]],'one frame longer than the transition');
}
{ // A linked picture and sound change together and share the tighter limit.
  const pair={version:1,fps,assets:[{id:'asset',kind:'video',duration:600}],tracks:[track('v1'),track('a1','audio'),track('v2')],
    clips:[clip('pic','v1',0,30,{avPeerId:'snd',audioDetached:true}),clip('snd','a1',0,30,{avPeerId:'pic',audioFromVideo:true,avOriginId:'pic'}),
      clip('song','a1',50,40),clip('ttl','v2',0,10,{kind:'text',assetId:null})]};
  assert.deepEqual(at(run(pair,{ids:['pic'],frames:90,limit:'individual'}).after,'pic','snd'),[[0,50],[0,50]]);
  assert.deepEqual(at(run(pair,{ids:['pic'],frames:90,ripple:true}).after,'pic','snd','song'),[[0,90],[0,90],[110,40]]);
  // In a group the member records follow, and the group stays valid for saving.
  groups.applyMetadata(pair,groups.create(pair,['pic','ttl'],'g1'));
  const {after}=run(pair,{ids:groups.selectedIds(pair,'ttl'),frames:42});groups.refresh(after);
  assert.ok(groups.valid(after));assert.deepEqual(after.clipGroups[0].members.map(m=>m.durationFrames),[42,42,42]);
}
{ // Clips whose length is bound to something else are refused by name; so is a request that changes nothing.
  const odd=(more)=>({...copy(row),clips:row.clips.map(c=>c.id==='q'?{...c,...more}:c)}),first=p=>[p.plan.error,p.plan.id];
  assert.deepEqual(first(run(odd({ratePercent:200}),{ids:['p','q'],frames:9})),['retime','q']);
  assert.deepEqual(first(run(odd({stabilization:{}}),{ids:['p','q'],frames:9})),['stabilization','q']);
  assert.deepEqual(first(run(odd({maskFrameEdits:[1]}),{ids:['p','q'],frames:9})),['mask','q']);
  assert.equal(run(row,{ids:['p','q'],frames:20}).plan.error,'unchanged');
  assert.equal(run(row,{ids:['p'],frames:0}).plan.error,'length');assert.equal(run(row,{ids:['p'],frames:2.5}).plan.error,'length');
  assert.equal(run(row,{ids:['p'],mode:'change',frames:0}).plan.error,'offset');assert.equal(run(row,{ids:[],frames:9}).plan.error,'empty');
  const tight={...copy(project),clips:[clip('a','v1',0,10),clip('b','v1',10,10),clip('c','v2',0,40),clip('d','v2',30,40,{transition:{kind:'dissolve',fromId:'c',duration:.2}})]};
  assert.equal(run(tight,{ids:['a','d'],frames:9}).plan.error,'noShared');
}
console.log('PASS length of several clips');

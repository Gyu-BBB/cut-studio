// Pure checks of static/sequences.js: switching, cycles, nesting and refreshing. No browser.
'use strict';
const assert=require('node:assert/strict');
const Q=require('../static/sequences.js');
const copy=value=>JSON.parse(JSON.stringify(value));

const track=(id,type='visual',more={})=>({id,name:id,type,muted:false,...more});
const clip=(id,trackId,start,duration,more={})=>({id,trackId,kind:'video',assetId:'m1',start,duration,sourceIn:0,...more});
const asset=(id,more={})=>({id,name:id,type:'video',duration:20,width:1280,height:720,hasAudio:true,...more});
const project=(clips,more={})=>({version:1,id:'p',name:'P',width:1280,height:720,fps:30,assets:[asset('m1')],
  tracks:[track('a1','audio'),track('v1'),track('v2'),track('v3')],clips,markers:[],exportRange:{},...more});

{ // Switching keeps every sequence as it is, in both directions, for ten rounds.
  const p=project([clip('c1','v1',0,2)]);
  Q.ensureState(p,'하나');
  p.sequences.list.push({id:'b',name:'둘',data:{...Q.blank(p,()=>'t'+Math.random(),['A','B','C']),fps:25,markers:[{id:'m',name:'m',time:1}]}},
    {id:'c',name:'셋',closed:true,data:{...Q.extract(project([clip('z','v2',1,1)])),version:2,clipGroups:[]}});
  const contents=()=>JSON.stringify(Q.list(p).map(r=>Object.entries(Q.contentOf(p,r.id)).sort()));
  const before=contents(),prints=JSON.stringify([...Q.prints(p)]);
  for(let i=0;i<10;i++){
    assert.equal(Q.activate(p,'b'),true);assert.equal(p.fps,25);assert.equal(p.markers.length,1);assert.equal(p.id,'p');assert.equal(p.assets.length,1);
    Q.activate(p,'c');assert.equal(p.version,2);assert.equal(Q.list(p).find(r=>r.id==='c').closed,undefined);
    Q.activate(p,'main');assert.equal(p.version,1);assert.ok(!('clipGroups' in p));
  }
  assert.equal(contents(),before);assert.equal(JSON.stringify([...Q.prints(p)]),prints);
  assert.equal(Q.activate(p,'main'),false);assert.equal(Q.activate(p,'nothing'),false);
}
{ // Cycles, direct and through another sequence.
  const nested=id=>[clip('n','v1',0,1,{sequenceId:id})];
  const p=project(nested('b'),{sequences:{active:'main',list:[{id:'main',name:'M'},{id:'b',name:'B',data:Q.extract(project(nested('c')))},{id:'c',name:'C',data:Q.extract(project([]))}]}});
  assert.equal(Q.wouldCycle(p,'main','main'),true);assert.equal(Q.wouldCycle(p,'c','main'),true);assert.equal(Q.wouldCycle(p,'c','b'),true);
  assert.equal(Q.wouldCycle(p,'main','c'),false);assert.deepEqual(Q.parentsOf(p,'c'),['b']);
  assert.equal(Q.looped(p),false);const loop=copy(p);loop.sequences.list[2].data.clips.push(clip('l','v1',0,1,{sequenceId:'main'}));assert.equal(Q.looped(loop),true);
  // A change deep inside changes the fingerprint of every sequence around it, and of no other.
  const before=Q.prints(p);p.sequences.list[2].data.clips.push(clip('x','v1',0,1));const after=Q.prints(p);
  for(const id of ['main','b','c'])assert.notEqual(before.get(id),after.get(id));
  p.markers.push({id:'k',name:'k',time:1});assert.equal(Q.prints(p).get('main'),after.get('main'));
  // A detached copy is recognised by the derived asset alone.
  p.assets.push(asset('d1',{sequenceId:'c'}));assert.equal(Q.sequenceOf(p,{assetId:'d1'}),'c');assert.equal(Q.sequenceOf(p,{assetId:'m1'}),null);
}
{ // Three clips with a transition and sound move together and keep their relative time.
  const p=project([clip('c1','v1',2,2),clip('c2','v1',3.5,2,{transition:{kind:'dissolve',duration:.5,fromId:'c1'}}),
    clip('s1','a1',2.5,1,{kind:'audio'}),clip('k','v1',8,1),clip('bg','v3',0,1)]);
  assert.equal(Q.nestPlan(p,['c2']).error,'link');
  const plan=Q.nestPlan(p,['c1','c2','s1']);
  assert.deepEqual(plan.slot,{start:2,duration:3.5,visual:true,trackId:'v1'});
  assert.deepEqual(plan.data.clips.map(c=>c.start),[0,1.5,.5]);assert.deepEqual(plan.data.tracks.map(t=>t.id),['a1','v1']);
  Q.ensureState(p,'M');
  Q.applyNest(p,plan,{sequence:{id:'n',name:'N'},clip:{id:'i',x:.5},track:{id:'t',name:'T'},asset:asset('sequence-1',{sequenceId:'n',duration:3.5})});
  assert.deepEqual(p.clips.map(c=>c.id),['i','k','bg']);
  assert.deepEqual([p.clips[0].start,p.clips[0].duration,p.clips[0].sourceIn,p.clips[0].kind],[2,3.5,0,'video']);
  assert.equal(p.sequences.list[1].data.clips.length,3);
  // Refreshing points every instance at the new file, in open and stored sequences, and trims a longer clip.
  Q.activate(p,'n');Q.activate(p,'main');
  const result=Q.relink(p,{n:asset('sequence-2',{sequenceId:'n',duration:3})});
  assert.deepEqual([result.changed,result.shortened,p.clips[0].assetId,p.clips[0].duration],[true,1,'sequence-2',3]);
  assert.deepEqual(p.assets.map(a=>a.id),['m1','sequence-2']);
  assert.equal(Q.relink(p,{n:asset('sequence-2',{sequenceId:'n',duration:3})}).changed,false);
}
{ // Nesting must not change the stacking order, the gain or the mute state.
  const between=project([clip('a','v1',0,2),clip('b','v2',0,2),clip('c','v3',0,2)]);
  assert.equal(Q.nestPlan(between,['a','c']).error,'order');
  const gain=project([clip('a','v1',0,2)]);gain.tracks[1].audioGainDb=-6;
  const plan=Q.nestPlan(gain,['a']);
  assert.equal(plan.slot.trackId,undefined);assert.equal(plan.slot.insertAt,2);assert.equal(plan.data.tracks[0].audioGainDb,-6);
  const gap=project([clip('a','v1',0,1),clip('x','v1',2,1),clip('b','v1',4,1)]);
  assert.equal(Q.nestPlan(gap,['a','b']).slot.insertAt,2);
  const solo=project([clip('a','v1',0,1),clip('s','v2',0,1)]);solo.tracks[2].audioSolo=true;
  assert.equal(Q.nestPlan(solo,['a','s']).slot.trackId,'v2');
  assert.equal(Q.nestPlan(project([clip('a','v1',0,1,{blendMode:'screen'}),clip('u','v1',0,1)].map((c,i)=>i?{...c,trackId:'v1',id:'u'}:{...c,trackId:'v2'})),['a']).error,'blend');
  const locked=project([clip('a','v1',0,1)]);locked.tracks[1].locked=true;assert.equal(Q.nestPlan(locked,['a']).error,'locked');
  const sound=Q.nestPlan(project([clip('s','a1',1,2,{kind:'audio'})]),['s']);
  assert.deepEqual(sound.slot,{start:1,duration:2,visual:false,trackId:'a1'});
  assert.equal(Q.nestPlan(project([]),[]).error,'empty');
}
{ // Names survive the server's cleaning, and format 3 refuses special sequences.
  assert.equal(Q.cleanName('  a/b:c.  ','x'),'a_b_c');assert.equal(Q.cleanName(' . ','x'),'x');
  const p=project([],{version:3,subclips:[],sequences:{active:'main',list:[{id:'main',name:'M'},
    {id:'b',name:'B',data:Q.extract(project([clip('t','v1',0,1,{transition:{}})]))},{id:'c',name:'C',data:Q.extract(project([clip('t','v1',0,1)]))}]}});
  assert.equal(Q.openProblem(p,'b'),'format3');assert.equal(Q.openProblem(p,'c'),null);
  Q.activate(p,'c');assert.equal(p.version,3);assert.deepEqual(p.subclips,[]);assert.equal(p.sequences.list[0].data.version,1);
}
{ // Bin fields and assets belong to the project, not to one sequence.
  const p=project([],{binEffects:{m1:[]},mediaBin:{folders:[],assignments:{}},masterEffects:[1]});
  assert.deepEqual(Object.keys(Q.extract(p)).filter(k=>['binEffects','mediaBin','assets','name','masterEffects'].includes(k)),['masterEffects']);
  assert.ok(copy(p));
}
console.log('PASS sequences pure');

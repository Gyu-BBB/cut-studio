// Keyboard moves and trims: the same whole frames as the mouse, snap points, limits, refusals and undo.
const assert=require('node:assert/strict');
const {moveRange,trimmed,trimRange,planTrim,nextSnap}=require('../static/grab-move.js');
const batch=require('../static/clip-batch-move.js'),groups=require('../static/clip-groups.js'),snap=require('../static/timeline-snap.js');

const copy=value=>JSON.parse(JSON.stringify(value));
const make=fps=>{
  const track=(id,type='visual',more={})=>({id,name:id,type,muted:false,...more});
  const clip=(id,trackId,start,length,source=0,more={})=>({id,trackId,kind:trackId[0]==='a'?'audio':'video',assetId:'asset',start:start/fps,duration:length/fps,sourceIn:source/fps,...more});
  return {track,clip,maxFrame:1800*fps,at:(p,id)=>{const c=p.clips.find(c=>c.id===id);return [c.trackId,...[c.start,c.duration,c.sourceIn].map(n=>Math.round(n*fps))].join(' ');}};
};
const limit=(n,low,high)=>Math.min(high,Math.max(low,n));

// The formulas of the trim handles in editor.js, written out once more for comparison.
function mouseTrim({left,length,src,available,fixed},edge,delta,ripple,max){
  const right=left+length;
  if(edge==='end'){
    const cap=fixed?max:Math.min(max,left+available-src);
    return [left,limit(right+delta,left+1,cap)-left,src];
  }
  if(ripple){
    const removed=limit(delta,fixed?left-max+length:-src,length-1);
    return [left,Math.min(length-removed,max-left),fixed?0:src+removed];
  }
  const next=limit(left+delta,fixed?0:Math.max(0,left-src),right-1);
  return [next,right-next,fixed?0:src+next-left];
}
for(const max of [1800*24,1800*60])for(const left of [0,7,400])for(const length of [1,12,90])for(const src of [0,5,200])for(const fixed of [false,true])
  for(const edge of ['start','end'])for(const ripple of [false,true])for(const delta of [-1e6,-500,-10,-5,-1,0,1,5,10,500,1e6]){
    const available=src+length+33,row={left,length,src:fixed?0:src,available,fixed};
    const got=trimmed({start:left,end:left+length,source:row.src,available:fixed?Infinity:available},{edge,delta,ripple,maxFrame:max});
    assert.deepEqual([got.start,got.end-got.start,got.source],mouseTrim(row,edge,delta,ripple,max),JSON.stringify([row,edge,ripple,delta]));
  }

for(const fps of [24,25,30,50,60]){ // Twelve edits without a mouse, each one checked frame by frame, then undone one by one.
  const {track,clip,maxFrame,at}=make(fps);
  let project={version:1,fps,assets:[{id:'asset',kind:'video',duration:200/fps}],tracks:[track('v1'),track('v2'),track('v3','visual',{locked:true})],
    clips:[clip('a','v1',100,60,30),clip('b','v1',200,60),clip('c','v2',20,40),clip('k','v3',90,30)]};
  const first=copy(project),past=[];
  const write=plan=>{assert.equal(plan.error,undefined);past.push(copy(project));batch.apply(project,plan);};
  const move=(delta,lane=0)=>write(batch.planMove(project,{ids:['a'],delta,lane,free:true,maxFrame}));
  const trim=(edge,delta)=>write(planTrim(project,{id:'a',edge,delta,maxFrame}));
  const points=()=>snap.candidates(project.clips.filter(c=>c.id!=='a'),70/fps).map(p=>batch.nearest(p.position,fps));
  const row=()=>batch.layout(project).find(r=>r.id==='a');
  const toSnap=direction=>move(nextSnap(points(),[row().start,row().end],direction,moveRange([row()],maxFrame)));
  const edits=[
    [()=>move(1),'v1 101 60 30'],[()=>move(5),'v1 106 60 30'],[()=>move(10),'v1 116 60 30'],[()=>move(-1),'v1 115 60 30'],
    [()=>trim('start',1),'v1 116 59 31'],[()=>trim('start',-5),'v1 111 64 26'],[()=>trim('end',5),'v1 111 69 26'],[()=>trim('end',-10),'v1 111 59 26'],
    // To the right: first its start reaches the end of k, then its end reaches the start of b.
    [()=>toSnap(1),'v1 120 59 26'],[()=>toSnap(1),'v1 141 59 26'],
    // One track up, then as long as the source allows.
    [()=>move(0,1),'v2 141 59 26'],[()=>trim('end',maxFrame),'v2 141 174 26']
  ];
  assert.equal(edits.length,12);
  for(const [run,expected] of edits){run();assert.equal(at(project,'a'),expected);assert.equal(at(project,'b'),'v1 200 60 0');assert.equal(at(project,'k'),'v3 90 30 0');}
  while(past.length>1)past.pop();
  assert.deepEqual(past.pop(),first,'undo returns to the first state');
}

{ // Snap points work in both directions, stay inside the limits and can be exhausted.
  assert.equal(nextSnap([0,50,100],[10,40],1,[-10,500]),10);assert.equal(nextSnap([0,50,100],[10,40],-1,[-10,500]),-10);
  assert.equal(nextSnap([0,50,100],[50],1,[-50,500]),50);assert.equal(nextSnap([0,50,100],[50],1,[-50,20]),null);assert.equal(nextSnap([],[5],1,[-5,5]),null);
}
{ // Ripple trims move the followers with the editor's own rule; a refusal there refuses the trim.
  const {track,clip,maxFrame,at}=make(30);
  const project={version:1,fps:30,assets:[{id:'asset',kind:'video',duration:600}],tracks:[track('v1'),track('v2')],clips:[clip('a','v1',10,40,20),clip('b','v1',60,20),clip('c','v2',60,20)]};
  const followers=(target,length)=>({changes:project.clips.filter(c=>c.trackId===target.trackId&&c.start>target.start).map(c=>[c,c.start+length/30-target.duration])});
  const plan=planTrim(project,{id:'a',edge:'start',delta:8,maxFrame,followers}),after=copy(project);batch.apply(after,plan);
  assert.deepEqual(['a','b','c'].map(id=>at(after,id)),['v1 10 32 28','v1 52 20 0','v2 60 20 0']);
  assert.deepEqual(plan.rows.map(r=>[r.id,r.start,r.end]),[['a',10,42],['b',52,72]],'the preview shows the followers too');
  const stopped=planTrim(project,{id:'a',edge:'end',delta:8,maxFrame,followers:()=>({error:'Reason'})});
  assert.deepEqual([stopped.error,stopped.message,stopped.changes],['ripple','Reason',undefined]);
  assert.deepEqual(trimRange(project,batch.layout(project)[0],{edge:'start',maxFrame}),[-10,39]);
  assert.deepEqual(trimRange(project,batch.layout(project)[0],{edge:'start',ripple:true,maxFrame}),[-20,39]);
}
{ // What the mouse refuses is refused here as well, and an opened group member may not reach another clip.
  const {track,clip,maxFrame}=make(30),base={version:1,fps:30,assets:[{id:'asset',kind:'video',duration:600}],tracks:[track('v1'),track('a1','audio'),track('v2','visual',{locked:true})],
    clips:[clip('a','v1',10,40),clip('b','v1',60,20),clip('z','v2',0,20),clip('p','v1',100,20,0,{avPeerId:'q',audioDetached:true}),clip('q','a1',100,20,0,{avPeerId:'p',audioFromVideo:true,avOriginId:'p'})]};
  const with_=more=>({...base,clips:base.clips.map(c=>c.id==='a'?{...c,...more}:c)}),refusal=(p,id)=>planTrim(p,{id,edge:'end',delta:5,maxFrame}).error;
  assert.deepEqual([refusal(base,'z'),refusal(base,'p'),refusal(base,'gone')],['locked','linked','selection']);
  assert.deepEqual([with_({ratePercent:50}),with_({stabilization:{}}),with_({maskSimilarity:[1]})].map(p=>refusal(p,'a')),['retime','stabilization','mask']);
  assert.equal(planTrim(base,{id:'a',edge:'end',delta:30,maxFrame}).error,undefined,'an ordinary clip may overlap, as with the mouse');
  const grouped=copy(base);groups.applyMetadata(grouped,groups.create(grouped,['a','b'],'g1'));
  assert.equal(planTrim(grouped,{id:'a',edge:'end',delta:30,maxFrame,edited:new Set(['a'])}).error,'overlap');
  assert.equal(planTrim(grouped,{id:'a',edge:'end',delta:5,maxFrame}).error,'group');
  const plan=planTrim(grouped,{id:'a',edge:'end',delta:5,maxFrame,edited:new Set(['a'])}),after=copy(grouped);batch.apply(after,plan);groups.refresh(after);
  assert.ok(groups.valid(after)&&groups.onlyChanged(grouped,after,'a'));
}
console.log('PASS keyboard move and trim');

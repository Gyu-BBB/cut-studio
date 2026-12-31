// The general interval engine behind lift, extract, spacer and gap removal.
'use strict';
const assert=require('node:assert/strict');
const engine=require('../static/region-extract.js');
const retime=require('../static/clip-retime.js');
const {pieces,reshape,applyPlan,gapsOf,describe,explain}=engine;
const clone=value=>JSON.parse(JSON.stringify(value));
const text=(ko,en)=>ko,label=c=>c.id;
const counter=(prefix='new')=>{let n=0;return ()=>prefix+(++n);};
const CAP=fps=>1800*fps;

const clip=(fps,id,trackId,start,length,source=0,extra={})=>({id,trackId,kind:trackId.startsWith('a')?'audio':'video',assetId:'media',
  start:start/fps,duration:length/fps,sourceIn:source/fps,x:.5,y:.5,endX:null,endY:null,fadeIn:0,fadeOut:0,audioFadeIn:0,audioFadeOut:0,...extra});
const project=(fps,clips,extra={})=>({version:1,id:'p',name:'P',width:1280,height:720,fps,
  assets:[{id:'media',type:'video',duration:900}],
  tracks:[{id:'v1',type:'visual',name:'영상 1'},{id:'v2',type:'visual',name:'영상 2'},{id:'a1',type:'audio',name:'오디오 1'},{id:'a2',type:'audio',name:'오디오 2'}],
  clips,markers:[],exportRange:{in:10/fps,out:30/fps},...extra});
const shape=p=>p.clips.map(c=>[c.id,c.trackId,Math.round(c.start*p.fps),Math.round(c.duration*p.fps),Math.round(c.sourceIn*p.fps)]);
const edit=(p,ids,lane,options={})=>reshape(p,{lanes:new Map(ids.map(t=>[t,lane])),newId:counter(),...options});
const apply=(p,plan,onSplit)=>applyPlan(clone(p),plan,{newId:counter('scrap'),onSplit});
const sourceFrame=(c,frame,fps)=>Math.floor(retime.time(c,frame/fps,fps,true)*fps+1e-6);

for(const fps of [24,25,30,50,60]){
  const p=project(fps,[clip(fps,'left','v1',0,15,5),clip(fps,'inside','v1',16,4,40),clip(fps,'right','v1',20,15,50),clip(fps,'later','v1',40,5,70),
    clip(fps,'music','a1',0,60,0),clip(fps,'title','v2',5,40,0)]);
  // KDL-CUT-06: 10–30f lift. Crossing clips are cut, only the target track changes, nothing moves.
  const lift=edit(p,['v1'],pieces.lift(10,30,CAP(fps)));
  assert.deepEqual(shape(apply(p,lift)),[['left','v1',0,10,5],['right','v1',30,5,60],['later','v1',40,5,70],['music','a1',0,60,0],['title','v2',5,40,0]]);
  // KDL-CUT-07: 10–30f extract over two tracks. Later material moves by −20f, others stay.
  const extract=edit(p,['v1','a1'],pieces.extract(10,30,CAP(fps)));
  assert.deepEqual(shape(apply(p,extract)),[['left','v1',0,10,5],['right','v1',10,5,60],['later','v1',20,5,70],['music','a1',0,10,0],['new1','a1',10,30,30],['title','v2',5,40,0]]);
  assert.equal(shape(p).length,6,'planning and applying to a copy leave the project alone');
}

// The general plan equals the strict one on every plain project.
{
  const fps=30;let seed=7;
  const random=n=>{seed=(seed*1103515245+12345)%2147483648;return seed%n;};
  let compared=0;
  for(let round=0;round<400;round++){
    const clips=[];
    for(const track of ['v1','a1','a2']){
      let at=random(8);
      for(let i=0;i<1+random(5);i++){const length=1+random(18);clips.push(clip(fps,track+i,track,at,length,random(40),{fadeIn:0}));at+=length+random(7);}
    }
    const p=project(fps,clips);
    p.assets.push({id:'sound',type:'audio',duration:900});
    for(const c of p.clips)if(c.kind==='audio')c.assetId='sound';
    const start=random(40),end=start+1+random(25);p.exportRange={in:start/fps,out:end/fps};
    const ids=['v1','a1','a2'].filter(()=>random(3)>0);if(!ids.length)continue;
    const fresh=Object.fromEntries(ids.map(t=>[t,'fresh-'+t]));
    for(const [mode,lane,cut] of [['extract',pieces.extract(start,end,CAP(fps)),'split'],['insert-gap',pieces.shift(start,end-start,CAP(fps)),'empty'],['remove-gap',pieces.close([[start,end]],CAP(fps)),'empty']]){
      const strict=engine.plan(p,ids,fresh,mode),general=edit(p,ids,lane,{cut,keepLinks:mode!=='extract'});
      if(strict.error){assert.equal(general.error??'range',strict.error==='range'?general.error??'range':strict.error);continue;}
      const key=c=>[c[1],...c.slice(2)].join();
      assert.deepEqual(shape(apply(p,general)).map(key).sort(),shape({...p,clips:strict.clips}).map(key).sort());
      compared++;
    }
  }
  assert.ok(compared>300,'enough comparable random edits: '+compared);
}

// Every kept frame shows the same source frame as before, for all clocks and speeds.
{
  const fps=30,length=40;
  const variants={plain:{},fast:{ratePercent:200},slow:{ratePercent:50},half:{ratePercent:150},reverse:{reverseVideo:true},freeze:{freezeAt:50/fps}};
  for(const [name,extra] of Object.entries(variants)){
    const c=clip(fps,name,'v1',4,length,20,extra),p=project(fps,[c,clip(fps,'tail','v1',44,10,0)]);
    for(const [lane,delta] of [[pieces.extract(12,24,CAP(fps)),-12],[pieces.shift(12,12,CAP(fps)),12]]){
      const next=apply(p,edit(p,['v1'],lane));
      for(let j=4;j<44;j++){
        const kept=lane.find(q=>q.from<=j&&j<q.to);if(!kept)continue;
        const now=next.clips.find(x=>x.id!=='tail'&&x.start*fps<=j+kept.delta+1e-6&&(x.start+x.duration)*fps>j+kept.delta+1e-6);
        assert.equal(sourceFrame(now,j+kept.delta,fps),sourceFrame(c,j,fps),name+' at '+j+' after '+delta);
      }
    }
  }
  // 1.25× can only be cut at every fourth frame; the refusal names the nearest ones.
  const p=project(fps,[clip(fps,'quick','v1',0,40,0,{ratePercent:125})]);
  const refused=edit(p,['v1'],pieces.lift(10,30,CAP(fps)));
  assert.deepEqual([refused.error,refused.id,refused.near],['rate','quick',[8,12]]);
  assert.ok(explain(p,refused,{label,text}).includes('8프레임이나 12프레임'));
  assert.equal(edit(p,['v1'],pieces.lift(8,32,CAP(fps))).error,undefined);
}

// Clips whose data covers the whole clip are never cut, but they can still move.
for(const [extra,why] of [[{speedCurve:'linear-150-50'},'retimed'],[{frameInterpolation:'half-motion',ratePercent:50},'retimed'],[{stabilization:{}},'stabilized'],
  [{maskFrameEdits:[1]},'mask'],[{maskShape:'polygon',maskKeys:[{t:0,x:0,y:0}]},'mask']]){
  const p=project(30,[clip(30,'special','v1',5,20,0,extra)]);
  assert.equal(edit(p,['v1'],pieces.extract(10,30,CAP(30))).error,why);
  assert.deepEqual(shape(apply(p,edit(p,['v1'],pieces.shift(5,12,CAP(30))))),[['special','v1',17,20,0]]);
}

// Linked picture and sound stay a valid pair, or the edit is refused with the missing track.
{
  const fps=30,pair=[clip(fps,'pic','v1',0,60,0,{avPeerId:'snd',audioDetached:true}),clip(fps,'snd','a1',0,60,0,{avPeerId:'pic',avOriginId:'pic',audioFromVideo:true})];
  const p=project(fps,pair);
  const alone=edit(p,['v1'],pieces.extract(10,30,CAP(fps)));
  assert.deepEqual(alone,{error:'linked',id:'pic',otherId:'snd',trackId:'a1'});
  assert.ok(explain(p,alone,{label,text}).includes('오디오 1'));
  const both=apply(p,edit(p,['v1','a1'],pieces.extract(10,30,CAP(fps))));
  assert.equal(both.clips.length,4);
  const by=new Map(both.clips.map(c=>[c.id,c]));
  for(const v of both.clips.filter(c=>c.kind==='video')){
    const a=by.get(v.avPeerId);
    assert.equal(a.avPeerId,v.id);assert.equal(a.avOriginId,v.id);
    for(const k of ['start','duration','sourceIn'])assert.equal(a[k],v[k]);
  }
}

// Transitions: kept when both ends move together, relinked to a new tail, dropped or refused otherwise.
{
  const fps=30,make=()=>project(fps,[clip(fps,'one','v1',0,50,0),clip(fps,'two','v1',40,50,0,{transition:{fromId:'one',kind:'dissolve',duration:10/fps}})]);
  const relinked=apply(make(),edit(make(),['v1'],pieces.extract(10,30,CAP(fps))));
  assert.deepEqual(shape(relinked),[['one','v1',0,10,0],['new1','v1',10,20,30],['two','v1',20,50,0]]);
  assert.equal(relinked.clips[2].transition.fromId,'new1');
  const through=edit(make(),['v1'],pieces.extract(35,45,CAP(fps)));
  assert.deepEqual([through.drops,through.notes[0].kind],[[],'transition']);
  assert.equal(apply(make(),through).clips.some(c=>c.transition),false);
  const before=edit(make(),['v1'],pieces.lift(20,50,CAP(fps)));
  assert.deepEqual(shape(apply(make(),before)),[['one','v1',0,20,0],['two','v1',50,40,10]]);
  const lifted=edit(make(),['v1'],pieces.lift(0,39,CAP(fps)));
  assert.equal(apply(make(),lifted).clips.find(c=>c.id==='two').transition.fromId,'one');
  assert.equal(edit(make(),['v1'],pieces.shift(45,12,CAP(fps)),{keepLinks:true}).error,'transition');
  assert.equal(edit(make(),['v1'],pieces.shift(45,12,CAP(fps)),{cut:'stay',keepLinks:true}).error,'empty');
  assert.equal(edit(make(),['v1'],pieces.shift(40,12,CAP(fps)),{cut:'stay',keepLinks:true}).error,'transition');
  const cross=project(fps,[clip(fps,'s1','a1',0,50,0),clip(fps,'s2','a1',40,50,0,{audioCrossfade:{fromId:'s1',kind:'power',duration:10/fps}})]);
  assert.equal(apply(cross,edit(cross,['a1'],pieces.shift(20,12,CAP(fps)),{keepLinks:true})).clips[2].audioCrossfade.fromId,'new1');
  const old=project(fps,[clip(fps,'under','v1',0,50,0),clip(fps,'over','v1',40,50,0,{fadeIn:.2})]);
  assert.equal(edit(old,['v1'],pieces.shift(30,12,CAP(fps)),{cut:'stay',keepLinks:true}).error,'transition');
}

// Fades stay at the outer ends and never exceed half of a piece; other features split their own data.
{
  const fps=30,c=clip(fps,'fade','v1',0,60,0,{fadeIn:.5,fadeOut:.5,endX:.9,endY:.5,x:.3,extra:{keep:1}}),p=project(fps,[c]);
  const events=[],next=apply(p,edit(p,['v1'],pieces.extract(20,40,CAP(fps))),detail=>events.push([detail.clip.id,detail.other.id,detail.leftFrames,detail.rightFrames,detail.kept]));
  assert.deepEqual(next.clips.map(x=>[x.fadeIn,x.fadeOut]),[[1/3,0],[0,1/3]]);
  assert.deepEqual(events,[['fade','new1',20,40,'both'],['scrap1','new1',20,20,'other']]);
  assert.ok(Math.abs(next.clips[0].endX-.5)<1e-9&&Math.abs(next.clips[1].x-.7)<1e-9&&Math.abs(next.clips[1].endX-.9)<1e-9);
  assert.deepEqual(next.clips[1].extra,{keep:1});
  assert.equal(edit(p,['v1'],pieces.extract(20,40,CAP(fps))).notes[0].kind,'fade');
}

// Groups move as a whole or not at all.
{
  const fps=30,p={...project(fps,[clip(fps,'g1','v1',40,10),clip(fps,'g2','a1',50,10),clip(fps,'free','v1',70,10)]),version:2,
    clipGroups:[{id:'g',members:[{clipId:'g1'},{clipId:'g2'}]}]};
  const whole=edit(p,['v1','a1'],pieces.shift(30,12,CAP(fps)));
  assert.equal(whole.grouped,true);
  assert.equal(edit(p,['v1','a1'],pieces.shift(60,12,CAP(fps))).grouped,false);
  assert.equal(edit(p,['v1'],pieces.shift(30,12,CAP(fps))).error,'group');
  assert.equal(edit(p,['v1','a1'],pieces.shift(45,12,CAP(fps))).error,'group');
}

// A matte picture has to keep covering its clip.
{
  const fps=30,p=project(fps,[clip(fps,'shot','v1',0,60,0,{trackMatte:{track:'v2',mode:'alpha'}}),clip(fps,'matte','v2',0,60,0,{kind:'image'})]);
  assert.equal(edit(p,['v2'],pieces.lift(10,30,CAP(fps))).error,'matte');
  assert.equal(edit(p,['v1'],pieces.lift(10,30,CAP(fps))).error,undefined);
  assert.equal(edit(p,['v1'],pieces.shift(30,12,CAP(fps))).error,'matte');
}

// Markers follow the same pieces; fixed ones stay and none is lost.
{
  const fps=30,p=project(fps,[clip(fps,'c','v1',0,60)],{markers:[{id:'m1',name:'앞',time:5/fps},{id:'m2',name:'안',time:20/fps},{id:'m3',name:'뒤',time:50/fps},{id:'m4',name:'고정',time:50/fps,fixed:true}]});
  const lane=pieces.extract(10,30,CAP(fps)),plan=edit(p,['v1'],lane,{markerLane:lane});
  assert.deepEqual(plan.markers.map(m=>[m.id,m.before,m.after,m.joined]),[['m2',20,10,true],['m3',50,30,false]]);
  assert.deepEqual(apply(p,plan).markers.map(m=>Math.round(m.time*fps)),[5,10,30,50]);
  const custom=edit(p,['v1'],lane,{markerLane:lane,adjustMarkers:rows=>rows.map(r=>({...r,patch:{end:2}}))});
  assert.equal(apply(p,custom).markers[2].end,2);
  const lines=describe(p,plan,{label,text});
  assert.deepEqual(lines[0],'영상 1 · c · 0–60 → 0–10 / 10–40 (−20) · 나눔');
  assert.ok(lines.at(-1).includes('50 → 30'));
}

// Limits and refusals never touch the input.
{
  const fps=30,p=project(fps,[clip(fps,'end','v1',1800*30-10,10)]),before=JSON.stringify(p);
  assert.deepEqual(edit(p,['v1'],pieces.shift(5,12,CAP(fps))),{error:'outside',id:'end'});
  assert.equal(edit(p,['nope'],pieces.shift(5,12,CAP(fps))).error,'target');
  assert.equal(reshape(p,{lanes:new Map(),newId:counter()}).error,'target');
  p.tracks[0].locked=true;
  assert.deepEqual(edit(p,['v1'],pieces.shift(5,12,CAP(fps))),{error:'locked',trackId:'v1'});
  delete p.tracks[0].locked;
  assert.equal(JSON.stringify(p),before);
  const full=project(fps,Array.from({length:180},(_,i)=>clip(fps,'c'+i,'v1',i*4,4)));
  assert.equal(edit(full,['v1'],pieces.shift(6,12,CAP(fps))).error,'limit');
  assert.equal(edit(full,['v1'],pieces.shift(8,12,CAP(fps))).error,undefined);
}

// Common gaps and per-track gaps.
{
  const fps=30,p=project(fps,[clip(fps,'a','v1',5,5),clip(fps,'b','v1',20,5),clip(fps,'c','a1',12,3),clip(fps,'d','a1',30,5)]);
  assert.deepEqual(gapsOf(p,['v1','a1']).map(g=>[g.start,g.end]),[[0,5],[10,12],[15,20],[25,30]]);
  assert.deepEqual(gapsOf(p,['v1','a1'],false).map(g=>[g.trackIds[0],g.start,g.end]),[['v1',0,5],['v1',10,20],['a1',0,12],['a1',15,30]]);
}
console.log('PASS range plan: lift, extract, space and gaps keep every remaining source frame, link, transition, group, matte and marker consistent.');

// Match frame: exact source index at every position and speed, and back to the timeline.
'use strict';
const assert=require('node:assert/strict');
const retime=require('../static/clip-retime.js');
const {sourceFrame,framesShowing,timelineMatches,candidates}=require('../static/match-frame.js');

const clip=(fps,id,trackId,start,length,source,extra={})=>({id,trackId,kind:trackId[0]==='a'?'audio':'video',assetId:'film',start:start/fps,duration:length/fps,sourceIn:source/fps,...extra});
const project=(fps,clips)=>({fps,tracks:[{id:'a1',type:'audio'},{id:'v1',type:'visual'},{id:'v2',type:'visual'}],clips});

for(const fps of [24,25,30,50,60]){
  // KDL-CUT-09: a trimmed clip at 2×, checked at three positions, and both ends.
  const fast=clip(fps,'fast','v1',100,60,30,{ratePercent:200});
  assert.deepEqual([100,117,159].map(at=>sourceFrame(retime,fast,at,fps)),[30,64,148]);
  assert.deepEqual([99,160].map(at=>sourceFrame(retime,fast,at,fps)),[null,null]);
  assert.deepEqual(framesShowing(retime,fast,64,fps),{first:117,last:117,exact:true});
  assert.deepEqual(framesShowing(retime,fast,65,fps),{first:117,last:117,exact:false},'a skipped frame names the one before it');
  assert.deepEqual(framesShowing(retime,fast,149,fps),{first:159,last:159,exact:false});
  assert.equal(framesShowing(retime,fast,150,fps),null);
  assert.equal(framesShowing(retime,fast,29,fps),null);
  const trimmed=clip(fps,'trimmed','v1',7,25,41);
  assert.deepEqual([7,20,31].map(at=>sourceFrame(retime,trimmed,at,fps)),[41,54,65]);

  // Every timeline frame leads to a source frame that leads back to it.
  const variants={normal:{},slow:{ratePercent:50},threeQuarter:{ratePercent:75},quick:{ratePercent:125},half:{ratePercent:150},double:{ratePercent:200},
    reverse:{reverseVideo:true},freeze:{freezeAt:50/fps},falling:{speedCurve:'linear-150-50'},rising:{speedCurve:'linear-50-150'},custom:{speedCurve:'linear-custom-60'},
    hold:{speedCurve:'linear-150-50',curveHold:{frame:8,frames:6}}};
  for(const [name,extra] of Object.entries(variants)){
    const c=clip(fps,name,'v1',13,48,20,extra),shown=new Set();
    for(let at=13;at<61;at++){
      const source=sourceFrame(retime,c,at,fps),place=framesShowing(retime,c,source,fps);
      assert.ok(place.exact&&place.first<=at&&at<=place.last,name+' at '+at);
      assert.equal(sourceFrame(retime,c,place.first,fps),source);assert.equal(sourceFrame(retime,c,place.last,fps),source);
      shown.add(source);
    }
    for(let source=0;source<140;source++)assert.equal(framesShowing(retime,c,source,fps)?.exact===true,shown.has(source),name+' source '+source);
  }
}

// All places are listed in timeline order, with speeds, linked sound and other media.
{
  const fps=30,p=project(fps,[clip(fps,'late','v2',200,30,60),clip(fps,'fast','v1',100,40,30,{ratePercent:200}),clip(fps,'v','v1',0,30,60,{avPeerId:'a'}),clip(fps,'a','a1',0,30,60,{avPeerId:'v',audioFromVideo:true}),
    clip(fps,'other','v2',0,30,60,{assetId:'else'}),{...clip(fps,'photo','v2',50,20,0),kind:'image',assetId:'photo'},{...clip(fps,'title','v2',80,20,0),kind:'text',assetId:undefined}]);
  assert.deepEqual(timelineMatches(p,retime,'film',70).map(r=>[r.clip.id,r.first,r.exact]),[['a',10,true],['v',10,true],['fast',120,true],['late',210,true]]);
  assert.deepEqual(timelineMatches(p,retime,'film',71).map(r=>[r.clip.id,r.first,r.exact]).at(-2),['fast',120,false]);
  assert.deepEqual(timelineMatches(p,retime,'photo',0),[{clip:p.clips[5],first:50,last:69,exact:true}]);
  assert.deepEqual(timelineMatches(p,retime,'film',500),[]);
  // One entry for the linked pair; the topmost picture first; titles have no source.
  assert.deepEqual(candidates(p,retime,10).map(r=>[r.clip.id,r.source]),[['other',70],['v',70]]);
  assert.deepEqual(candidates(p,retime,55).map(r=>[r.clip.id,r.source]),[['photo',null]]);
  assert.deepEqual(candidates(p,retime,85),[]);
}
console.log('PASS match frame');

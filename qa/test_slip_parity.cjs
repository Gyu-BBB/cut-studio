const assert=require('node:assert/strict');
const {plan}=require('../static/precision-edit.js');
const fixtures=require('./fixtures/slip-parity.json');
for(const r of fixtures){
 const fps=r.fps, a={id:'media',type:r.kind,duration:r.available/fps};
 const v={id:'target',kind:r.kind,trackId:'track',assetId:a.id,start:r.start/fps,duration:r.length/fps,sourceIn:r.source/fps};
 if(r.retime)v.ratePercent=125;
 if(r.linked)v.avPeerId='peer';
 if(r.fade)v.fadeIn=.1;
 if(r.transition)v.transition={fromId:'peer'};
 const clips=[v];
 if(r.overlap)clips.push({...v,id:'peer',start:(r.start+1)/fps});
 const out=plan({clips,assets:[a],tracks:[{id:'track',type:r.kind==='audio'?'audio':'visual',locked:!!r.locked}],
  clipId:v.id,mode:'slip',delta:r.delta,fps,maxFrame:1800*fps});
 if(r.browser)assert.equal(out.error,r.browser,JSON.stringify(r));
 else assert.deepEqual(out.changes.map(x=>x.after),[{start:r.start,length:r.length,source:r.after}]);
}
console.log('PASS browser CUT-15 slip planner on 12 shared timeline vector cases');

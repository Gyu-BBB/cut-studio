const assert=require('node:assert/strict');
const {plan}=require('../static/precision-edit.js');
const fixtures=require('./fixtures/roll-parity.json');
for(const r of fixtures){
 const fps=r.fps, x={kind:r.kind,trackId:'track',start:0,duration:12/fps,sourceIn:8/fps};
 const l={...x,id:'left',assetId:'one'}, q={...x,id:'right',assetId:'two',start:(12+(r.gap||0))/fps};
 if(r.retime)q.reverseVideo=true;
 if(r.linked)l.avPeerId='same';
 if(r.transition)q.transition={fromId:l.id};
 const clips=[q,l];
 if(r.overlap)clips.push({...l,id:'other',start:20/fps,duration:5/fps});
 const args={clips,assets:[{id:'one',type:r.kind,duration:28/fps},{id:'two',type:r.kind,duration:44/fps}],
   tracks:[{id:'track',type:r.kind==='audio'?'audio':'visual',locked:!!r.locked}],delta:r.delta,fps,maxFrame:1800*fps};
 for(const [id,mode] of [[l.id,'roll-out'],[q.id,'roll-in']]){
  const out=plan({...args,clipId:id,mode});
  if(r.browser)assert.equal(out.error,r.browser,JSON.stringify(r));
  else assert.deepEqual(out.changes.map(x=>x.after),[{start:0,length:r.cut,source:8},
                                                    {start:r.cut,length:24-r.cut,source:8+r.delta}]);
 }
}
console.log('PASS 14 common CUT-15 roll-in / roll-out geometry and rejection fixtures');

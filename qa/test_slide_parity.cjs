const assert=require('node:assert/strict');
const {plan}=require('../static/precision-edit.js');
const fixtures=require('./fixtures/slide-parity.json');
for(const r of fixtures){
 const fps=r.fps, x={kind:r.kind,trackId:'track',start:0,duration:12/fps,sourceIn:8/fps};
 const l={...x,id:'left',assetId:'one'}, c={...x,id:'center',assetId:'two',start:12/fps},
       q={...x,id:'right',assetId:'two',start:(24+(r.gap||0))/fps};
 if(r.retime)c.reverseVideo=true;
 if(r.linked)l.avPeerId='same';
 if(r.transition)q.transition={fromId:c.id};
 const clips=[q,c,l];
 if(r.overlap)clips.push({...l,id:'other',start:32/fps,duration:3/fps});
 const out=plan({clips,clipId:'center',mode:'slide',assets:[{id:'one',type:r.kind,duration:28/fps},
   {id:'two',type:r.kind,duration:44/fps}],tracks:[{id:'track',type:r.kind==='audio'?'audio':'visual',locked:!!r.locked}],
   delta:r.delta,fps,maxFrame:1800*fps});
 if(r.browser)assert.equal(out.error,r.browser,JSON.stringify(r));
 else assert.deepEqual(out.changes.map(x=>x.after),[{start:0,length:r.cut,source:8},
     {start:r.cut,length:12,source:8},{start:r.cut+12,length:24-r.cut,source:8+r.delta}]);
}
console.log('PASS 14 common browser CUT-15 three-clip slide geometry and refusal fixtures');

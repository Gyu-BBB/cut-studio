'use strict';
const test=require('node:test');
const assert=require('node:assert/strict');
const {sequencePlan,draftPlan,titleFontSize}=require('../static/mogrt-inspect.js');
const copy=v=>structuredClone(v);
const controls=[
  {type:6,kind:'text',label:'First',value:'첫 번째\r\n제목'},
  {type:2,kind:'slider',label:'Unrelated',value:8,min:0,max:10},
  {type:6,kind:'text',label:'Second',value:'Second title'},
  {type:4,kind:'declared-color',label:'Declared swatch',rgba:[.9,.5,.2,1],swatch:'#e68033'},
  {type:6,kind:'text',label:'Third',value:'Third 🌙'},
  {type:4,kind:'declared-color',rgba:[1,0,0,.5],swatch:'#ff0000'},
  {type:10,kind:'unsupported',label:'Replace Media'}
];
const track=(id,extra={})=>({id,type:'visual',muted:false,...extra});
const clip=(trackId,start,duration,extra={})=>({trackId,start,duration,...extra});
function fixture(){
  return {context:{id:'p',revision:7,at:2,fps:25},project:{id:'p',fps:25,height:720,
    tracks:[track('first'),track('top')],clips:[clip('top',0,2),clip('top',11,2)]},
    revision:7,at:2,maxTime:1800,font:'Apple SD Gothic Neo',controls:copy(controls),indices:[4,0,2],colorIndex:3};
}

test('explicit selected declaration order, LF and emoji, 3 seconds, captured grid, pure',()=>{
  const args=fixture();const before=copy(args);
  assert.deepEqual(sequencePlan(args),{trackId:'top',rows:[
    {text:'첫 번째\n제목',color:'#e68033',fontFamily:args.font,fontSize:72,start:2,duration:3},
    {text:'Second title',color:'#e68033',fontFamily:args.font,fontSize:72,start:5,duration:3},
    {text:'Third 🌙',color:'#e68033',fontFamily:args.font,fontSize:72,start:8,duration:3}
  ]});
  assert.deepEqual(args,before);
  args.colorIndex=null;assert.ok(sequencePlan(args).rows.every(row=>row.color==='#ffffff'));
});

test('requires 2–8 distinct valid exposed text controls, exact opaque manually chosen swatch',()=>{
  for(const indices of [[],[0],[0,0],[0,1],[0,6],[0,7],[0,2.5],[-1,0]])assert.equal(sequencePlan({...fixture(),indices}),null);
  for(const bad of [' ','x'.repeat(241),'a\n'.repeat(16)+'x','a\u0000z','a\u202ez','a\ud800']) {
    const args=fixture();args.controls[2].value=bad;assert.equal(sequencePlan(args),null);
  }
  const args=fixture();args.controls[2].type=10;assert.equal(sequencePlan(args),null);
  for(const colorIndex of [1,5,8,'3'])assert.equal(sequencePlan({...fixture(),colorIndex}),null);
  for(const rgba of [[.9,.5,.2,.999],[.9,.5,.2,2],[.9,.5,'0.2',1],[.9,.5,.2,1,0],[.9,.5,NaN,1]]) {
    const invalid=fixture();invalid.controls[3].rgba=rgba;assert.equal(sequencePlan(invalid),null);
  }
  const staleColor=fixture();staleColor.controls[3].swatch='#000000';assert.equal(sequencePlan(staleColor),null);
  const many=fixture();many.controls=Array.from({length:9},(_,i)=>({type:6,kind:'text',value:String(i)}));
  many.colorIndex=null;many.indices=Array.from({length:9},(_,i)=>i);
  assert.equal(sequencePlan(many),null);
  many.indices.pop();assert.equal(sequencePlan(many).rows.length,8);
});

test('stale project/revision/fps/playhead and out of bounds or unaligned requests refuse',()=>{
  for(const change of [{revision:8},{at:3},{font:''},{maxTime:10}]){
    assert.equal(sequencePlan({...fixture(),...change}),null);
  }
  const stale=fixture();stale.project.id='other';assert.equal(sequencePlan(stale),null);
  const rate=fixture();rate.project.fps=30;assert.equal(sequencePlan(rate),null);
  const grid=fixture();grid.at=grid.context.at=2.01;assert.equal(sequencePlan(grid),null);
  const negative=fixture();negative.at=negative.context.at=-1;assert.equal(sequencePlan(negative),null);
  const edge=fixture();edge.at=edge.context.at=1791;assert.equal(sequencePlan(edge).rows[2].start,1797);
});

test('whole sequence must fit a single unlocked visible ordinary track or one new track',()=>{
  const args=fixture();
  args.project.clips.push(clip('top',5,1));assert.equal(sequencePlan(args).trackId,'first');
  args.project.tracks[0].locked=true;assert.equal(sequencePlan(args).trackId,null);
  // Full track count prevents any partial sequence or reuse of an
  // unsuitable track. These include captions, shape/PSD and matte lanes.
  args.project.tracks.push(...Array.from({length:14},(_,i)=>track('x'+i,{muted:true})));
  assert.equal(sequencePlan(args),null);
  const matte=fixture();matte.project.clips.push(clip('first',20,1,{trackMatte:{track:'top'}}));
  assert.equal(sequencePlan(matte).trackId,'first');
  const structured=fixture();structured.project.tracks[1].psdRaster={};structured.project.tracks[0].role='caption';
  assert.equal(sequencePlan(structured).trackId,null);
  const malformed=fixture();malformed.project.clips.push(clip('top',2.01,.3));assert.equal(sequencePlan(malformed),null);
});

test('clip count and exact boundaries fail before any mutation',()=>{
  const args=fixture();args.project.clips=Array.from({length:178},()=>clip('first',20,1));
  const before=copy(args);assert.equal(sequencePlan(args),null);assert.deepEqual(args,before);
  args.project.clips.pop();assert.equal(sequencePlan(args).rows.length,3);
});

test('native MOGRT font size follows exact saved bounds for both portrait and ordinary height',()=>{
  const portrait=fixture();portrait.project.height=3840;
  assert.ok(sequencePlan(portrait).rows.every(r=>r.fontSize===240));
  assert.equal(titleFontSize(3840),240);assert.equal(titleFontSize(720),72);
  assert.equal(titleFontSize(2160),216);assert.equal(titleFontSize(100),24);
  for(const h of [0,-1,NaN,Infinity,'3840',3840.1]){
    assert.equal(titleFontSize(h),null);
    const bad=fixture();bad.project.height=h;assert.equal(sequencePlan(bad),null);
  }
});


test('explicit native draft retains declaration order, individual user settings and no input mutations',()=>{
  const args=fixture(),drafts=[{index:4,text:'New C',duration:2,fontSize:180,color:'#123456'},
    {index:0,text:'새 제목\r\n두 줄',duration:1,fontSize:16,color:'#ff0000'}];
  const request={...args,drafts,confirmed:true},before=copy(request);
  assert.deepEqual(draftPlan(request),{trackId:'top',rows:[
    {text:'새 제목\n두 줄',color:'#ff0000',fontFamily:args.font,fontSize:16,start:2,duration:1},
    {text:'New C',color:'#123456',fontFamily:args.font,fontSize:180,start:3,duration:2}
  ]});assert.deepEqual(request,before);
  assert.equal(draftPlan({...request,confirmed:false}),null);
  for(const patch of [{index:1},{index:6},{index:99},{duration:0},{duration:31},{duration:1.5},
    {fontSize:15},{fontSize:241},{fontSize:'72'},{color:'#aBcDeF'},{color:'#111111ff'},
    {text:' '},{text:'\ud800'},{text:'x'.repeat(241)},{extra:1},{index:0}]){
    assert.equal(draftPlan({...request,drafts:[{...drafts[0],...patch},drafts[1]]}),null);
  }
  assert.equal(draftPlan({...request,at:4}),null);
  assert.equal(draftPlan({...request,maxTime:4}),null);
  const invalid=copy(request);invalid.controls[0].value='\ud800';
  assert.equal(draftPlan(invalid),null);
});

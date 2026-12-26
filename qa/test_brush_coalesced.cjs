const assert=require('node:assert/strict');
const fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const {movePoints,pressure,inspect}=require('../static/brush-tip.js');
const event=(x,y,p,t,extra={})=>({pointerId:7,pointerType:'pen',isPrimary:true,clientX:x,clientY:y,pressure:p,timeStamp:t,...extra});
const point=e=>[e.clientX,e.clientY,pressure(e)];
const tail=[10,10,.2];
const events=[event(20,40,.4,1),event(40,40,.9,2),event(60,10,.2,3)];
const parent=event(60,10,.2,4,{getCoalescedEvents:()=>events,getPredictedEvents:()=>{throw Error('predictions prohibited');}});
assert.deepEqual(movePoints(parent,7,point,10,tail),{points:[[20,40,.4],[40,40,.9],[60,10,.2]],limited:false});
// Parent is an aggregate, not an extra raw sample; even if its value differs.
assert.deepEqual(movePoints({...parent,clientX:99,pressure:1},7,point,10,tail).points,events.map(point));
for(const getCoalescedEvents of [undefined,()=>[],()=>{throw Error('unsupported');},()=>[event(1,1,.4,5)],()=>[events[1],events[0]],()=>[event(1,1,.4,1,{pointerId:8})],()=>[event(1,1,.4,1,{pointerType:'mouse'})],()=>[event(1,1,NaN,1)],()=>Array(2001).fill(events[0])]){
 assert.deepEqual(movePoints({...parent,getCoalescedEvents},7,point,10,tail),{points:[[60,10,.2]],limited:false});
}
assert.deepEqual(movePoints({...parent,pointerType:'mouse',getCoalescedEvents:()=>{throw Error('must not call');}},7,point,10,tail),{points:[[60,10,1]],limited:false});
assert.deepEqual(movePoints(parent,8,point,10,tail),{points:[],limited:false});
assert.deepEqual(movePoints(parent,7,point,0,tail),{points:[],limited:true});
assert.deepEqual(movePoints(parent,7,point,2,tail),{points:[[20,40,.4],[40,40,.9]],limited:true});
const stationary=[event(10,10,.2,1),event(10,10,.6,2),event(10,10,.6,3)];
assert.deepEqual(movePoints({...parent,getCoalescedEvents:()=>stationary},7,point,10,tail),{points:[[10,10,.6]],limited:false});
const stroke={erase:false,width:20,color:'#123456',tip:{curve:'linear',hardness:1,texture:'smooth',spacing:.15},points:[tail,...movePoints(parent,7,point,10,tail).points]};
const old={...stroke,points:[tail,point(parent)]};
assert.ok(inspect(stroke).maxRadiusPx>inspect(old).maxRadiusPx&&inspect(stroke).boundsPx[3]>inspect(old).boundsPx[3]);
// Deterministic browser renderer path via Canvas command model. No actual
// browser or tablet: collect the exact rendered dab rectangles, then use
// independent center/extent checks to prove extra bend and pressure coverage.
function render(s){
 const dabs=[];
 const ctx={drawImage:(tile,x,y,w,h)=>dabs.push({rect:[x,y,w,h],alpha:tile.alpha}),save(){},restore(){}};
 const tile={getContext(){return {createImageData:(w,h)=>({data:new Uint8ClampedArray(w*h*4)}),putImageData:img=>{this.alpha=Array.from(img.data).filter((_,i)=>i%4===3);}};}};
 const sandbox={window:{},document:{createElement:()=>Object.create(tile)},console};
 vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../static/brush-tip.js'),'utf8'),sandbox);
 const tip=sandbox.window.CutStudioBrushTip.mount(ctx),state=tip.start(s,s.points[0]);
 s.points.slice(1).forEach((p,i)=>tip.line(s,s.points[i],p,state));return dabs;
}
const dabs=render(stroke),oldDabs=render(old);
assert.ok(dabs.some(({rect:[x,y,w,h]})=>y+h/2>37&&w>15));
assert.ok(oldDabs.every(({rect:[x,y,w,h]})=>y+h/2===10&&w<10));
// Independent nearest-center software raster of actual generated tip alpha.
// It is deliberately not a claim about Canvas interpolation implementation.
const alphaAt=(ds,px,py)=>ds.reduce((a,{rect:[x,y,w,h],alpha})=>{
 const ix=Math.floor((px+.5-x)*48/w),iy=Math.floor((py+.5-y)*48/h);
 if(ix<0||iy<0||ix>=48||iy>=48)return a;
 return Math.round(alpha[iy*48+ix]+a*(1-alpha[iy*48+ix]/255));
},0);
assert.ok(alphaAt(dabs,39,40)>200);assert.equal(alphaAt(oldDabs,39,40),0);
assert.ok(alphaAt(dabs,39,46)>100);assert.equal(alphaAt(oldDabs,39,46),0);
assert.deepEqual(render(JSON.parse(JSON.stringify(stroke))),dabs);
assert.deepEqual(render({...stroke,erase:true}),dabs);
// Existing editor integration invokes the helper and commits each accepted
// triple in order with both existing point caps; persistent schema unchanged.
const editor=fs.readFileSync(path.join(__dirname,'../static/editor.js'),'utf8');
assert.match(editor,/const remaining=Math\.min\(MAX_STROKE_POINTS-current\.points\.length,MAX_POINTS-pointCount\)/);
assert.match(editor,/movePoints\(e,pointer,point,remaining,current\.points\.at\(-1\)\)/);
assert.match(editor,/for\(const p of batch\.points\)\{[\s\S]*?current\.points\.push\(p\);pointCount\+\+/);
assert.match(editor,/version:1,width:ink\.width,height:ink\.height,strokes:clone\(strokes\)/);
console.log('coalesced pen event, dab geometry and serialization fixtures passed');

'use strict';
const assert=require('node:assert/strict'),test=require('node:test'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const src=fs.readFileSync(path.join(__dirname,'../static/brush-tip.js'),'utf8'),brush=require('../static/brush-tip.js');
const {customCurve,customCurveValid,inspect,pressure}=brush;
const make=(curve,curvePoints,point=.25)=>({erase:false,width:100,color:'#ffffff',points:[[100,100,point]],tip:{curve,hardness:1,texture:'smooth',spacing:.15,...(curve==='custom'?{curvePoints}: {})}});
test('quarter knots, interpolated values, fixed endpts and safe bounds',()=>{
 const knots=[10,60,90];
 for(const [p,v] of [[0,0],[.125,.05],[.25,.1],[.375,.35],[.5,.6],[.625,.75],[.75,.9],[.875,.95],[1,1]])assert.ok(Math.abs(customCurve(knots,p)-v)<1e-12);
 for(const x of [null,[],[1,2],[1,2,3,4],[0,-1,100],[0,101,101],[3,2,1],[1.1,2,3],[0,1,NaN],[0,1,Infinity],[false,1,2],Array(3)]){
  assert.equal(customCurveValid(x),false);assert.throws(()=>customCurve(x,.5));
 }
 for(const p of [-1,1.1,NaN])assert.throws(()=>customCurve(knots,p));
 assert.equal(inspect(make('custom',knots,.01)).minRadiusPx,7.67);
 assert.equal(inspect(make('custom',knots,.25)).minRadiusPx,11.75);
 assert.equal(inspect(make('custom',knots,.5)).maxRadiusPx,33);
 assert.equal(inspect(make('custom',knots,.75)).maxRadiusPx,45.75);
 assert.equal(inspect(make('custom',knots,1)).maxRadiusPx,50);
 for(const kind of ['mouse','touch'])assert.equal(inspect(make('custom',knots,pressure({pointerType:kind,pressure:0}))).maxRadiusPx,50);
 const copy=inspect(make('custom',knots));copy.curvePoints[0]=99;assert.deepEqual(knots,[10,60,90]);
 assert.deepEqual(inspect(make('firm')).curve,'firm');assert.equal('curvePoints'in inspect(make('linear')),false);
 assert.equal(inspect(make('firm')).minRadiusPx,10.156);
 assert.equal(inspect(make('linear')).minRadiusPx,18.125);
 assert.equal(inspect(make('soft')).minRadiusPx,28.75);
});
function render(s){
 const dabs=[];
 const ctx={drawImage:(tile,x,y,w,h)=>dabs.push({x,y,w,h,alpha:tile.alpha}),save(){},restore(){}};
 const sandbox={window:{},document:{createElement:()=>({getContext(){return {createImageData:(w,h)=>({data:new Uint8ClampedArray(w*h*4)}),putImageData:im=>{this.alpha=Array.from(im.data).filter((_,i)=>i%4===3);}};}})},atob:base64=>Buffer.from(base64,'base64').toString('binary')};
 vm.runInNewContext(src,sandbox);
 const tip=sandbox.window.CutStudioBrushTip.mount(ctx),state=tip.start(s,s.points[0]);
 s.points.slice(1).forEach((p,i)=>tip.line(s,s.points[i],p,state));
 return {dabs,mode:ctx.globalCompositeOperation};
}
// Independent nearest-center evaluation of actual emitted alpha tiles with
// independent opacity accumulation. Not browser Canvas pixel interpolation.
function sample(ds,x,y,initial=0,erase=false){
 return ds.reduce((a,d)=>{
  const sx=Math.floor((x+.5-d.x)*48/d.w),sy=Math.floor((y+.5-d.y)*48/d.h);
  if(sx<0||sy<0||sx>=48||sy>=48)return a;
  const v=d.alpha[sy*48+sx];
  return Math.round(erase?a*(1-v/255):v+a*(1-v/255));
 },initial);
}
test('custom pressure genuinely changes dab alpha coverage, replay and eraser',()=>{
 const low=make('custom',[10,60,90]),high=make('custom',[80,90,95]);
 const a=render(low),b=render(high);
 assert.equal(a.dabs[0].w,23.5);assert.equal(b.dabs[0].w,83);
 assert.equal(sample(a.dabs,133,100),0);assert.equal(sample(b.dabs,133,100),255);
 assert.equal(sample(a.dabs,100,100),255);
 const erased=render({...high,erase:true});assert.equal(erased.mode,'destination-out');assert.equal(sample(erased.dabs,133,100,255,true),0);
 assert.deepEqual(render(JSON.parse(JSON.stringify(high))),b);
 const bitmap={...high,tip:{...high.tip,bitmap:{width:2,height:1,alpha:'/wA='}}};
 const renderedBitmap=render(bitmap);
 assert.equal(renderedBitmap.dabs[0].w,83);assert.equal(renderedBitmap.dabs[0].h,41.5);
 assert.deepEqual(renderedBitmap.dabs[0].alpha,[255,0]);
 // Layout of a sampled stroke's pressure interpolation changes its
 // intermediate width while leaving recorded coordinates unchanged.
 const line={...high,points:[[100,100,.25],[130,100,.75]]},original=JSON.stringify(line.points);
 const drawn=render(line);assert.equal(drawn.dabs.length,3);
 assert.ok(drawn.dabs[1].w>drawn.dabs[0].w);assert.equal(JSON.stringify(line.points),original);
 const edited={...line,tip:{...line.tip,curvePoints:[5,10,15]}};
 assert.deepEqual(edited.points,line.points);assert.ok(render(edited).dabs[1].w<drawn.dabs[1].w);
});
test('fixed native geometry worker exposes approved custom curve without changing old output',()=>{
 const {execFileSync}=require('node:child_process'),worker=path.join(__dirname,'../native/brush-pressure.cjs');
 const run=s=>JSON.parse(execFileSync(process.execPath,[worker],{input:JSON.stringify(s),encoding:'utf8',timeout:5000}));
 const ordinary=make('firm'),custom=make('custom',[10,60,90]);
 assert.deepEqual(run(ordinary),inspect(ordinary));assert.deepEqual(run(custom),inspect(custom));
 const py=fs.readFileSync(path.join(__dirname,'../mcp_brush_pressure.py'),'utf8');
 assert.match(py,/curve:Literal\['soft','linear','firm','custom'\]/);
 assert.match(py,/curvePoints:NotRequired\[/);
 assert.match(py,/result.get\('curvePoints'\)!=s\['tip'\].get\('curvePoints'\)/);
});
test('real saved-curve mocked controls isolate draft, apply, discard and stale events',()=>{
 class Control{
  constructor(value=''){this.value=value;this.disabled=false;this.hidden=false;this.events={};}
  get valueAsNumber(){return this.value===''?NaN:Number(this.value);}
  addEventListener(name,handler){this.events[name]=handler;}
  dispatch(name){this.events[name]?.();}
 }
 const a=make('firm'),b=make('custom',[10,60,90]);let active=a,allowed=true,redraws=0,lastError=null;
 const select=new Control(),panel=new Control(),inputs=[new Control(),new Control(),new Control()],apply=new Control();
 const draft=brush.mountSavedCurve({select,panel,inputs,apply,getActive:()=>active,canEdit:()=>allowed,
     onChange:()=>redraws++,onError:e=>{lastError=e;}});
 const choose=v=>{select.value=v;select.dispatch('change');};
 const fields=vals=>inputs.forEach((input,i)=>{input.value=String(vals[i]);});
 const before=JSON.stringify(a),second=JSON.stringify(b);
 draft.show(a);assert.equal(select.value,'firm');assert.equal(panel.hidden,true);
 choose('custom');
 assert.equal(JSON.stringify(a),before,'selection is only a draft');
 assert.equal(draft.commitIssue(),'pending');assert.equal(panel.hidden,false);assert.equal(apply.disabled,false);
 select.value='firm';assert.equal(draft.commitIssue(),'pending');select.value='custom';
 fields([40,20,90]);apply.dispatch('click');assert.equal(lastError,'invalid');assert.equal(JSON.stringify(a),before);
 assert.equal(draft.commitIssue(),'invalid');assert.equal(redraws,0);
 fields([10,20,80]);apply.dispatch('click');
 assert.equal(a.tip.curve,'custom');assert.deepEqual(a.tip.curvePoints,[10,20,80]);assert.equal(redraws,1);
 assert.equal(draft.commitIssue(),null);assert.equal(JSON.stringify(b),second);
 const applied=JSON.stringify(a);fields([20,70,90]);assert.equal(draft.commitIssue(),'pending');
 allowed=false;draft.refresh();assert.equal(apply.disabled,true);apply.dispatch('click');assert.equal(JSON.stringify(a),applied);
 allowed=true;draft.refresh();
 // A stale event after external active selection changes is inert before
 // the new panel is bound. Selecting B discards A's pending field values.
 active=b;apply.dispatch('click');assert.equal(JSON.stringify(a),applied);assert.equal(JSON.stringify(b),second);
 assert.equal(draft.commitIssue(),'pending');draft.show(b);assert.deepEqual(inputs.map(i=>i.valueAsNumber),[10,60,90]);
 assert.equal(draft.commitIssue(),null);fields([1,2,3]);
 // Model the actual undo/reopen/close reset and reselect same object.
 draft.show(null,true);active=b;assert.equal(draft.commitIssue(),'pending');draft.show(b);assert.deepEqual(inputs.map(i=>i.valueAsNumber),[10,60,90]);
 assert.equal(JSON.stringify(b),second);
 choose('linear');assert.equal(b.tip.curve,'linear');assert.equal('curvePoints'in b.tip,false);
 choose('custom');assert.equal(b.tip.curve,'linear');assert.equal(draft.commitIssue(),'pending');
 choose('soft');assert.equal(b.tip.curve,'soft');assert.equal('curvePoints'in b.tip,false);assert.equal(draft.commitIssue(),null);
 choose('custom');const oldTip=b.tip;b.tip={...oldTip};apply.dispatch('click');
 assert.equal(b.tip.curve,'soft','replaced tip makes stale apply inert');
 draft.show(b);assert.equal(select.value,'soft');assert.equal(draft.commitIssue(),null);
});
test('saved and new controls, locale, data-only commit and no silent custom field',()=>{
 const root=path.join(__dirname,'..'),editor=fs.readFileSync(path.join(root,'static/editor.js'),'utf8'),html=fs.readFileSync(path.join(root,'static/index.html'),'utf8'),locale=fs.readFileSync(path.join(root,'static/locale.js'),'utf8');
 for(const prefix of ['new','saved'])for(const knot of [25,50,75])assert.match(html,new RegExp('id="paint-'+prefix+'-curve-'+knot+'"'));
 assert.match(editor,/if\(!curveValid\(points\)\)\{status.textContent=curveError\(\);return;\}\s*tip.curvePoints=points.slice\(\)/);
 assert.match(editor,/const issue=savedCurve.commitIssue\(\)/);
 assert.match(editor,/savedCurve.show\(null,true\);redraw\(\);strokeList\(\)/);
 assert.match(editor,/mountSavedCurve\(\{/);
 assert.match(editor,/version:1,width:ink.width,height:ink.height,strokes:clone\(strokes\)/);
 assert.match(locale,/"필압별 반응 \(%\)": "Pressure response \(%\)"/);
 assert.match(locale,/"획에 곡선 적용": "Apply curve to stroke"/);
});

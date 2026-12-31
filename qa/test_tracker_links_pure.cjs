'use strict';
// Tracker paths: saving in source time, following on the canvas, smoothing and key reduction.
const assert=require('node:assert/strict');
global.window=global;
require('../static/motion.js');require('../static/transform-keys.js');global.CutStudioRetime=require('../static/clip-retime.js');
delete global.window;
const sheet=require('../static/dope-sheet.js');global.CutStudioDopeSheet=sheet;
const T=require('../static/tracker-links.js');

const FPS=30,size={width:1920,height:1080,assetWidth:1920,assetHeight:1080},near=(a,b,e=1e-6)=>assert.ok(Math.abs(a-b)<=e,a+' != '+b);
const footage={id:'film',kind:'video',assetId:'a1',start:2,duration:4,sourceIn:1,x:.5,y:.5,scale:1,rotation:0,opacity:1,maskShape:'ellipse',
  maskKeys:[{t:0,x:.2,y:.5,ease:'linear'},{t:.5,x:.6,y:.4,ease:'linear'},{t:1,x:.4,y:.8,ease:'linear'}],
  maskSimilarity:[{t:0,angle:0,scale:1},{t:.5,angle:20,scale:1.2},{t:1,angle:10,scale:1}]};
const saved=T.fromMask(footage,{id:'p1',name:'공',fps:FPS}).path;
assert.deepEqual(saved.points.map(p=>p.f),[30,90,149],'points are source frames of the asset');
assert.deepEqual(saved.points[1],{f:90,x:.6,y:.4,angle:20,scale:1.2});
assert.equal(T.pointAt(saved,20),null);near(T.pointAt(saved,60).x,.4);near(T.pointAt(saved,120,60).x,.4);
// Manual corrections are part of the path and stay local to their frame.
const fixed=T.fromMask({...footage,maskSimilarity:null,maskFrameEdits:[{frame:30,x:.9,y:.1}]},{id:'p2',name:'보정',fps:FPS}).path;
near(T.pointAt(fixed,60).x,.9);near(T.pointAt(fixed,59).x,.2+.4*29/60,1e-5);near(T.pointAt(fixed,61).x,.2+.4*31/60,1e-5);
assert.equal(T.fromMask({...footage,maskKeys:null},{fps:FPS}).error,T.ERRORS.track);assert.equal(T.fromMask({...footage,maskKeys:footage.maskKeys.slice(0,1)},{fps:FPS}).error,T.ERRORS.short);

const title={id:'t1',kind:'text',start:2,duration:4,x:.3,y:.3,scale:1,rotation:5,opacity:1};
const go=(options,target=title,film=footage)=>T.follow(target,film,saved,size,FPS,{lanes:{position:true},...options});
const value=(result,lane,frame,target=title)=>sheet.valueAt(sheet.write(structuredClone(target),result.change),lane,frame/frames(target));
const frames=target=>Math.round(target.duration*FPS);
// On the point: the title sits where the tracked point is, at the keys and between them.
const onPoint=go({keep:false});
for(const [f,x,y] of [[0,.2,.5],[60,.6,.4],[30,.4,.45],[119,.4,.8]]){const at=value(onPoint,'position',f);near(at.x,x,.004);near(at.y,y,.007);}
assert.ok(onPoint.count<=16&&onPoint.errors.position<=.0005);
// Keeping the distance: unchanged at the reference frame, moved by the same amount elsewhere.
const kept=go({keep:true,reference:60}),there=value(kept,'position',0);
near(value(kept,'position',0).x,.3);near(there.y,.3);near(value(kept,'position',60).x,.7);near(value(kept,'position',60).y,.2);
// Rotation and size are relative to the reference; the distance turns with them.
const full=go({keep:true,reference:60,lanes:{position:true,scale:true,rotation:true}});
near(value(full,'rotation',0).v,5);near(value(full,'rotation',60).v,25,.05);near(value(full,'scale',60).v,1.2,.001);
const arm=[.1*1920*1.2,-.2*1080*1.2],a=20*Math.PI/180,glued=value(full,'position',60);
near(glued.x,.6+(arm[0]*Math.cos(a)-arm[1]*Math.sin(a))/1920,.001);near(glued.y,.4+(arm[0]*Math.sin(a)+arm[1]*Math.cos(a))/1080,.001);
// Trimming or moving the footage keeps the same picture content under the title.
const trimmed={...footage,start:4,duration:2,sourceIn:3,maskKeys:null,maskSimilarity:null},later=go({keep:false},title,trimmed);
assert.equal(later.from,120);near(value(later,'position',60).x,.6,.004);near(value(later,'position',119).y,.8,.007);
// The pose of the footage clip counts: half size, turned by 90 degrees, moved.
const posed={...footage,scale:.5,rotation:90,x:.4,y:.6},turned=T.onCanvas(posed,{x:.75,y:.5,angle:0,scale:1},0,size,sheet);
near(turned.x,.4);near(turned.y,.6+.25*1920*.5/1080);assert.equal(turned.rotation,90);assert.equal(turned.scale,.5);
// Nothing happens without an overlap, a property, or permission to replace keys.
assert.equal(go({},{...title,start:20}).error,T.ERRORS.overlap);assert.equal(go({lanes:{}}).error,T.ERRORS.lanes);
const keyed={...title,motionKeys:[{t:0,x:.1,y:.1,ease:'linear'}]};
assert.equal(go({},keyed).error,T.ERRORS.keys);assert.ok(go({replace:true},keyed).change);
assert.equal(go({keep:false,offset:{x:.9,y:0}}).limited>0,true,'points outside the picture are reported');

// Smoothing keeps the ends and lowers jitter; reduction keeps the largest error known and small.
const noisy=Array.from({length:61},(_,i)=>({f:i,x:i/60+(i%2?.01:-.01),y:0,rotation:0,scale:1})),calm=T.smooth(noisy,5);
assert.equal(calm[0].x,noisy[0].x);assert.equal(calm.at(-1).x,noisy.at(-1).x);
const jitter=rows=>Math.max(...rows.slice(7,-7).map((r,i,all)=>i?Math.abs(r.x-all[i-1].x-1/60):0));assert.ok(jitter(calm)<jitter(noisy)/5);
const arc=Array.from({length:200},(_,i)=>({f:i,x:.5+.4*Math.sin(i/30)})),few=T.reduce(arc,{x:.0005});
assert.equal(few.rows.length,16);const left=few.error*.0005;assert.ok(left<.02);
for(let k=1;k<few.rows.length;k++){const p=few.rows[k-1],q=few.rows[k];for(let f=p.f;f<=q.f;f++)assert.ok(Math.abs(arc[f].x-p.x-(q.x-p.x)*(f-p.f)/(q.f-p.f))<=left+1e-9);}
assert.equal(T.reduce(arc.map(r=>({...r,x:.5})),{x:.0005}).rows.length,2);

// Curved tracking keys and clips with another speed keep what the preview shows on every frame.
const shown=(clip,frame)=>{const t=clip.start+frame/FPS,R=global.CutStudioRetime,n=frames(clip);return global.CutStudioMotion.sample(clip.maskKeys,clip.speedCurve?R.curveMaskFraction(clip,t,FPS):frame/n);};
for(const more of [{maskKeys:footage.maskKeys.map(k=>({...k,ease:'smooth'}))},{maskKeys:footage.maskKeys.map(k=>({...k,ease:'hold'}))},{ratePercent:200},{reverseVideo:true},{speedCurve:'linear-150-50',maskSimilarity:null}]){
  const clip={...footage,...more},path=T.fromMask(clip,{id:'p',name:'x',fps:FPS}).path;assert.ok(path.points.length<=128);
  for(const f of [0,7,31,59,60,61,95,119]){
    const source=Math.floor(global.CutStudioRetime.time(clip,clip.start+f/FPS,FPS)*FPS+1e-6),point=T.pointAt(path,source),want=shown(clip,f);
    near(point.x,want.x,more.speedCurve?.008:.0003);near(point.y,want.y,more.speedCurve?.008:.0003);
  }
}
// Names never contain what the server refuses.
assert.equal(T.cleanName('  \u0000공\u2028 <b> \n'),'공 <b>');assert.equal(T.cleanName('\ud800'),'');assert.equal([...T.cleanName('\u{1FAE0}'.repeat(70))].length,60);assert.equal(T.cleanName('a'.repeat(59)+' b'),'a'.repeat(59));
console.log('PASS test_tracker_links_pure');

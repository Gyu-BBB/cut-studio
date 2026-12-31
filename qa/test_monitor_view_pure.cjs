'use strict';
const assert=require('node:assert/strict');
const v=require('../static/monitor-view.js');
const near=(a,b,e=1e-6)=>assert.ok(Math.abs(a-b)<e,`${a} is not ${b}`);

// 720p, 1080p and 4K, landscape and portrait: fit never crops, 100 % is one device pixel,
// and the picture pixel below the pointer stays there while zooming.
const stage={width:900,height:500};
for(const [width,height] of [[1280,720],[1920,1080],[3840,2160],[720,1280],[1080,1920],[2160,3840]])for(const dpr of [1,2]){
  const content={width,height},fit=v.scaleFor('fit',stage,content,dpr);
  assert.ok(width*fit<=stage.width+1e-9&&height*fit<=stage.height+1e-9);
  near(Math.max(width*fit/stage.width,height*fit/stage.height),1);
  near(v.scaleFor(1,stage,content,dpr)*dpr,1);near(v.scaleFor(.5,stage,content,dpr)*dpr,.5);
  const start={mode:'fit',pan:{x:0,y:0}},point={x:width*fit*.1,y:-height*fit*.2};
  const before=v.pictureAt(start,point,stage,content,dpr),zoomed=v.zoomAt(start,4,point,stage,content,dpr),after=v.pictureAt(zoomed,point,stage,content,dpr);
  near(before.x,after.x,1e-6);near(before.y,after.y,1e-6);
  near(before.x,width*.6);near(before.y,height*.3);
  // Panning far away stops exactly at the picture edge, and fit is centred again.
  const scale=v.scaleFor(4,stage,content,dpr),shown={width:width*scale,height:height*scale};
  assert.deepEqual(v.clampPan({x:1e9,y:-1e9},stage,shown),{x:Math.max(0,(shown.width-stage.width)/2),y:-Math.max(0,(shown.height-stage.height)/2)||0});
  const back=v.zoomAt(zoomed,'fit',point,stage,content,dpr);
  assert.equal(back.mode,'fit');near(back.pan.x,0);near(back.pan.y,0);
}
assert.equal(v.scaleFor('fit',{width:0,height:5},{width:1,height:1}),1);

// A layer box follows position, scale, crop and rotation in project pixels.
const project={width:1920,height:1080},media={width:3840,height:2160};
const clip={x:.5,y:.5,scale:.5,rotation:0,cropLeft:.1,cropRight:0,cropTop:0,cropBottom:.25};
const box=v.layerBox(clip,media,project);
assert.deepEqual([box.left,box.right,box.top,box.bottom],[576,1440,270,675]);
const turned=v.outline(v.layerBox({...clip,rotation:90,cropLeft:0,cropBottom:0},media,project));
near(turned.right-turned.left,540);near(turned.bottom-turned.top,960);

// Snapping uses the visible guides and reports the line to draw.
const plain={x:.5,y:.5,scale:.5,rotation:0},half=v.layerBox(plain,media,project);
const lines=v.snapLines(project,{safe:true,thirds:true,grid:4,lines:[{axis:'x',at:.2}]});
assert.deepEqual(v.snapLines(project,{}),{x:[0,960,1920],y:[0,540,1080]});
for(const at of [96,192,640,480,384])assert.ok(lines.x.some(x=>Math.abs(x-at)<1e-6),String(at));
assert.ok(!lines.y.some(y=>Math.abs(y-216)<1e-6));
const hit=v.snapMove(half,-475,3,v.snapLines(project,{}),10);
assert.deepEqual([hit.dx,hit.x,hit.dy,hit.y],[-480,0,0,540]);
const free=v.snapMove(half,-300,100,v.snapLines(project,{}),10);
assert.deepEqual([free.dx,free.x,free.dy,free.y],[-300,null,100,null]);

// Handle edits stay inside the limits of the project validator.
assert.deepEqual(v.movePatch(plain,project,192,-108),{x:.6,y:.4});
assert.deepEqual(v.movePatch(plain,project,1e6,-1e6),{x:1,y:0});
assert.deepEqual(v.scalePatch(plain,1.99),{scale:1});
assert.deepEqual(v.scalePatch(plain,1.99,false),{scale:.995});
assert.deepEqual(v.scalePatch(plain,100),{scale:4});assert.deepEqual(v.scalePatch(plain,0),{scale:.05});
assert.deepEqual(v.rotatePatch({rotation:170},30),{rotation:-160});
assert.deepEqual(v.rotatePatch({rotation:0},91),{rotation:90});
assert.deepEqual(v.rotatePatch({rotation:0},91,false),{rotation:91});
assert.deepEqual(v.rotatePatch({rotation:90},90),{rotation:180});
assert.deepEqual(v.cropPatch({cropLeft:.1},'left',.2),{cropLeft:.3});
assert.deepEqual(v.cropPatch({},'bottom',9),{cropBottom:.45});assert.deepEqual(v.cropPatch({cropTop:.1},'top',-1),{cropTop:0});
near(v.cropAmount(half,'left',{x:480,y:540},{x:576,y:540}),.1);
near(v.cropAmount({...half,rotation:90},'left',{x:960,y:60},{x:960,y:156}),.1);

// Stored guides are untrusted input.
assert.deepEqual(v.guideState(null),{grid:0,lines:[]});
assert.deepEqual(v.guideState({grid:99,lines:[{axis:'x',at:.25},{axis:'z',at:.5},{axis:'y',at:2},null]}),{grid:0,lines:[{axis:'x',at:.25}]});
assert.equal(v.guideState({grid:8,lines:Array(50).fill({axis:'y',at:.1})}).lines.length,20);
console.log('PASS monitor view: zoom, pan, layer box, snapping, handle limits and guides');

'use strict';
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path');
const q=require('../static/preview-quality.js');
const uhd={width:3840,height:2160};

// Composite sizes and the effect limit of each level.
assert.deepEqual(q.canvasSize(uhd,'full'),{width:3840,height:2160});
assert.deepEqual(q.canvasSize(uhd,'half'),{width:1920,height:1080});
assert.deepEqual(q.canvasSize(uhd,'quarter'),{width:960,height:540});
assert.deepEqual(q.canvasSize({width:1080,height:1350},'quarter'),{width:270,height:338});
assert.equal(q.effectEdge(uhd,'full'),1280);
assert.equal(q.effectEdge(uhd,'half'),1280);
assert.equal(q.effectEdge(uhd,'quarter'),960);
assert.equal(q.effectEdge({width:1080,height:1920},'quarter'),480);

// Every due frame is counted once: 100 frames, 3 skipped over, 2 that had to wait.
const fps=30,ms=1000/fps,meter=q.createMeter(fps,0);
meter.tick({now:80,frame:0,drawn:true,ready:false});
meter.tick({now:120,frame:1,drawn:true,ready:true});
let now=120;
for(let frame=2;frame<=100;frame++){
  now+=ms;
  if([10,11,50].includes(frame))continue;
  meter.tick({now,frame,ready:![70,71].includes(frame),late:frame===90,offset:frame%2?.01:-.005});
}
const run=meter.run,s=q.summarize(run,[90,100,300,110]);
assert.equal(run.startMs,120);
assert.deepEqual([run.due,run.shown,run.dropped,run.waited,run.late],[100,95,3,2,1]);
assert.equal(run.shown+run.dropped+run.waited,run.due);
assert.equal(s.waitMs,Math.round(2*ms));
assert.equal(s.missingPercent,5);
assert.ok(Math.abs(s.offsetP95Ms-10)<1e-9&&Math.abs(s.offsetP95Frames-.3)<1e-9);
assert.equal(s.seekMedianMs,100);
assert.equal(s.seekP95Ms,300);
// The same frame drawn twice, a loop restart and a jump are not dropped frames.
meter.tick({now:now+1,frame:100});meter.tick({now:now+ms,frame:5});meter.tick({now:now+2*ms,frame:600});
assert.equal(run.due,100);
// A stalled browser is: two seconds of missing frames count in full.
meter.tick({now:now+2*ms+2000,frame:660});
assert.equal(run.dropped,3+59);
assert.equal(q.summarize(q.createMeter(30,0).run).missingPercent,null);

// Automatic quality ignores the first second, then lowers, recovers and backs off.
const warm=q.createMeter(30,0);
for(let i=0;i<=31;i++)warm.tick({now:i*ms,frame:i});
assert.equal(warm.takeWindow(),null);
for(let i=32;i<=62;i++)warm.tick({now:i*ms,frame:i});
assert.deepEqual(warm.takeWindow(),{due:31,missing:0});
assert.equal(warm.takeWindow(),null);
const auto=q.createAuto(),bad={due:30,missing:6},good={due:30,missing:0};
assert.deepEqual(auto.window(bad),{level:'half',reason:'dropped',percent:20});
assert.equal(auto.window(bad).level,'quarter');
assert.equal(auto.window(bad),null);
for(let i=0;i<9;i++)assert.equal(auto.window(good),null);
assert.deepEqual(auto.window(good),{level:'half',reason:'recovered',percent:0});
assert.equal(auto.window(bad).level,'quarter');
for(let i=0;i<19;i++)assert.equal(auto.window(good),null);
assert.equal(auto.window(good).level,'half');
assert.equal(q.createAuto().window({due:30,missing:1}),null);

// Original, proxy and browser copy are told apart from the player's own address.
const asset={url:'/media/a',proxyUrl:'/media/a-proxy',previewUrl:'/media/a-preview'},base='http://localhost:8765/';
assert.equal(q.sourceKind(asset,base+'media/a',base),'original');
assert.equal(q.sourceKind(asset,'/media/a-proxy',base),'proxy');
assert.equal(q.sourceKind(asset,'/media/a-preview',base),'preview');
assert.equal(q.sourceKind(asset,'/api/frei0r?x=1',base),'derived');
assert.equal(q.sourceKind({url:'/media/a'},'',base),'none');

// The copied report states targets, conditions and that exports ignore the quality.
const conditions={at:'t',...uhd,fps:30,clips:1,level:'half',auto:true,canvasWidth:1920,canvasHeight:1080,effectEdge:1280,sources:{original:1,proxy:0},warm:true,
  decoder:{dropped:1,total:300},exactPictures:true,seekTimeouts:0,outputLatencyMs:NaN,fingerprint:'ab',agent:'test'};
const ko=q.reportLines(s,conditions).join('\n'),en=q.reportLines(s,conditions,true).join('\n');
assert.match(ko,/나와야 할 프레임 100 = 표시 95 \+ 건너뜀 3 \+ 대기 2/);
assert.match(ko,/누락률: 5\.00% · 목표 ≤1% · 미달/);
assert.match(ko,/내보내기 크기: 3840×2160/);
assert.match(en,/Frames due 100 = shown 95 \+ dropped 3 \+ waiting 2/);
assert.match(en,/95% 300 ms · target ≤250 ms · not met/);
assert.match(q.reportLines(q.summarize(q.createMeter(30,0).run),conditions,true).join('\n'),/Missing: —% · target ≤1% · not measured/);

// The setting must stay out of the project and of every request.
const source=fs.readFileSync(path.join(__dirname,'../static/preview-quality.js'),'utf8');
assert.doesNotMatch(source,/host\.mutate|exportPayload|declareRootField/);
const core=fs.readFileSync(path.join(__dirname,'../static/editor.js'),'utf8');
assert.match(core,/features\.filter\('previewSize',\{width:project\.width,height:project\.height\},project\)/);
assert.match(core,/getCanvas:\(\)=>features\.filter\('fullCanvas',preview\)/);
assert.match(core,/const canvas=document\.createElement\('canvas'\);canvas\.width=width;canvas\.height=height;/);
console.log('PASS preview quality: sizes, frame accounting, automatic level, sources and report');

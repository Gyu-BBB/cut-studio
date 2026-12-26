'use strict';
const {test}=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const Z=require('../static/timeline-view-zoom.js');
const base={width:800,header:136,scroll:7200};
const near=(a,b)=>assert.ok(Math.abs(a-b)<1e-9, a+' vs '+b);
test('pointer anchored exact logical time on twenty alternating zooms, with no time mutation',()=>{
  let zoom=72,v={...base},x=431;
  const t=(v.scroll+x-v.header)/zoom;
  for(let i=0;i<20;i++){
    const p=Z.anchor(v,zoom,i%2?72:150,{pointer:x});
    near(p.time,t);near((p.scroll+x-v.header)/p.zoom,t);zoom=p.zoom;v.scroll=p.scroll;
  }
  assert.deepEqual(base,{width:800,header:136,scroll:7200});
});
test('playhead center if offscreen and visible position if in viewport',()=>{
  const v={width:800,header:136,scroll:7000};
  const p=Z.anchor(v,72,130,{playhead:100});
  near(p.x,336);near(p.scroll+336-136,p.time*p.zoom);
  const off=Z.anchor(v,72,130,{playhead:600});
  near(off.x,468);near(off.scroll+468-136,600*130);
  assert.ok(off.visibleRight>=600);
});
test('fit long project and selected interval, no above-limit scale',()=>{
  const v={width:800,header:136,scroll:9999};
  const whole=Z.fit(v,0,600);
  assert.ok(whole.fits&&whole.zoom*600<=664);assert.equal(whole.scroll,-6);
  const selection=Z.fit(v,510,540);
  assert.ok(selection.fits);near(selection.scroll,510*selection.zoom-6);
  const longest=Z.fit(v,0,1800);assert.ok(longest.fits&&longest.zoom>=Z.MIN);
  assert.equal(Z.fit(v,200,200.001).zoom,200);
  assert.equal(Z.fit({width:160,header:136,scroll:0},0,1800).fits,false);
});
test('bounded timeline span, ruler density and ordinary inclusive project references',()=>{
  const p={clips:[{start:590,duration:10}],markers:[{time:610}],exportRange:{in:650}};
  assert.equal(Z.projectEnd(p),650);
  assert.equal(Z.extent(1800,.05,2000,136),1805);
  assert.equal(Z.extent(0,72,800,136),20);
  assert.ok(Z.tickSpacing(.05)*.05>=40);
  assert.equal(Z.tickSpacing(72),1);assert.equal(Z.tickSpacing(32),2);
  assert.equal(Z.projectEnd({clips:[{start:1799,duration:2}]}),null);
  assert.equal(Z.projectEnd({clips:Array(181).fill({start:0,duration:1})}),null);
});
test('invalid input and clamp physical edges honestly',()=>{
  assert.equal(Z.anchor(base,72,0,{pointer:400}),null);
  assert.equal(Z.anchor(base,72,80,{pointer:100}),null);
  assert.equal(Z.anchor(base,72,80,{playhead:1801}),null);
  assert.equal(Z.fit(base,20,20),null);
  assert.equal(Z.clampScroll(-1,1500,800),0);assert.equal(Z.clampScroll(1000,1500,800),700);
  assert.equal(Z.scale(.001),.05);assert.equal(Z.scale(999),200);
});
test('low-scale fit never invents clip hitboxes; detail needs pixel/frame and body between trim edges',()=>{
  const whole=Z.fit({width:800,header:136,scroll:0},0,600);
  assert.ok(Z.overview(whole.zoom,30));
  const short=Z.interaction(whole.zoom,30,1/30);
  near(short.width,whole.zoom/30);assert.equal(short.pointer,false);assert.equal(short.keyboard,false);
  const long=Z.interaction(whole.zoom,30,100);
  assert.ok(long.width>=24);assert.equal(long.pointer,false);assert.equal(long.keyboard,false);
  assert.deepEqual(Z.interaction(30,30,1/30),{width:1,pointer:false,keyboard:true});
  const narrow=Z.interaction(72,30,.1);near(narrow.width,7.2);assert.equal(narrow.keyboard,true);assert.equal(narrow.pointer,false);
  assert.deepEqual(Z.interaction(60,30,.4),{width:24,pointer:true,keyboard:true});
  assert.equal(Z.overview(59.99,60),true);assert.equal(Z.overview(60,60),false);
  assert.equal(Z.interaction(30,30,1801).pointer,false);
});
test('static wiring preserves actual scale value, existing rendering, narrow wheel and keyboard scope',()=>{
  const read=n=>fs.readFileSync(path.join(__dirname,'..',n),'utf8'),html=read('static/index.html'),editor=read('static/editor.js'),server=read('server.py');
  assert.match(html,/id="timeline-zoom" min="0\.05" max="200" value="72" step="0\.01"/);
  assert.ok(html.indexOf('/timeline-view-zoom.js')<html.indexOf('/editor.js'));
  assert.match(server,/UI_ASSETS = \{[^\n]*'timeline-view-zoom\.js'/);
  assert.ok(editor.includes('slider.value=String(zoom)'));
  assert.ok(editor.includes('zoom=plan.zoom;zoomExtentAnchor=plan.visibleRight??0;renderTimeline()'));
  assert.ok(editor.includes('if(!ev.altKey||ev.ctrlKey||ev.metaKey||ev.shiftKey||ev.isComposing||!zoomAllowed()'));
  assert.ok(editor.includes("!drag&&!timelineScrubbing&&!document.querySelector('dialog[open]')"));
  assert.ok(editor.includes("if(ev.isComposing||ev.altKey||ev.ctrlKey||ev.metaKey||ev.shiftKey||!zoomAllowed())return"));
  assert.ok(editor.includes('cancelWheelZoom();zoomExtentAnchor=0'));
  assert.ok(editor.includes("if(!hit.keyboard)"));
  assert.ok(editor.includes("bar.style.width=hit.width+'px'"));
  assert.ok(editor.includes("if(hit.pointer)clip.append"));
  assert.ok(editor.includes("!timelineZoom.interaction(zoom,project.fps,c.duration).pointer"));
  assert.ok(editor.includes("if(overview){ev.dataTransfer.dropEffect='none'"));
  assert.doesNotMatch(editor,/clip\.style\.width=Math\.max\(9,c\.duration\*zoom\)/);
  assert.ok(read('static/styles.css').includes('.tl-clip.tl-keyboard-only{pointer-events:none;min-width:0;padding:0;border:0'));
  assert.ok(read('static/styles.css').includes('.tl-overview-clip{position:absolute'));
});

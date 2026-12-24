'use strict';
const assert=require('node:assert/strict'),{test}=require('node:test'),fs=require('node:fs'),vm=require('node:vm');
const {recorder,mount,MAX_EVENTS}=require('../static/pen-diagnostic.js');
const browser={};vm.runInNewContext(fs.readFileSync(require.resolve('../static/brush-tip.js'),'utf8'),{window:browser});
const pressure=browser.CutStudioBrushTip.pressure;
const event=(type,more={})=>({type,pointerId:99,pointerType:'pen',pressure:.7,tiltX:-14,tiltY:11,
  isTrusted:true,clientX:123,clientY:456,privateData:'SECRET-NEVER-RETAIN',...more});
const newRecorder=(extra={})=>recorder({pointerEventsAvailable:true,captureAvailable:true,brushPressure:pressure,...extra});
test('explicit start; aggregate only inside pad; actual native pressure floor; lifetime and trust unverified',()=>{
  const r=newRecorder(),capture=[];
  const handle=(e,inside=true)=>r.handle(e,inside,id=>{capture.push(id);return true;});
  assert.equal(handle(event('pointerdown')),false);assert.equal(r.report().counts.events,0);
  r.start();
  assert.equal(handle(event('pointerdown',{pressure:.25}),false),false);
  handle(event('pointerdown',{pressure:0,tiltX:-90,tiltY:80}));
  handle(event('gotpointercapture'));
  assert.equal(handle(event('pointermove',{pressure:1,tiltX:90,tiltY:-90}),false),false);
  assert.equal(handle(event('pointermove',{pointerId:100,pressure:1})),false);
  handle(event('pointermove',{pressure:.85,tiltX:40,tiltY:-35,isTrusted:false}));
  handle(event('pointerup',{pressure:1}),false); // lifecycle only, outside sample excluded
  handle(event('lostpointercapture'),false);
  handle(event('pointerdown',{pointerType:'mouse',pressure:.5}));
  r.stop();
  assert.deepEqual(capture,[99]);
  const p=r.report();
  assert.deepEqual(p.ranges,{pointerPressure:[0,.85],nativeBrushPressure:[.01,.85],tiltX:[-90,40],tiltY:[-35,80]});
  assert.equal(p.counts.penContactSamples,2);assert.equal(p.counts.validPressureSamples,2);
  assert.equal(p.counts.untrustedPenSamples,1);assert.equal(p.counts.trustedPenSamples,1);
  assert.equal(p.counts.penContacts,1);assert.equal(p.counts.otherContacts,1);
  assert.equal(p.counts.gotCapture,1);assert.equal(p.counts.lostCapture,1);
  assert.equal(p.counts.completedContacts,1);assert.equal(p.physicalHardwareVerified,false);
  assert.equal(p.fixtureStatus,'untrusted_pen_events_observed');
  assert.equal(handle(event('pointerdown')),false);
  const text=JSON.stringify(p);assert.doesNotMatch(text,/SECRET|pointerId|clientX|clientY|timestamp|serialNumber|userAgent/);
  p.ranges.pointerPressure[0]=1;assert.equal(r.report().ranges.pointerPressure[0],0);
  r.clear();assert.equal(r.report().counts.events,0);assert.equal(r.report().ranges.pointerPressure,null);
});

test('capture failure, missing or malformed axis values, interrupted/cancelled lifecycles and no hardware claim',()=>{
  const r=newRecorder(),handle=e=>r.handle(e,true,()=>{throw Error('private-raw-error');});
  r.start();handle(event('pointerdown',{pressure:NaN,tiltX:Infinity,tiltY:91}));
  handle(event('pointermove',{pressure:2,tiltX:-91,tiltY:0}));
  handle(event('lostpointercapture')); // capture loss ends active contact
  assert.equal(handle(event('pointermove')),false);
  handle(event('pointerdown',{pressure:.5}));handle(event('pointercancel'));
  r.stop();let p=r.report();
  assert.equal(p.counts.captureAttempts,2);assert.equal(p.counts.captureAcquired,0);
  assert.equal(p.counts.interruptedContacts,1);assert.equal(p.counts.cancelledContacts,1);
  assert.equal(p.counts.validPressureSamples,1);assert.equal(p.counts.tiltXSamples,1);
  assert.equal(p.fixtureStatus,'browser_reported_pen_only_unverified');assert.equal(p.physicalHardwareVerified,false);
  assert.doesNotMatch(JSON.stringify(p),/private-raw-error/);
  const absent=newRecorder({pointerEventsAvailable:false});assert.equal(absent.report().status,'unsupported');
  absent.start();assert.equal(absent.handle(event('pointerdown'),true,()=>true),false);
  absent.clear();assert.equal(absent.report().status,'unsupported');assert.equal(absent.report().counts.events,0);
  const noCapture=newRecorder({captureAvailable:false,brushPressure:null});noCapture.start();
  noCapture.handle(event('pointerdown'),true,()=>{throw Error('not available')});noCapture.stop();
  p=noCapture.report();assert.equal(p.captureAvailable,false);assert.equal(p.nativeBrushNormalizationAvailable,false);
  assert.deepEqual(p.ranges.pointerPressure,[.7,.7]);assert.equal(p.ranges.nativeBrushPressure,null);
});

test('event cap stops collection; cannot infer hardware from trusted synthetic events',()=>{
  const r=newRecorder();r.start();r.handle(event('pointerdown'),true,()=>true);
  for(let i=0;i<MAX_EVENTS+8;i++)r.handle(event('pointermove'),true,()=>true);
  let p=r.report();assert.equal(p.status,'sample_limit');assert.equal(p.counts.events,MAX_EVENTS);
  assert.equal(p.counts.penContactSamples,MAX_EVENTS);
  assert.equal(p.fixtureStatus,'browser_reported_pen_only_unverified');
  assert.equal(p.physicalHardwareVerified,false);assert.equal(r.activePointer(),null);
  assert.equal(r.handle(event('pointerdown'),true,()=>true),false);
  r.start();p=r.report();assert.equal(p.counts.events,0);assert.equal(p.status,'recording');
});

test('mounted UI starts only on explicit click, hooks only pad and downloads bounded aggregate explicitly',async()=>{
  const keys=['pen-pad','pen-report','pen-start','pen-stop','pen-reset','pen-download','pen-language','pen-status'];
  const nodes=Object.fromEntries(keys.map(k=>[k,{events:{},dataset:{},textContent:'',
    disabled:false,addEventListener(name,f){this.events[name]=f;}}]));
  const pad=nodes['pen-pad'];let held=null,releases=0;
  Object.assign(pad,{getBoundingClientRect:()=>({left:0,right:200,top:0,bottom:500}),
    setPointerCapture:id=>{held=id;},hasPointerCapture:id=>held===id,
    releasePointerCapture:id=>{assert.equal(held,id);held=null;releases++;}});
  nodes['pen-language'].value='ko';const dl={};
  const doc={getElementById:id=>nodes[id],querySelectorAll:()=>[],documentElement:{},title:'',
    body:{append:node=>{dl.node=node;}},
    createElement(name){assert.equal(name,'a');return {click(){dl.clicked=true;dl.file=this.download;},
      remove(){dl.removed=true;}};}};
  const win={PointerEvent:function(){},CutStudioBrushTip:browser.CutStudioBrushTip,Blob,
    URL:{createObjectURL:blob=>{dl.blob=blob;return 'blob:fixture';},
      revokeObjectURL:href=>{assert.equal(href,'blob:fixture');dl.revoked=true;}},
    setTimeout:fn=>fn()};
  const r=mount(doc,win);
  assert.deepEqual(Object.keys(pad.events).sort(),['gotpointercapture','lostpointercapture','pointercancel','pointerdown','pointermove','pointerup']);
  pad.events.pointerdown(event('pointerdown'));assert.equal(r.report().counts.events,0);assert.equal(dl.clicked,undefined);
  nodes['pen-download'].events.click();assert.equal(dl.clicked,undefined);
  nodes['pen-start'].events.click();
  pad.events.pointerdown(event('pointerdown',{pressure:.2}));
  pad.events.pointermove(event('pointermove',{clientX:201,pressure:1}));
  pad.events.pointermove(event('pointermove',{pressure:.6}));
  assert.equal(r.report().counts.validPressureSamples,2);
  nodes['pen-stop'].events.click();assert.equal(releases,1);assert.equal(dl.clicked,undefined);
  nodes['pen-download'].events.click();assert.equal(dl.file,'cut-studio-pen-diagnostic.json');
  const payload=await dl.blob.text();assert.deepEqual(JSON.parse(payload).ranges.pointerPressure,[.2,.6]);
  assert.doesNotMatch(payload,/SECRET|pointerId|clientX|clientY/);
  assert.ok(dl.clicked&&dl.removed&&dl.revoked);
  nodes['pen-language'].value='en';nodes['pen-language'].events.change();assert.equal(doc.documentElement.lang,'en');
  nodes['pen-reset'].events.click();assert.equal(r.report().counts.events,0);
  assert.ok(nodes['pen-download'].disabled);
});

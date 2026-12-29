'use strict';
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const {geometry,mount}=require('../static/monitor-guides.js');
const rect=(left,top,width,height)=>({left,top,width,height});
// Horizontal letterboxing and vertical pillarboxing: guides use canvas,
// not its padded stage or the media source's intrinsic pixel dimensions.
assert.deepEqual(geometry(rect(10,20,800,600),rect(90,140,640,360)),{left:80,top:120,width:640,height:360});
assert.deepEqual(geometry(rect(20,30,800,500),rect(295,30,250,500)),{left:275,top:0,width:250,height:500});
assert.deepEqual(geometry(rect(10,20,800,600),rect(90.5,140.25,640.75,360.5),2,3,4,5),{left:82.5,top:122.25,width:640.75,height:360.5});
assert.equal(geometry(rect(0,0,0,500),rect(10,0,2,2)),null);
assert.equal(geometry(rect(0,0,500,500),rect(25,0,2,0)),null);
assert.equal(geometry(rect(0,0,500,500),rect(NaN,0,2,2)),null);
assert.equal(geometry(rect(0,0,500,500),rect(10,0,2,2),-1),null);

class Element {
  constructor(){this.attrs=new Map();this.events={};this.style={};this.textContent='';this.disabled=false;this.clientLeft=this.clientTop=this.scrollLeft=this.scrollTop=0;}
  setAttribute(key,value){this.attrs.set(key,String(value));}
  toggleAttribute(key,force){if(force)this.attrs.set(key,'');else this.attrs.delete(key);}
  hasAttribute(key){return this.attrs.has(key);}
  getAttribute(key){return this.attrs.get(key);}
  addEventListener(name,callback){(this.events[name]??=[]).push(callback);}
  fire(name){for(const cb of this.events[name]??[])cb();}
  getBoundingClientRect(){return this.rect;}
}
function fixture(observer=true){
  const ids=['viewer-stage','viewer-canvas','monitor-guides','monitor-safe-toggle','monitor-thirds-toggle','monitor-safe-guides','monitor-thirds-guides'];
  const nodes=Object.fromEntries(ids.map(id=>[id,new Element()]));
  const doc={documentElement:{lang:'ko'},getElementById:id=>nodes[id]};
  const win=new Element();
  let ro=null;
  if(observer)win.ResizeObserver=class{
    constructor(cb){this.cb=cb;this.targets=[];ro=this;}
    observe(el){this.targets.push(el);}
  };
  nodes['viewer-stage'].rect=rect(50,100,1000,600);
  nodes['viewer-canvas'].rect=rect(150,175,800,450);
  const canvas=nodes['viewer-canvas'];
  Object.defineProperty(canvas,'getContext',{get(){throw Error('canvas drawing is forbidden');}});
  const mounted=mount(doc,win);
  return {nodes,doc,win,ro,mounted};
}
const {nodes:n,doc,win,ro,mounted}=fixture();
const stage=n['viewer-stage'],canvas=n['viewer-canvas'],overlay=n['monitor-guides'],
  safe=n['monitor-safe-toggle'],thirds=n['monitor-thirds-toggle'],
  safeGroup=n['monitor-safe-guides'],thirdsGroup=n['monitor-thirds-guides'];
assert.ok(mounted);
assert.deepEqual(ro.targets,[stage,canvas]);
assert.equal(overlay.hasAttribute('hidden'),true);
assert.equal(safe.getAttribute('aria-pressed'),'false');
assert.equal(thirds.getAttribute('aria-pressed'),'false');
assert.equal(safeGroup.hasAttribute('hidden'),true);
assert.equal(thirdsGroup.hasAttribute('hidden'),true);
assert.match(safe.textContent,/동작 5% · 제목 10%/);
safe.fire('click');
assert.deepEqual(overlay.style,{left:'100px',top:'75px',width:'800px',height:'450px'});
assert.equal(overlay.hasAttribute('hidden'),false);
assert.equal(safe.getAttribute('aria-pressed'),'true');
assert.equal(safeGroup.hasAttribute('hidden'),false);
assert.equal(thirdsGroup.hasAttribute('hidden'),true);
thirds.fire('click');
safe.fire('click');
assert.equal(overlay.hasAttribute('hidden'),false);
assert.equal(safeGroup.hasAttribute('hidden'),true);
assert.equal(thirdsGroup.hasAttribute('hidden'),false);
stage.rect=rect(80,90,600,400);canvas.rect=rect(280,90,200,400);
ro.cb();assert.deepEqual(overlay.style,{left:'200px',top:'0px',width:'200px',height:'400px'});
canvas.rect=rect(280,90,0,0);ro.cb();
assert.equal(overlay.hasAttribute('hidden'),true);
assert.equal(thirds.getAttribute('aria-pressed'),'true');
canvas.rect=rect(280,90,200,400);win.fire('resize');
assert.equal(overlay.hasAttribute('hidden'),false);
doc.documentElement.lang='en-US';win.fire('cutstudio:language');
assert.equal(safe.getAttribute('aria-label'),'Safe areas (action 5% · title 10%)');
assert.equal(thirds.textContent,'3 × 3 composition grid');
assert.equal(thirds.getAttribute('aria-pressed'),'true');
thirds.fire('click');assert.equal(overlay.hasAttribute('hidden'),true);
assert.equal(thirdsGroup.hasAttribute('hidden'),true);
const unsupported=fixture(false);
assert.equal(unsupported.mounted,null);
assert.equal(unsupported.nodes['monitor-safe-toggle'].disabled,true);
assert.equal(unsupported.nodes['monitor-thirds-toggle'].disabled,true);
assert.equal(unsupported.nodes['monitor-guides'].hasAttribute('hidden'),true);

const read=p=>fs.readFileSync(path.join(__dirname,'..',p),'utf8');
const html=read('static/index.html'),css=read('static/styles.css'),server=read('server.py');
assert.match(html,/<script defer src="\/monitor-guides\.js"><\/script>/);
assert.match(server,/UI_ASSETS\s*=\s*\{'monitor-guides\.js',/);
for(const id of ['safe','thirds'])assert.match(html,new RegExp('id="monitor-'+id+'-toggle" type="button" aria-pressed="false" aria-controls="monitor-'+id+'-guides"'));
assert.match(html,/<svg id="monitor-guides" viewBox="0 0 100 100" preserveAspectRatio="none"[^>]*aria-hidden="true" focusable="false" hidden>/);
assert.match(html,/<rect x="5" y="5" width="90" height="90" vector-effect="non-scaling-stroke"\/>/);
assert.match(html,/<rect x="10" y="10" width="80" height="80" vector-effect="non-scaling-stroke"\/>/);
assert.match(html,/M33\.333333333 0V100M66\.666666667 0V100M0 33\.333333333H100M0 66\.666666667H100/);
assert.match(css,/#monitor-guides\{[^}]*pointer-events:none/);
assert.match(css,/#monitor-guides \[hidden\]\{display:none!important\}/);
console.log('CUT_MONITOR_GUIDES_PURE_PASS');

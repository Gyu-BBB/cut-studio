// Ruler labels, direct time entry, cut and marker jumps, loop turns, view following and zoom bar.
const assert=require('node:assert/strict');
const path=require('node:path');
const file=name=>path.join(__dirname,'..','static',name);
const ruler=require(file('timeline-ruler.js')),nav=require(file('transport-nav.js')),tc=require(file('timecode-calculator.js'));
const pad=n=>String(n).padStart(2,'0');
const oracle=(frame,fps)=>{let s=0,m=0,f=frame;while(f>=fps){f-=fps;s++;}while(s>=60){s-=60;m++;}return pad(m)+':'+pad(s)+':'+pad(f);};

for(const fps of [24,25,30,50,60]){
  for(let i=0;i<20;i++){
    const frame=i*i*37+i*(fps+1),label=ruler.positionLabel(frame,fps);
    assert.equal(label,oracle(frame,fps));
    assert.deepEqual(ruler.parseEntry(label,{fps}),{frame,relative:false});
    assert.equal(ruler.parseEntry(String(frame),{fps}).frame,frame);
    assert.equal(ruler.parseEntry(ruler.positionLabel(frame,fps,'seconds'),{fps,mode:'seconds'}).frame,frame);
  }
  for(const zoom of [.05,.4,3,16,30,72,140,200])for(const mode of ruler.MODES){
    const p=ruler.plan(zoom,fps,mode),px=zoom/fps;
    assert.ok(Number.isInteger(p.step)&&Number.isInteger(p.minor)&&p.step%p.minor===0,[fps,zoom,mode].join());
    const {labels}=ruler.ticks(p,zoom,fps,0,1200);
    assert.ok(labels.every((t,i)=>Number.isInteger(t.frame)&&Math.abs(t.x-t.frame*px)<1e-9&&t.frame===i*p.step));
    if(mode==='auto'&&p.step%fps===0)assert.match(ruler.rulerLabel(p.step,fps,mode,p.step),/^\d\d:\d\d$/);
  }
}
assert.ok(ruler.plan(200,30).step<30,'frames show at a close zoom');
assert.equal(ruler.plan(.05,30).step%(60*30),0,'minutes show at a far zoom');
for(const [fps,mode] of [[30,'2997-df'],[60,'5994-df']])for(let i=0;i<20;i++){
  const frame=i*1799+(i%3),label=ruler.positionLabel(Math.min(frame,1800*fps),fps,'dropframe');
  assert.equal(label,tc.toLabel(Math.min(frame,1800*fps),mode));
  assert.equal(ruler.parseEntry(label,{fps,mode:'dropframe'}).frame,Math.min(frame,1800*fps));
}
const entry=(text,more={})=>ruler.parseEntry(text,{fps:30,current:100,...more});
assert.deepEqual(entry('+12'),{frame:112,relative:true});
assert.deepEqual(entry('-1:00'),{frame:70,relative:true});
assert.equal(entry('−5').frame,95);
assert.equal(entry('-20:00').frame,0);
assert.equal(entry('120f').frame,120);
assert.equal(entry('２．５초').frame,75);
assert.equal(entry('90:00').frame,2700);
assert.equal(entry('00;01;00;02').frame,1800);
assert.equal(entry('00;01;00;00').error,'skipped');
assert.equal(entry('1:00;00',{fps:25}).error,'drop');
assert.equal(entry('0:61:00:00').error,'field');
assert.equal(entry('00:00:30').error,'field');
assert.equal(entry('1801:00').error,'range');
assert.equal(entry('1:2:3:4:5').error,'format');
assert.equal(entry('abc').error,'format');
assert.equal(entry('  ').error,'empty');

const clips=Array.from({length:19},(_,i)=>({trackId:i%2?'a':'b',start:i*17/30,duration:17/30}));
const project={fps:30,clips,markers:[{time:2},{time:1},{time:1}]};
const cuts=nav.cutFrames(project);
assert.deepEqual(cuts,Array.from({length:20},(_,i)=>i*17));
let at=-1,seen=[];
for(let next;(next=nav.neighbour(cuts,at,1))!==null;at=next)seen.push(next);
assert.deepEqual(seen,cuts);
assert.equal(nav.neighbour(cuts,34,-1),17);
assert.equal(nav.neighbour(cuts,0,-1),null);
assert.equal(nav.cutFrames(project,'a').length,18);
assert.deepEqual(nav.markerFrames(project),[30,60]);

// Two seconds, ten turns, at three display rates: no position may leave the zone.
for(const fps of [24,25,30,50,60])for(const hz of [60,120,144])for(const rate of [1,-1,4]){
  const zone={in:3*fps,out:5*fps},dt=1/hz;let position=rate>0?3:5-1/fps,turns=0;const shown=new Set();
  for(let guard=0;turns<10&&guard<200000;guard++){
    const next=position+dt*rate,turn=nav.loopAdvance({next,rate,elapsed:dt},zone,fps);
    if(turn){assert.ok(turn.restart&&turn.playing);turns++;position=turn.position;}else position=next;
    assert.ok(position>=3-1e-9&&position<5,'left the zone at '+position);
    // Sound runs on until the next check, which must still lie inside the zone.
    if(rate>0&&hz>=fps)assert.ok(position+dt*rate<=5+1e-9,'sound past the end at '+position);
    shown.add(Math.floor(position*fps+1e-6));
  }
  assert.equal(turns,10);
  if(Math.abs(rate)===1&&hz>2*fps)assert.equal(shown.size,2*fps,'every frame of the zone is shown');
}
assert.equal(nav.loopAdvance({next:9,rate:1,elapsed:.016},null,30),null);
assert.deepEqual(nav.playableZone({in:10,out:90,on:true},60),{in:10,out:60});
assert.equal(nav.playableZone({in:60,out:90,on:true},60),null);
assert.equal(nav.playableZone({in:10,out:90,on:false},60),null);
assert.equal(nav.zoneFrom({in:5,out:5},100),null);
assert.equal(nav.zoneFrom({in:'0',out:5},100),null);
assert.deepEqual(nav.settingsFrom({step:0,afterStop:'x',follow:'y'}),{...nav.DEFAULTS});
assert.deepEqual(nav.settingsFrom({step:12,afterStop:'return',follow:'center'}),{step:12,afterStop:'return',follow:'center'});

const view={scroll:0,view:1136,header:136,max:5000};
assert.equal(nav.followScroll({mode:'page',x:900,...view}),null);
assert.equal(nav.followScroll({mode:'page',x:1200,...view,rate:1}),984);
assert.equal(nav.followScroll({mode:'off',x:4000,...view}),null);
assert.equal(nav.followScroll({mode:'center',x:2000,...view}),1364);
assert.equal(nav.followScroll({mode:'center',x:200,...view}),null);
const geometry={view:1136,header:136,extent:100};
for(const range of [{from:0,to:1},{from:.2,to:.5},{from:.9,to:.95}]){
  const v=nav.viewFromBar(range,geometry),back=nav.barFromView({scroll:v.scroll,...geometry,zoom:v.zoom});
  assert.ok(Math.abs(back.from-range.from)<.002&&Math.abs(back.to-range.to)<.002);
}
console.log('PASS transport and ruler');

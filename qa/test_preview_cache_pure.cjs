// Signatures of preview cache segments: an edit may change only the segments that it touches.
const assert=require('node:assert/strict'),crypto=require('node:crypto');
const {sha256,canonical,createSigner,touched,merge,createDropMeter,priming}=require('../static/preview-cache.js');

for(const text of ['','abc','한국어 🎬','x'.repeat(55),'x'.repeat(56),'x'.repeat(64),'y'.repeat(5000)])
  assert.equal(sha256(text),crypto.createHash('sha256').update(text).digest('hex'));
assert.equal(canonical({b:1,a:[1/3,null],c:undefined}),'{"a":[0.333333,null],"b":1}');

const clip=(id,start,duration,extra={})=>({id,trackId:'v1',kind:'video',assetId:'a',start,duration,sourceIn:0,x:.5,y:.5,scale:1,volume:1,effects:[],...extra});
const base=()=>({id:'p',version:1,name:'Film',width:1920,height:1080,fps:25,
  tracks:[{id:'a1',type:'audio',name:'A1'},{id:'v1',type:'visual',name:'V1'},{id:'v2',type:'visual',name:'V2'}],
  assets:[{id:'a',type:'video',duration:60,hasAudio:true,name:'one.mp4',url:'/m/a'},{id:'s',type:'audio',duration:60,hasAudio:true}],markers:[],
  clips:[clip('c1',0,10),clip('c2',10,10),clip('c3',20,10),{id:'m',trackId:'a1',kind:'audio',assetId:'s',start:0,duration:30,sourceIn:0,volume:1}]});
const env={active:c=>c.transition??null,intervals:()=>new Map(),effectTypes:new Set(['echoTrail'])};
const keys=(project,e=env,size=720)=>{const s=createSigner(project,e);return Array.from({length:s.count},(_,i)=>s.key(i,size));};
const changed=(edit,e)=>{const p=base();edit(p);const a=keys(base(),e),b=keys(p,e);return Array.from({length:Math.max(a.length,b.length)},(_,i)=>i).filter(i=>a[i]!==b[i]);};
const range=(a,b)=>Array.from({length:b-a},(_,i)=>a+i);

assert.equal(keys(base()).length,15);
assert.equal(new Set(keys(base())).size,15);
assert.notEqual(keys(base())[0],keys(base(),env,360)[0]);
// Edits that cannot change the picture or the sound.
assert.deepEqual(changed(p=>{p.name='Other';p.markers=[{id:'x',time:3,name:'m'}];p.tracks[1].name='Main';p.tracks[1].locked=true;p.exportRange={in:1,out:2};p.assets[0].proxyUrl='/p';}),[]);
// Defaults that saving fills in.
assert.deepEqual(changed(p=>{for(const c of p.clips)Object.assign(c,{opacity:1,rotation:0,fadeIn:0,maskShape:'none',endX:null});}),[]);
// An effect on the middle clip touches its own segments, not the neighbours (visual only).
assert.deepEqual(changed(p=>{p.clips[1].effects=[{id:'e',type:'gaussianBlur',enabled:true,x:3,y:3}];}),range(5,10));
// Volume also reaches the next segment through the limiter, and the previous one through its look-ahead.
assert.deepEqual(changed(p=>{p.clips[1].volume=.5;}),range(4,11));
// Trimming the end keeps the earlier part; the segment before the new end hears it through the look-ahead.
assert.deepEqual(changed(p=>{p.clips[2].duration=8;}),[13,14]);
assert.deepEqual(changed(p=>{p.clips[0].duration=9;}).filter(i=>i<4),[]);
assert.deepEqual(changed(p=>{p.clips[0].fadeOut=1;}),[4]);
// A clip with movement depends on its whole length.
{const p=base(),q=base();p.clips[2].endX=q.clips[2].endX=.8;q.clips[2].duration=8;const a=keys(p),b=keys(q);assert.ok(range(10,14).every(i=>a[i]!==b[i]));}
// Unknown fields always count: on a clip, a track and the project.
// (an unknown sound feature may ring for seconds, so its later neighbours count too).
assert.deepEqual(changed(p=>{p.clips[1].newFeature={amount:1};}),range(4,15));
assert.deepEqual(changed(p=>{p.tracks[2].newFeature=1;}),range(0,15));
assert.deepEqual(changed(p=>{p.programme={amount:1};}),range(0,15));
assert.deepEqual(changed(p=>{p.clips[1].newFeature=1;},{...env,ignored:new Set(['newFeature'])}),[]);
// Timed rows only touch their own time (segment 0: the numbers could also be frames).
{const p=base(),q=base();p.captions={rows:[]};q.captions={rows:[{id:'k',start:12.5,end:13.2,text:'hi'}]};const a=keys(p),b=keys(q);assert.deepEqual(range(0,15).filter(i=>a[i]!==b[i]),[0,6]);}
// Muting removes a track from every segment; a muted track does not count at all.
assert.deepEqual(changed(p=>{p.tracks[0].muted=true;}),range(0,15));
{const p=base(),q=base();p.tracks[2].muted=q.tracks[2].muted=true;q.clips.push(clip('hidden',4,2,{trackId:'v2'}));assert.deepEqual(keys(p),keys(q));}
// A transition touches its own window; a new clip only its own time.
assert.deepEqual(changed(p=>{p.clips.push(clip('t',4,2,{trackId:'v2',kind:'text',text:'A',assetId:undefined}));}),[2]);
{const p=base(),q=base();for(const x of [p,q])x.clips[1].start=9;q.clips[1].transition={kind:'dissolve',fromId:'c1',duration:1};const a=keys(p),b=keys(q);assert.deepEqual(range(0,15).filter(i=>a[i]!==b[i]),[4,5]);}
// Undo brings the old signature back.
{const p=base();p.clips[1].effects=[{type:'gaussianBlur',enabled:true,x:3,y:3}];p.clips[1].effects=[];assert.deepEqual(keys(p),keys(base()));}
// Unusual projects: empty, shorter than one segment.
assert.equal(keys({...base(),clips:[]}).length,0);
{const p=base();p.clips=[clip('s',0,.4)];const s=createSigner(p,env);assert.deepEqual(s.segment(0),{in:0,out:10});assert.equal(s.count,1);}

const signer=createSigner(base(),env);
assert.deepEqual(touched(signer,60,110),[1,2]);assert.deepEqual(touched(signer,0,9999),range(0,15));assert.deepEqual(touched(signer,900,950),[]);
assert.deepEqual(merge(['live','live','ready']),[{state:'live',from:0,to:2},{state:'ready',from:2,to:3}]);
assert.deepEqual([[96000,97280],[96000,97024],[96000,96256],[96000,96000],[10250,11264],[10250,12288]].map(v=>priming(...v)),[1024,1024,0,0,0,1024]);
const meter=createDropMeter();for(const n of [0,2,4,6])meter.frame(n,false);for(const n of [7,8,9])meter.frame(n,true);
assert.deepEqual(meter.totals,{live:{expected:6,drawn:3},cached:{expected:2,drawn:2}});
console.log('PASS preview cache signatures');

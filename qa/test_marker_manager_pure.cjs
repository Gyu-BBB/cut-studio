// Markers: ripple mode, ripple trim, source markers on trimmed and retimed clips, search and the edit form.
'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const root=path.join(__dirname,'..'),M=require('../static/marker-manager.js'),fps=25,at=f=>f/fps;
const mark=(id,start,end,more)=>({id,name:id,time:at(start),...(end===undefined?{}:{end:at(end)}),...more}),R={ripple:true};
const seen=rows=>rows.map(m=>[Math.round(m.time*fps),m.end===undefined?null:Math.round(m.end*fps)]);

// Ripple mode: a pinned marker never moves, a moving one follows inserted and removed material.
const all=[mark('pinned',100),mark('before',10,undefined,R),mark('at',50,undefined,R),mark('after',100,120,R),mark('across',40,60,R),mark('ends',30,50,R)];
assert.deepEqual(seen(M.shift(all,{at:50,delta:20},fps)),[[100,null],[10,null],[70,null],[120,140],[40,80],[30,50]]);
// Removing 30–50: a marker inside the removed part goes to the cut, a range loses only what was removed.
assert.deepEqual(seen(M.shift([...all,mark('inside',35,undefined,R),mark('gone',35,45,R)],{at:50,delta:-20},fps)),[[100,null],[10,null],[30,null],[80,100],[30,40],[30,null],[30,null],[30,null]]);
const moved=M.shift(all,{at:50,delta:20},fps);assert.equal(moved[0],all[0]);assert.equal(moved[1],all[1]);assert.equal(all[3].time,4);
assert.deepEqual(seen(M.shift([mark('late',44990,45000,R)],{at:0,delta:100},fps)),[[45000,null]]);

// A finished ripple trim is recognised at the tail and at the head; a plain trim or move is not.
const clip=(id,start,duration,sourceIn=0)=>({id,trackId:'v',start:at(start),duration:at(duration),sourceIn:at(sourceIn)}),P=(...clips)=>({clips});
const before=P(clip('a',0,50,10),clip('b',50,50),clip('c',120,20));
assert.deepEqual(M.rippleOf(before,P(clip('a',0,40,10),clip('b',40,50),clip('c',110,20)),fps),{at:50,delta:-10});
assert.deepEqual(M.rippleOf(before,P(clip('a',0,40,20),clip('b',40,50),clip('c',110,20)),fps),{at:10,delta:-10});
assert.deepEqual(M.rippleOf(before,P(clip('a',0,60,0),clip('b',60,50),clip('c',130,20)),fps),{at:0,delta:10});
for(const after of [P(clip('a',0,40,10),clip('b',50,50),clip('c',120,20)),P(clip('a',0,50,10),clip('b',60,50),clip('c',130,20)),
  P(clip('a',0,40,10),clip('b',45,50),clip('c',110,20)),P(clip('a',0,40,10),clip('b',40,50)),before])assert.equal(M.rippleOf(before,after,fps),null);

// The clip shows source frames through the application's own retiming code.
const sandbox={window:{},document:{addEventListener(){}},console};sandbox.globalThis=sandbox;vm.createContext(sandbox);
vm.runInContext(fs.readFileSync(path.join(root,'static/clip-retime.js'),'utf8'),sandbox);
const retime=sandbox.window.CutStudioRetime,sourceAt=(c,k)=>Math.floor(retime.time(c,c.start+k/fps,fps)*fps+1e-6);
const on=(m,c)=>M.onClip(m,c,fps,k=>sourceAt(c,k)),three=mark('three',3),range=mark('range',11,21);
const video=(id,start,duration,sourceIn,more)=>({...clip(id,start,duration,sourceIn),kind:'video',assetId:'asset',...more});
assert.deepEqual([on(three,video('x',0,50,0)),on(range,video('x',0,50,0))],[{from:3,to:4},{from:11,to:21}]);
// The same markers in a second, trimmed use of the source; a cut-off range shows the visible part only.
assert.deepEqual([on(three,video('y',100,50,2)),on(range,video('y',100,50,2))],[{from:1,to:2},{from:9,to:19}]);
assert.deepEqual([on(three,video('z',0,5,15)),on(range,video('z',0,5,15)),on(range,video('z',0,20,21)),on(three,video('z',0,3,0))],[null,{from:0,to:5},null,null]);
// 2x shows source frame 11 from clip frame 5 (which shows 10 and skips 11); 0.5x shows every frame twice.
assert.deepEqual([on(three,video('f',0,25,0,{ratePercent:200})),on(range,video('f',0,25,0,{ratePercent:200}))],[{from:1,to:2},{from:5,to:11}]);
assert.deepEqual([on(three,video('s',0,50,0,{ratePercent:50})),on(range,video('s',0,50,0,{ratePercent:50}))],[{from:6,to:8},{from:22,to:42}]);
assert.deepEqual([on(three,video('r',0,50,0,{reverseVideo:true})),on(range,video('r',0,50,0,{reverseVideo:true}))],[{from:46,to:47},{from:29,to:39}]);
assert.deepEqual([on(range,video('h',0,30,0,{freezeAt:12.5/fps})),on(three,video('h',0,30,0,{freezeAt:12.5/fps}))],[{from:0,to:30},null]);
// Every clip frame inside the reported part shows a source frame of the marker, whatever the speed.
for(const more of [{},{ratePercent:50},{ratePercent:25},{reverseVideo:true}])for(let start=0;start<40;start+=3)for(let source=0;source<30;source+=4){
  const c=video('c',7,30,source,more),m=mark('m',start,start+6),got=on(m,c),inside=k=>{const f=sourceAt(c,k);return f>=start&&f<start+6;};
  const want=Array.from({length:30},(_,k)=>k).filter(inside);
  assert.deepEqual(got&&Array.from({length:got.to-got.from},(_,i)=>got.from+i),want.length?want:null,JSON.stringify([more,start,source,got]));
}

// One search over ten items; the results carry the exact frame, and three uses of a source stay apart.
const project={fps,tracks:[{id:'v',name:'영상 1'},{id:'t',name:'자막 1',role:'caption'}],assets:[{id:'asset',name:'인터뷰.mp4',type:'video'}],
  clips:[video('one',0,50,0),video('two',100,50,2),video('three',200,25,0,{ratePercent:200}),{...clip('cap',75,25),trackId:'t',kind:'text',text:'안녕하세요 여러분'}],
  markers:[mark('첫 장면',75),mark('재촬영',149,170,{category:'review',note:'초점이 흐림'}),mark('엔딩',250,undefined,{category:'good'})],
  sourceMarkers:{asset:[{...three,name:'눈 깜빡임',category:'review'},{...range,name:'좋은 대사'}],lost:[mark('사라진 원본',1)]},
  projectNotes:[{id:'n1',frame:75,text:'장면 설명\n초점 확인'},{id:'n2',frame:300,text:'음악 교체'}]};
const find=(filter,en=false)=>M.search(project,filter,{en,sourceAt});
assert.equal(find({}).length,3+6+2+1);assert.deepEqual(find({query:'초점'}).map(r=>[r.kind,r.frame]),[['note',75],['marker',149]]);
assert.deepEqual(find({query:'눈'}).map(r=>[r.clipId,r.instance,r.instances,r.frame,r.source]),[['one',1,3,3,3],['two',2,3,101,3],['three',3,3,201,3]]);
assert.deepEqual(find({query:'대사',kinds:['source']}).map(r=>[r.frame,r.end]),[[11,21],[109,119],[205,211]]);
assert.deepEqual(find({category:'review'}).map(r=>[r.kind,r.frame]),[['source',3],['source',101],['marker',149],['source',201]]);
assert.deepEqual(find({category:'general'}).filter(r=>r.kind==='marker').map(r=>r.title),['첫 장면']);
assert.deepEqual([find({query:'여러분 안녕'})[0].frame,find({query:'없는 말'}).length,find({query:'REVIEW'},true).length],[75,0,4]);
assert.deepEqual(find({query:'눈'}),find({query:'눈'.normalize('NFD')}));
// Times written inside a note are found and sought on their own.
const noted={...project,projectNotes:[{id:'n1',frame:75,text:'00:03:00 장면 설명\n00:05:24 초점 확인'}]},links=require('../static/project-notes.js').links;
assert.deepEqual(M.search(noted,{query:'초점',kinds:['note']},{sourceAt,links}).map(r=>[r.title,r.frame]),[['00:03:00 장면 설명',75],['초점 확인',149]]);
const hidden=M.search({...project,clips:[]},{kinds:['source']},{sourceAt});assert.deepEqual(hidden.map(r=>r.frame),[null,null]);

// The edit form: exact time codes, plain text and only known categories are stored.
assert.deepEqual(['00:03:00','1:02:24','00:00:25','00:60:00','x'].map(v=>M.parseTimecode(v,fps)),[75,1574,null,null,null]);
const options={fps,limit:1800*fps,known:['general','review']},form=(patch={})=>M.build({name:' 이름. ',start:10,end:null,category:'general',note:'',ripple:false,...patch},options);
assert.deepEqual(form(),{marker:{name:'이름',time:.4}});
assert.deepEqual(form({end:20,category:'review',note:'첫 줄\r\n둘째\t줄 ',ripple:true}),{marker:{name:'이름',time:.4,end:.8,category:'review',note:'첫 줄\n둘째 줄',ripple:true}});
for(const bad of [{name:' . '},{name:'a:b'},{name:'가'.repeat(81)},{start:-1},{start:null},{start:45001},{end:10},{end:NaN},{note:'가'.repeat(501)},{note:'\u0007'}])assert.equal(form(bad).error.length,2,JSON.stringify(bad));
assert.equal('category' in form({category:'removed'}).marker,false);
assert.equal(M.categories({},true)[1].name,'Review');assert.equal(M.categoryOf(M.categories({}),{category:'removed'}).id,'general');

// The timeline names inserted and removed material inside the edit, so one undo restores clips and markers.
const editor=fs.readFileSync(path.join(root,'static/editor.js'),'utf8');
assert.equal(editor.split("features.emit('ripple'").length-1,3);
console.log('PASS markers: ripple mode, source markers on 2 uses and retimed clips, search, exact seek, edit form');

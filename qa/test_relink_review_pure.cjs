'use strict';
// Bulk relink: 10 sources, 3 missing, 2 of them with the same base name. No wrong file may be linked by itself.
const test=require('node:test'),assert=require('node:assert/strict'),{webcrypto}=require('node:crypto');
const {fileSize,plainName,kindOf,sampleSpans,quickDigest,conflict,match,update,clashes,approvedRows}=require('../static/relink-review.js');
const pattern=Uint8Array.from({length:256},(_,i)=>(i*31+7)&255);
const bytes=n=>{const out=new Uint8Array(n);for(let i=0;i<n;i+=256)out.set(pattern.subarray(0,Math.min(256,n-i)),i);return out;};
const video=(id,name,more={})=>({id,name,type:'video',width:1920,height:1080,duration:4,hasAudio:true,uses:[],...more});
const file=(path,more={})=>({key:path,path,name:path.split('/').pop(),type:'video',size:900,...more});

test('content digests are the same as media_index.py writes',async()=>{
  assert.deepEqual(sampleSpans(3*1024*1024),[[0,3*1024*1024]]);assert.deepEqual(sampleSpans(3500000),[[0,1048576],[1225712,1048576],[2451424,1048576]]);
  // The same two values are checked in qa/test_asset_relink_pure.py.
  assert.equal(await quickDigest(new Blob([bytes(1000)]),webcrypto.subtle),'c24cbbb37a4586faf06c46ef767c22f8a9850365a6a087cfff571933d5a5aebb');
  assert.equal(await quickDigest(new Blob([bytes(3500000)]),webcrypto.subtle),'ad912167e309ac718f88dc681e92f7a23db6985f06da88d8d433ddf9ebc6e975');
});
test('two missing files with one base name are told apart by content; the wrong file is refused with its reason',()=>{
  const missing=[video('a','clip.mp4',{quick:'q-a',size:900}),video('b','clip.mp4',{quick:'q-b',size:900}),{id:'i',name:'logo.png',type:'image',width:64,height:48,duration:5,hasAudio:false,quick:'q-i',size:70,uses:[]}];
  const files=[file('wrong/clip.mp4',{quick:'q-x',size:950,duration:9,width:1920,height:1080,hasAudio:true}),file('two/clip.mp4',{quick:'q-b',duration:4}),file('one/clip.mp4',{quick:'q-a',duration:4}),
    file('renamed.png',{type:'image',quick:'q-i',size:70})];
  for(const order of [files,[...files].reverse()]){
    const rows=match(missing,order,25);
    assert.deepEqual(rows.map(r=>[r.id,r.state,r.choice,r.approved]),[['a','exact','one/clip.mp4',true],['b','exact','two/clip.mp4',true],['i','exact','renamed.png',true]]);
    assert.deepEqual(rows[0].refused.map(j=>[j.file.path,j.conflict]),[['wrong/clip.mp4','length']]);
    assert.ok(rows.every(r=>r.options.every(o=>o.file.path!=='wrong/clip.mp4')));
    assert.equal(clashes(rows).size,0);assert.equal(approvedRows(rows).length,3);
  }
});
test('without recorded content nothing is approved in advance, and equal candidates are ambiguous',()=>{
  const rows=match([video('a','clip.mp4'),video('b','clip.mp4'),video('c','only.mov')],[file('x/clip.mp4',{duration:4}),file('y/clip.mp4',{duration:4}),file('only.mp4',{duration:4,width:1920,height:1080}),file('other.mp4',{duration:4})],25);
  assert.deepEqual(rows.map(r=>[r.state,r.choice,r.approved]),[['ambiguous',null,false],['ambiguous',null,false],['candidate',null,false]]);
  assert.deepEqual(rows[2].options[0].reasons,['stem','length','size']);
  assert.deepEqual(match([video('a','clip.mp4')],[],25)[0].state,'none');
  // A person approves one file for two different sources: that blocks the whole change.
  for(const r of rows.slice(0,2)){r.choice='x/clip.mp4';r.approved=true;}
  assert.deepEqual([...clashes(rows)],['a','b']);
});
test('a second search keeps what a person decided',()=>{
  const sources=[video('a','clip.mp4'),video('b','b.mp4'),video('c','c.mp4')],files=[file('x/clip.mp4',{duration:4}),file('b.mp4',{duration:4})];
  const rows=match(sources,files,25),picked=file('picked by hand.mp4');
  Object.assign(rows[0],{choice:'x/clip.mp4',approved:true});Object.assign(rows[1],{skipped:true});
  Object.assign(rows[2],{choice:picked.key,approved:true,options:[{file:picked,level:'facts',confidence:0,reasons:[],conflict:null}]});
  const next=update(rows,sources,[...files,file('y/clip.mp4',{duration:4})],25);
  assert.deepEqual(next.map(r=>[r.choice,r.approved,!!r.skipped]),[['x/clip.mp4',true,false],[null,false,true],['picked by hand.mp4',true,false]]);
  assert.deepEqual(next[0].options.map(o=>[o.file.path,o.confidence]),[['x/clip.mp4',70],['y/clip.mp4',70],['b.mp4',25]]);assert.equal(next[2].options[0].file,picked);
});
test('a same-named file whose recorded content differs is only a candidate',()=>{
  const [row]=match([video('a','clip.mp4',{quick:'old',size:900})],[file('clip.mp4',{quick:'new',duration:4})],25);
  assert.equal(row.state,'candidate');assert.equal(row.approved,false);assert.ok(row.options[0].reasons.includes('changed'));
});
test('properties that would change a cut refuse the file',()=>{
  const old=video('a','a.mp4');
  assert.equal(conflict(old,{type:'audio'},25),'type');assert.equal(conflict(old,{type:'video',width:1280,height:720},25),'size');
  assert.equal(conflict(old,{type:'video',hasAudio:false},25),'sound');assert.equal(conflict(old,{type:'video',duration:4.03},25),'length');
  assert.equal(conflict(old,{type:'video',duration:4.01},25),null);assert.equal(conflict(old,{type:'video'},25),null,'unknown facts do not refuse');
  assert.equal(conflict({type:'image',width:10,height:10,duration:5},{type:'image',width:10,height:10,duration:9},25),null);
});
test('package window: what each choice contains, what is left out and when it is blocked',()=>{
  const {packageChoice}=require('../static/project-folder.js'),plan={all:{count:10,bytes:900,fits:true},used:{count:3,bytes:200,fits:true},omitted:Array(7).fill({}),limit:{count:32,bytes:1000}};
  assert.deepEqual(packageChoice(plan,'used'),{count:3,bytes:200,left:7,saved:700,blocked:null});assert.deepEqual(packageChoice(plan,'all'),{count:10,bytes:900,left:0,saved:0,blocked:null});
  assert.equal(packageChoice({...plan,all:{count:40,bytes:9,fits:false}},'all').blocked,'limit');assert.equal(packageChoice({...plan,used:{count:0,bytes:0,fits:true}},'used').blocked,'empty');
  assert.deepEqual([255,1048576*2.5].map(fileSize),['0.2 KB','2.5 MB']);
});
test('names compare like the names that were registered',()=>{
  assert.equal(plainName(' 가:b/c.MP4'),'가_b_c.mp4');assert.equal(plainName('가.mp4'.normalize('NFD')),plainName('가.mp4'));
  assert.equal(kindOf('A.MOV'),'video');assert.equal(kindOf('note.txt'),null);
});

// Project profiles: supported formats match the server, damaged storage is ignored, and the effect of a change is counted.
'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),P=require('../static/project-profile.js');
const server=fs.readFileSync(path.join(__dirname,'../server.py'),'utf8');
const sizes=[...server.match(/if frame not in \{(.+?)\}:/)[1].matchAll(/\((\d+),(\d+)\)/g)].map(m=>m[1]+'x'+m[2]);
assert.deepEqual([...P.SIZES].sort(),sizes.sort());
assert.deepEqual([...P.RATES],server.match(/if fps not in \(([\d,]+)\): raise ValueError\('유효하지/)[1].split(',').map(Number));
assert.deepEqual([[1920,1080],[1080,1920],[720,720],[2560,1440]].map(v=>P.ratio(...v)),['16:9','9:16','1:1','16:9']);
const good={name:'방송 25',width:1920,height:1080,fps:25};
assert.deepEqual(P.read(JSON.stringify([good,{...good},{...good,name:'NTSC',fps:29.97},{...good,name:'SD',width:640,height:480},{...good,name:' x '},{...good,name:''},null,3,{...good,name:'세로',width:1080,height:1920,extra:1}])),
  [good,{name:'세로',width:1080,height:1920,fps:25}]);
for(const bad of [null,'','{','{}','3'])assert.deepEqual(P.read(bad),[]);
assert.equal(P.read(JSON.stringify(Array.from({length:40},(_,i)=>({...good,name:'p'+i})))).length,30);
assert.deepEqual([P.title('  a\n\tb '),Array.from(P.title('가'.repeat(60))).length],['a b',40]);
const empty={version:1,clips:[],markers:[],exportRange:{}};
assert.deepEqual(P.impact(empty),{clips:0,keyframes:0,free:true});
assert.deepEqual(P.impact({...empty,clips:[{id:'a',motionKeys:[1,2],transformKeys:{opacity:[1,2],scale:[1]},text:'keys'},{id:'b',effects:[{type:'blur',keyframes:[{at:0},{at:5},{at:9}]}]},{id:'c'}]}),{clips:3,keyframes:8,free:false});
for(const more of [{markers:[{}]},{projectNotes:[{}]},{sourceMarkers:{a:[{}]}},{exportRange:{in:1}},{version:2}])assert.equal(P.impact({...empty,...more}).free,false);
console.log('PASS project profiles: formats equal the server, storage, ratio, impact on clips and keyframes');

// A first source that differs is only reported when clips are in place; opening a project or an unknown source says nothing.
(async()=>{
  const vm=require('node:vm'),on={},said=[],host={generation:1,future:[],project:null,text:ko=>ko,notify:m=>said.push(m),json:async(url,{assetId})=>{asked.push([url,assetId]);if(assetId==='unknown')throw Error('x');return {assetId,profile:{width:1920,height:1080,fps:25}};}};
  let asked=[];
  const element=()=>new Proxy(function(){},{get:(t,k)=>k===Symbol.iterator?undefined:k==='then'?undefined:element(),set:()=>true,apply:()=>element()});
  const features={ui:{...Object.fromEntries(['node','button','field','input','select','actions'].map(k=>[k,element])),dialog:()=>({isOpen:false}),onLanguage(){}},on:(k,f)=>{on[k]=f;},command(){},register:(id,f)=>f(host)};
  vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../static/project-profile.js'),'utf8'),{window:{CutStudioFeatures:features},document:{getElementById:()=>null},localStorage:{getItem:()=>null},console});
  const clip={transformKeys:{opacity:[1,2]}},video=id=>({id,type:'video'}),state=async(generation,assets,more)=>{Object.assign(host,{generation,project:{version:1,width:1920,height:1080,fps:30,clips:[clip],assets,...more}});on.assets();await new Promise(setImmediate);};
  await state(1,[]);await state(1,[video('a')]);
  assert.deepEqual(asked,[['/api/assets/source-profile-suggestion','a']]);assert.equal(said.length,1);assert.match(said[0],/25 fps.*30 fps.*클립 1개와 키프레임 2개/);assert.deepEqual([host.project.fps,host.project.width],[30,1920]);
  said.length=0;asked=[];
  await state(2,[video('a')]);await state(2,[video('a'),video('b')]);await state(3,[]);await state(3,[video('a')],{clips:[]});assert.deepEqual([asked,said],[[],[]]);
  await state(4,[]);await state(4,[video('unknown')]);await state(5,[]);await state(5,[video('a')],{fps:25});assert.equal(asked.length,2);assert.deepEqual(said,[]);
  console.log('PASS first source notice: only with clips in place, nothing changed');
})().catch(e=>{console.error(e);process.exitCode=1;});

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

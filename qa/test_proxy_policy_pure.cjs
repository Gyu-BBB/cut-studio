// Proxy rule: three sources against two thresholds, codecs, length, queue room; size texts of the cache manager.
const assert=require('node:assert/strict');
const {reasons,nextBatch,codecOf}=require('../static/proxy-policy.js'),{bytes,limitRows,total,GIB}=require('../static/cache-manager.js');
const video=(id,width,height,videoCodec,duration=10)=>({id,type:'video',width,height,duration,sourceTechnical:{videoCodec}});
const small=video('s',1280,720,'h264'),phone=video('p',2160,3840,'hevc'),camera=video('c',1920,1080,'prores'),all=[small,phone,camera];
const rule=(side,codecs=[],seconds=0)=>({auto:true,side,codecs,seconds});
const chosen=policy=>all.filter(a=>reasons(a,policy).length).map(a=>a.id).join('');
assert.equal(chosen(rule(1920)),'pc');assert.equal(chosen(rule(2560)),'p');assert.equal(chosen(rule(0)),'');
assert.equal(chosen(rule(0,['prores'])),'c');assert.deepEqual(reasons(phone,rule(2560,['hevc'])),['side','codec']);
assert.deepEqual(reasons(phone,rule(2560,[],11)),[]);assert.deepEqual(reasons({...phone,type:'image'},rule(1280)),[]);
assert.equal(codecOf({}),'unknown');assert.equal(codecOf(video('x',1,1,'av1')),'unknown');
const queue=(extra={})=>({jobs:[],proxies:{},failures:{},capacity:8,...extra}),many=Array.from({length:9},(_,i)=>video('v'+i,3840,2160,'h264'));
assert.equal(nextBatch(many,queue(),rule(1920)).length,6);assert.deepEqual(nextBatch(many,queue({capacity:1}),rule(1920)),['v0']);assert.deepEqual(nextBatch(many,queue({capacity:0}),rule(1920)),[]);
assert.deepEqual(nextBatch(all,queue({jobs:[{assetId:'p'}],failures:{c:null}}),rule(1280)),['s']);
assert.deepEqual(nextBatch(all,queue({proxies:{s:{},p:{},c:{}}}),rule(1280)),[]);
assert.equal(bytes(0),'0 B');assert.equal(bytes(1536),'1.5 KB');assert.equal(bytes(5*GIB),'5 GB');assert.equal(bytes(-1),'0 B');
assert.ok(limitRows(3*GIB).includes(3*GIB));assert.equal(new Set(limitRows(5*GIB)).size,limitRows(null).length);
assert.equal(total([{id:'a',bytes:2},{id:'b',bytes:3}],new Set(['b'])),3);
console.log('PASS proxy policy and cache sizes');

const assert=require('node:assert/strict');
const {SessionRegistry}=require('./qa04_ci_sessions.cjs');
(async()=>{
 const r=new SessionRegistry();let a=0,b=0;
 const first=await r.launch(async()=>r.own(async()=>{a++;}));
 await assert.rejects(r.launch(async()=>{r.own(async()=>{b++;});throw Error('later launch failed');}),/later launch failed/);
 assert.deepEqual([a,b,r.live.size],[1,1,0]);await first();assert.equal(a,1);
 const s=new SessionRegistry();let c=0,d=0;
 s.own(async()=>{c++;throw Error('failure');});s.own(async()=>{d++;});
 await assert.rejects(s.launch(async()=>{throw Error('start failed');}),/cleanup unverified/);
 assert.deepEqual([c,d,s.live.size],[1,1,1]);await assert.rejects(s.drain(),/cleanup unverified/);assert.equal(c,1);
 console.log('QA04 session registry pure controls passed');
})().catch(e=>{console.error(e);process.exitCode=1;});

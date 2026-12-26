'use strict';
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const {create,active,output}=require('../static/render-queue.js');
const id=n=>String(n).padStart(32,'0');
const flush=()=>new Promise(resolve=>setImmediate(resolve));
function deferred(){let resolve,reject;const promise=new Promise((a,b)=>{resolve=a;reject=b;});return {promise,resolve,reject};}
function setup(){
  const posts=[],gets=[],timers=[],events=[];
  const q=create({post:(endpoint,body)=>{const d=deferred();posts.push({endpoint,body,...d});return d.promise;},
    get:endpoint=>{const d=deferred();gets.push({endpoint,...d});return d.promise;},
    wait:ms=>{const d=deferred();timers.push({ms,...d});return d.promise;},change:(job,prev)=>events.push([job?.serial,job?.state,prev])});
  const start=(project={name:'one',clips:[{duration:1}]},details={})=>q.start('/api/render',project,{name:'one',measuring:false,...details});
  return {q,posts,gets,timers,events,start};
}
const done=(name='test.mp4')=>({state:'complete',percent:100,filename:name,url:'/exports/'+encodeURIComponent(name)});
test('two admitted snapshots remain independent through edits and out-of-order finish, third refused',async()=>{
  const {q,posts,gets,timers,start}=setup();
  const p={name:'first',clips:[{duration:1}]};const a=start(p);
  p.name='second';p.clips[0].duration=2;
  assert.equal(start(p),null); // one admission at a time
  assert.equal(JSON.parse(posts[0].body).clips[0].duration,1);
  posts[0].resolve({id:id(1)});await flush();
  const b=start(p);posts[1].resolve({id:id(2)});await flush();
  assert.equal(start(p),null);assert.equal(q.canSubmit(),false);
  p.clips[0].duration=5;assert.equal(JSON.parse(posts[1].body).clips[0].duration,2);
  timers[0].resolve();timers[1].resolve();await flush();
  assert.deepEqual(gets.map(x=>x.endpoint),['/api/render/'+id(1),'/api/render/'+id(2)]);
  gets[1].resolve(done('second.mov'));await flush();
  assert.equal(b.state,'complete');assert.equal(a.state,'queued');assert.equal(q.canSubmit(),true);
  gets[0].resolve(done('first.mp4'));await flush();
  assert.deepEqual(q.jobs.map(j=>j.output.filename),['first.mp4','second.mov']);
  assert.equal(q.jobs.filter(active).length,0);
});
test('lost polling retains token/slot and explicit GET resume; no POST retry',async()=>{
  const {q,posts,gets,timers,start}=setup();const a=start();
  posts[0].resolve({id:id(1)});await flush();timers[0].resolve();await flush();
  gets[0].reject(Error('offline'));await flush();
  assert.equal(a.paused,true);assert.equal(a.state,'queued');assert.equal(a.id,id(1));assert.equal(posts.length,1);
  q.resume(a);await flush();timers[1].resolve();await flush();gets[1].resolve(done());await flush();
  assert.equal(a.state,'complete');assert.equal(posts.length,1);
});
test('cancel is per-job, double invocation suppressed and late GET cannot resurrect terminal',async()=>{
  const {q,posts,gets,timers,start}=setup();const a=start();
  posts[0].resolve({id:id(1)});await flush();timers[0].resolve();await flush();
  const cancel=q.cancel(a);await q.cancel(a);assert.equal(posts.length,2);
  assert.deepEqual(JSON.parse(posts[1].body),{id:id(1)});
  posts[1].resolve({state:'cancelled',percent:17});await cancel;
  gets[0].resolve({state:'rendering',percent:75});await flush();
  assert.equal(a.state,'cancelled');assert.equal(a.output,null);assert.equal(q.canSubmit(),true);
});
test('cancel response lost retains job and never automatically retries POST',async()=>{
  const {q,posts,timers,start}=setup();const a=start();
  posts[0].resolve({id:id(1)});await flush();
  const cancel=q.cancel(a);posts[1].reject(Error('lost'));await cancel;
  timers[0].resolve();await flush();
  assert.equal(a.paused,true);assert.equal(a.state,'queued');assert.equal(q.canCancel(a),true);assert.equal(posts.length,2);
});
test('uncertain admission does not invent a token or silently retry; explicit dismissal only',async()=>{
  const {q,posts,start}=setup();const a=start();posts[0].reject(Error('lost'));await flush();
  assert.equal(a.state,'uncertain');assert.equal(a.id,null);assert.equal(q.canCancel(a),false);assert.equal(posts.length,1);
  const b=start();posts[1].resolve({id:['0'.repeat(32)]});await flush();
  assert.equal(b.state,'uncertain');assert.equal(q.canSubmit(),false);
  assert.equal(q.forgetUncertain(a),true);assert.equal(q.canSubmit(),true);assert.equal(posts.length,2);
  assert.equal(q.forgetUncertain(a),false);
});
test('explicit HTTP rejection frees slot; malformed result and cross-origin filename rejected',async()=>{
  const {q,posts,gets,timers,start}=setup();const a=start();posts[0].reject(Object.assign(Error('capacity'),{httpStatus:400}));await flush();
  assert.equal(a.state,'rejected');assert.equal(q.canSubmit(),true);
  const b=start();posts[1].resolve({id:id(2)});await flush();timers[0].resolve();await flush();
  gets[0].resolve({state:'complete',percent:100,filename:'test.mp4',url:'https://example.test/test.mp4'});await flush();
  assert.equal(b.paused,true);assert.equal(b.output,null);
  for(const bad of ['/exports/%2Ftest.mp4','/exports/test.mp4?x=1','/exports/test.mp4#x','/exports/%ZZ.mp4','//exports/test.mp4'])
    assert.equal(output({url:bad,filename:'test.mp4'}),null);
  assert.deepEqual(output(done('한글 · test.mp4')),{url:'/exports/'+encodeURIComponent('한글 · test.mp4'),filename:'한글 · test.mp4'});
});
test('completed measurement has no file link and terminal history is bounded',async()=>{
  const {q,posts,gets,timers,start}=setup();
  for(let i=1;i<=13;i++){
    const a=start({}, {measuring:true});posts[i-1].resolve({id:id(i)});await flush();
    timers[i-1].resolve();await flush();gets[i-1].resolve({state:'complete',percent:100,programLoudness:{integratedLufs:-14}});await flush();
    assert.equal(a.state,'complete');assert.equal(a.output,null);assert.equal(a.report.integratedLufs,-14);
  }
  assert.equal(q.jobs.length,12);assert.equal(q.jobs[0].serial,2);
});
test('markup and wiring keep nonmodal queue, existing output endpoints and footer',()=>{
  const read=name=>fs.readFileSync(path.join(__dirname,'..',name),'utf8');
  const html=read('static/index.html'),editor=read('static/editor.js'),server=read('server.py');
  assert.match(html,/<aside id="render-queue-panel"[^>]*hidden>/);
  assert.match(html,/aria-controls="render-queue-panel"/);
  assert.match(html,/id="export-cancel"/);assert.match(html,/id="export-link"/);
  assert.ok(html.indexOf('/render-queue.js')<html.indexOf('/editor.js'));
  assert.match(server,/UI_ASSETS = \{'render-queue.js'/);
  assert.match(editor,/renderQueue\.start\(range===true\?'\/api\/render-range':'\/api\/render',payload/);
  assert.doesNotMatch(editor,/overlay\.showModal\(\).*renderId/);
});

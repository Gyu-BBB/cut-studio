'use strict';
// Exact product JS in a VM (not an OS sandbox). Only fixed real loopback API
// calls; one deliberately lost response at the adapter boundary, no retry POST.
const fs=require('node:fs'), vm=require('node:vm'), crypto=require('node:crypto'), assert=require('node:assert/strict'), http=require('node:http');
const raw=fs.readFileSync(0);assert(raw.length>0&&raw.length<=2097152);
const req=JSON.parse(raw.toString('utf8'));
assert.deepEqual(Object.keys(req).sort(),['port','project','source']);
assert(Number.isInteger(req.port)&&req.port>1024&&req.port<=65535&&![8768,18768].includes(req.port));
const source=Buffer.from(req.source,'base64');
assert.equal(crypto.createHash('sha256').update(source).digest('hex'),'c04690c9b80f9edffb86f0f4c313d5e7448e5b8a171ff561ca7531e86c18e1be');
const sandbox=vm.createContext({module:{exports:{}}});vm.runInContext(source.toString('utf8'),sandbox,{timeout:1500});
const {create}=sandbox.module.exports;
const base=req.project;
assert.equal(base.name,'Queue A');assert.equal(base.clips.length,1);assert.equal(base.clips[0].color,'#e03010');
const copy=x=>JSON.parse(JSON.stringify(x));
const a={...copy(base),exportFormat:'pngSequence',exportRange:{in:0,out:1/24}};
const b={...copy(base),name:'Queue B',exportFormat:'pngSequence',exportRange:{in:1,out:25/24}};
b.clips[0].text='B9';b.clips[0].color='#1040e0';b.clips[0].fontSize=72;
const snapshots=[JSON.stringify(a),JSON.stringify(b)];
let posts=0,gets=0,lostGet=false,resumed=false;
const ids=[];
function httpJson(method,route,body){
  return new Promise((resolve,reject)=>{
    const headers={'X-Cut-Studio':'local'};
    if(body!==undefined){headers['Content-Type']='application/json';headers['Content-Length']=Buffer.byteLength(body);}
    const r=http.request({hostname:'127.0.0.1',port:req.port,path:route,method,headers,agent:false,timeout:8000},resp=>{
      let chunks=[],n=0;
      resp.on('data',x=>{n+=x.length;if(n>65536){r.destroy(Error('response cap'));return;}chunks.push(x);});
      resp.on('error',reject);resp.on('end',()=>{try{assert.equal(resp.statusCode,method==='POST'?202:200);assert.match(resp.headers['content-type'],/^application\/json/);resolve(JSON.parse(Buffer.concat(chunks)));}catch(e){reject(e);}});
    });
    r.on('error',reject);r.on('timeout',()=>r.destroy(Error('timeout')));r.end(body);
  });
}
const post=async(route,body)=>{
  assert.equal(route,'/api/render-range');assert(posts<2);assert.equal(body,snapshots[posts++]);
  const response=await httpJson('POST',route,body);
  assert.equal(typeof response.id,'string');assert.match(response.id,/^[0-9a-f]{32}$/);assert(!ids.includes(response.id));ids.push(response.id);
  return response;
};
const get=async route=>{
  assert(ids.some(id=>route==='/api/render/'+id));assert(++gets<=180);
  const result=await httpJson('GET',route);
  assert(['queued','rendering','complete'].includes(result.state));assert(Number.isFinite(result.percent));
  if(route==='/api/render/'+ids[0]&&!lostGet){lostGet=true;throw Error('mock lost response after actual GET');}
  if(route==='/api/render/'+ids[0]&&lostGet)resumed=true;
  return result;
};
const wait=ms=>new Promise(resolve=>setTimeout(resolve,ms));
const q=create({post,get,wait});
const until=async fn=>{const end=Date.now()+18000;while(!fn()){assert(Date.now()<end);await wait(20);}};
(async()=>{
  const current=copy(a);const first=q.start('/api/render-range',current,{name:'Queue A',measuring:false});
  assert(first);Object.assign(current,copy(b));
  await until(()=>first.id!==null);
  const second=q.start('/api/render-range',current,{name:'Queue B',measuring:false});assert(second);
  // Controller retains exactly the original A/B requests despite subsequent edit.
  current.clips[0].color='#ffffff';current.name='Not exported';
  await until(()=>first.paused&&!first.polling);
  assert.equal(first.id,ids[0]);assert(lostGet);assert.equal(posts,2);
  q.resume(first);
  await until(()=>first.state==='complete'&&second.state==='complete');
  assert(resumed);assert.equal(posts,2);assert.equal(q.jobs.length,2);
  const rows=[first,second].map(j=>({id:j.id,percent:j.percent,filename:j.output.filename,url:j.output.url}));
  process.stdout.write(JSON.stringify({rows,posts,gets,lostGet,resumed}));
})().catch(()=>{process.exitCode=1;});

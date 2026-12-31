'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),zlib=require('node:zlib'),vm=require('node:vm');
const gen=require('../static/generated-still.js');
const read=n=>fs.readFileSync(path.join(__dirname,'..',n),'utf8');
function independentCrc(bytes){let c=0xffffffff;for(const x of bytes){c^=x;for(let k=0;k<8;k++)c=c&1?(c>>>1)^0xedb88320:c>>>1;}return(c^0xffffffff)>>>0;}
function inspect(g,expected){
 const b=Buffer.from(g.bytes),{width:w,height:h}=g.plan;assert.ok(b.length<=3*1024*1024&&b.subarray(0,8).equals(Buffer.from([137,80,78,71,13,10,26,10])));
 let at=8;const names=[],chunks={};
 while(at<b.length){const n=b.readUInt32BE(at),type=b.toString('ascii',at+4,at+8),body=b.subarray(at+8,at+8+n);
  assert.equal(independentCrc(b.subarray(at+4,at+8+n)),b.readUInt32BE(at+8+n));names.push(type);chunks[type]=body;at+=12+n;}
 assert.equal(at,b.length);assert.deepEqual(names,['IHDR','sRGB','IDAT','IEND']);
 assert.deepEqual([...chunks.IHDR.subarray(8)],[8,2,0,0,0]);assert.equal(chunks.IHDR.readUInt32BE(),w);assert.equal(chunks.IHDR.readUInt32BE(4),h);
 assert.deepEqual([...chunks.sRGB],[0]);const raw=zlib.inflateSync(chunks.IDAT),stride=1+3*w;assert.equal(raw.length,stride*h);
 const row=Buffer.alloc(stride);for(let x=0;x<w;x++)row.set(expected(x,w),1+x*3);
 for(let y=0;y<h;y++)assert.ok(raw.subarray(y*stride,(y+1)*stride).equals(row),'pixel row');
}
const solid={mode:'solid',dimensions:'640x360',color:'#1234aB'},bars={mode:'bars',dimensions:'1280x720'};
const g=gen.generate(solid);assert.equal(g.plan.name,'solid-640x360.png');assert.equal(g.plan.color,'#1234AB');inspect(g,()=>[18,52,171]);
assert.deepEqual(gen.generate(solid).bytes,g.bytes);
const tampered=gen.generate(solid);tampered.bytes[15]^=1;assert.equal(gen.claim(tampered),null);assert.equal(gen.claim({...g}),null);
const once=gen.generate(solid);assert.deepEqual(gen.claim(once).bytes,once.bytes);assert.equal(gen.claim(once),null);
const palette=[[255,255,255],[255,255,0],[0,255,255],[0,255,0],[255,0,255],[255,0,0],[0,0,255]];
inspect(gen.generate(bars),(x,w)=>palette.find((_,i)=>x<Math.ceil((i+1)*w/7)));inspect(gen.generate({mode:'bars',dimensions:'720x720'}),(x,w)=>palette.find((_,i)=>x<Math.ceil((i+1)*w/7)));
for(const r of [null,{}, {...solid,color:'red'}, {...solid,dimensions:'3840x2160'}, {...bars,color:'#ffffff'}, {...bars,name:'x'}, {...bars,mode:'audio'}])assert.throws(()=>gen.generate(r));
(async()=>{
 const editor=read('static/editor.js'),start=editor.indexOf('  function generatedStillContext('),end=editor.indexOf('  async function upload(',start);
 assert.ok(start>=0&&end>start);assert.ok(read('static/index.html').includes('id="generated-still-open"'));
 let hook,imports=0,mutations=0,assignments=0,mode='success';
 const project={id:'p',version:1,assets:[]},asset={id:'a'.repeat(32),name:g.plan.name,type:'image',width:640,height:360,duration:5,hasAudio:false,url:'/media/'+'a'.repeat(32)};
 const env={project,projectGeneration:1,revision:1,playing:false,drag:null,timelineScrubbing:false,saving:false,exporting:false,sourceSession:null,importing:false,Blob,
  mediaBin:{currentFolder:()=> 'folder',assignImported:(p,f,a)=>{assert.equal(p,project);assert.equal(f,'folder');assignments++;}},
  mutate:f=>{mutations++;f();},window:{CutStudioGeneratedStill:{mount:h=>{hook=h;},claim:gen.claim}},
  api:async(route,body,headers)=>{
   imports++;assert.equal(route,'/api/assets');assert.equal(headers['X-Filename'],g.plan.name);assert.equal(body.type,'image/png');assert.deepEqual(Buffer.from(await body.arrayBuffer()),Buffer.from(g.bytes));
   if(mode==='stale')env.revision++;if(mode==='lost')throw Error('lost');return {asset:mode==='bad'?{...asset,width:1}:asset};
  }};
 vm.runInNewContext(editor.slice(start,end),env,{timeout:1500});assert.ok(hook);
 for(const flag of ['playing','drag','timelineScrubbing','saving','exporting','sourceSession','importing']){const before=env[flag];env[flag]=true;assert.equal(hook.getContext(),null);env[flag]=before;}
 let context=hook.getContext();env.revision++;assert.equal(await hook.create(context,g),'refused');assert.equal(imports,0);
 assert.equal(await hook.create(hook.getContext(),{...g}),'refused');assert.equal(imports,0);
 for(const state of ['stale','lost','bad']){mode=state;const generated=gen.generate(solid);assert.equal(await hook.create(hook.getContext(),generated),state==='stale'?'stale':'uncertain');assert.equal(project.assets.length,0);assert.equal(env.importing,false);}
 mode='success';const generated=gen.generate(solid);assert.equal(await hook.create(hook.getContext(),generated),'attached');assert.equal(await hook.create(hook.getContext(),generated),'refused');assert.deepEqual(project.assets,[asset]);assert.equal(mutations,1);assert.equal(assignments,1);assert.equal(imports,4);
 console.log('KDL_GENERATED_STILL_PURE_PASS');
})().catch(()=>{process.exitCode=1;});

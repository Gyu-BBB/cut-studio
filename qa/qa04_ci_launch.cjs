// Only staged as the historical assertion scripts' launch adapter by hosted proof.
const fs=require('node:fs'),path=require('node:path'),{spawn}=require('node:child_process'),assert=require('node:assert/strict'),net=require('node:net');
const {SessionRegistry}=require('./qa04_ci_sessions.cjs');
const sessions=new SessionRegistry();
const stage=process.env.QA04_FIXED_STAGE,app=process.env.QA04_FIXED_APP;
assert.ok(stage&&app&&path.dirname(app)===stage&&path.basename(app)==='Cut Studio Offline');
assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
assert.equal(process.cwd(),app);assert.ok(fs.existsSync(path.join(app,'OFFLINE_SOURCE_MANIFEST.json')));
const puppeteer=require(process.env.CUT_STUDIO_PUPPETEER);
let counter=0;
const script=path.basename(process.argv[1]);
const ports={ 'benchmark_edit_workflow.cjs':[23160], 'test_offline_transparent_psd_browser.cjs':[23161], 'test_project_package_browser.cjs':[23162,23163] };
assert.ok(Object.hasOwn(ports,script));
function denied(){return new Promise((resolve,reject)=>{
 const start=Date.now(),s=net.createConnection({host:'192.0.2.1',port:80});
 const timer=setTimeout(()=>{s.destroy();reject(Error('no immediate OS denial'));},500);
 s.once('connect',()=>{clearTimeout(timer);s.destroy();reject(Error('unexpected external connection'));});
 s.once('error',e=>{clearTimeout(timer);s.destroy();if(['EPERM','EACCES'].includes(e.code)&&Date.now()-start<500)resolve();else reject(Error('no verified OS denial'));});
});}
function ownedStore(s){
 assert.equal(path.dirname(s),fs.realpathSync('/tmp'));assert.match(path.basename(s),/^cut-studio-parallel-[A-Za-z0-9_]+$/);
 const st=fs.lstatSync(s);assert.ok(st.isDirectory()&&!st.isSymbolicLink()&&st.uid===process.getuid()&&(st.mode&0o777)===0o700);return s;
}
function boundedExit(proc,send){return new Promise((resolve,reject)=>{
 if(proc.exitCode!==null||proc.signalCode!==null){resolve();return;}
 const timer=setTimeout(()=>{reject(Error('owned child exit not verified'));},6000);
 proc.once('exit',()=>{clearTimeout(timer);resolve();});if(send)proc.kill(send);
});}
async function launchOne(){
 await denied();const n=ports[script][counter++];assert.ok(n);
 const home=fs.mkdtempSync(path.join(stage,'browser-home-'));fs.chmodSync(home,0o700);
 const python=process.env.PYTHON,media=path.dirname(process.env.FFMPEG);
 const launchFile=path.join(app,'컷 스튜디오 열기.command');
 const env={...process.env,HOME:home,CFFIXED_USER_HOME:home,PYTHONDONTWRITEBYTECODE:'1',PYTHONPATH:''};
 const server=spawn(launchFile,['--offline-workspace',String(n),python,media],{cwd:app,env,stdio:['ignore','pipe','pipe']});
 let browser,store,logs='',errBytes=0;let external=0;const errors=[];
 const cleanup=sessions.own(async()=>{
   let failure=null;
   if(browser){const child=browser.process();try{let timer;try{await Promise.race([browser.close(),new Promise((_,reject)=>{timer=setTimeout(()=>reject(Error('Chrome close timeout')),6000);})]);}finally{clearTimeout(timer);}if(child)await boundedExit(child,null);}catch(e){failure=e;}}
   try{await boundedExit(server,'SIGINT');}catch(e){failure=failure||e;}
   if(failure)throw failure;
   assert.equal(external,0);assert.ok(errBytes<65536);
   // The isolated CI runner owns these stores; do not recursively delete or
   // inspect anything outside the exact child-owned store. Runner disposal
   // removes them after all owned processes are confirmed exited.
 });
 try{
  const info=await new Promise((resolve,reject)=>{
   const timer=setTimeout(()=>reject(Error('own server startup timeout')),20000);
   server.stderr.on('data',b=>{errBytes+=b.length;if(errBytes>=65536){clearTimeout(timer);reject(Error('own server stderr cap'));}});
   server.stdout.on('data',b=>{
    if(logs.length>32768){clearTimeout(timer);reject(Error('own server stdout cap'));return;}
    logs+=b.toString('utf8');const m=logs.match(/^테스트 워크스페이스: ([^\r\n]+)[\r\n]/m);
    if(m&&!store)try{store=ownedStore(m[1]);}catch(e){clearTimeout(timer);reject(e);return;}
    if(logs.includes(`격리 테스트 준비 완료: http://127.0.0.1:${n}/`)){
     clearTimeout(timer);if(!store||!logs.includes('[확인] ffmpeg: '+path.join(media,'ffmpeg'))||!logs.includes('[확인] ffprobe: '+path.join(media,'ffprobe')))reject(Error('own launcher identity not verified'));else resolve(`http://127.0.0.1:${n}/`);
    }
   });server.once('error',e=>{clearTimeout(timer);reject(e);});server.once('exit',()=>{clearTimeout(timer);reject(Error('own server premature exit'));});
  });
  // Request only after own exclusive bind/known ready signal; never probe an
  // unrelated listener on a port collision.
  const health=await fetch(info+'api/health',{signal:AbortSignal.timeout(3000)}).then(r=>r.json());assert.equal(health.version,fs.readFileSync(path.join(app,'VERSION'),'utf8').trim());
  const projects=await fetch(info+'api/projects',{signal:AbortSignal.timeout(3000)}).then(r=>r.json());assert.deepEqual(projects.projects,[]);
  browser=await puppeteer.launch({executablePath:process.env.CHROME_PATH,headless:true,pipe:true,userDataDir:path.join(home,'profile'),env,handleSIGINT:false,handleSIGTERM:false,handleSIGHUP:false,args:['--disable-background-networking','--disable-component-update','--disable-quic','--force-webrtc-ip-handling-policy=disable_non_proxied_udp','--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1']});
  const child=browser.process();assert.ok(child);
  assert.ok(!child.spawnargs.some(x=>['--no-sandbox','--disable-setuid-sandbox','--disable-seccomp-filter-sandbox'].some(d=>x===d||x.startsWith(d+'='))),'native Chrome sandbox disabled');
  const p=await browser.newPage();await p.setBypassServiceWorker(true);await p.setCacheEnabled(false);await p.setRequestInterception(true);
  const origin=new URL(info).origin;
  p.on('request',r=>{const u=new URL(r.url());if(u.origin===origin||u.protocol==='data:'||u.href==='about:blank')return r.continue();external++;return r.abort('blockedbyclient');});
  p.on('pageerror',()=>errors.push('pageerror'));p.on('dialog',d=>d.accept());await p.setViewport({width:1480,height:920});
  return {page:p,info,cleanup,errors,store,emptyStart:true};
 }catch(e){throw e;}
}
// The exact exchange witness starts two sessions before entering its finally.
// Any later launch failure drains this registry, including earlier sessions.
async function launch(){return sessions.launch(()=>launchOne());}
async function finish(ok){
 try{await sessions.drain();if(ok===true){console.log('QA04_OWNED_SESSIONS_DRAINED');return;}}
 catch(_){console.error('QA04 session cleanup unverified');}
 if(ok!==true)console.error('QA04 witness failed');
 process.exitCode=1;
}
module.exports={launch,finish};

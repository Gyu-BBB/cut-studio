// Test-only process restrictions; deliberately preserve Chrome's native sandbox.
const assert=require('node:assert/strict'), fs=require('node:fs'), path=require('node:path');
const net=require('node:net'), http=require('node:http'), child=require('node:child_process');
const py=process.env.PYTHON||'python3', mac='/usr/bin/sandbox-exec', script=path.join(__dirname,'seatbelt_loopback_child.py');
const app=path.resolve(__dirname,'..');
const scope=process.env.CUT_STUDIO_QA_PARALLEL_SEATBELT==='1';
async function listen(server){
 await new Promise((resolve,reject)=>{
  server.once('error',reject);
  server.listen(0,'127.0.0.1',resolve);
 });
 return server.address().port;
}
async function port(){
 const held=net.createServer(), n=await listen(held);
 await new Promise(resolve=>held.close(resolve));
 assert.ok(n>1024&&n!==8768);
 return n;
}
function freshStore(store){
 const st=fs.lstatSync(store);
 assert.equal(path.dirname(store),fs.realpathSync('/tmp'));
 assert.match(path.basename(store),/^cut-studio-parallel-[A-Za-z0-9_]+$/);
 assert.ok(st.isDirectory()&&!st.isSymbolicLink()&&st.uid===process.getuid());
 assert.equal(st.mode&0o777,0o700);
 return store;
}
async function runParallel(){
 assert.equal(process.platform,'darwin');
 assert.ok(fs.existsSync(mac),'legacy macOS sandbox-exec is unavailable');
 const n=await port();
 let profile=child.execFileSync(py,['-I','-B',script,'--profile'],{encoding:'utf8',timeout:5000});
 const prepared=process.env.CUT_STUDIO_QA_OFFLINE_MEDIA_BIN;
 const alternate=process.env.CUT_STUDIO_QA_RELOCATED_ROOT;
 const executable=process.env.CUT_STUDIO_QA_OFFLINE_PYTHON;
 if(prepared){
  assert.ok(alternate&&path.isAbsolute(alternate)&&executable&&path.isAbsolute(executable)&&path.isAbsolute(prepared));
  // Restrict the exact original Homebrew media dependency, not Python or the
  // operating system. The caller owns this disposable process; no OS changes.
  profile+='\n(deny file-read* process-exec (subpath "/opt/homebrew/Cellar/ffmpeg") (subpath "/opt/homebrew/opt/ffmpeg") (literal "/opt/homebrew/bin/ffmpeg") (literal "/opt/homebrew/bin/ffprobe"))\n';
 }
 const launch=path.join(prepared?alternate:app,'컷 스튜디오 열기.command');
 const home=fs.mkdtempSync(path.join(fs.realpathSync('/tmp'),'cut-studio-offline-home-'));
 const server=child.spawn(mac,['-p',profile,py,'-I','-B',script,launch,String(n),...(prepared?[executable,prepared]:[])],{
  cwd:app,env:{...process.env,HOME:home,PYTHONPATH:'',PYTHONDONTWRITEBYTECODE:'1',
   CUT_STUDIO_QA_LEGACY_FFMPEG_PRESENT:fs.existsSync('/opt/homebrew/Cellar/ffmpeg')?'1':'0'},stdio:['ignore','pipe','pipe']
 });
 let store=null,proof=false,ready=false,logs='';
 server.stderr.pipe(process.stderr);
 const stop=async()=>{
  if(server.exitCode===null&&server.signalCode===null){
   await new Promise(resolve=>{
    const timer=setTimeout(()=>server.kill('SIGKILL'),4000);
    server.once('close',()=>{clearTimeout(timer);resolve();});server.kill('SIGINT');
   });
  }
  if(store)fs.rmSync(freshStore(store),{recursive:true,force:true});
  fs.rmSync(home,{recursive:true,force:true});
 };
 try{
  const info=await new Promise((resolve,reject)=>{
   const timer=setTimeout(()=>reject(Error('Parallel Seatbelt launcher timed out: '+logs)),12000);
   server.stdout.on('data',buffer=>{
    logs+=buffer;
    if(logs.length>24000){clearTimeout(timer);reject(Error('Unexpected launcher output'));return;}
    proof=logs.includes('Seatbelt platform guard: loopback works, reserved non-loopback denied in parent and child');
    const m=logs.match(/^테스트 워크스페이스: ([^\r\n]+)[\r\n]/m);
    if(m&&!store){
     try{store=freshStore(m[1]);}catch(e){clearTimeout(timer);reject(e);return;}
    }
    if(logs.includes(`격리 테스트 준비 완료: http://127.0.0.1:${n}/`)){
     clearTimeout(timer);
     if(!store||!proof)reject(Error('No private store or enforced descendant policy proof'));
     else if(prepared&&(!logs.includes('Seatbelt media guard: legacy Homebrew FFmpeg directory inaccessible')||
           !logs.includes('[확인] ffmpeg: '+path.join(prepared,'ffmpeg'))||
           !logs.includes('[확인] ffprobe: '+path.join(prepared,'ffprobe'))))
          reject(Error('No local prepared media tool proof: '+logs));
     else{ready=true;resolve(`http://127.0.0.1:${n}/`);}
    }
   });
   server.once('error',e=>{clearTimeout(timer);reject(e);});
   server.once('exit',code=>{if(!ready){clearTimeout(timer);reject(Error(`Parallel launcher exited ${code}: ${logs}`));}});
  });
  const [health,projects]=await Promise.all([fetch(new URL('api/health',info),{signal:AbortSignal.timeout(3000)}).then(r=>r.json()),
   fetch(new URL('api/projects',info),{signal:AbortSignal.timeout(3000)}).then(r=>r.json())]);
  assert.equal(health.version,fs.readFileSync(path.join(app,'VERSION'),'utf8').trim());
  assert.deepEqual(projects.projects,[]);
  console.log('Real parallel Finder launcher started with an empty private store under inherited loopback-only IP policy.');
  return {server,store,info,stop};
 }catch(e){await stop();throw e;}
}
async function rejectProxy(info){
 // An explicitly configured proxy cannot accidentally forward: no client
 // fetch/Agent exists in this process. Decline HTTP and HTTPS CONNECT alike.
 const denials=[];
 const denied={http:0,connect:0};
 const note=(kind,url)=>{denied[kind]++;if(denials.length<64)denials.push(url);};
 const proxy=http.createServer((req,res)=>{
  note('http',req.url);
  res.writeHead(403,{'Content-Type':'text/plain','Connection':'close'});
  res.end('Cut Studio QA proxy refused the destination');
 });
 proxy.on('connect',(req,socket)=>{
  socket.on('error',error=>{if(!['ECONNRESET','EPIPE'].includes(error.code))throw error;});
  note('connect',req.url);socket.end('HTTP/1.1 403 Forbidden\r\nConnection: close\r\n\r\n');
 });
 const p=await listen(proxy),local=new URL(info);
 return {denials,denied,args:[`--proxy-server=http://127.0.0.1:${p}`,
   `--proxy-bypass-list=<-loopback>;127.0.0.1:${local.port}`,
   '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1',
   '--disable-quic','--force-webrtc-ip-handling-policy=disable_non_proxied_udp'],
   close:()=>new Promise(resolve=>proxy.close(resolve))};
}
async function verifyChromeProxy(browser,proxy){
 const page=await browser.newPage();
 try{
  const url='http://192.0.2.1/cut-studio-qa-reserved';
  const response=await page.goto(url,{waitUntil:'domcontentloaded',timeout:4000});
  assert.equal(response.status(),403);assert.ok(proxy.denials.includes(url));
 }finally{await page.close();}
}
module.exports={scope,runParallel,rejectProxy,verifyChromeProxy};

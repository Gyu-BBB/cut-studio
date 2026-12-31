"use strict";
const fs=require("node:fs"),vm=require("node:vm"),assert=require("node:assert/strict");
const source=fs.readFileSync(require("node:path").join(__dirname,"../static/editor.js"),"utf8");
const helper=source.slice(source.indexOf("  function migrationCopyReply("),source.indexOf("  const migrationDialog="));
const click=source.slice(source.indexOf("  button('project-migration-copy',async()=>{"),source.indexOf("  async function listProtectedProjects()"));
assert.ok(helper.includes("groupToken")&&click.includes("X-Cut-Group-Permit"));
const tok="a".repeat(64),pid="b".repeat(32),permit="c".repeat(32);
const report={sourceVersion:2,targetVersion:2,revision:"d".repeat(64),canCopy:true,groupMigrationPermit:permit};
const reply={project:{version:2,id:pid,clipGroups:[{id:"g",members:[{clipId:"x"},{clipId:"y"}]}]},groupRevision:tok};
const v1report={sourceVersion:1,targetVersion:1,revision:"e".repeat(64),canCopy:true};
const v1reply={project:{version:1,id:"legacy"}};
const gate=vm.runInNewContext(helper+";migrationCopyReply");
assert.equal(gate(report,reply,()=>true).groupToken,tok);
assert.equal(gate(report,{...reply,groupRevision:"bad"},()=>true),null);
assert.equal(gate(report,{...reply,subclipRevision:tok},()=>true),null);
assert.equal(gate(report,reply,()=>false),null);
assert.equal(gate(report,v1reply,()=>true),null);
assert.equal(gate(v1report,reply,()=>true),null);
assert.equal(gate(v1report,v1reply,()=>true).groupToken,null);
async function run({r=report,value=reply,stale=false,staleRevision=false,closed=false,replaced=false,reject=false}={}){
 let calls=[],loads=[],notes=[],handler,resolve,rejectAPI;
 const status={textContent:""},state={file:{},report:r,busy:false,copyAttempted:false};
 const context={migration:state,migrationCopy:{},migrationDownload:{},migrationClose:{},migrationDialog:{open:true,close(){this.open=false;}},revision:7,projectGeneration:4,
  $:id=>id==="project-migration-status"?status:{close(){}},safeToChange:()=>true,locale:()=>"en-US",groups:{valid:()=>true},
  showMigrationError:()=>{},notify:msg=>notes.push(msg),loadProject:(p,token)=>loads.push([p,token]),
  button:(_,fn)=>handler=fn,api:(path,file,headers)=>{calls.push({path,file,headers});return new Promise((a,b)=>{resolve=a;rejectAPI=b;});}};
 vm.createContext(context);vm.runInContext(helper+";"+click,context);
 const work=handler();assert.equal(calls.length,1);
 if(stale)context.projectGeneration++;
 if(staleRevision)context.revision++;
 if(closed){context.migrationDialog.open=false;context.migration=null;}
 if(replaced){context.migration={busy:true};context.migrationCopy.disabled='new-state';context.migrationClose.disabled='new-state';}
 if(reject)rejectAPI(Error("lost reply"));else resolve(value);
 await work;return {calls,loads,state,status,notes,context,replay:handler};
}
(async()=>{
 let x=await run();assert.equal(x.calls[0].headers["X-Cut-Group-Migration"],"preserve-v2");assert.equal(x.calls[0].headers["X-Cut-Group-Permit"],permit);
 assert.deepEqual(x.loads,[[reply.project,tok]]);await x.replay();assert.equal(x.calls.length,1);
 for(const options of [{value:{...reply,groupRevision:"bad"}},{stale:true},{staleRevision:true},{reject:true}]){
  x=await run(options);assert.equal(x.loads.length,0);assert.match(x.status.textContent,/uncertain.*no automatic retry/i);
  await x.replay();assert.equal(x.calls.length,1);
 }
 for(const options of [{closed:true},{replaced:true}]){
  x=await run(options);assert.equal(x.loads.length,0);assert.equal(x.status.textContent,"");assert.match(x.notes[0],/uncertain.*no automatic retry/i);
  if(options.replaced){assert.equal(x.context.migrationCopy.disabled,"new-state");assert.equal(x.context.migrationClose.disabled,"new-state");}
  await x.replay();assert.equal(x.calls.length,1);
 }
 x=await run({r:v1report,value:v1reply});assert.deepEqual(x.loads,[[v1reply.project,null]]);
 assert.ok(!Object.hasOwn(x.calls[0].headers,"X-Cut-Group-Permit"));assert.ok(!Object.hasOwn(x.calls[0].headers,"X-Cut-Group-Migration"));
 console.log("GROUPED_MIGRATION_REPLY_PURE_MOCK_PASS");
})().catch(e=>{console.error(e);process.exitCode=1;});

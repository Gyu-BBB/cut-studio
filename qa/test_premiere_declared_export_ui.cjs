'use strict';
const assert=require('node:assert/strict'),test=require('node:test'),vm=require('node:vm'),fs=require('node:fs'),crypto=require('node:crypto');
const source=fs.readFileSync(require('node:path').join(__dirname,'../static/premiere-declared-export.js'),'utf8');
const profile='cut-studio-declared-picture-interchange-export-v1',sha='a'.repeat(64),sha2='b'.repeat(64),body=Buffer.alloc(22,1);const hash=crypto.createHash('sha256').update(body).digest('hex');
function fixture(mode){
 const calls=[],downloads=[],questions=[];let project={id:'prior',fps:25,assets:[{id:'A',name:'Local source',type:'video',hasAudio:false,duration:1.92}]};
 let button;const host={},list={append(v){button=v;}};
 const document={querySelector:()=>null,createElement:tag=>({tag,addEventListener(k,f){this[k]=f;},click(){downloads.push(this.download);}})};
 const reply={profile,confirmationDigest:sha,sourceConfirmationDigest:sha2,adobeHostVerified:false,originalAdobeIdentityVerified:false,projectModified:false,trackCount:1,cutCount:1,sourceReceipts:[{mediaObjectOrdinal:1,frameCount:48,byteCount:10,sourceSha256:sha}]};
 const sandbox={window:{addEventListener(){},confirm(q){questions.push(q);return !(mode==='previewCancel'&&questions.length===1||mode==='confirmCancel'&&questions.length===2);}},document,URL:{createObjectURL:()=> 'blob:mock',revokeObjectURL(){}},Blob,crypto:crypto.webcrypto,Uint8Array,atob,setTimeout:f=>f()};
 vm.runInNewContext(source,sandbox);sandbox.window.CutStudioPremiereDeclaredExport.mount({list,host,tr:(ko,en)=>en,notify(){},getProject:()=>project,json:async(route,req)=>{calls.push([route,req]);if(route.endsWith('preview')){if(mode==='stale')project={...project,id:'changed'};return reply;}
 return {...reply,archiveBase64:body.toString('base64'),archiveSha256:mode==='badHash'?'0'.repeat(64):hash,confirmationDigest:mode==='badBinding'?sha2:sha};}});
 return {run:()=>button.click(),calls,downloads,questions};
}
test('explicit source and consent, verified digest download fixed filename',async()=>{const f=fixture();await f.run();assert.equal(f.calls.length,2);assert.equal(f.calls[0][1].mapping[0].originTicks,'0');assert.equal(f.calls[1][1].confirmationDigest,sha);assert.equal(f.calls[1][1].sourceConfirmationDigest,sha2);assert.deepEqual(f.downloads,['cut-studio-declared-interchange.zip']);assert.match(f.questions[0],/Adobe/);});
test('cancelled, changed or mismatched response never downloads',async()=>{for(const mode of ['previewCancel','confirmCancel','stale','badHash','badBinding']){const f=fixture(mode);await f.run();assert.equal(f.downloads.length,0,mode);}});

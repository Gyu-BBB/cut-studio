'use strict';
// Real selected smart-source button callback; no browser/network/media.
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const code=fs.readFileSync(path.join(__dirname,'../static/psd_layers.js'),'utf8');
const a=code.indexOf('    const smartExactLabelOK='),b=code.indexOf("    rgb16Button.addEventListener",a);
assert.ok(a>=0&&b>a);
const project={clips:[{id:'clip',trackId:'track'}],tracks:[{id:'track',name:'Proof smart'}]};
let selected='clip',fetchCalls=[],downloads=[],messages=[],onBlob=()=>{},onResponse=()=>{};
const button={addEventListener:(event,fn)=>{assert.equal(event,'click');button.click=fn;}};
const env={smartExactExport:button,getProject:()=>project,getSelectedClip:()=>selected,
  refresh(){},notify:(...args)=>messages.push(args),en:()=>true,
  fetch:async(route,options)=>{
    fetchCalls.push([route,JSON.parse(options.body)]);
    onResponse();
    return {ok:true,blob:async()=>{onBlob();return {};}}
  },
  URL:{createObjectURL:()=> 'blob:mock',revokeObjectURL(){}},
  document:{createElement:tag=>({click(){downloads.push(this.download);}})},setTimeout:fn=>fn()};
vm.createContext(env);
vm.runInContext('let busy=false;\n'+code.slice(a,b)+'\nthis.labelOK=smartExactLabelOK;',env);
(async()=>{
  for(const label of ['Subject: 01','.Background','...','Bad / label','bad\\label',' leading','trailing ','x'.repeat(66),'bad\nname','bad\u00a0space']){
    project.tracks[0].name=label;
    await button.click();
    assert.equal(fetchCalls.length,0);assert.equal(downloads.length,0);
    assert.equal(messages.at(-1)[1],true);
  }
  project.tracks[0].name='Proof smart';
  onResponse=()=>{selected='another';};
  await button.click();
  assert.equal(fetchCalls.length,1);assert.equal(downloads.length,0);
  selected='clip';onResponse=()=>{};onBlob=()=>{project.tracks[0].name='Changed after headers';};
  await button.click();
  assert.equal(fetchCalls.length,2);assert.equal(downloads.length,0);
  project.tracks[0].name='한글 Smart';onBlob=()=>{};
  assert.equal(env.labelOK(project.tracks[0].name),true);
  await button.click();
  assert.equal(fetchCalls.length,3);assert.deepEqual(fetchCalls.at(-1),['/api/psd/export-smart-exact',{project,clipId:'clip'}]);
  assert.deepEqual(downloads,['cut-studio-embedded-smart-source.psd']);
  console.log('Smart source export: invalid draft label refused before fetch, stale selection/project refused after response, valid label preserved.');
})().catch(e=>{console.error(e);process.exitCode=1;});

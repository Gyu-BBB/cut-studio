'use strict';
// Existing ordinary PSD and PSB routes still use their original confirmation
// scopes after adding PSB ordinary-exact. Mocked DOM/transport only.
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),path=require('node:path'),test=require('node:test');
const code=fs.readFileSync(path.join(__dirname,'../static/psd-report.js'),'utf8'),sha='a'.repeat(64);
function fixture(mode,format,issue){
  const calls=[];
  class N{constructor(tag){this.tag=tag;this.children=[];this.style={};this.events={};}
    append(...values){this.children.push(...values);}setAttribute(){}addEventListener(k,f){this.events[k]=f;}
    remove(){}close(v){this.returnValue=v;this.events.close?.();}
    showModal(){const c=this.children.find(x=>x.className==='psd-report-actions');c.children.at(-1).events.click();}}
  const env={window:{},document:{documentElement:{lang:'en'},createElement:t=>new N(t),body:new N('body')},
    fetch:async(url,{headers})=>{calls.push({url,headers});
      if(calls.length===1)return {ok:false,status:409,json:async()=>({digest:sha,report:{
        format,mode:'RGB',depth:8,width:1280,height:720,layerCount:3,iccProfile:{state:'srgb'},issues:[{code:issue,level:'notice'}]}})};
      return {ok:true,status:201,json:async()=>({mode,layers:[{visible:true},{visible:true},{visible:true}]})};
    }};
  vm.runInNewContext(code,env,{timeout:1000});
  return {calls,run:()=>env.window.CutStudioPSDReport.request({name:'synthetic.'+format.toLowerCase()},mode,3,()=>true,{width:1280,height:720})};
}
test('legacy ordinary PSD, nested PSB and sparse PSB preserve route and digest choices',async()=>{
  for(const [mode,format,issue,endpoint,digestHeader] of [
    ['ordinary-exact','PSD','ordinary_exact_ready','/api/psd/ordinary-exact','X-PSD-Ordinary-Exact-Digest'],
    ['psb-nested-folders','PSB','nested_folder_ready','/api/psb/nested-folders','X-PSB-Nested-Folder-Digest'],
    ['psb-layers','PSB','psb_layers','/api/psb/editable-layers',null],
  ]){
    const f=fixture(mode,format,issue);const result=await f.run();assert.equal(result.mode,mode);
    assert.equal(f.calls.length,2);for(const call of f.calls){
      assert.equal(call.url,endpoint);assert.equal(call.headers['X-PSB-Ordinary-Exact-Digest'],undefined);
    }
    assert.equal(f.calls[0].headers['X-PSD-Confirm-Loss'],undefined);
    assert.equal(f.calls[1].headers['X-PSD-Confirm-Loss'],'1');
    if(digestHeader)assert.equal(f.calls[1].headers[digestHeader],sha);
  }
});

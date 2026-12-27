'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const code=fs.readFileSync(require('node:path').join(__dirname,'../static/psd-report.js'),'utf8');
const title={text:'HIT',fontFamily:'Arial',fontSize:50,color:'#ff3300',textAlign:'left',x:.25,y:284/720};
const sha='a'.repeat(64);
function sandbox({action='apply',preview=title,returned=title,stale=false}={}){
  const calls=[],buttons=[];
  class N{
    constructor(tag){this.tag=tag;this.children=[];this.style={};this.events={};}
    append(...x){this.children.push(...x);}
    setAttribute(){}
    addEventListener(name,fn){this.events[name]=fn;}
    remove(){}
    close(value){this.returnValue=value;this.events.close?.();}
    showModal(){
      const controls=this.children.find(x=>x.className==='psd-report-actions');
      buttons.push(controls.children.length);
      const button=action==='apply'?controls.children[controls.children.length-1]:controls.children[0];
      button.events.click();
    }
  }
  const context={window:{},document:{documentElement:{lang:'en'},createElement:tag=>new N(tag),body:new N('body')},
    fetch:async(url,options)=>{
      calls.push({url,headers:options.headers});
      if(calls.length===1)return {ok:false,json:async()=>({digest:sha,report:{mode:'RGB',depth:8,width:1280,height:720,layerCount:1,
        styledTitleCandidate:preview,titlePreview:'YWJj',issues:[{code:'styled_title_ready',level:'notice'}]}})};
      return {ok:true,json:async()=>({mode:'styled-title-copy',layers:[{nativeStyledTitle:returned}]})};
    }};
  vm.runInNewContext(code,context,{timeout:1000});
  const api=context.window.CutStudioPSDReport;
  return {api,calls,buttons,request:()=>api.request({name:'known.psd'},'styled-title-copy',2,()=>!stale,{width:1280,height:720})};
}
(async()=>{
  let s=sandbox();assert.equal(s.api.validStyledTitle(title),true);
  for(const v of [{...title,color:['#ff3300']},{...title,fontFamily:'Arial-BoldMT'},{...title,x:Infinity},{...title,fontSize:50.5},
    {...title,text:'HIT\n'}, {...title,textAlign:'justify'},{...title,warp:true}])assert.equal(s.api.validStyledTitle(v),false);
  let result=await s.request();assert.equal(result.mode,'styled-title-copy');assert.equal(s.calls.length,2);
  assert.equal(s.calls[0].url,'/api/psd/styled-title-copy');assert.equal(s.calls[0].headers['X-PSD-Confirm-Loss'],undefined);
  assert.equal(s.calls[1].headers['X-PSD-Confirm-Loss'],'1');assert.equal(s.calls[1].headers['X-PSD-Styled-Title-Digest'],sha);
  for(const align of ['center','right']){
    const aligned={...title,textAlign:align};s=sandbox({preview:aligned,returned:aligned});
    assert.equal(s.api.validStyledTitle(aligned),true);assert.equal((await s.request()).mode,'styled-title-copy');
    s=sandbox({preview:aligned,returned:title});await assert.rejects(s.request(),/Invalid styled title conversion/);
  }
  s=sandbox({action:'cancel'});assert.equal(await s.request(),null);assert.equal(s.calls.length,1);
  s=sandbox({stale:true});assert.equal((await s.request()).mode,'changed');assert.equal(s.calls.length,1);
  s=sandbox({preview:{...title,warp:true}});assert.equal(await s.request(),null);assert.equal(s.buttons[0],1);assert.equal(s.calls.length,1);
  s=sandbox({returned:{...title,fontSize:51}});await assert.rejects(s.request(),/Invalid styled title conversion/);
  assert.equal(s.calls.length,2);
  process.stdout.write('Styled PSD report: exact opt-in, digest, cancel, stale, malformed preview and altered apply response passed.\n');
})().catch(e=>{console.error(e);process.exitCode=1;});

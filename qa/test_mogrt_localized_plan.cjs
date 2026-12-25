'use strict';
const test=require('node:test'),assert=require('node:assert/strict');
const {localizedText,localizedControls,sequencePlan}=require('../static/mogrt-inspect.js');
const a={type:6,kind:'text',value:'English',defaultLocale:'en_US',localizations:[
  {locale:'ko_KR',text:'한글\r\n제목'},{locale:'en_US',text:'English'},{locale:'ja_JP',text:'日本語'}]};
const b={type:6,kind:'text',value:'Bonjour',defaultLocale:'fr_FR',localizations:[
  {locale:'fr_FR',text:'Bonjour'},{locale:'ko_KR',text:'둘째'},{locale:'long',text:'x'.repeat(241)}]};
const color={type:4,kind:'declared-color',rgba:[.9,.5,.2,1],swatch:'#e68033'};
const controls=[a,{type:10,kind:'unsupported'},b,color];
function args(c){return {context:{id:'p',revision:1,at:2,fps:30},revision:1,at:2,font:'Apple SD Gothic Neo',
  project:{id:'p',fps:30,height:720,tracks:[{id:'v',type:'visual',muted:false}],clips:[]},controls:c,indices:[2,0],colorIndex:3};}
test('exact selected locale and no implicit fallback; sequence uses selected literal only',()=>{
  assert.equal(localizedText(a,'ko_KR'),'한글\n제목');
  assert.equal(localizedText(a,'ja_JP'),'日本語');
  assert.equal(localizedText(a,'en_US'),'English');
  for(const key of [null,'','ko','ko-kr','KO_KR','fr_FR','unknown'])assert.equal(localizedText(a,key),null);
  assert.equal(localizedText(b,'long'),null);
  const before=structuredClone(controls), selected=new Map([[0,'ko_KR'],[2,'fr_FR']]);
  const c=localizedControls(controls,selected);
  assert.deepEqual(sequencePlan(args(c)),{trackId:'v',rows:[
    {text:'한글\n제목',color:'#e68033',fontFamily:'Apple SD Gothic Neo',fontSize:72,start:2,duration:3},
    {text:'Bonjour',color:'#e68033',fontFamily:'Apple SD Gothic Neo',fontSize:72,start:5,duration:3}]});
  assert.deepEqual(controls,before);
  assert.equal(sequencePlan(args(localizedControls(controls,new Map([[0,'ko_KR']])))),null);
  assert.equal(sequencePlan(args(localizedControls(controls,new Map([[0,'ko_KR'],[2,'en_US']])))),null);
});
test('ambiguous metadata and unsupported controls fail closed',()=>{
  for(const patch of [{type:10},{kind:'unsupported'},{defaultLocale:'ko_KR'},{defaultLocale:'none'},
    {localizations:[...a.localizations,a.localizations[0]]},{localizations:[]},
    {localizations:[...a.localizations,{locale:'ko\n',text:'wrong'}]},
    {localizations:[{locale:'en_US',text:'English'},{locale:'ko_KR',text:'bad\uD800'}]},
    {localizations:[{locale:'en_US',text:'English'},{locale:'ko_KR',text:'bad\u202e'}]}]){
    assert.equal(localizedText({...a,...patch},'ko_KR'),null);
  }
  assert.equal(localizedControls(controls,new Map([[1,'ko_KR']])),null);
  assert.equal(localizedControls(controls,new Map([[3,'ko_KR']])),null);
  assert.equal(localizedControls(controls,new Map([[99,'ko_KR']])),null);
  assert.equal(localizedControls(controls,new Map([[0,0]])),null);
});

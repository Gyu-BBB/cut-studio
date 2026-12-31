// Untranslated visible text of index.html, server message templates, IME safety, spoken status.
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path');
const file=name=>path.join(__dirname,'..','static',name);
const locale=require(file('locale.js')),keys=require(file('keyboard-shortcuts.js')),status=require(file('a11y-status.js'));
const hangul=/[\u3131-\u318e\uac00-\ud7a3]/;

function visibleText(html){
  const body=html.slice(html.indexOf('<body')),rows=[],open=[],single=new Set(['input','br','hr','img','path','rect','circle','use']);
  const decode=s=>s.replace(/&lt;/g,'<').replace(/&gt;/g,'>').replace(/&quot;/g,'"').replace(/&amp;/g,'&');
  const token=/<!--[\s\S]*?-->|<(\/)?([a-zA-Z][\w-]*)((?:"[^"]*"|'[^']*'|[^"'>])*)>|([^<]+)/g;
  for(let m;(m=token.exec(body));){
    if(m[4]!=null){
      const text=decode(m[4]).trim();
      if(text&&!open.some(t=>['script','style'].includes(t.tag)||t.id==='ui-language'))rows.push(text);
    }else if(m[2]){
      const tag=m[2].toLowerCase();
      if(m[1]){const at=open.map(t=>t.tag).lastIndexOf(tag);if(at>=0)open.length=at;continue;}
      const attr=name=>new RegExp('\\s'+name+'="([^"]*)"').exec(m[3])?.[1];
      for(const name of ['title','aria-label','placeholder','alt'])if(attr(name))rows.push(decode(attr(name)));
      if(!single.has(tag)&&!m[3].endsWith('/'))open.push({tag,id:attr('id')});
    }
  }
  return [...new Set(rows)];
}
const texts=visibleText(fs.readFileSync(file('index.html'),'utf8'));
assert.ok(texts.length>400,'the page was read');
const missing=texts.filter(t=>hangul.test(t)&&!locale.hasTranslation(t));
assert.deepEqual(missing,[],'Korean text of index.html without an English translation');
const mixed=texts.filter(t=>hangul.test(t)&&hangul.test(locale.translate('en',t)));
assert.deepEqual(mixed,[],'English text that still contains Korean');
// Product names, units and formats stay as they are in both languages.
const latin=texts.filter(t=>!hangul.test(t)&&/[a-z]{4,}/.test(t)&&!/\b(fps|kbps|dBTP|LUFS|English|Space|Alpha|ProRes)\b/.test(t));
assert.deepEqual(latin,[],'text of index.html that is only English');

assert.equal(locale.translate('en','EDL 12행이 너무 길어요.'),'EDL line 12 is too long.');
assert.equal(locale.translate('en','EDL 3행: 릴 이름에 맞는 소스가 여러 개예요.'),'EDL line 3: several sources match the reel name.');
assert.equal(locale.translate('en','내 여행 영상 10초'),'내 여행 영상 10초','names of the owner stay unchanged');
assert.equal(locale.translate('ko','EDL 12행이 너무 길어요.'),'EDL 12행이 너무 길어요.');
assert.match(locale.translate('ko','Failed to fetch'),hangul);
for(const text of ['Failed to fetch','Load failed','Project changed','No untouched local archive','migration copy reply refused']){
  assert.match(locale.translate('ko',text),hangul);assert.doesNotMatch(locale.translate('en',text),hangul,text);
}

const event=(key,code,more={})=>({key,code,metaKey:false,ctrlKey:false,shiftKey:false,altKey:false,keyCode:0,...more});
const free={textEntry:false,dialogOpen:false,selected:true};
assert.equal(keys.route(keys.defaults,event('ㅏ','KeyK'),free).action,'stop','a Korean input source keeps the shortcuts');
assert.equal(keys.route(keys.defaults,event('ㄴ','KeyS',{metaKey:true}),free).action,'save');
assert.equal(keys.route(keys.defaults,event('k','KeyT'),free).action,'stop','another Latin layout keeps its own letters');
for(let i=0;i<20;i++){
  const composing=event('ㅇ','KeyD',i%2?{isComposing:true}:{keyCode:229});
  assert.equal(keys.route(keys.defaults,composing,free).invoke,false);
  assert.ok(keys.composing(composing));
  assert.equal(keys.route(keys.defaults,event('ㅇ','KeyD'),{...free,textEntry:true}).invoke,false);
}
assert.ok(!keys.composing(event('Enter','Enter')));
assert.deepEqual(keys.unused(['Shift+M','Alt+Shift+I'],[{keys:['Shift+Alt+I']},{keys:[]}]),['Shift+M']);

let at=null,visits=[];
for(let i=0;i<30;i++){at=status.nextRegion(at,1);visits.push(at);}
assert.deepEqual(visits.slice(0,6),[...status.CYCLE]);
assert.equal(new Set(visits).size,6);
for(let i=0;i<29;i++)at=status.nextRegion(at,-1);
assert.equal(at,visits[0]);
assert.equal(status.nextRegion(null,-1),'effects');

const track=(more={})=>({id:'v1',name:'영상 1',...more}),clip=(id,start=0,duration=1)=>({id,trackId:'v1',start,duration});
const before={tracks:[track()],clips:[clip('a')]};
const say=after=>status.describeEdit(before,{...before,...after})[1];
assert.equal(say({tracks:[track({locked:true})]}),'Track 영상 1 locked');
assert.equal(say({clips:[clip('a'),clip('b',1)]}),'Clips added: 1');
assert.equal(say({clips:[clip('a',2)]}),'Clips moved: 1');
assert.equal(say({clips:[clip('a',0,2)]}),'Clips trimmed: 1');
assert.equal(say({clips:[]}),'Clips deleted: 1');
assert.equal(say({}),'Edit applied');
const one={at:1},two={at:2};
let seen=status.historyMark([],[]);
assert.equal(status.historyStep(seen,[one],[]),'edit');
seen=status.historyMark([one],[]);
assert.equal(status.historyStep(seen,[one],[]),null);
assert.equal(status.historyStep(seen,[],[{at:1}]),'undo');
seen=status.historyMark([],[{at:1}]);
assert.equal(status.historyStep(seen,[{at:1}],[]),'redo');
assert.equal(status.historyStep(seen,[two],[]),'edit','an edit after an undo is not a redo');
assert.equal(status.historyStep(status.historyMark([one,two],[]),[],[]),null,'another project');

let quarter=0,spoken=0;
for(let p=0;p<=100;p++){const step=status.jobStep('렌더링 '+p+'%',quarter);quarter=step.quarter;spoken+=step.say;}
assert.equal(spoken,4,'progress is spoken four times');
assert.ok(status.jobStep('MP4 내보내기를 완료했어요.',4).say);
assert.equal(status.compose({edit:'편집',status:'클립을 이동했어요.',selection:'선택: a'}),'클립을 이동했어요. 선택: a');
assert.equal(status.compose({status:'실행 취소했어요.',undo:'실행 취소: 분할'}),'실행 취소: 분할');

const hints=require(file('context-hints.js'));
const basic={split:{keys:'D',ko:'분할',en:'split'},remove:{keys:'Delete',ko:'삭제',en:'delete'},play:{keys:'Space',ko:'재생',en:'play'}};
const command=(id,group,more={})=>({id,group,ko:id,en:id,keywords:'',keys:['X'],hidden:false,...more});
const commands=[command('zoom','view'),command('ripple','edit'),command('key','effects',{keywords:'keyframe'}),command('mute','audio')];
const shown=state=>hints.hintsFor(hints.situation(state),{basic,commands}).map(r=>r.keys+':'+(r.command??r.en));
assert.deepEqual(shown({selected:1}),['D:split','Delete:delete','Space:play','X:ripple']);
assert.deepEqual(shown({selected:0}),['Space:play','X:zoom']);
assert.deepEqual(shown({selected:1,trimming:true}),['Shift:skip snapping']);
assert.deepEqual(shown({selected:1,keyframes:true}),['Space:play','X:key']);
assert.ok(!shown({selected:1,dialogOpen:true}).some(s=>/split|delete/.test(s)));
assert.deepEqual(shown({selected:1,textEntry:true}),['Tab:next item']);
assert.deepEqual(hints.hintsFor('typing',{basic,commands,timeEntry:true}).map(r=>r.keys),['Enter','Esc','↑ ↓']);
console.log('PASS language, shortcuts, spoken status and hints');

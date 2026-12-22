(() => {
  'use strict';
  const words={
    ko:{title:'AAF 구조 검사',note:'읽기 전용입니다. 파일은 현재 컴퓨터에서만 검사합니다. 원본 미디어의 위치는 열거나 표시하지 않고, 프로젝트에 가져오지 않아요.',
      label:'검사할 AAF',close:'닫기',checking:'AAF 구조를 확인하고 있어요…',
      parser:'별도의 로컬 AAF 검사기가 설정되지 않았어요. 자동 설치하지 않습니다.',
      limit:'4 MiB 또는 검사 작업 한도를 초과했어요. 잠시 후 다시 시도하거나 작은 AAF를 사용하세요.',
      format:'지원하는 AAF 컨테이너를 찾지 못했어요.',structure:'AAF 구조를 안전하게 읽지 못했어요.',
      composition:'컴포지션이 하나인 AAF만 검사할 수 있어요.',done:'읽기 전용 · 컴포지션 1개',track:'트랙',
      picture:'영상',sound:'오디오',timecode:'타임코드',other:'기타',
      info:'편집률 · 원점 · 길이',unsupported:'이 트랙의 효과, 전환 또는 구조는 컷으로 해석하지 않았어요.',
      cuts:'컷 (트랙 내부 오프셋 · 길이 → 소스 시작 · 슬롯 · 편집률)',
      reference:'위치 정보 있음',absent:'위치 정보 없음',unknown:'확인 못함',df:'드롭 프레임',ndf:'논드롭',
    },
    en:{title:'Inspect AAF structure',note:'Read only, on this computer. Media locations are neither opened nor displayed. Nothing is imported into the project.',
      label:'AAF to inspect',close:'Close',checking:'Checking AAF structure…',
      parser:'An isolated local AAF parser has not been configured. Nothing is installed automatically.',
      limit:'The 4 MiB or analysis limit was reached. Retry later or use a smaller AAF.',
      format:'No supported AAF container was found.',structure:'The AAF structure could not be read safely.',
      composition:'Only AAF files with one composition can be inspected.',done:'Read only · one composition',track:'Track',
      picture:'Video',sound:'Audio',timecode:'Timecode',other:'Other',
      info:'Edit rate · origin · length',unsupported:'Effects, transitions, or structures in this track were not interpreted as cuts.',
      cuts:'Cuts (track-relative offset · length → source start · slot · edit rate)',
      reference:'Locator present',absent:'No locator',unknown:'Unknown',df:'Drop-frame',ndf:'Non-drop',
    },
  };
  const $=id=>document.getElementById('aaf-inspect-'+id);
  const language=()=>words[document.documentElement.lang==='en'?'en':'ko'];
  const node=(tag,text)=>{const e=document.createElement(tag);e.textContent=text;return e;};
  let version=0,report=null,message=null;
  function render(){
    const w=language();
    $('heading').textContent=$('open').textContent=w.title;
    $('note').textContent=w.note;$('label').textContent=w.label;$('close').setAttribute('aria-label',w.close);
    $('status').textContent=message?w[message]||w.structure:'';
    const root=$('tracks');root.replaceChildren();
    if(!report)return;
    const rational=r=>r?r.join('/'):'?';
    for(const track of report.tracks){
      const section=node('section','');
      section.append(node('h3',w.track+' '+track.id+' · '+w[track.kind]),
        node('p',w.info+': '+rational(track.editRate)+' · '+(track.origin??'?')+' · '+(track.length??'?')));
      if(track.status==='unsupported')section.append(node('p',w.unsupported));
      else if(track.status==='timecode'){
        const {start,nominalFps,drop}=track.timecode;
        section.append(node('p',w.timecode+': '+start+' @ '+nominalFps+' · '+(drop?w.df:w.ndf)));
      }else{
        section.append(node('p',w.cuts));
        const list=node('ul','');
        for(const {offset,length,source} of track.cuts){
          list.append(node('li',offset+' · '+length+' → '+source.start+' · '+source.slotId+' · '+rational(source.editRate)+
            ' | '+source.mobId+' | '+(source.locatorPresent===true?w.reference:source.locatorPresent===false?w.absent:w.unknown)));
        }
        section.append(list);
      }
      root.append(section);
    }
  }
  function reset(){
    version++;report=null;message=null;$('file').value='';render();
  }
  $('open').addEventListener('click',()=>{reset();$('dialog').showModal();});
  $('close').addEventListener('click',()=>$('dialog').close());
  $('dialog').addEventListener('close',reset);
  $('file').addEventListener('change',async()=>{
    const f=$('file').files?.[0];reset();if(!f)return;
    const current=version;
    if(f.size>4*1024**2){message='limit';render();return;}
    message='checking';render();
    try{
      const response=await fetch('/api/exchange/aaf/inspect',{method:'POST',cache:'no-store',headers:{
        'X-Cut-Studio':'local','Content-Type':'application/octet-stream',
      },body:f});
      const result=await response.json();
      if(current!==version)return;
      if(response.ok&&result.mode==='inspect-only'){report=result;message='done';}
      else message=result.reason||'structure';
    }catch{if(current===version)message='structure';}
    if(current===version)render();
  });
  window.addEventListener('cutstudio:language',render);
  render();
})();

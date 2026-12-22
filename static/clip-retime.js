/* Positive constant speed and a silent single-frame hold, without ripple. */
(() => {
  'use strict';
  const rates=[50,75,100,125,150,200];
  const active=c=>!!c&&(c.ratePercent!=null&&c.ratePercent!==100||c.freezeAt!=null);
  const rate=c=>(c.ratePercent??100)/100;
  const frame=(n,fps)=>Math.floor(n*fps+.5+1e-8);
  const time=(c,t)=>c.freezeAt??(c.sourceIn+Math.max(0,t-c.start)*rate(c));
  const sourceFrames=(length,percent)=>Math.ceil(length*percent/100);
  const ko={name:'속도 · 정지 프레임',selection:'타임라인에서 영상 또는 오디오를 선택하세요.',locked:'잠긴 트랙은 변경할 수 없어요.',
    linked:'분리되거나 링크된 영상·오디오는 지원하지 않아요.',available:'이 속도로 재생할 원본 프레임이 부족해요.',
    freezePosition:'정지할 프레임에 재생 헤드를 놓으세요.',mask:'기존 마스크 추적을 지운 뒤 적용하세요.',close:'닫기',
    position:'재생 위치의 프레임 고정 (무음)',fixed:'타임라인 시작점과 길이는 유지돼요. 속도를 바꾸면 같은 길이에 쓰는 원본 구간이 달라져요.',
    setting:'설정', apply:'적용',changed:'클립 속도 또는 정지 프레임을 적용했어요.',
    reset:'1× 보통 재생', unchanged:'이미 이 설정이 적용되어 있어요.',
    restricted:'속도·정지 프레임을 1×로 되돌린 뒤 이 편집을 적용하세요.'};
  const en={name:'Speed · Freeze Frame',selection:'Select a video or audio clip on the timeline.',locked:'A locked track cannot be changed.',
    linked:'Linked or detached audio/video is not supported.',available:'There are not enough source frames at this speed.',
    freezePosition:'Put the playhead on the frame to freeze.',mask:'Clear the tracked mask before applying.',close:'Close',
    position:'Freeze frame at playhead (silent)',fixed:'Timeline start and duration stay fixed. Changing speed changes how much of the source is used.',
    setting:'Setting',apply:'Apply',changed:'Applied clip speed or freeze frame.',reset:'1× Normal playback',unchanged:'This setting is already applied.',
    restricted:'Set the clip back to 1× before using this edit.'};
  const words=()=>document.documentElement.lang==='en'?en:ko;
  function plan(c,a,locked,fps,playhead,mode){
    const error=key=>({error:key});
    if(!c||!a||!['audio','video'].includes(c.kind))return error('selection');
    if(locked)return error('locked');
    if(c.avPeerId||c.audioDetached||c.audioFromVideo)return error('linked');
    if(mode!=='100'&&(c.maskKeys?.length||c.maskFrameEdits?.length||c.stabilization))return error('mask');
    const src=frame(c.sourceIn,fps), len=frame(c.duration,fps), limit=Math.floor(a.duration*fps+1e-6);
    if(mode==='freeze'){
      const delta=frame(playhead,fps)-frame(c.start,fps);
      if(c.kind!=='video'||delta<0||delta>=len)return error('freezePosition');
      const hold=c.freezeAt==null?src+Math.floor(delta*(c.ratePercent??100)/100):frame(c.freezeAt,fps);
      if(hold<0||hold>=limit||src+len>limit)return error('available');
      const freezeAt=hold/fps;
      if(c.freezeAt===freezeAt)return error('unchanged');
      return {freezeAt,hold};
    }
    const percent=Number(mode);
    if(!rates.includes(percent)||src+sourceFrames(len,percent)>limit)return error('available');
    if(c.freezeAt==null&&(c.ratePercent??100)===percent)return error('unchanged');
    return {percent,source:[src,src+sourceFrames(len,percent)]};
  }
  function mount({get,stop,apply,notify}){
    const launch=document.getElementById('clip-retime');
    if(!launch)return;
    function node(tag,parent,id){const el=document.createElement(tag);if(id)el.id=id; parent?.append(el);return el;}
    const dialog=node('dialog',document.body,'clip-retime-dialog');dialog.setAttribute('aria-labelledby','clip-retime-title');
    const head=node('header',dialog);head.className='modal-head';
    const heading=node('h2',head,'clip-retime-title'),close=node('button',head,'clip-retime-close');close.type='button';close.textContent='×';
    const form=node('form',dialog),target=node('p',form),note=node('p',form);
    const row=node('div',form);row.className='precision-edit-row';
    const wrap=node('label',row),name=node('span',wrap),select=node('select',wrap,'clip-retime-mode');
    const options=rates.map(r=>{const o=node('option',select);o.value=String(r);o.textContent=(r/100)+'×';return o;});
    const freeze=node('option',select);freeze.value='freeze';
    const result=node('p',form,'clip-retime-status');result.setAttribute('role','status');
    const actions=node('div',form);actions.className='form-actions';
    const submit=node('button',actions,'clip-retime-apply');submit.type='submit';submit.className='primary';
    let id, projectId;
    function status(){
      const t=words(),x=get(), valid=x.clip?.id===id&&x.projectId===projectId;
      const out=valid?plan(x.clip,x.asset,x.locked,x.fps,x.playhead,select.value):{error:'selection'};
      result.dataset.error=out.error??'';submit.disabled=!!out.error;
      const english=t===en;
      result.textContent=out.error?t[out.error]:out.hold!=null?(english?'Source frame ':'원본 프레임 ')+out.hold
        :(english?'Source frames ':'원본 프레임 ')+out.source.join(' → ')+(english?' (end excluded)':' (끝 제외)');
      return out;
    }
    function localize(){
      const t=words();launch.textContent=heading.textContent=t.name;
      launch.title=t.name;close.setAttribute('aria-label',t.close);close.title=t.close;
      note.textContent=t.fixed;name.textContent=t.setting;submit.textContent=t.apply;
      freeze.textContent=t.position;options[rates.indexOf(100)].textContent=t.reset;
      if(dialog.open)status();
    }
    launch.addEventListener('click',()=>{
      stop();const x=get();id=x.clip?.id;projectId=x.projectId;
      target.textContent=x.label||'';freeze.disabled=x.clip?.kind!=='video';
      select.value=x.clip?.freezeAt!=null?'freeze':String(x.clip?.ratePercent??100);
      dialog.showModal();localize();select.focus();
    });
    select.addEventListener('change',status);
    close.addEventListener('click',()=>dialog.close());
    form.addEventListener('submit',ev=>{
      ev.preventDefault();const out=status();if(out.error)return;
      apply(id,out);dialog.close();notify(words().changed);
    });
    window.addEventListener('cutstudio:language',localize);localize();
  }
  const api={active,rate,time,plan,sourceFrames,words,mount};
  if(typeof module==='object')module.exports=api;
  else window.CutStudioRetime=api;
})();

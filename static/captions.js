
window.CutStudioCaptions=(()=>{
  const codes={menu:['SRT 자막','SRT captions'],import:['SRT 가져오기','Import SRT'],export:['SRT 내보내기','Export SRT'],title:['자막','Captions'],
    imported:['SRT 자막을 가져왔어요.','SRT captions imported.'],exported:['SRT 자막을 저장했어요.','SRT captions exported.'],
    none:['SRT 내보낼 자막 트랙이 없어요.','No caption track to export.'],
    invalid:['SRT 시간을 읽을 수 없거나 지원 범위를 넘었어요.','Invalid SRT timecode or supported limits exceeded.'],
    noRoom:['새 자막 트랙이나 클립을 추가할 공간이 없어요.','No room for a new caption track or all its clips.'],
    file:['1MB 이하의 UTF-8 SRT 파일을 선택하세요.','Choose a UTF-8 SRT file up to 1 MB.']};
  const tr=k=>codes[k][document.documentElement.lang==='en'?1:0];
  const make=(tag,name)=>{const e=document.createElement(tag);if(name)e.textContent=name;return e;};
  function parseTime(s){
    const m=/^(\d{2}):([0-5]\d):([0-5]\d)[,.](\d{3})$/.exec(s);
    if(!m)return NaN;
    return +m[1]*3600 + +m[2]*60 + +m[3] + +m[4]/1000;
  }
  function parse(s,fps){
    const data=s.replace(/^\uFEFF/,'').replace(/\r\n?/g,'\n').trim();
    const groups=data.split(/\n[ \t]*\n+/), rows=[];
    if(!data||groups.length>180)throw Error(tr('invalid'));
    for(const b of groups){
      const ls=b.split('\n');
      if(/^\d+$/.test(ls[0]?.trim()))ls.shift();
      const timing=/^(\d{2}:[0-5]\d:[0-5]\d[,.]\d{3})[ \t]+-->[ \t]+(\d{2}:[0-5]\d:[0-5]\d[,.]\d{3})(?:[ \t]+.*)?$/.exec(ls.shift()?.trim()||'');
      if(!timing)throw Error(tr('invalid'));
      const a=parseTime(timing[1]),z=parseTime(timing[2]);
      const begin=Math.round(a*fps),end=Math.round(z*fps);
      const text=ls.join('\n').replace(/<\/?(?:i|b|u)>/gi,'').trim();
      if(!Number.isFinite(a)||!Number.isFinite(z)||a<0||z>1800||end<=begin||!text||text.length>240)throw Error(tr('invalid'));
      rows.push({start:begin/fps,duration:(end-begin)/fps,text});
    }
    return rows.sort((a,b)=>a.start-b.start);
  }
  function stamp(n){
    const p=(x,w=2)=>String(x).padStart(w,'0'), ms=Math.max(0,Math.round(n*1000)), s=Math.floor(ms/1000);
    return p(Math.floor(s/3600))+':'+p(Math.floor(s/60)%60)+':'+p(s%60)+','+p(ms%1000,3);
  }
  function encode(p){
    const tracks=new Set(p.tracks.filter(t=>t.role==='caption').map(t=>t.id));
    return p.clips.filter(c=>tracks.has(c.trackId)&&c.kind==='text'&&c.text?.trim())
      .sort((a,b)=>a.start-b.start).map((c,i)=>(i+1)+'\n'+stamp(c.start)+' --> '+stamp(c.start+c.duration)+'\n'+c.text.trim().replace(/\n[ \t]*\n+/g,'\n')).join('\n\n');
  }
  function mount({project,insert,notify}){
    const tool=document.querySelector('.top-actions');if(!tool||document.querySelector('#srt-menu'))return;
    const details=make('details');details.id='srt-menu';
    const head=make('summary','SRT'), menu=make('div'), load=make('button'), save=make('button'), pick=make('input');
    menu.className='srt-actions';load.type=save.type='button';load.id='srt-import';save.id='srt-export';pick.id='srt-file';pick.type='file';pick.accept='.srt,application/x-subrip';pick.hidden=true;
    function update(){head.title=tr('menu');load.textContent=tr('import');save.textContent=tr('export');}
    update();window.addEventListener('cutstudio:language',update);
    details.append(head,menu,pick);menu.append(load,save);tool.insertBefore(details,document.querySelector('#ui-language'));
    load.addEventListener('click',()=>{details.open=false;pick.click();});
    pick.addEventListener('change',async()=>{
      const f=pick.files?.[0];pick.value='';if(!f)return;
      const old=project();
      try{
        if(f.size>1048576||!f.name.toLowerCase().endsWith('.srt'))throw Error(tr('file'));
        let raw;try{raw=new TextDecoder('utf-8',{fatal:true}).decode(await f.arrayBuffer());}catch{throw Error(tr('file'));}
        const rows=parse(raw,old.fps);
        if(project().id!==old.id)return;
        if(!insert(old.id,rows,tr('title')))throw Error(tr('noRoom'));
        notify(tr('imported'));
      }catch(e){notify(e.message,true);}
    });
    save.addEventListener('click',()=>{
      details.open=false;
      const p=project(), output=encode(p);
      if(!output){notify(tr('none'),true);return;}
      const uri=URL.createObjectURL(new Blob([output+'\n'],{type:'application/x-subrip;charset=utf-8'}));
      const a=make('a');a.href=uri;a.download=(p.name.replace(/[\\/:*?"<>|]/g,'_')||'cut-studio')+'.srt';a.click();
      setTimeout(()=>URL.revokeObjectURL(uri),5000);notify(tr('exported'));
    });
  }
  return Object.freeze({mount});
})();

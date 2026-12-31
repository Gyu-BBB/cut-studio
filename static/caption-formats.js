// Caption files: reads SRT, WebVTT, SBV and ASS/SSA into cues and writes each language in any of those formats.
// Whatever cannot be kept is listed with its cue numbers instead of being dropped silently.
(() => {
  'use strict';
  const L=typeof module==='object'&&module.exports?require('./caption-languages.js'):window.CutStudioCaptionLanguages;
  const MAX_BYTES=1024*1024,MAX_FILES=8,SECONDS=1800,MAX_LAYER=9999;
  const EXTENSIONS={srt:'srt',vtt:'vtt',sbv:'sbv',ass:'ass',ssa:'ass'};
  const ENCODINGS=[['utf-8','UTF-8'],['utf-16le','UTF-16 LE'],['utf-16be','UTF-16 BE'],['euc-kr','EUC-KR (CP949)'],
    ['shift_jis','Shift JIS'],['gb18030','GB18030'],['big5','Big5'],['windows-1252','Windows-1252']];
  const STYLE_FIELDS=['Name','Fontname','Fontsize','PrimaryColour','SecondaryColour','OutlineColour','BackColour','Bold','Italic',
    'Underline','StrikeOut','ScaleX','ScaleY','Spacing','Angle','BorderStyle','Outline','Shadow','Alignment','MarginL','MarginR','MarginV','Encoding'];
  const EVENT_FIELDS=['Layer','Start','End','Style','Name','MarginL','MarginR','MarginV','Effect','Text'];
  // ASS style values that this editor stores but does not draw, with what they mean when nothing is stored.
  const KEPT={SecondaryColour:'&H000000FF',OutlineColour:'&H00000000',BackColour:'&H00000000',Bold:'0',Italic:'0',Underline:'0',StrikeOut:'0',
    ScaleX:'100',ScaleY:'100',Spacing:'0',BorderStyle:'1',Outline:'0',Shadow:'0',MarginL:'0',MarginR:'0',MarginV:'0',Encoding:'1'};
  const NOT_DRAWN={Bold:['굵게','bold'],Italic:['기울임','italic'],Underline:['밑줄','underline'],StrikeOut:['취소선','strikeout'],
    ScaleX:['글자 폭','character width'],ScaleY:['글자 높이','character height'],Spacing:['글자 간격','letter spacing'],
    BorderStyle:['배경 상자','background box'],Outline:['외곽선','outline'],Shadow:['그림자','shadow']};
  const WEB_COLORS={white:'#ffffff',lime:'#00ff00',cyan:'#00ffff',red:'#ff0000',yellow:'#ffff00',magenta:'#ff00ff',blue:'#0000ff',black:'#000000'};
  const FONT_COLORS={...WEB_COLORS,aqua:'#00ffff',fuchsia:'#ff00ff',green:'#008000',gray:'#808080',grey:'#808080',silver:'#c0c0c0',
    maroon:'#800000',navy:'#000080',olive:'#808000',purple:'#800080',teal:'#008080',orange:'#ffa500',pink:'#ffc0cb'};

  // -- What could not be kept ------------------------------------------------
  const NOTES={
    unread:['읽을 수 없는 줄이 있어서 건너뛰었어요','Lines that could not be read were skipped'],
    empty:['문구가 없는 자막은 뺐어요','Cues without text were left out'],
    order:['끝 시간이 시작 시간보다 빠르거나 같은 자막은 뺐어요','Cues that do not end after they start were left out'],
    outside:['프로젝트 시간(0~30분) 밖의 자막은 뺐어요','Cues outside the project time (0–30 minutes) were left out'],
    cut:['프로젝트 시간(0~30분)에 맞춰 앞이나 뒤를 잘랐어요','Cues were trimmed to the project time (0–30 minutes)'],
    short:['한 프레임보다 짧은 자막을 한 프레임으로 늘렸어요','Cues shorter than one frame were extended to one frame'],
    long:['240자 또는 16줄을 넘는 문구를 잘랐어요','Text beyond 240 characters or 16 lines was cut'],
    wide:['화면보다 긴 줄이 있어요. 자동 줄바꿈은 하지 않으니 줄을 나눠 주세요','Lines wider than the frame. They are not wrapped automatically, so split them'],
    stacked:['같은 시간에 겹치는 자막을 위아래로 쌓았어요','Cues shown at the same time were stacked'],
    bold:['일부 글자의 굵게','Bold on part of the text'],italic:['글자 기울임','Italic text'],underline:['밑줄','Underlined text'],strike:['취소선','Struck-out text'],
    face:['글꼴·크기나 알 수 없는 색을 지정한 태그','Tags with a font, a size or an unknown colour'],ruby:['루비 문자는 괄호 안에 넣었어요','Ruby text was put in brackets'],
    karaoke:['노래방 시간 태그(글자별 색 진행)','Karaoke timing'],speaker:['화자 이름','Speaker names'],class:['글자 클래스','Text classes'],
    cueId:['자막 이름(ID)','Cue identifiers'],comment:['주석','Comments'],vttStyle:['STYLE 블록의 CSS','CSS in STYLE blocks'],
    region:['REGION 영역 지정','REGION areas'],vertical:['세로쓰기','Vertical text'],size:['자막 상자 폭','Cue box width'],
    lineNumber:['줄 번호로 정한 위치를 가까운 높이로 바꿨어요','Line-number positions became the nearest height'],
    header:['머리글의 추가 정보','Extra header information'],coordinates:['SRT 화면 좌표','SRT screen coordinates'],
    fontSize:['글자 크기를 16~240px에 맞췄어요','Font sizes were limited to 16–240 px'],
    missingStyle:['파일에 없는 스타일 이름을 써서 기본 스타일로 읽었어요','Cues naming a missing style use the default style'],
    layer:['레이어 번호를 0~9999에 맞췄어요','Layer numbers were limited to 0–9999'],
    mixed:['한 자막 안에서 달라지는 색·크기·글꼴은 첫 글자 모양으로 통일했어요','Colour, size or font changes inside a cue use the look of its first letters'],
    move:['자막 길이와 시간이 다른 이동은 시작 위치에 고정했어요','Moves that do not span the whole cue stay at their start position'],
    fadeCut:['페이드를 자막 길이의 절반까지로 줄였어요','Fades were limited to half of the cue'],
    drawing:['글자가 아닌 그림(\\p) 자막은 뺐어요','Drawings (\\p) were left out'],
    stretch:['가로와 세로 비율이 다른 글자 늘이기','Text stretched unevenly'],fade:['단계별 페이드(\\fade)','Multi-step fades (\\fade)'],
    effect:['스크롤 같은 Effect 항목','Effect entries such as scrolling'],timer:['Timer 재생 배율','Timer speed'],
    embedded:['파일 안에 든 글꼴이나 그림','Embedded fonts or pictures'],section:['읽지 않은 구역','Sections that were not read'],
    look:['글꼴·크기·색 같은 글자 모양','Text look such as font, size and colour'],position:['화면 위치와 정렬','Position and alignment'],
    layers:['레이어 번호','Layer numbers'],fades:['페이드','Fades'],animated:['움직임은 저장하지 않고 시작 위치만 써요','Motion is not saved; only the start position is used'],
    spacing:['줄 간격은 재생 프로그램의 기본값으로 보여요','Line spacing follows the player']
  };
  // Counts each cue once per kind of loss; `cue` is a cue number, or the name of a style.
  function collector(){
    const rows=new Map();
    const note=(key,cue=null,detail='')=>{
      const id=key+'\n'+detail,row=rows.get(id)??{key,detail,seen:new Set(),count:0};
      if(!rows.has(id)&&rows.size>=80)return;
      if(cue===null||!row.seen.has(cue))row.count++;
      if(cue!==null)row.seen.add(cue);
      rows.set(id,row);
    };
    note.list=()=>[...rows.values()].map(({key,detail,seen,count})=>({key,detail,count,cues:[...seen].slice(0,12)}));
    return note;
  }
  // One note as [Korean, English].
  function noteText({key,detail,count,cues}){
    const list=cues.join(', '),more=count>cues.length;
    if(key==='notDrawn'){
      const names=detail.split(' ').map(name=>NOT_DRAWN[name]);
      return ['스타일 '+list+(more?' 등 '+count+'개':'')+' — '+names.map(name=>name[0]).join(', ')+' 값은 화면에 보이지 않아요. ASS로 내보낼 때는 그대로 저장해요',
        'Style '+list+(more?' and more, '+count+' in total':'')+' — '+names.map(name=>name[1]).join(', ')+' is not drawn here. ASS export keeps it'];
    }
    const text=key==='tag'?['ASS 태그 \\'+detail,'ASS tag \\'+detail]
      :key==='markup'?['태그 <'+detail+'>','Tag <'+detail+'>']
      :key==='font'?['‘'+detail+'’ 글꼴이 없어서 다른 글꼴로 보여요. ASS로 내보낼 때는 원래 이름을 저장해요','The font “'+detail+'” is not available, so another one is shown. ASS export keeps the original name']
      :key==='cueFont'?['자막에 따로 지정한 ‘'+detail+'’ 글꼴은 쓸 수 없어요','The font “'+detail+'” set on a cue is not available']
      :NOTES[key].map(part=>part+(detail?' ('+detail+')':''));
    if(!cues.length)return count>1?[text[0]+' — '+count+'번',text[1]+' — '+count+' times']:text;
    return [text[0]+' — 자막 '+list+'번'+(more?' 등 '+count+'개':''),text[1]+' — '+(count===1?'cue ':'cues ')+list+(more?' and more, '+count+' in total':'')];
  }

  // -- Time and text ---------------------------------------------------------
  // Integer arithmetic, so a frame written to a file and read back is the same frame.
  const toFrame=(ms,fps)=>Math.floor((ms*fps+500)/1000);
  const toMs=(frame,fps)=>Math.floor((frame*2000+fps)/(2*fps));
  const toCs=(frame,fps)=>Math.floor((frame*200+fps)/(2*fps));
  const pad=(value,width)=>String(value).padStart(width,'0');
  function stamp(total,hours,mark,digits){
    const unitsPerSecond=10**digits,seconds=Math.floor(total/unitsPerSecond);
    return pad(Math.floor(seconds/3600),hours)+':'+pad(Math.floor(seconds/60)%60,2)+':'+pad(seconds%60,2)+mark+pad(total%unitsPerSecond,digits);
  }
  const clock=(hours,minutes,seconds,fraction)=>((Number(hours??0)*60+Number(minutes))*60+Number(seconds))*1000+Math.round(Number('0.'+(fraction??'0'))*1000);
  const linesOf=text=>text.replace(/^\uFEFF/,'').replace(/\r\n?/g,'\n').split('\n');
  const printable=text=>text.replace(/[\x00-\x08\x0b-\x1f\x7f\uFEFF]/g,'');
  // An empty line would end the cue in SRT, VTT and SBV, so it is written as a no-break space.
  const solid=text=>text.split('\n').map(line=>line.trim()?line:'\u00a0').join('\n');
  function cueText(raw){
    const lines=printable(raw).split('\n'),blank=line=>/^[ \t]*$/.test(line);
    while(lines.length&&blank(lines[0]))lines.shift();
    while(lines.length&&blank(lines.at(-1)))lines.pop();
    return lines.map(line=>/^[ \t\u00a0]*$/.test(line)?'':line).join('\n');
  }
  function fitText(text,cue,note){
    const lines=text.split('\n');
    let kept='';
    if(text.length<=L.MAX_TEXT&&lines.length<=L.MAX_LINES)return text;
    note('long',cue);
    for(const letter of lines.slice(0,L.MAX_LINES).join('\n')){if(kept.length+letter.length>L.MAX_TEXT)break;kept+=letter;}
    return kept.trimEnd();
  }
  // Rough width in em: full-width letters count 1, others about half. Enough to warn about a line that leaves the frame.
  const emWidth=line=>[...line].reduce((sum,letter)=>sum+(/[\u1100-\u11ff\u2e80-\ua4cf\uac00-\ud7a3\uf900-\ufaff\uff00-\uff60]/.test(letter)?.92:/[\s.,'!|:;il]/.test(letter)?.28:.54),0);
  const tooWide=(text,look,width)=>text.split('\n').some(line=>emWidth(line)*look.fontSize>width);
  const hex=value=>value.toString(16).toUpperCase().padStart(2,'0');

  function decode(bytes,encoding='auto'){
    if(encoding!=='auto')return {text:new TextDecoder(encoding).decode(bytes),encoding};
    const mark=bytes[0]===0xff&&bytes[1]===0xfe?'utf-16le':bytes[0]===0xfe&&bytes[1]===0xff?'utf-16be':null;
    if(mark)return decode(bytes,mark);
    try{return {text:new TextDecoder('utf-8',{fatal:true}).decode(bytes),encoding:'utf-8'};}
    catch{return decode(bytes,'euc-kr');}
  }
  function detect(name,text=''){
    const known=EXTENSIONS[/\.([a-z]+)$/i.exec(name)?.[1].toLowerCase()];
    if(known)return known;
    if(/^\uFEFF?WEBVTT/.test(text))return 'vtt';
    if(/^\s*\[Script Info\]/im.test(text))return 'ass';
    if(/^\d{1,2}:\d{2}:\d{2}\.\d{3},\d{1,2}:\d{2}:\d{2}\.\d{3}\s*$/m.test(text))return 'sbv';
    return / --> /.test(text)?'srt':null;
  }

  // -- Placement -------------------------------------------------------------
  const plainStyle=p=>({name:'',fontFamily:L.FONTS[0],fontSize:L.standardSize(p),color:'#ffffff',opacity:1,rotation:0,lineSpacing:8,x:.5,y:.83,textAlign:'center'});
  // Walks cues in time order the way a caption player does: a cue without a position of its own moves away from the
  // others on the same layer, further from its edge. `choose(row, settle)` returns the place a cue takes part with, or
  // null when it has its own position; settle(look) is where a player would put it.
  function stack(rows,size,choose){
    let taken=[];
    for(const row of rows){
      const lines=L.lineCount(row.text);
      taken=taken.filter(other=>other.end>row.begin);
      const settle=look=>{
        const home=L.place(look,lines,size),half=L.blockHeight(lines,look)/2,start=home.y*size.height,down=home.y<.5;
        const others=taken.filter(other=>other.layer===row.layer&&other.begin<row.end);
        let y=start,hit;
        while((hit=others.find(other=>y-half<other.bottom-.01&&y+half>other.top+.01)))y=down?hit.bottom+half:hit.top-half;
        const moved=y!==start&&y-half>=0&&y+half<=size.height;
        return {place:moved?{...home,y:L.unit(y/size.height)}:home,half,moved};
      };
      const at=choose(row,settle);
      if(at)taken.push({begin:row.begin,end:row.end,layer:row.layer,top:at.place.y*size.height-at.half,bottom:at.place.y*size.height+at.half});
    }
  }

  // -- SRT, VTT and SBV ------------------------------------------------------
  const TIME='(?:(\\d{1,3}):)?(\\d{1,2}):(\\d{1,2})(?:[,.](\\d{1,3}))?';
  const ARROW=new RegExp('^\\s*'+TIME+'\\s*-->\\s*'+TIME+'(?:\\s+(.*))?$');
  const COMMA=new RegExp('^\\s*'+TIME+'\\s*,\\s*'+TIME+'\\s*$');
  const times=m=>[clock(m[1],m[2],m[3],m[4]),clock(m[5],m[6],m[7],m[8])];
  const ENTITIES={amp:'&',lt:'<',gt:'>',nbsp:'\u00a0',quot:'"',apos:"'",lrm:'\u200e',rlm:'\u200f'};
  const entities=text=>text.replace(/&(?:#(\d{1,7})|#x([0-9a-f]{1,6})|([a-z]+));/gi,(whole,decimal,hexadecimal,name)=>{
    if(name)return ENTITIES[name.toLowerCase()]??whole;
    const code=decimal?Number(decimal):parseInt(hexadecimal,16);
    return code>0&&code<=0x10ffff&&(code<0xd800||code>0xdfff)?String.fromCodePoint(code):whole;
  });
  const cssColor=value=>{
    const text=String(value??'').trim().toLowerCase(),short=/^#([0-9a-f])([0-9a-f])([0-9a-f])$/.exec(text);
    if(short)return '#'+short.slice(1).map(c=>c+c).join('');
    return /^#[0-9a-f]{6}$/.test(text)?text:/^[0-9a-f]{6}$/.test(text)?'#'+text:FONT_COLORS[text]??null;
  };
  // Tags in angle brackets. A colour that covers the whole cue is kept; the rest is noted.
  function markup(raw,cue,note,vtt){
    const colors=[null],used=new Set(),tags=vtt?/(<\/?[a-z][^<>]*>|<[\d:.]+>|<\/>)/i:/(<\/?(?:b|i|u|s|font)(?:\s[^<>]*)?>)/i;
    let text='';
    for(const [index,part] of raw.split(tags).entries()){
      if(index%2===0){
        const plain=vtt?entities(part):part;
        text+=plain;if(plain.trim())used.add(colors.at(-1));
        continue;
      }
      const [,slash,word,classes,rest]=/^<(\/?)([a-z]*)([^\s>]*)\s*([^>]*)>$/i.exec(part),name=word.toLowerCase(),close=slash==='/';
      if(name==='rt')text+=close?')':'(';
      if(name==='font'||name==='c'){
        if(close){if(colors.length>1)colors.pop();continue;}
        const color=name==='font'?cssColor(/color\s*=\s*["']?([^"'\s>]+)/i.exec(rest)?.[1]):classes.split('.').map(value=>WEB_COLORS[value]).find(Boolean)??null;
        colors.push(color??colors.at(-1));
        if(name==='c'?!color:/\b(face|size)\s*=/i.test(rest)||!color)note(name==='c'?'class':'face',cue);
      }else if(!close){
        const key={'':'karaoke',v:'speaker',rt:'ruby',ruby:null,b:'bold',i:'italic',u:'underline',s:'strike'}[name];
        if(key)note(key,cue);else if(key===undefined)note('markup',cue,name.slice(0,20));
      }
    }
    const [first]=used;
    if(used.size>1)note('mixed',cue);
    return {text,look:first?{color:first}:{}};
  }
  // `{\an8}` and similar tags are common in SRT files. They use the ASS reader, with the frame size players assume.
  const SRT_FRAME=[384,288];
  function withTags(raw,cue,note,context){
    const parts=raw.split(/(\{\\[^{}]*\})/);
    if(parts.length===1)return {text:raw,look:{}};
    const [width,height]=SRT_FRAME,frame={...context,scaleX:context.width/width,scaleY:context.height/height};
    return readAssText(parts.map((part,index)=>index%2?part:assText(part)).join(''),plainStyle(context),cue,note,frame);
  }
  function blocksOf(lines,pattern,numbered){
    const starts=lines.flatMap((line,index)=>pattern.test(line)?[index]:[]);
    return starts.map((start,index)=>{
      let stop=starts[index+1]??lines.length;
      if(numbered&&starts[index+1]!==undefined&&/^\s*\d+\s*$/.test(lines[stop-1])&&stop-1>start)stop--;
      return {m:pattern.exec(lines[start]),raw:lines.slice(start+1,stop).join('\n')};
    });
  }
  function readSrt(lines,note,context){
    const first=lines.findIndex(line=>ARROW.test(line));
    if(lines.slice(0,Math.max(0,first)).some(line=>line.trim()&&!/^\s*\d+\s*$/.test(line)))note('unread');
    return blocksOf(lines,ARROW,true).map(({m,raw},index)=>{
      const number=index+1,[from,to]=times(m),tagged=withTags(raw,number,note,context),plain=markup(tagged.text,number,note,false);
      if(m[9]?.trim())note('coordinates',number);
      return {...tagged,number,from,to,text:plain.text,look:{...tagged.look,...plain.look}};
    });
  }
  function readSbv(lines,note){
    const first=lines.findIndex(line=>COMMA.test(line));
    if(lines.slice(0,Math.max(0,first)).some(line=>line.trim()))note('unread');
    return blocksOf(lines,COMMA,false).map(({m,raw},index)=>{
      const [from,to]=times(m);return {number:index+1,from,to,text:raw.replace(/\[br\]/gi,'\n'),look:{}};
    });
  }
  const percent=value=>{const m=/^(\d{1,3}(?:\.\d+)?)%$/.exec(value??'');return m&&Number(m[1])<=100?Number(m[1])/100:null;};
  // WebVTT places a box; the box edge that matches the text alignment is where the text is anchored.
  function vttBox(settings,cue,note){
    const given=Object.fromEntries(settings.split(/\s+/).filter(Boolean).map(pair=>{const at=pair.indexOf(':');return [pair.slice(0,at),pair.slice(at+1)];}));
    if(given.vertical)note('vertical',cue);
    if(given.region)note('region',cue);
    const width=percent(given.size)??1;
    if(width<1)note('size',cue);
    const align={start:'left',left:'left',end:'right',right:'right'}[given.align]??'center',box={};
    if(given.align||given.position||width<1){
      const [where,edge]=(given.position??'').split(','),position=percent(where)??{left:0,center:.5,right:1}[align];
      const side={'line-left':'left','line-right':'right',center:'center'}[edge]??align;
      const share={left:0,center:.5,right:1},span=Math.min(width,{left:1-position,right:position,center:2*Math.min(position,1-position)}[side]);
      box.textAlign=align;box.x=L.unit(position-share[side]*span+share[align]*span);
    }
    const [line,edge]=(given.line??'').split(',');
    if(percent(line)!==null){box.y=percent(line);box.edge={center:0,end:-1}[edge]??1;}
    else if(/^-?\d{1,3}$/.test(line)){box.row=Number(line);note('lineNumber',cue);}
    return Object.keys(box).length?box:undefined;
  }
  function readVtt(lines,note){
    const rows=[];
    if(/^WEBVTT(?:[ \t]|$)/.test(lines[0])){
      const end=lines.findIndex((line,index)=>index>0&&(!line.trim()||ARROW.test(line)));
      const header=lines.slice(0,end<0?lines.length:end);
      if(header.length>1||header[0].trim()!=='WEBVTT')note('header');
      lines=end<0?[]:lines.slice(end);
    }
    let block=[];
    const close=()=>{
      const at=block.findIndex(line=>ARROW.test(line)),head=block[0]??'';
      if(!block.length)return;
      if(/^NOTE(?:\s|$)/.test(head))note('comment');
      else if(/^STYLE\s*$/.test(head))note('vttStyle');
      else if(/^REGION\s*$/.test(head))note('region');
      else if(at<0||at>1)note('unread');
      else{
        const number=rows.length+1,m=ARROW.exec(block[at]),[from,to]=times(m),{text,look}=markup(block.slice(at+1).join('\n'),number,note,true);
        if(at===1&&!/^\s*\d+\s*$/.test(head))note('cueId',number);
        rows.push({number,from,to,text,look,box:m[9]?vttBox(m[9],number,note):undefined});
      }
      block=[];
    };
    for(const line of lines){if(line.trim())block.push(line);else close();}
    close();
    return rows;
  }

  // -- ASS and SSA -----------------------------------------------------------
  function assColor(token){
    const text=String(token??'').trim(),m=/^&?H?([0-9a-f]{1,8})&?$/i.exec(text);
    const value=/^-?\d+$/.test(text)?Number(text)>>>0:m&&/H/i.test(text)?parseInt(m[1],16):NaN;
    if(!Number.isFinite(value))return null;
    return {color:('#'+hex(value&255)+hex(value>>>8&255)+hex(value>>>16&255)).toLowerCase(),alpha:value>>>24,raw:'&H'+[24,16,8,0].map(shift=>hex(value>>>shift&255)).join('')};
  }
  const opacityOf=alpha=>Math.round((1-alpha/255)*1e4)/1e4,alphaOf=opacity=>Math.floor((1-opacity)*255+.5);
  const turn=degrees=>{const value=((degrees+180)%360+360)%360-180;return Math.round((value===-180?180:value)*1000)/1000;};
  const plainNumber=text=>{const value=Number(text);return Number.isFinite(value)&&Math.abs(value)<1e5?String(Math.round(value*1000)/1000):null;};
  const SSA_ALIGNMENT={1:1,2:2,3:3,5:7,6:8,7:9,9:4,10:5,11:6};
  function pickFont(name,fonts){return fonts.find(font=>font.toLowerCase()===name.toLowerCase());}
  function pixels(value,cue,note){
    const size=Math.min(240,Math.max(16,Math.round(value)));
    if(size!==Math.round(value))note('fontSize',cue);
    return size;
  }
  function readAssStyle(row,ssa,frame,note){
    const {scaleX,scaleY,fonts}=frame,number=(key,fallback)=>{const value=Number(row[key]);return row[key]&&Number.isFinite(value)?value:fallback;};
    const name=L.styleName((row.Name??'').replace(/^\*+/,''))||'Default',fontName=L.styleName((row.Fontname??'').replace(/^@/,'')),font=pickFont(fontName,fonts);
    const primary=assColor(row.PrimaryColour)??assColor('&HFFFFFF'),align=ssa?SSA_ALIGNMENT[number('Alignment',2)]:Math.round(number('Alignment',2));
    const wide=number('ScaleX',100),high=number('ScaleY',100),even=wide===high&&wide>0,ass={};
    for(const [key,fallback] of Object.entries(KEPT)){
      const source=ssa&&key==='OutlineColour'?row.TertiaryColour:row[key];
      ass[key]=key.endsWith('Colour')?assColor(source)?.raw??fallback:plainNumber(source||fallback)??fallback;
    }
    if(even)ass.ScaleX=ass.ScaleY='100';
    for(const [key,scale] of [['MarginL',scaleX],['MarginR',scaleX],['MarginV',scaleY]])ass[key]=plainNumber(Math.round(number(key,10)*scale))??'0';
    for(const key of ['Outline','Shadow'])ass[key]=plainNumber(number(key,0)*scaleY)??'0';
    ass.Alignment=String(align>=1&&align<=9?align:2);
    if(fontName&&!font){ass.Fontname=fontName;note('font',null,fontName);}
    const hidden=Object.keys(NOT_DRAWN).filter(key=>ass[key]!==KEPT[key]);
    if(hidden.length)note('notDrawn',name,hidden.join(' '));
    const size=number('Fontsize',18)*scaleY,base={size,wide:even?wide:100,high:even?high:100};
    const style={name,fontFamily:font??fonts[0],fontSize:pixels(size*base.high/100,null,note),color:primary.color,
      opacity:opacityOf(primary.alpha),rotation:turn(-number('Angle',0)),lineSpacing:0,ass};
    frame.sizes.set(name,base);
    return {...style,...L.place(style,1,frame)};
  }
  const TAGS=['alpha','iclip','clip','xbord','ybord','xshad','yshad','fscx','fscy','fade','bord','blur','shad','move','fad','fax','fay','frx','fry','frz','fsp',
    'pos','org','pbo','an','be','fe','fn','fr','fs','kf','ko','kt','1c','2c','3c','4c','1a','2a','3a','4a','a','b','c','i','k','K','p','q','r','s','t','u'];
  // One override block as [name, argument] pairs; brackets may be nested, as in \t(\clip(...)).
  function overrides(block){
    const found=[];
    let at=0;
    while((at=block.indexOf('\\',at))>=0){
      at++;
      const name=TAGS.find(tag=>block.startsWith(tag,at))??/^[a-zA-Z]+/.exec(block.slice(at))?.[0];
      if(!name)continue;
      at+=name.length;
      let end=at,depth=0;
      while(end<block.length&&(depth>0||block[end]!=='\\')){depth+=block[end]==='('?1:block[end]===')'?-1:0;end++;}
      found.push([name,block.slice(at,end).trim().replace(/^\((.*)\)$/s,'$1')]);
      at=end;
    }
    return found;
  }
  // One Dialogue text: what covers the whole cue is kept as its look, position, fades and move; the rest is noted.
  function readAssText(raw,style,cue,note,frame){
    const {scaleX,scaleY,fonts,styles=[],sizes=new Map()}=frame,runs=[];
    const fresh=from=>({fontFamily:from.fontFamily,color:from.color,opacity:from.opacity,rotation:from.rotation,...(sizes.get(from.name)??{size:from.fontSize,wide:100,high:100})});
    let state=fresh(style),text='',buffer='',drawing=false,drawn=false,fades,align,pos,move;
    const flush=()=>{
      if(buffer.trim()&&drawing){drawn=true;note('drawing',cue);}
      else if(!drawing){
        text+=buffer;
        if(buffer.trim())runs.push({...state,fontSize:pixels(state.size*state.high/100,cue,note)});
      }
      buffer='';
    };
    const numbers=argument=>argument.split(',').map(Number);
    function apply(name,argument){
      const value=Number(argument),given=argument!==''&&Number.isFinite(value);
      if(name==='pos'||name==='move'){
        const [x,y,x2,y2,...when]=numbers(argument);
        if(pos||!Number.isFinite(x)||!Number.isFinite(y))return;
        pos=[x*scaleX,y*scaleY];
        if(name==='move'&&Number.isFinite(x2)&&Number.isFinite(y2))move={to:[x2*scaleX,y2*scaleY],when};
      }else if(name==='an'||name==='a'){
        const chosen=name==='an'?value:SSA_ALIGNMENT[value];
        if(chosen>=1&&chosen<=9)align??=Math.round(chosen);
      }else if(name==='fad'){
        const [into,out]=numbers(argument);
        if(into>=0&&out>=0)fades={fadeIn:into/1000,fadeOut:out/1000};
      }else if(name==='fs')state.size=given&&!/^[+-]/.test(argument)?value*scaleY:fresh(style).size;
      else if(name==='fn'){
        const font=argument?pickFont(L.styleName(argument.replace(/^@/,'')),fonts):style.fontFamily;
        if(font)state.fontFamily=font;else note('cueFont',cue,L.styleName(argument));
      }else if(name==='c'||name==='1c')state.color=assColor(argument)?.color??style.color;
      else if(name==='alpha'||name==='1a'){const tone=/^&?H?([0-9a-f]{1,2})&?$/i.exec(argument);state.opacity=tone?opacityOf(parseInt(tone[1],16)):style.opacity;}
      else if(name==='fr'||name==='frz')state.rotation=given?turn(-value):style.rotation;
      else if(name==='fscx')state.wide=given?value:fresh(style).wide;
      else if(name==='fscy')state.high=given?value:fresh(style).high;
      else if(name==='r')state=fresh(styles.find(row=>row.name===L.styleName(argument))??style);
      else if(name==='p')drawing=value>0;
      else if(['k','K','kf','ko','kt'].includes(name))note('karaoke',cue);
      else if(name==='fade')note('fade',cue);
      else if(name==='b'||name==='i'||name==='u'||name==='s'){
        const kept={b:'Bold',i:'Italic',u:'Underline',s:'StrikeOut'}[name];
        if((value!==0)!==(Number(style.ass?.[kept]??0)!==0))note({b:'bold',i:'italic',u:'underline',s:'strike'}[name],cue);
      }else if(name!=='q'||value!==2)note('tag',cue,name.slice(0,20));
    }
    for(let at=0;at<raw.length;){
      const next=raw[at+1],end=raw[at]==='{'?raw.indexOf('}',at):-1;
      if(end>0){
        const block=raw.slice(at+1,end);
        flush();
        if(block.split('\\')[0].trim())note('comment',cue);
        for(const [name,argument] of overrides(block))apply(name,argument);
        at=end+1;
      }else if(raw[at]==='\\'&&next!==undefined&&'Nnh{}\u2060'.includes(next)){
        buffer+={N:'\n',n:frame.wrap==='2'?'\n':' ',h:'\u00a0','\u2060':'\\'}[next]??next;at+=2;
      }else buffer+=raw[at++];
    }
    flush();
    const look={},first=runs[0];
    if(first){
      for(const key of ['fontFamily','fontSize','color','opacity','rotation']){
        if(runs.some(run=>run[key]!==first[key]))note('mixed',cue);
        if(first[key]!==style[key])look[key]=first[key];
      }
      if(runs.some(run=>run.wide!==run.high))note('stretch',cue);
    }
    return {text,look,fades,align,pos,move,drawn};
  }
  function readAss(lines,note,context){
    const styles=[],script={},events=[],styleRows=[];
    let section='',styleFormat=STYLE_FIELDS,eventFormat=EVENT_FIELDS,ssa=false;
    const cells=(text,format)=>{
      const parts=text.split(','),last=format.length-1,values=[...parts.slice(0,last),parts.slice(last).join(',')];
      return Object.fromEntries(format.map((key,index)=>[key,key==='Text'?values[index]??'':(values[index]??'').trim()]));
    };
    const columns=(text,known)=>text.split(',').map(name=>known.find(field=>field.toLowerCase()===name.trim().toLowerCase())??name.trim());
    for(const line of lines){
      const head=/^\s*\[(.+?)\]\s*$/.exec(line);
      if(head){
        section=head[1].trim().toLowerCase();
        if(section==='v4 styles')ssa=true;
        else if(section==='fonts'||section==='graphics')note('embedded');
        else if(!['script info','v4+ styles','events','aegisub project garbage'].includes(section))note('section',null,L.styleName(head[1]));
        continue;
      }
      if(!line.trim()||/^\s*;/.test(line))continue;
      const m=/^\s*([^:]+?)\s*:\s?(.*)$/.exec(line),key=m?.[1].toLowerCase();
      if(section==='script info'){if(m)script[key]=m[2].trim();}
      else if(section==='v4+ styles'||section==='v4 styles'){
        if(key==='format')styleFormat=columns(m[2],STYLE_FIELDS);
        else if(key==='style')styleRows.push(cells(m[2],styleFormat));
        else note('unread');
      }else if(section==='events'){
        if(key==='format')eventFormat=columns(m[2],EVENT_FIELDS);
        else if(key==='dialogue')events.push(cells(m[2],eventFormat));
        else note(key==='comment'?'comment':['picture','sound','movie','command'].includes(key)?'effect':'unread');
      }
    }
    const [givenX,givenY]=[script.playresx,script.playresy].map(value=>Number(value)>0?Number(value):0);
    const playX=givenX||(givenY?givenY*4/3:384),playY=givenY||(givenX?givenX*3/4:288);
    const frame={...context,scaleX:context.width/playX,scaleY:context.height/playY,wrap:script.wrapstyle,styles,sizes:new Map()};
    if(script.timer&&Number(script.timer)!==100)note('timer');
    for(const row of styleRows){
      const style=readAssStyle(row,ssa,frame,note),at=styles.findIndex(other=>other.name===style.name);
      if(at<0)styles.push(style);else styles[at]=style;
    }
    if(!styles.length)styles.push(readAssStyle({Name:'Default'},false,frame,note));
    const fallback=styles.find(style=>style.name==='Default')??styles[0],rows=[];
    const time=value=>{const m=/^(\d{1,3}):(\d{1,2}):(\d{1,2})(?:[.:,](\d{1,3}))?$/.exec(value??'');return m?clock(m[1],m[2],m[3],m[4]):NaN;};
    for(const [index,event] of events.entries()){
      const number=index+1,from=time(event.Start),to=time(event.End),wanted=L.styleName((event.Style??'').replace(/^\*+/,''));
      if(!Number.isFinite(from)||!Number.isFinite(to)){note('unread');continue;}
      const style=styles.find(row=>row.name===wanted)??fallback;
      if(style.name!==wanted)note('missingStyle',number);
      if(event.Name)note('speaker',number);
      if(event.Effect)note(/karaoke/i.test(event.Effect)?'karaoke':'effect',number);
      const given=Number(event.Layer),layer=Number.isFinite(given)?Math.min(MAX_LAYER,Math.max(0,Math.trunc(given))):0;
      if(Number.isFinite(given)&&layer!==given)note('layer',number);
      const read=readAssText(event.Text??'',style,number,note,frame),margins={};
      for(const [key,scale] of [['MarginL',frame.scaleX],['MarginR',frame.scaleX],['MarginV',frame.scaleY]])
        if(Number(event[key])>0)margins[key]=plainNumber(Math.round(Number(event[key])*scale))??'0';
      if(read.text.trim()||!read.drawn)rows.push({...read,number,from,to,layer,style:style.name,margins});
    }
    return {rows,styles,total:events.length};
  }

  // -- Reading ---------------------------------------------------------------
  // Where a WebVTT cue box puts the centre of its text.
  function boxPlace(box,look,lines,size){
    const {height}=size,half=L.blockHeight(lines,look)/2,home=L.place(look,lines,size);
    const at={x:box.x??home.x,y:home.y,textAlign:box.textAlign??home.textAlign};
    if(box.edge!==undefined)at.y=L.unit(box.y+box.edge*half/height);
    if(box.row!==undefined){
      const top=box.row*(look.fontSize+look.lineSpacing)+(box.row<0?height:0);
      at.y=L.unit((Math.max(0,Math.min(top,height-2*half))+half)/height);
    }
    return at;
  }
  // Reads one file. `offset` (milliseconds) moves every cue.
  function parse(text,{format,fps,width,height,fonts=L.FONTS,offset=0}){
    const size={width,height},note=collector(),context={fps,width,height,fonts:fonts.length?fonts:L.FONTS},plain=plainStyle(context),lines=linesOf(text);
    const file=format==='ass'?readAss(lines,note,context):{styles:[],rows:({srt:readSrt,vtt:readVtt,sbv:readSbv})[format](lines,note,context)};
    const limit=SECONDS*fps,cues=[];
    for(const row of [...file.rows].sort((a,b)=>a.from-b.from||a.number-b.number)){
      const {number}=row,words=fitText(cueText(row.text),number,note),count=L.lineCount(words);
      if(!words.trim()){note('empty',number);continue;}
      if(row.to<=row.from){note('order',number);continue;}
      let begin=toFrame(row.from+offset,fps),end=toFrame(row.to+offset,fps);
      if(row.to+offset<=0||begin>=limit){note('outside',number);continue;}
      if(begin<0||end>limit){note('cut',number);begin=Math.max(0,begin);end=Math.min(limit,end);}
      if(end<=begin){note('short',number);end=begin+1;}
      const style=file.styles.find(one=>one.name===row.style)??plain,look={...style,...row.look};
      // An alignment or margins on the cue itself; without a style of the file, the usual bottom margins apply.
      if(row.align||row.pos||Object.keys(row.margins??{}).length)
        look.ass={Alignment:'2',MarginL:'10',MarginR:'10',MarginV:String(Math.round(height*.05)),...look.ass,...row.margins,...(row.align&&{Alignment:String(row.align)})};
      if(tooWide(words,look,width))note('wide',number);
      const cue={number,begin,end,text:words,layer:row.layer??0,style:row.style??'',look};
      if(row.box)cue.at=boxPlace(row.box,look,count,size);
      if(row.pos){
        const at=([x,y])=>L.centre(x,y,Number(look.ass.Alignment),look,count,size);
        cue.at=at(row.pos);
        if(row.move){
          const [t1=0,t2=0]=row.move.when,whole=t1<=0&&(t2<=0||t2>=row.to-row.from)&&end-begin===toFrame(row.to,fps)-toFrame(row.from,fps);
          if(whole){const last=at(row.move.to);cue.at.endX=last.x;cue.at.endY=last.y;}else note('move',number);
        }
      }
      if(row.fades){
        const half=(end-begin)/fps/2;
        cue.fades={fadeIn:Math.min(half,row.fades.fadeIn),fadeOut:Math.min(half,row.fades.fadeOut)};
        if(cue.fades.fadeIn<row.fades.fadeIn||cue.fades.fadeOut<row.fades.fadeOut)note('fadeCut',number);
      }
      cues.push(cue);
    }
    stack(cues,size,(cue,settle)=>{
      if(cue.at)return null;
      const home=settle(cue.look);
      cue.at=home.place;
      if(home.moved)note('stacked',cue.number);
      return home;
    });
    return {format,cues,styles:file.styles,notes:note.list(),total:file.total??file.rows.length};
  }
  // The style most cues use becomes the track's own; the others keep their name on the cue.
  function mainStyle(cues){
    const counts=new Map();
    for(const cue of cues)if(cue.style)counts.set(cue.style,(counts.get(cue.style)??0)+1);
    return [...counts].sort((a,b)=>b[1]-a[1])[0]?.[0]??'';
  }
  function toClips(cues,{fps,trackStyle='',uid,make}){
    return cues.map(cue=>{
      const clip={id:uid(),kind:'text',start:cue.begin/fps,duration:(cue.end-cue.begin)/fps,text:cue.text,...Object.fromEntries(L.LOOK.map(key=>[key,cue.look[key]])),...cue.at,...cue.fades};
      if(cue.style&&cue.style!==trackStyle)clip.captionStyle=cue.style;
      if(cue.layer)clip.captionLayer=cue.layer;
      return make(clip);
    });
  }
  // Everything an ASS style line holds, so that a style written by this editor is recognised when it comes back.
  const CENTRED={left:4,center:5,right:6};
  const assStyle=style=>({...KEPT,Fontname:L.styleName(style.fontFamily),Alignment:String(CENTRED[style.textAlign]),...style.ass});
  const sameStyle=(a,b)=>['fontSize','color','opacity','rotation'].every(key=>a[key]===b[key])&&
    Object.entries(assStyle(a)).every(([key,value])=>assStyle(b)[key]===value);
  // Puts the styles of a file into the project and gives its cues the names they have there. A style the project
  // already has is reused, a different one under the same name gets a number. `left` names the styles without room:
  // their cues keep the look but no style name.
  function adoptStyles(p,{styles,cues}){
    const all=[...L.stylesOf(p)],used=new Set(cues.map(cue=>cue.style)),names=new Map(),left=[];
    for(const style of [...styles].sort((a,b)=>used.has(b.name)-used.has(a.name))){
      const old=all.find(row=>(row.name===style.name||row.name.startsWith(style.name+' '))&&sameStyle(row,style));
      if(old)names.set(style.name,old);
      else if(all.length>=L.MAX_STYLES)left.push(style.name);
      else{const added={...style,name:L.uniqueName(all.map(row=>row.name),style.name,64)};all.push(added);names.set(style.name,added);}
    }
    L.setStyles(p,all);
    return {left,cues:cues.map(cue=>{
      const style=names.get(cue.style);
      return {...cue,style:style?.name??'',look:style?{...cue.look,lineSpacing:style.lineSpacing}:cue.look};
    })};
  }

  // -- Writing ---------------------------------------------------------------
  const frameOf=(seconds,fps)=>Math.floor(seconds*fps+.5+1e-8);
  // The cues of one track in time order, cut to `range` ({in, out} in frames) with its start at zero.
  function rowsOf(p,trackId,range){
    const rows=[];
    for(const clip of L.cuesOf(p,trackId)){
      const begin=frameOf(clip.start,p.fps),end=begin+frameOf(clip.duration,p.fps);
      const from=range?Math.max(begin,range.in)-range.in:begin,to=range?Math.min(end,range.out)-range.in:end;
      if(to>from&&clip.text.trim())rows.push({clip,begin:from,end:to,text:clip.text,layer:clip.captionLayer??0});
    }
    return rows.map((row,index)=>({row,index})).sort((a,b)=>a.row.begin-b.row.begin||a.index-b.index).map(({row})=>row);
  }
  // At most three decimals, without trailing zeros.
  function short(value){
    const n=Math.floor(Math.abs(value)*1000+.5),fraction=pad(n%1000,3).replace(/0+$/,'');
    return (value<0&&n?'-':'')+Math.floor(n/1000)+(fraction?'.'+fraction:'');
  }
  const share=value=>short(Math.floor(value*1e4+.5)/100)+'%';
  function vttSettings({clip,text},p){
    const look=L.lookOf(clip,p),plain=plainStyle(p);
    if(L.near(look,plain,p))return '';
    const top=look.y-L.blockHeight(L.lineCount(text),look)/2/p.height;
    return ' line:'+share(Math.max(0,top))+' position:'+share(look.x)+' align:'+look.textAlign;
  }
  const bgr=color=>(color.slice(5,7)+color.slice(3,5)+color.slice(1,3)).toUpperCase();
  function styleLine(style){
    const row={...assStyle(style),Name:style.name,Fontsize:style.fontSize,PrimaryColour:'&H'+hex(alphaOf(style.opacity))+bgr(style.color),Angle:short(-style.rotation)};
    return 'Style: '+STYLE_FIELDS.map(key=>row[key]).join(',');
  }
  const assText=text=>text.replace(/\\(?=[Nnh{}])/g,'\\\u2060').replace(/[{}]/g,'\\$&').replaceAll('\n','\\N');
  // The alignment 1-9 under which a player would put the cue where it is, or 0 when it needs coordinates.
  function alignmentOf({clip,style,own},settle,p){
    const first=Number(style.ass?.Alignment??0);
    if(!first||moves(clip))return [0,null];
    for(const align of [first,1,2,3,4,5,6,7,8,9]){
      const at=settle({...style,fontSize:own.fontSize,lineSpacing:own.lineSpacing,rotation:own.rotation,ass:{...style.ass,Alignment:String(align)}});
      if(L.near(own,at.place,p))return [align,at];
    }
    return [0,null];
  }
  const moves=clip=>!clip.motionKeys?.length&&(clip.endX!=null&&clip.endX!==clip.x||clip.endY!=null&&clip.endY!==clip.y);
  function cueTags({clip,style,own,align},p){
    const pixel=(x,y)=>short(x*p.width)+','+short(y*p.height),usual=Number(assStyle(style).Alignment),wanted=align||CENTRED[own.textAlign];
    let tags=wanted===usual?'':'\\an'+wanted;
    if(!align)tags+=moves(clip)?'\\move('+pixel(own.x,own.y)+','+pixel(clip.endX??clip.x,clip.endY??clip.y)+')':'\\pos('+pixel(own.x,own.y)+')';
    if(own.fontFamily!==style.fontFamily)tags+='\\fn'+L.styleName(own.fontFamily);
    if(own.fontSize!==style.fontSize)tags+='\\fs'+own.fontSize;
    if(own.color!==style.color)tags+='\\c&H'+bgr(own.color)+'&';
    if(own.opacity!==style.opacity)tags+='\\alpha&H'+hex(alphaOf(own.opacity))+'&';
    if(own.rotation!==style.rotation)tags+='\\frz'+short(-own.rotation);
    if(clip.fadeIn>0||clip.fadeOut>0)tags+='\\fad('+Math.floor((clip.fadeIn??0)*1000+.5)+','+Math.floor((clip.fadeOut??0)*1000+.5)+')';
    return tags&&'{'+tags+'}';
  }
  function writeAss(rows,p,track){
    const styles=rows.some(({clip})=>L.styleOf(p,clip))?[...L.stylesOf(p)]:[],bare=rows.find(({clip})=>!L.styleOf(p,clip));
    const base=bare&&L.styleFromCue(p,bare.clip,L.uniqueName(styles.map(style=>style.name),'Default',64));
    if(base)styles.push(base);
    const events=rows.map(row=>({...row,style:L.styleOf(p,row.clip)??base,own:L.lookOf(row.clip,p)}));
    stack(events,p,(event,settle)=>{
      const [align,at]=alignmentOf(event,settle,p);
      event.align=align;return at;
    });
    const time=frame=>stamp(toCs(frame,p.fps),1,'.',2);
    return '\uFEFF'+['[Script Info]','; Cut Studio','Title: '+track.name.replace(/[\r\n]/g,' '),'ScriptType: v4.00+','WrapStyle: 2','ScaledBorderAndShadow: yes',
      'PlayResX: '+p.width,'PlayResY: '+p.height,'','[V4+ Styles]','Format: '+STYLE_FIELDS.join(', '),...styles.map(styleLine),'',
      '[Events]','Format: '+EVENT_FIELDS.join(', '),
      ...events.map(event=>'Dialogue: '+[event.layer,time(event.begin),time(event.end),event.style.name,'',0,0,0,'',cueTags(event,p)+assText(event.text)].join(',')),''].join('\n');
  }
  // One caption track as the text of a file, or '' when it has no cue in the range.
  function encode(p,trackId,format,range=null){
    const rows=rowsOf(p,trackId,range),span=(row,hours,mark,arrow)=>stamp(toMs(row.begin,p.fps),hours,mark,3)+arrow+stamp(toMs(row.end,p.fps),hours,mark,3);
    if(!rows.length)return '';
    if(format==='ass')return writeAss(rows,p,p.tracks.find(track=>track.id===trackId));
    if(format==='srt')return rows.map((row,index)=>(index+1)+'\n'+span(row,2,',',' --> ')+'\n'+solid(row.text)+'\n').join('\n');
    if(format==='sbv')return rows.map(row=>span(row,1,'.',',')+'\n'+solid(row.text)+'\n').join('\n');
    const escaped=text=>solid(text.replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;'));
    return 'WEBVTT\n\n'+rows.map(row=>span(row,2,'.',' --> ')+vttSettings(row,p)+'\n'+escaped(row.text)+'\n').join('\n');
  }
  // What the chosen format cannot hold, as notes with cue numbers in time order.
  function losses(p,trackId,format,range=null){
    const note=collector(),plain=plainStyle(p);
    for(const clip of L.cuesOf(p,trackId))if(!clip.text.trim())note('empty');
    rowsOf(p,trackId,range).forEach(({clip,text,layer},index)=>{
      const number=index+1,look=L.lookOf(clip,p);
      if(clip.motionKeys?.length||Object.keys(clip.transformKeys??{}).length||format!=='ass'&&moves(clip))note('animated',number);
      if(format==='ass'){if(text.includes('\n')&&look.lineSpacing>0)note('spacing',number);return;}
      if(L.LOOK.some(key=>look[key]!==plain[key]))note('look',number);
      if(format!=='vtt'&&!L.near(look,plain,p))note('position',number);
      if(clip.fadeIn>0||clip.fadeOut>0)note('fades',number);
      if(layer)note('layers',number);
    });
    return note.list();
  }
  // "movie.ko.srt" for each language; a second file with the same name gets a number.
  function fileNames(stem,rows){
    const names=[];
    for(const {language,format} of rows){
      const base=stem+(language==='und'?'':'.'+language);
      for(let n=1;;n++){const name=base+(n===1?'':'.'+n)+'.'+format;if(!names.includes(name)){names.push(name);break;}}
    }
    return names;
  }

  const api=Object.freeze({MAX_BYTES,MAX_FILES,ENCODINGS,STYLE_FIELDS,KEPT,toFrame,toMs,toCs,decode,detect,parse,encode,losses,noteText,fileNames,
    mainStyle,toClips,adoptStyles,plainStyle,tooWide});
  if(typeof module==='object'&&module.exports){module.exports=api;return;}
  const F=window.CutStudioFeatures,ui=F.ui;
  window.CutStudioCaptionFormats=api;
  const TYPES={srt:'application/x-subrip',vtt:'text/vtt',sbv:'text/plain',ass:'text/x-ssa'};
  ui.style('caption-formats',`
.caption-notes{display:grid;gap:4px;line-height:1.45}
.caption-notes ul{max-height:22vh}
.feature-body .caption-notes li{display:block;padding:5px 8px}
.caption-notes summary{cursor:pointer;color:#ffd9a0}
.caption-sample{font-size:12px;white-space:pre-wrap;overflow-wrap:anywhere;color:var(--text)}
.feature-body p.is-warning{color:#ffd0c0}
`);

  F.register('caption-formats',host=>{
    const english=()=>document.documentElement.lang==='en';
    const list=notes=>{const rows=ui.node('ul');rows.append(...notes.map(note=>ui.node('li',null,ui.pick(noteText(note)))));return rows;};
    function noteBox(title,notes){
      const box=ui.node('details','caption-notes');box.open=true;
      box.append(ui.node('summary',null,title+' ('+notes.length+')'),list(notes));
      return box;
    }

    // -- Import ----------------------------------------------------------------
    let job=null;
    const settings=()=>{const {fps,width,height}=host.project;return {fps,width,height,fonts:host.titleFonts()};};
    function read(file){
      const {text,encoding}=decode(file.bytes,file.encoding);
      file.used=encoding;file.format??=detect(file.name,text);
      if(file.format)file.parsed=parse(text,{...settings(),format:file.format,offset:Math.round(file.offset*1000)});
      file.language??=L.guessLanguage(file.name,file.parsed?.cues.slice(0,40).map(cue=>cue.text).join('\n')??text.slice(0,4000));
      return file;
    }
    // With too many cues, every file is cut at the same moment, so that translations stay in step.
    function kept(){
      const all=job.files.flatMap(file=>file.parsed.cues.map(cue=>({file,cue}))),room=L.MAX_CLIPS-host.project.clips.length;
      if(all.length<=room)return {all,rows:all,room};
      return {all,room,rows:[...all].sort((a,b)=>a.cue.begin-b.cue.begin).slice(0,Math.max(0,room))};
    }
    const cuesFor=(rows,file)=>{const chosen=new Set(rows.filter(row=>row.file===file).map(row=>row.cue));return file.parsed.cues.filter(cue=>chosen.has(cue));};
    async function openFiles(chosen){
      const generation=host.generation,files=[...chosen];
      if(files.length>MAX_FILES){host.notify(host.text('자막 파일은 한 번에 '+MAX_FILES+'개까지 가져올 수 있어요.','Import up to '+MAX_FILES+' caption files at a time.'),true);return;}
      const large=files.find(file=>file.size>MAX_BYTES);
      if(large){host.notify(host.text('자막 파일은 1MB까지 읽을 수 있어요: ','Caption files can be up to 1 MB: ')+large.name,true);return;}
      let loaded;
      try{loaded=await Promise.all(files.map(async file=>({name:file.name,bytes:new Uint8Array(await file.arrayBuffer()),encoding:'auto',offset:0,track:''})));}
      catch{host.notify(host.text('자막 파일을 읽지 못했어요.','The caption file could not be read.'),true);return;}
      if(host.generation!==generation)return;
      job={generation,files:loaded.map(read),partial:false,raise:true};
      const unknown=job.files.filter(file=>!file.parsed);
      if(unknown.length){host.notify(host.text('SRT, VTT, SBV, ASS, SSA 자막 파일만 가져올 수 있어요: ','Only SRT, VTT, SBV, ASS and SSA files can be imported: ')+unknown.map(file=>file.name).join(', '),true);return;}
      importDialog.open();
    }
    const picker=ui.input('file',null,{accept:'.srt,.vtt,.sbv,.ass,.ssa',multiple:true,hidden:true});
    picker.id='caption-file';document.body.append(picker);
    picker.addEventListener('change',()=>{const files=[...picker.files];picker.value='';if(files.length)openFiles(files);});

    const later=dialog=>L.whenSettled(()=>{if(dialog.isOpen)L.refreshDialog(dialog);});
    function fileFields(file,index){
      const box=ui.node('fieldset'),grid=ui.node('div','caption-fields'),keyed=(node,name)=>{node.dataset.key=index+':'+name;return node;};
      const set=(input,apply)=>{input.addEventListener('change',()=>{if(apply(input.value)!==false)read(file);later(importDialog);});return input;};
      const language=ui.input('text',file.language==='und'?'':file.language,{maxLength:35,autocomplete:'off',spellcheck:false,placeholder:'ko, en, pt-BR'});
      language.setAttribute('list','caption-language-codes');
      set(keyed(language,'language'),value=>{
        const found=value.trim()?L.parseLanguage(value):'und';
        file.wrong=!found;
        if(!found){importDialog.say(host.text('언어는 ko, en, zh-Hant처럼 BCP 47 코드로 적으세요.','Write the language as a BCP 47 code such as ko, en or zh-Hant.'),true);return false;}
        importDialog.say('');file.language=found;
      });
      const track=set(keyed(ui.input('text',file.track,{maxLength:80,placeholder:L.languageName(file.language,english())}),'track'),value=>{file.track=value.trim();});
      const offset=set(keyed(ui.input('number',file.offset,{min:-36000,max:36000,step:.001}),'offset'),value=>{file.offset=Math.min(36000,Math.max(-36000,Number(value)||0));});
      const format=set(keyed(ui.select(L.FORMATS.map(value=>[value,value.toUpperCase()]),file.format),'format'),value=>{file.format=value;});
      const auto=ENCODINGS.find(row=>row[0]===file.used)?.[1]??file.used;
      const encoding=set(keyed(ui.select([['auto',host.text('자동 ('+auto+')','Automatic ('+auto+')')],...ENCODINGS],file.encoding),'encoding'),value=>{file.encoding=value;});
      grid.append(ui.field(host.text('언어','Language'),language),ui.field(host.text('트랙 이름','Track name'),track),
        ui.field(host.text('시간 옮기기 (초)','Shift time (seconds)'),offset),ui.field(host.text('형식','Format'),format),ui.field(host.text('글자 인코딩','Text encoding'),encoding));
      const {cues,notes,total}=file.parsed;
      file.wrong=false;
      box.append(ui.node('legend',null,file.name),grid);
      if(cues.length){
        const first=cues[0],time=frame=>host.timecode(frame/host.project.fps);
        box.append(ui.node('p',null,host.text(`자막 ${total}개 가운데 ${cues.length}개를 읽었어요. ${time(first.begin)}부터 ${time(Math.max(...cues.map(cue=>cue.end)))}까지예요.`,
          `${cues.length} of ${total} cues were read, from ${time(first.begin)} to ${time(Math.max(...cues.map(cue=>cue.end)))}.`)),
          ui.node('p','caption-sample',cues.slice(0,2).map(cue=>time(cue.begin)+'  '+cue.text.replaceAll('\n',' / ')).join('\n')));
      }else box.append(ui.node('p','is-warning',host.text('읽을 수 있는 자막이 없어요. 형식과 인코딩, 옮긴 시간을 확인하세요.','No cue could be read. Check the format, the encoding and the time shift.')));
      if(notes.length)box.append(noteBox(host.text('그대로 가져올 수 없는 것','What cannot be kept as it is'),notes));
      if(job.files.length>1){
        const remove=keyed(ui.button(host.text('이 파일 빼기','Leave this file out'),()=>{job.files.splice(index,1);L.refreshDialog(importDialog);}),'remove');
        box.append(ui.actions(remove));
      }
      return box;
    }
    const importDialog=ui.dialog({id:'caption-import',ko:'자막 파일 가져오기',en:'Import caption files',wide:true,onClose(){job=null;},build(body,api){
      if(!job)return;
      const {all,rows,room}=kept(),over=all.length>room;
      body.append(ui.node('p',null,host.text('파일마다 자막 트랙이 하나씩 생겨요. 원본 파일은 바뀌지 않아요.','Each file becomes one caption track. The files themselves are not changed.')),...job.files.map(fileFields));
      if(over){
        const partial=ui.input('checkbox',job.partial,{disabled:!rows.length});partial.dataset.key='partial';
        partial.addEventListener('change',()=>{job.partial=partial.checked;later(api);});
        body.append(ui.node('p','is-warning',host.text(`클립과 자막은 모두 ${L.MAX_CLIPS}개까지예요. 자막 ${all.length}개를 넣을 자리가 ${Math.max(0,room)}개뿐이에요.`,
          `Clips and cues share a limit of ${L.MAX_CLIPS}. There is room for ${Math.max(0,room)} of the ${all.length} cues.`)),
          ui.field(host.text(`앞 시간부터 들어가는 ${rows.length}개만 가져오기`,`Import only the first ${rows.length} cues that fit`),partial,{inline:true}));
      }
      const trial={captionStyles:L.stylesOf(host.project)},styles=job.files.flatMap(file=>adoptStyles(trial,file.parsed).left);
      if(styles.length)body.append(ui.node('p','is-warning',host.text(`공통 스타일은 ${L.MAX_STYLES}개까지라서 다음 스타일은 이름 없이 모양만 가져와요: `,
        `A project can hold ${L.MAX_STYLES} shared styles, so these keep their look without a name: `)+styles.join(', ')));
      const raise=ui.input('checkbox',job.raise);raise.dataset.key='raise';
      raise.addEventListener('change',()=>{job.raise=raise.checked;});
      if(job.files.length>1||L.tracksOf(host.project).some(track=>!track.muted))
        body.append(ui.field(host.text('다른 언어와 겹치면 그 위에 놓기','Place it above another language it would cover'),raise,{inline:true}));
      body.append(ui.actions(ui.button(host.text('취소','Cancel'),api.close),
        ui.button(host.text('가져오기','Import'),apply,{primary:true,disabled:job.files.some(file=>!file.parsed.cues.length)||over&&!(job.partial&&rows.length)})));
    }});
    function apply(){
      if(!job||job.generation!==host.generation){importDialog.close();host.notify(host.text('프로젝트가 바뀌어서 자막을 가져오지 않았어요.','The project changed, so nothing was imported.'),true);return;}
      // The message about a language that cannot be read is already shown.
      if(job.files.some(file=>file.wrong))return;
      job.files.forEach(read);
      const {all,rows,room}=kept(),chosen=all.length>room&&job.partial?rows:all,full=L.room(host.project,job.files.length,chosen.length);
      if(full||!chosen.length){importDialog.say(full?ui.pick(full):host.text('가져올 자막이 없어요.','There are no cues to import.'),true);return;}
      const {raise,files}=job,parts=files.map(file=>({file,cues:cuesFor(chosen,file)})),added=[];
      host.mutate(()=>{
        const p=host.project;
        for(const {file,cues} of parts){
          const adopted=adoptStyles(p,{styles:file.parsed.styles,cues}).cues,style=mainStyle(adopted);
          const name=L.uniqueName(p.tracks.map(track=>track.name),file.track||L.languageName(file.language,english()));
          const clips=toClips(adopted,{fps:p.fps,trackStyle:style,uid:host.uid,make:clip=>host.normaliseClip({...host.baseClip(),...clip})});
          const track=L.addTrack(p,{name,language:file.language,style,clips},host.uid);
          if(raise)L.lift(p,track.id);
          added.push(track.id);
        }
      },['자막 파일 가져오기','Import caption files']);
      importDialog.close();host.setActiveTrack(added[0]);
      host.notify(host.text(`자막 ${chosen.length}개를 트랙 ${added.length}개로 가져왔어요.`,`Imported ${chosen.length} cues into ${added.length} ${added.length===1?'track':'tracks'}.`));
    }
    function openImport(){
      const full=L.room(host.project,1,1);
      if(full){host.notify(ui.pick(full),true);return;}
      picker.click();
    }

    // -- Export per language ---------------------------------------------------
    let choice={track:'',format:'',ranged:false};
    function download(name,text,format){
      const link=ui.node('a'),url=URL.createObjectURL(new Blob([text],{type:TYPES[format]+';charset=utf-8'}));
      link.href=url;link.download=name;link.click();setTimeout(()=>URL.revokeObjectURL(url),5000);
    }
    // The files the current choice writes: {track, language, format, name, text}.
    function exportFiles(){
      const p=host.project,ranged=choice.ranged&&host.rangeOk();
      const range=ranged?{in:host.frameCount(p.exportRange.in),out:host.frameCount(p.exportRange.out)}:null;
      const rows=L.tracksOf(p).filter(track=>choice.track==='all'||track.id===choice.track).reverse()
        .map(track=>({track,language:L.info(track).language,format:choice.format||L.info(track).format,range}));
      const names=fileNames(p.name.replace(/[\\/:*?"<>|]/g,'_').trim()||'cut-studio',rows);
      return rows.map((row,index)=>({...row,name:names[index],text:encode(p,row.track.id,row.format,range)}));
    }
    const exportDialog=ui.dialog({id:'caption-export-files',ko:'언어별 자막 파일로 받기',en:'Download captions by language',build(body,api){
      const tracks=L.tracksOf(host.project).reverse();
      if(!tracks.length){body.append(ui.node('p',null,host.text('자막 트랙이 없어요.','There are no caption tracks.')));return;}
      if(choice.track!=='all'&&!tracks.some(track=>track.id===choice.track))choice.track=tracks[0].id;
      const redraw=()=>later(api),label=track=>L.languageName(L.info(track).language,english())+' · '+track.name;
      const track=ui.select([...tracks.map(row=>[row.id,label(row)]),...(tracks.length>1?[['all',host.text('모든 언어를 각각의 파일로','Every language, one file each')]]:[])],choice.track);
      const format=ui.select([...(choice.track==='all'?[['',host.text('트랙마다 정한 형식','The format chosen for each track')]]:[]),...L.FORMATS.map(value=>[value,value.toUpperCase()])],
        choice.format||(choice.track==='all'?'':L.info(tracks.find(row=>row.id===choice.track)).format));
      const ranged=ui.input('checkbox',choice.ranged&&host.rangeOk(),{disabled:!host.rangeOk()});
      track.dataset.key='track';format.dataset.key='format';ranged.dataset.key='range';
      track.addEventListener('change',()=>{choice.track=track.value;choice.format='';redraw();});
      format.addEventListener('change',()=>{choice.format=format.value;redraw();});
      ranged.addEventListener('change',()=>{choice.ranged=ranged.checked;redraw();});
      const files=exportFiles(),ready=files.filter(file=>file.text);
      body.append(ui.field(host.text('언어','Language'),track),ui.field(host.text('형식','Format'),format),
        ui.field(host.text('내보내기 구간만 저장 (구간 시작이 0초가 돼요)','Only the export range (its start becomes zero)'),ranged,{inline:true}));
      for(const file of files){
        const notes=losses(host.project,file.track.id,file.format,file.range);
        body.append(ui.node('p',null,file.text?file.name:file.name+' — '+host.text('저장할 자막이 없어요.','There is no cue to save.')));
        if(file.text&&notes.length)body.append(noteBox(host.text(file.format.toUpperCase()+' 파일에 담을 수 없는 것','What '+file.format.toUpperCase()+' cannot hold'),notes));
      }
      body.append(ui.actions(ui.button(host.text('닫기','Close'),api.close),ui.button(host.text('파일로 받기','Download'),()=>{
        const current=exportFiles().filter(file=>file.text);
        current.forEach((file,index)=>setTimeout(()=>download(file.name,file.text,file.format),index*250));
        api.close();host.notify(host.text('자막 파일 '+current.length+'개를 저장했어요.',current.length+' caption '+(current.length===1?'file':'files')+' saved.'));
      },{primary:true,disabled:!ready.length})));
    }});
    function openExport(trackId){
      const tracks=L.tracksOf(host.project);
      if(!tracks.length)return;
      choice={track:(tracks.find(track=>track.id===(trackId??host.activeTrack))??tracks.at(-1)).id,format:'',ranged:false};
      exportDialog.open();
    }
    window.CutStudioCaptionFormats=Object.freeze({...api,openImport,openExport,openFiles});
    F.command({id:'captions.import',ko:'자막 파일 가져오기 (SRT·VTT·SBV·ASS)',en:'Import caption files (SRT, VTT, SBV, ASS)',group:'text',
      keywords:'subtitle import srt vtt sbv ass ssa 자막 불러오기',run:openImport});
    F.command({id:'captions.export',ko:'언어별 자막 파일로 받기',en:'Download captions by language',group:'text',
      keywords:'subtitle export srt vtt sbv ass 자막 저장 내보내기',enabled:()=>L.tracksOf(host.project).length>0,run:()=>openExport()});
  });
})();

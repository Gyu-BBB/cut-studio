"""Shared pieces of the Kdenlive project exchange.

Bounded XML reading, MLT clocks and keyframes, the title document and the list of
everything a conversion changes or leaves out.  No files, media or project state.
"""
from __future__ import annotations
import math
import re
from xml.etree import ElementTree as ET
from xml.parsers import expat

import title_typography
from motion import _ease

RATES=(24,25,30,50,60)
SIZES={(2560,1440),(1920,1080),(1080,1920),(1080,1080),(1280,720),(720,1280),(720,720),(3840,2160),(2160,3840)}
MAX_SECONDS=1800
MAX_XML=8*1024*1024
MAX_NODES=200_000
MAX_DEPTH=24
MAX_KEYS=4096
INTERNAL='237'      # Kdenlive marks the filters and transitions it adds by itself.

UNSAFE='DTD, 엔티티 또는 처리 명령이 들어 있는 파일은 열지 않아요.'
TOO_BIG='Kdenlive 파일이 너무 크거나 구조가 너무 복잡해요.'
BROKEN='XML을 읽을 수 없어요. 파일이 손상됐는지 확인하세요.'
BAD_TIME='Kdenlive 파일의 시간 값을 읽을 수 없어요.'


# -- XML --------------------------------------------------------------------
def parse_xml(source,limit=MAX_XML,nodes=MAX_NODES):
    """Element tree of an untrusted document: no DTD, entities or unbounded shapes."""
    raw=source.encode('utf-8') if isinstance(source,str) else bytes(source)
    if not raw:raise ValueError(BROKEN)
    if len(raw)>limit:raise ValueError(TOO_BIG)
    builder=ET.TreeBuilder();count=depth=0

    def refuse(*_):
        raise ValueError(UNSAFE)

    def start(tag,attributes):
        nonlocal count,depth
        count+=1;depth+=1
        if count>nodes or depth>MAX_DEPTH or len(attributes)>40:raise ValueError(TOO_BIG)
        builder.start(tag,attributes)

    def end(tag):
        nonlocal depth
        depth-=1;builder.end(tag)

    parser=expat.ParserCreate('utf-8');parser.buffer_text=True
    parser.StartElementHandler,parser.EndElementHandler,parser.CharacterDataHandler=start,end,builder.data
    parser.StartDoctypeDeclHandler=parser.EntityDeclHandler=refuse
    parser.ExternalEntityRefHandler=parser.ProcessingInstructionHandler=refuse
    try:
        parser.Parse(raw,True)
        return builder.close()
    except expat.ExpatError:raise ValueError(BROKEN) from None


def props(node):
    """Direct ``<property name=…>`` children; like MLT, the last one with a name wins."""
    return {p.get('name'):(p.text or '') for p in node if p.tag=='property' and p.get('name')}


def add(parent,tag,attributes=None,**values):
    """Append an element whose keyword arguments become MLT properties (``__`` stands for ``:``)."""
    node=ET.SubElement(parent,tag,attributes or {})
    put(node,{key.replace('__',':'):value for key,value in values.items()})
    return node


def put(node,values):
    for key,value in values.items():ET.SubElement(node,'property',{'name':key}).text=str(value)
    return node


# -- Clocks -----------------------------------------------------------------
def clock(frame,fps):
    """``hh:mm:ss.mmm`` as Kdenlive writes it; reading it back gives the same frame."""
    ms=round(frame*1000/fps)
    return f'{ms//3600000:02d}:{ms//60000%60:02d}:{ms//1000%60:02d}.{ms%1000:03d}'


def frames(text,fps):
    """An MLT time value: a frame count, ``hh:mm:ss.mmm`` or ``hh:mm:ss:ff``."""
    text=str(text).strip()
    if re.fullmatch(r'\d{1,10}',text):return int(text)
    if m:=re.fullmatch(r'(\d{1,3}):(\d{1,2}):(\d{1,2})(?:[.,](\d{1,9}))?',text):
        seconds=int(m[1])*3600+int(m[2])*60+int(m[3])+float('0.'+(m[4] or '0'))
        return math.floor(seconds*fps+.5)
    if m:=re.fullmatch(r'(\d{1,3}):(\d{1,2}):(\d{1,2})[:;](\d{1,2})',text):
        return (int(m[1])*3600+int(m[2])*60+int(m[3]))*fps+int(m[4])
    raise ValueError(BAD_TIME)


def number(value,places=6):
    text=f'{round(value,places):.{places}f}'.rstrip('0').rstrip('.')
    return '0' if text in ('','-0') else text


# -- Keyframes --------------------------------------------------------------
# The mark before "=" is the interpolation from that key to the next one.  Letters exist since
# MLT 7.22; "c" (sinusoidal in and out) differs from our smooth curve by about one percent.
MARKS={'linear':'','hold':'|','easeIn':'d','easeOut':'e','smooth':'c'}
EASES={'':'linear','|':'hold','!':'hold','d':'easeIn','e':'easeOut','c':'smooth'}
KEYFRAME=re.compile(r'(-?[0-9:.,]+)\s*([^0-9\s=]?)=(.*)',re.S)


def keyframes(text,fps,length):
    """``(rows, exact)``; rows are ``(frame, ease, value text)``, one row for a constant."""
    rows={};exact=True
    parts=[part.strip() for part in text.split(';') if part.strip()]
    if len(parts)>MAX_KEYS:raise ValueError(TOO_BIG)
    if len(parts)==1 and '=' not in parts[0]:return [(0,'linear',parts[0])],True
    for part in parts:
        m=KEYFRAME.fullmatch(part)
        if not m:raise ValueError('Kdenlive 키프레임을 읽을 수 없어요.')
        at=length-frames(m[1][1:],fps) if m[1].startswith('-') else frames(m[1],fps)
        ease=EASES.get(m[2]);exact=exact and ease is not None
        rows[at]=(at,ease or ('smooth' if m[2] in '~$-' else 'linear'),m[3].strip())
    return [rows[at] for at in sorted(rows)],exact


def eased(key,u):
    """Progress 0–1 through the segment that starts at a Cut Studio key."""
    mode=key.get('ease','linear')
    if mode=='hold':return 0.0
    extra=()
    if mode=='bezier':extra=(key['bezier1'],key['bezier2'],key.get('bezierTime1',1/3),key.get('bezierTime2',2/3))
    lo,hi=key.get('curveA',0),key.get('curveB',1)
    first,last=_ease(mode,lo,*extra),_ease(mode,hi,*extra)
    return (_ease(mode,lo+(hi-lo)*u,*extra)-first)/(last-first) if abs(last-first)>1e-12 else u


class Curve:
    """One animated value of a clip: keys at whole frames, evaluated like our renderer."""
    def __init__(self,keys,field,length,default):
        self.keys=[(round(k['t']*length),k[field],k) for k in keys or []] or [(0,default,{'ease':'linear'})]

    def at(self,frame):
        if frame<=self.keys[0][0]:return self.keys[0][1]
        for (a,va,key),(b,vb,_) in zip(self.keys,self.keys[1:]):
            if frame<b:return va+(vb-va)*eased(key,(frame-a)/(b-a))
        return self.keys[-1][1]

    def segment(self,a,b):
        """Interpolation between two frames: a mark name, None when it is constant, or 'bake'."""
        for (left,va,key),(right,vb,_) in zip(self.keys,self.keys[1:]):
            if left<=a and b<=right:
                mode=key.get('ease','linear')
                if va==vb:return None
                if mode=='linear' and 'curveA' not in key:return 'linear'
                if mode=='hold':return 'hold' if b==right else None
                return mode if (left,right)==(a,b) and mode in MARKS and 'curveA' not in key else 'bake'
        return None


def pieces(curves):
    """``(first, last, mark name)`` for every stretch between keys; 'bake' when no mark fits all curves."""
    stops=sorted({key[0] for curve in curves for key in curve.keys});out=[]
    for a,b in zip(stops,stops[1:]):
        kinds={curve.segment(a,b) for curve in curves}-{None}
        out.append((a,b,kinds.pop() if len(kinds)==1 else 'bake' if kinds else 'linear'))
    return stops[-1],out


def rough(curves):
    return any(kind=='bake' for _,_,kind in pieces(curves)[1])


def animate(curves,fps,value,losses,name):
    """MLT animation text for values that move together, for example the parts of a rectangle."""
    end,parts=pieces(curves);out=[]
    for a,b,kind in parts:
        if kind=='bake':
            # Straight pieces, at most one per frame, follow a curve no single mark can describe.
            out+=[(frame,'') for frame in range(a,b,max(1,math.ceil((b-a)/120)))];losses.add('curve',name)
        else:
            out.append((a,MARKS[kind]))
            if kind=='smooth':losses.add('smooth',name)
    out.append((end,''))
    return ';'.join(f'{clock(frame,fps)}{mark}={value(frame)}' for frame,mark in out)


# -- Titles -----------------------------------------------------------------
# Kdenlive places a text box by its top edge and font metrics, we place a baseline.  Both
# directions use the same nominal metrics, so our own titles return unchanged.
ASCENT,LINE=.92,1.2
ALIGN={'left':'1','right':'2','center':'4'}


def first_baseline(size,spacing,rows):
    return size*.32-(rows-1)/2*(size+spacing)


def title_document(clip,width,height,length):
    size=clip['fontSize'];look=title_typography.normalize(clip)
    text='\n'.join(title_typography.lines(clip['text']));spacing=look['lineSpacing']
    color=','.join(str(int(clip['color'][i:i+2],16)) for i in (1,3,5))+',255'
    root=ET.Element('kdenlivetitle',{'duration':str(length),'LC_NUMERIC':'C','width':str(width),'height':str(height),'out':str(length-1)})
    item=ET.SubElement(root,'item',{'type':'QGraphicsTextItem','z-index':'0'})
    left={'left':width/2,'center':0,'right':-width/2}[look['textAlign']]
    top=height/2+first_baseline(size,spacing,text.count('\n')+1)-ASCENT*size
    place=ET.SubElement(item,'position',{'x':number(left,3),'y':number(top,3)})
    ET.SubElement(place,'transform',{'zoom':'100'}).text='1,0,0,0,1,0,0,0,1'
    ET.SubElement(item,'content',{'font':look['fontFamily'],'font-pixel-size':str(size),'font-weight':'400','font-italic':'0',
        'font-underline':'0','font-color':color,'font-outline':'0','font-outline-color':'0,0,0,255','letter-spacing':'0',
        'line-spacing':str(round(size+spacing-LINE*size)),'alignment':ALIGN[look['textAlign']],'tab-width':'80',
        'shadow':'0;#64000000;3;3;3','typewriter':'0;2;1;0;0','box-width':str(width),
        'box-height':str(round((size+spacing)*(text.count('\n')+1)))}).text=text
    for tag in ('startviewport','endviewport'):ET.SubElement(root,tag,{'rect':f'0,0,{width},{height}'})
    ET.SubElement(root,'background',{'color':'0,0,0,0'})
    return ET.tostring(root,encoding='unicode')


def decimal(value,default=0.0):
    try:result=float(value)
    except (TypeError,ValueError):return default
    return result if math.isfinite(result) else default


def read_title(source,width,height,losses,name):
    """The first text of a Kdenlive title as Cut Studio title fields, or None without text."""
    root=parse_xml(source,512*1024,4000)
    if root.tag!='kdenlivetitle':raise ValueError('제목 문서를 읽을 수 없어요.')
    fit=min(width/(decimal(root.get('width')) or width),height/(decimal(root.get('height')) or height))
    items=[node for node in root if node.tag=='item']
    texts=[node for node in items if node.get('type')=='QGraphicsTextItem' and (node.findtext('content') or '').strip()]
    if len(items)>len(texts[:1]):losses.add('title-items',name,len(items)-len(texts[:1]))
    background=(root.find('background').get('color') if root.find('background') is not None else '') or ''
    if background.split(',')[-1:] not in ([''],['0']):losses.add('title-items',name)
    views=[root.find(tag).get('rect') for tag in ('startviewport','endviewport') if root.find(tag) is not None]
    if len(set(views))>1:losses.add('title-style',name)
    if not texts:return None
    content=texts[0].find('content');place=texts[0].find('position')
    text=(content.text or '').replace('\r\n','\n').replace('\r','\n')
    kept='\n'.join(title_typography.lines(''.join(x for x in text if ord(x)>=32 or x in '\n\t')))[:240]
    if kept!=text:losses.add('title-text',name)
    raw=(decimal(content.get('font-pixel-size')) or decimal(content.get('font-size'))*4/3 or 60)*fit
    size=max(16,min(240,round(raw)))
    if abs(size-raw)>.5:losses.add('title-size',name)
    family=content.get('font') or ''
    if family not in title_typography.FONTS:
        losses.add('title-font',f'{name} ({family[:60]})');family=title_typography.DEFAULT_FONT
    rgba=[max(0,min(255,round(decimal(v,255)))) for v in (content.get('font-color') or '255,255,255,255').split(',')[:4]]
    rgba+=[255]*(4-len(rgba))
    transform=(place.findtext('transform') or '').replace(' ','') if place is not None else ''
    styled=(content.get('font-italic','0')!='0' or content.get('font-underline','0')!='0' or decimal(content.get('font-outline'))>0
        or content.get('shadow','0').split(';')[0] not in ('','0') or decimal(content.get('letter-spacing'))
        or content.get('typewriter','0').split(';')[0] not in ('','0') or decimal(content.get('font-weight'),400) not in (0,50,400)
        or content.get('gradient') or transform not in ('','1,0,0,0,1,0,0,0,1'))
    if styled:losses.add('title-style',name)
    align={v:k for k,v in ALIGN.items()}.get(content.get('alignment'),'left')
    box=decimal(content.get('box-width'))*fit
    left,top=(decimal(place.get(axis))*fit if place is not None else 0 for axis in 'xy')
    spacing=max(0,min(120,round(decimal(content.get('line-spacing'))*fit+LINE*size-size)))
    anchor={'left':0,'center':box/2,'right':box}[align]
    middle=top+ASCENT*size-first_baseline(size,spacing,kept.count('\n')+1)
    return {'text':kept,'fontSize':size,'fontFamily':family,'textAlign':align,'lineSpacing':spacing,
            'color':'#'+''.join(f'{v:02x}' for v in rgba[:3]),'x':(left+anchor)/width,'y':middle/height,'opacity':round(rgba[3]/255,6)}


# -- What a conversion changes ----------------------------------------------
# code: (the item stays but changes, Korean, English)
LOSSES={
    'field':(False,'Kdenlive에 없는 클립 설정','Clip settings Kdenlive does not have'),
    'effect':(False,'옮길 수 없는 효과','Effects that cannot be carried over'),
    'root':(False,'옮길 수 없는 프로젝트 설정','Project settings that cannot be carried over'),
    'track':(False,'옮길 수 없는 트랙 설정·트랙 효과','Track settings and track effects'),
    'marker':(False,'마커의 색·설명·길이','Marker colours, comments and lengths'),
    'transition':(True,'다른 모양의 전환은 디졸브로 바뀌어요','Other transition shapes become a dissolve'),
    'mix-audio':(True,'전환 구간의 소리는 교차 페이드로 바뀌어요','Sound under a transition becomes a crossfade'),
    'smooth':(True,'부드러운 키프레임은 거의 같은 사인 곡선으로 바뀌어요 (차이 약 1%)','Smooth keyframes become a nearly equal sine curve (about 1%)'),
    'curve':(True,'키프레임 곡선을 짧은 직선으로 나눴어요','Keyframe curves are split into short straight pieces'),
    'speed-start':(True,'배속 클립의 원본 시작점을 가장 가까운 프레임으로 맞췄어요','The source start of a speed clip is rounded to the nearest frame'),
    'captions':(True,'자막 트랙은 SRT 파일로 따로 저장돼요 (글자 모양과 위치는 빠져요)','Caption tracks are saved as separate SRT files (without style and position)'),
    'title-metrics':(True,'제목의 세로 위치와 줄 간격은 글꼴에 따라 조금 달라질 수 있어요','Title height and line spacing can shift slightly with the font'),
    'clip':(False,'가져올 수 없는 종류의 클립 (자리는 비워 둬요)','Clips of a kind that cannot be imported (their place stays empty)'),
    'nested':(False,'다른 시퀀스를 넣은 클립 (자리는 비워 둬요)','Clips that contain another sequence (their place stays empty)'),
    'title-mix':(False,'제목과 이어진 전환 (앞 클립을 겹친 만큼 줄여요)','Transitions with a title (the earlier clip is shortened)'),
    'unused':(False,'어느 시퀀스에도 없고 연결되지 않은 미디어','Unconnected media that no sequence uses'),
    'composition':(False,'트랙 사이 합성·와이프','Compositions between tracks'),
    'master':(False,'시퀀스 전체에 걸린 효과','Effects on the whole sequence'),
    'speed':(True,'지원하지 않는 속도는 100%로 바뀌어요','Unsupported speeds become 100%'),
    'keyframes':(True,'옮길 수 없는 키프레임은 첫 값으로 고정돼요','Keyframes that cannot be carried over keep their first value'),
    'range':(True,'범위를 벗어난 값은 가장 가까운 값으로 바뀌어요','Values out of range become the nearest allowed value'),
    'stretch':(True,'가로세로를 따로 늘인 크기는 비율을 유지한 크기로 바뀌어요','Stretched sizes keep their aspect ratio'),
    'fade-black':(True,'검정에서 시작하거나 끝나는 페이드는 투명 페이드로 바뀌어요','Fades from or to black become transparent fades'),
    'groups':(False,'클립 그룹','Clip groups'),
    'subtitles':(False,'자막 (SRT로 저장한 뒤 자막 가져오기를 쓰세요)','Subtitles (save them as SRT and use the caption import)'),
    'source-markers':(False,'미디어에 붙은 마커와 구간','Markers and zones on media'),
    'title-items':(False,'제목의 도형·그림·배경·두 번째 글자 상자','Shapes, pictures, backgrounds and further texts of a title'),
    'title-style':(False,'제목의 테두리·그림자·굵기·기울임·움직임','Title outlines, shadows, weight, slant and movement'),
    'title-font':(True,'이 앱에 없는 제목 글꼴은 기본 글꼴로 바뀌어요','Title fonts this app does not have become the default font'),
    'title-size':(True,'제목 크기를 16–240px 범위로 맞췄어요','Title size is limited to 16–240 px'),
    'title-text':(True,'긴 제목은 240자·16줄까지만 가져와요','Long titles keep 240 characters and 16 lines'),
}


MAX_ROWS=200


class Losses:
    """Counts every change with the names of a few affected items.

    ``label`` splits a code into one row per setting, for example per clip field.
    """
    def __init__(self):
        self.rows={}

    def add(self,code,name='',count=1,label=None):
        # Labels can come from the file: keep each one short and their number bounded.
        if label:label=tuple(str(part)[:80] for part in label)
        if (code,label) not in self.rows and len(self.rows)>=MAX_ROWS:label=None
        row=self.rows.setdefault((code,label),[0,[]]);row[0]+=count
        name=str(name)[:120]
        if name and name not in row[1] and len(row[1])<6:row[1].append(name)

    def merge(self,other):
        for (code,label),(count,names) in other.rows.items():
            for name in names:self.add(code,name,0,label)
            self.add(code,'',count,label)

    def report(self):
        rows=[]
        for code,(changed,ko,en) in LOSSES.items():
            for (key,label),(count,names) in self.rows.items():
                if key!=code:continue
                extra=label or ('','')
                rows.append({'code':code,'changed':changed,'count':count,'names':names,
                             'ko':ko+(f': {extra[0]}' if extra[0] else ''),'en':en+(f': {extra[1]}' if extra[1] else '')})
        return rows

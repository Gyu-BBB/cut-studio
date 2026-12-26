"""Bounded Final Cut Pro 7 XML (xmeml) interchange. Never opens a referenced path."""
from pathlib import PurePath
from urllib.parse import unquote, urlsplit
from collections import defaultdict
from fractions import Fraction
import math, re, unicodedata, uuid, xml.etree.ElementTree as ET
from marker_placement import MAX_MARKERS

PROFILES={(1920,1080),(1080,1920),(1080,1080),(1280,720),(720,1280),(720,720),(3840,2160),(2160,3840)}
FPS=(24,25,30,50,60)
ID=re.compile(r'[A-Za-z0-9_-]{1,64}\Z')
FEATURES={'effects':None,'x':.5,'y':.5,'endX':None,'endY':None,'scale':1,'rotation':0,'opacity':1,'brightness':0,
          'volume':1,'contrast':1,'saturation':1,'maskShape':'none','cropTop':0,'cropBottom':0,'cropLeft':0,'cropRight':0,
          'fadeIn':0,'fadeOut':0,'audioFadeIn':0,'audioFadeOut':0,'keyframes':None,'motionKeys':None,'maskPath':None}

def child(parent, tag, value=None, **attrs):
    n=ET.SubElement(parent,tag,attrs)
    if value is not None: n.text=str(value)
    return n

def rate(parent, fps):
    n=child(parent,'rate');child(n,'timebase',fps);child(n,'ntsc','FALSE')

def settings(parent,w,h,fps):
    n=child(parent,'samplecharacteristics');rate(n,fps)
    child(n,'width',w);child(n,'height',h)
    child(n,'anamorphic','FALSE');child(n,'pixelaspectratio','square');child(n,'fielddominance','none')

ALIGNMENT = {'left': 1, 'center': 2, 'right': 3}
TITLE_STYLE = {'fontFamily': 'Apple SD Gothic Neo', 'fontSize': 64, 'textAlign': 'center', 'color': '#ffffff'}
EXTRA_EFFECTS = {'audioFX': None, 'transformKeys': None, 'maskKeys': None, 'maskFeather': 0, 'maskInvert': False,
                 'lutId': None, 'exposure': 0, 'temperature': 0, 'tint': 0, 'blendMode': 'normal',
                 'transition': None, 'audioCrossfade': None, 'ratePercent': 100, 'speedCurve':None, 'freezeFrame': None}

def nondefault(c, defaults):
    return any(c.get(k, default)!=default and (default is not None or bool(c.get(k))) for k,default in defaults.items())

def title_safe(text):
    return isinstance(text,str) and len(text)<=240 and 1<=len(text.split('\n'))<=16 and bool(text.strip()) and all(
        ch in ('\n','\t') or (ord(ch)>=32 and unicodedata.category(ch)[0]!='C') for ch in text)

def effect_fields(effect, name, ident, category, kind, lane):
    for k,v in [('name',name),('effectid',ident),('effectcategory',category),('effecttype',kind),('mediatype',lane)]:
        child(effect,k,v)

def parameter(effect, ident, label, value):
    p=child(effect,'parameter');child(p,'parameterid',ident);child(p,'name',label)
    element=child(p,'value')
    if isinstance(value,dict):
        for k,v in value.items():child(element,k,v)
    else:element.text=str(value)

def export_title(track,c,fps,start,end):
    title=child(track,'generatoritem',id='cut-title-'+c['id'])
    child(title,'name','Text');child(title,'duration',end-start);rate(title,fps)
    for k,v in [('in',0),('out',end-start),('start',start),('end',end),('enabled','TRUE'),('alphatype','black')]:
        child(title,k,v)
    e=child(title,'effect')
    effect_fields(e,'Text','Text','Text','generator','video')
    values={**TITLE_STYLE,**c}
    rgb={k:int(values['color'][i:i+2],16) for k,i in [('red',1),('green',3),('blue',5)]}
    for k,n,v in [('str','Text',c['text']),('fontname','Font',values['fontFamily']),('fontsize','Size',values['fontSize']),
                  ('fontstyle','Style',1),('fontalign','Alignment',ALIGNMENT[values['textAlign']]),
                  ('fontcolor','Font Color',{'alpha':255,**rgb}),('origin','Origin',{'horiz':0,'vert':0})]:
        parameter(e,k,n,v)
    child(child(title,'sourcetrack'),'mediatype','video')

def export_audio_gain(node, value):
    e=child(child(node,'filter'),'effect')
    effect_fields(e,'Audio Levels','audiolevels','audiolevels','audiolevels','audio')
    parameter(e,'level','Level',value)

def safe_parameter_map(e):
    params={}
    if e is None or e.find('.//keyframe') is not None or e.find('appspecificdata') is not None:
        return None
    for p in e.findall('parameter'):
        key=p.findtext('parameterid','').strip()
        if not key or key in params or len(p.findall('value'))!=1 or p.find('appspecificdata') is not None:
            return None
        params[key]=p.find('value')
    return params

def export_warning(warnings, kind):
    warnings[kind]+=1

def import_title(ci, warnings):
    e=ci.find('effect')
    if e is None or e.findtext('effectid')!='Text' or e.findtext('effecttype')!='generator' or e.findtext('mediatype')!='video':
        export_warning(warnings,'title-generator')
        return None
    fields=safe_parameter_map(e)
    if fields is None:
        export_warning(warnings,'title-generator')
        return None
    data=fields.get('str')
    text=data.text.replace('\r\n','\n').replace('\r','\n') if data is not None and not len(data) and data.text else ''
    if not title_safe(text):
        export_warning(warnings,'title-generator')
        return None
    r=dict(text=text,**TITLE_STYLE)
    def scalar(key):
        e=fields.get(key)
        return e.text if e is not None and not len(e) else None
    family=scalar('fontname')
    if family and len(family)<=80 and re.fullmatch(r"[^\W_][\w .,'()+\-]{0,79}",family.strip()):
        r['fontFamily']=family.strip()
    elif 'fontname' in fields:export_warning(warnings,'title-font')
    size=_int(scalar('fontsize'))
    if size is not None and 16<=size<=240:r['fontSize']=size
    elif 'fontsize' in fields:export_warning(warnings,'title-size')
    align=_int(scalar('fontalign'))
    if align in ALIGNMENT.values():r['textAlign']=next(k for k,v in ALIGNMENT.items() if v==align)
    elif 'fontalign' in fields:export_warning(warnings,'title-alignment')
    if 'fontcolor' in fields:
        color=fields['fontcolor']; rgb=[_int(color.findtext(k)) for k in ('red','green','blue')]
        if all(n is not None and 0<=n<=255 for n in rgb):
            r['color']='#'+''.join(f'{n:02x}' for n in rgb)
        else:export_warning(warnings,'title-color')
        if _int(color.findtext('alpha','255'))!=255:export_warning(warnings,'title-alpha')
    if ('fontstyle' in fields and _int(scalar('fontstyle'))!=1):export_warning(warnings,'title-style')
    if 'origin' in fields and any(fields['origin'].findtext(k) not in ('0','0.0','0.00','0.0000') for k in ('horiz','vert')):
        export_warning(warnings,'title-layout')
    for k in fields.keys()-{'str','fontname','fontsize','fontalign','fontcolor','origin','fontstyle'}:
        export_warning(warnings,'title-other')
    for _ in ci.findall('filter'):export_warning(warnings,'title-other')
    return r

def import_audio_gain(filters):
    if len(filters)!=1:return None
    f=filters[0];e=f.find('effect');p=safe_parameter_map(e)
    if (not _flag(f,'enabled') or f.findtext('start','-1')!='-1' or f.findtext('end','-1')!='-1'
        or p is None or set(p)!={'level'} or len(p['level']) or e.findtext('effectid')!='audiolevels'
        or e.findtext('effecttype')!='audiolevels' or e.findtext('mediatype')!='audio'
        or _flag(e,'pproBypass','FALSE')):
        return None
    try:value=float(p['level'].text)
    except (TypeError,ValueError):return None
    return value if math.isfinite(value) and 0<=value<=2 else None

def marker_name(text):
    # Native marker names are bounded by save validation; refuse instead of
    # silently shortening or substituting any of those characters in XML.
    return (isinstance(text,str) and 1<=len(text)<=80 and text==text.strip()
            and text==text.strip(' .') and not any(ch in '/\\:' or unicodedata.category(ch)[0]=='C' for ch in text))


def export_point_markers(seq,markers,fps,duration,warnings):
    emitted=0
    for item in markers:
        name=item.get('name')
        time=item.get('time')
        start=round(time*fps) if type(time) in (int,float) and math.isfinite(time) else -1
        if emitted>=MAX_MARKERS or not 0<=start<=duration or abs(start-time*fps)>1e-7 or not marker_name(name):
            export_warning(warnings,'xml-point-markers')
            continue
        node=child(seq,'marker')
        child(node,'name',name);child(node,'in',start);child(node,'out',-1)
        emitted+=1


def import_point_markers(root,seq,fps,duration,warnings):
    rows=[]
    markers=seq.findall('marker')
    nested=sum(1 for _ in root.iter('marker'))-len(markers)
    if nested:warnings['xml-clip-markers']+=nested
    for m in markers:
        fields=defaultdict(list)
        for item in m:fields[item.tag].append(item)
        names=('name','in','out')
        if (root.get('version') not in ('4','5') or len(rows)>=MAX_MARKERS or m.attrib
            or any(len(fields[k])!=1 for k in names) or any(len(v)>1 for v in fields.values())
            or not fields.keys()<={'name','in','out','comment','color'}
            or any(len(fields[k][0]) or fields[k][0].attrib for k in names)):
            export_warning(warnings,'xml-point-markers')
            continue
        title=m.findtext('name')
        start=_int(m.findtext('in'));end=_int(m.findtext('out'))
        if start is None or end!=-1 or not 0<=start<=duration or not marker_name(title):
            export_warning(warnings,'xml-point-markers')
            continue
        if (m.findtext('comment','').strip() or any(c.attrib or len(c) for c in fields.get('comment',()))
                or 'color' in fields):
            export_warning(warnings,'xml-marker-annotations')
        rows.append({'id':uuid.uuid4().hex,'name':title,'time':start/fps})
    return rows

TRACK_LOCK_ERROR='XML 트랙 잠금 상태가 중복되거나 지원되지 않거나, 유지되지 않는 트랙에 있어요. 잠금 상태를 보존할 수 있는 컷과 연결 오디오를 사용하세요.'


def native_track_lock(track):
    value=track.get('locked',False)
    if type(value) is not bool:raise ValueError(TRACK_LOCK_ERROR)
    return value


def xml_track_lock(track):
    fields=track.findall('locked')
    # Only the direct, exact Apple track child represents this native lock.
    # Reject lock-like descendants in unsupported nested track/data wrappers
    # instead of silently treating the explicit declaration as absent.
    if any(c.tag.rsplit('}',1)[-1].lower()=='locked' and c not in fields for c in track.iter() if c is not track):
        raise ValueError(TRACK_LOCK_ERROR)
    if not fields:return False  # Apple specifies absent lock as FALSE.
    if len(fields)!=1 or fields[0].attrib or len(fields[0]) or (fields[0].tail or '').strip():
        raise ValueError(TRACK_LOCK_ERROR)
    value=(fields[0].text or '').strip()
    if not re.fullmatch(r'(?:TRUE|FALSE)',value,re.I|re.ASCII):raise ValueError(TRACK_LOCK_ERROR)
    return value.upper()=='TRUE'


def preserve_track_locks(project,expected):
    try:
        rows=project['tracks']
        actual={t['id']:native_track_lock(t) for t in rows}
        if len(rows)!=len(actual) or actual!=expected:raise ValueError(TRACK_LOCK_ERROR)
    except (KeyError,TypeError,AttributeError):raise ValueError(TRACK_LOCK_ERROR) from None


LINKED_AUDIO_ERROR='연결 오디오는 동일한 속도·시작·길이·소스 구간이며 서로 가리키는 영상·음성 한 쌍만 별도 편집 트랙으로 가져올 수 있어요.'


def write_links(descriptors,video_id,audio_id):
    for owner in (video_id,audio_id):
        for linked in (video_id,audio_id):
            _,lane,ti,ci=descriptors[linked]
            item=child(descriptors[owner][0],'link')
            for key,val in [('linkclipref',linked),('mediatype',lane),('trackindex',ti),('clipindex',ci)]:
                child(item,key,val)


def verified_pair(video,audio):
    return (video is not None and audio.get('avPeerId')==video.get('id') and video.get('avPeerId')==audio.get('id')
            and audio.get('avOriginId')==video.get('id') and video.get('kind')=='video' and video.get('audioDetached')
            and all(video.get(k)==audio.get(k) for k in ('assetId','start','duration','sourceIn')))


def linked_lane_pair(video,audio,meta,fps):
    vn,vc=video; an,ac=audio
    identities={vn.get('id'),an.get('id')}
    if len(identities)!=2 or any(not x or not ID.fullmatch(x) for x in identities):
        raise ValueError(LINKED_AUDIO_ERROR)
    for node in (vn,an):
        if _int(node.findtext('rate/timebase'),fps)!=fps or _flag(node,'rate/ntsc','FALSE'):
            raise ValueError(LINKED_AUDIO_ERROR)
        start,end,sin,sout=(_int(node.findtext(k)) for k in ('start','end','in','out'))
        if None in (start,end,sin,sout) or sout-sin!=end-start:
            raise ValueError(LINKED_AUDIO_ERROR)
        links=node.findall('link')
        if len(links)!=2 or {l.findtext('linkclipref') for l in links}!=identities:
            raise ValueError(LINKED_AUDIO_ERROR)
        for l in links:
            ident=l.findtext('linkclipref')
            if ((l.findtext('mediatype'),_int(l.findtext('trackindex')),_int(l.findtext('clipindex')))!=meta[ident]
                or _int(l.findtext('groupindex','1'))!=1):
                raise ValueError(LINKED_AUDIO_ERROR)
    if (ac['assetId']!=vc['assetId'] or any(vc[k]!=ac[k] for k in ('start','duration','sourceIn'))
        or an.findtext('sourcetrack/mediatype')!='audio' or an.findtext('sourcetrack/trackindex')!='1'):
        raise ValueError(LINKED_AUDIO_ERROR)
    vc.update(audioDetached=True,avPeerId=ac['id'])
    ac.update(audioFromVideo=True,avOriginId=vc['id'],avPeerId=vc['id'])


def export_xml(project, read_asset, verified_channels=None):
    fps=project['fps']; frame=lambda s:round(s*fps)
    locks={t['id']:native_track_lock(t) for t in project['tracks']}
    root=ET.Element('xmeml',version='5')
    seq=child(root,'sequence',id='cut-studio-sequence')
    child(seq,'name',project['name'])
    duration=max((frame(c['start']+c['duration']) for c in project['clips']),default=0)
    child(seq,'duration',duration)
    rate(seq,fps)
    origin=_project_origin(project,duration)
    tc=child(seq,'timecode');rate(tc,fps);child(tc,'string',_tc_label(origin,fps));child(tc,'frame',origin);child(tc,'displayformat','NDF')
    media=child(seq,'media');v=child(media,'video');a=child(media,'audio')
    settings(child(v,'format'),project['width'],project['height'],fps)
    am=child(child(a,'format'),'samplecharacteristics');child(am,'depth',16);child(am,'samplerate',48000);child(a,'numOutputChannels',2)
    asset_cache={}; full_files=set(); effects=0; titles=0; titles_written=0; warnings=defaultdict(int)
    source_audio={}
    def item(track,c,lane,index,identity):
        ca,path=asset_cache[c['assetId']]
        node=child(track,'clipitem',id=identity)
        child(node,'name',ca['name']);child(node,'enabled','TRUE')
        source_length=max(1,frame(ca['duration']))
        start,end=frame(c['start']),frame(c['start']+c['duration'])
        source=frame(c['sourceIn'])
        if ca['type']=='image':source_length=max(source_length,end-start)
        child(node,'duration',source_length);rate(node,fps)
        for key,val in [('start',start),('end',end),('in',source),('out',source+end-start)]:child(node,key,val)
        file=child(node,'file',id='cs-'+ca['id'])
        if ca['id'] not in full_files:
            full_files.add(ca['id']);child(file,'name',ca['name']); child(file,'pathurl',path.absolute().as_uri())
            rate(file,fps);child(file,'duration',source_length)
            m=child(file,'media')
            if ca['type']!='audio':settings(child(m,'video'),ca['width'],ca['height'],fps)
            if ca.get('hasAudio'):
                au=child(m,'audio');ch=child(au,'samplecharacteristics');child(ch,'depth',16);child(ch,'samplerate',48000);child(au,'channelcount',(verified_channels or {}).get(ca['id'],1 if ca.get('aafMonoSource') is True else 2))
        if ca['type']=='image':child(node,'stillframe','TRUE')
        st=child(node,'sourcetrack');child(st,'mediatype',lane);child(st,'trackindex',1)
        return node
    tracks={'visual':0,'audio':0}; native_audio=[]; linked_audio=[]
    native_ids={c['id']:c for c in project['clips']}
    descriptors={}
    for t in project['tracks']:
        lane='video' if t['type']=='visual' else 'audio'
        tr=child(v if lane=='video' else a,'track')
        tracks[t['type']]+=1;ti=tracks[t['type']]
        child(tr,'name',t['name']);child(tr,'enabled','FALSE' if t.get('muted') else 'TRUE');child(tr,'locked','TRUE' if locks[t['id']] else 'FALSE')
        if t.get('audioGainDb') or t.get('audioSolo'):export_warning(warnings,'track-mix')
        for c in sorted((c for c in project['clips'] if c['trackId']==t['id']),key=lambda c:c['start']):
            if c['kind']=='text':
                if not title_safe(c.get('text')):
                    titles+=1;export_warning(warnings,'title-generator')
                    continue
                start,end=frame(c['start']),frame(c['start']+c['duration'])
                export_title(tr,c,fps,start,end);titles_written+=1
                if nondefault(c,{**FEATURES,**EXTRA_EFFECTS,'lineSpacing':8}) or t.get('role')=='caption':
                    effects+=1;export_warning(warnings,'title-layout')
                continue
            if c.get('audioFromVideo'):
                peer=native_ids.get(c.get('avPeerId'))
                if not verified_pair(peer,c):
                    effects+=1;export_warning(warnings,'linked-audio');continue
                linked_audio.append(('cut-'+peer['id'],'cut-'+c['id']))
            aid=c['assetId']
            if aid not in asset_cache:asset_cache[aid]=read_asset(aid)
            defaults={**FEATURES,**EXTRA_EFFECTS}
            if c['kind']=='audio':defaults.pop('volume',None)
            if nondefault(c,defaults):
                effects+=1;export_warning(warnings,'audio-filter' if lane=='audio' else 'video-filter')
            identity='cut-'+c['id']; ci=len(tr.findall('clipitem'))+1
            ni=item(tr,c,lane,ti,identity);descriptors[identity]=(ni,lane,ti,ci)
            if c['kind']=='audio' and c.get('volume',1)!=1:export_audio_gain(ni,c['volume'])
            if lane=='video' and asset_cache[aid][0].get('hasAudio') and c.get('volume',1)>0 and not c.get('audioDetached'):
                native_audio.append((t,c,identity))
        if locks[t['id']] and not (tr.findall('clipitem') or tr.findall('generatoritem')):
            raise ValueError(TRACK_LOCK_ERROR)
    for t,c,identity in native_audio:
        if t['id'] not in source_audio:
            atr=child(a,'track'); tracks['audio']+=1
            source_audio[t['id']]=(atr,tracks['audio'])
            child(atr,'name',t['name']+' · Source audio');child(atr,'enabled','FALSE' if t.get('muted') else 'TRUE');child(atr,'locked','TRUE' if locks[t['id']] else 'FALSE')
        atr,ai=source_audio[t['id']]; aci=len(atr.findall('clipitem'))+1
        a_id='source-audio-'+c['id']
        an=item(atr,c,'audio',ai,a_id);descriptors[a_id]=(an,'audio',ai,aci)
        write_links(descriptors,identity,a_id)
    for video_id,audio_id in linked_audio:write_links(descriptors,video_id,audio_id)
    if not descriptors and not titles_written:raise ValueError('지원하는 XML 컷이나 제목이 없어요.')
    export_point_markers(seq,project.get('markers',[]),fps,duration,warnings)
    if project.get('exportRange'):warnings['export-range']=1
    ET.indent(root)
    body='<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE xmeml>\n'+ET.tostring(root,encoding='unicode')
    return {'xml':body,'titlesOmitted':titles,'effectsOmitted':effects,'omittedItems':dict(warnings)}

def _parse(value):
    if not isinstance(value,str) or not value or len(value)>1_500_000:raise ValueError('XML 파일은 1.5MB 이하만 지원해요.')
    value=re.sub(r'<!DOCTYPE\s+xmeml\s*>','',value,count=1,flags=re.I)
    if re.search(r'<!\s*(DOCTYPE|ENTITY)\b',value,re.I):raise ValueError('외부 정의 또는 XML 개체는 지원하지 않아요.')
    try: root=ET.fromstring(value)
    except (ET.ParseError,ValueError) as exc:raise ValueError('FCP 7 XML을 읽을 수 없어요.') from exc
    if root.tag!='xmeml' or sum(1 for _ in root.iter())>16000:raise ValueError('FCP 7 XML(xmeml) 한 개만 지원해요.')
    return root

def _int(value, fallback=None):
    s=str(value).strip()
    return int(s) if re.fullmatch(r'-?\d{1,9}',s) else fallback

def _flag(node,path,default='TRUE'):
    return str(node.findtext(path,default)).strip().upper() in ('TRUE','1','YES')

def _basename(value):
    if not value:return ''
    try: value=urlsplit(value).path if '://' in value else value
    except ValueError: return ''
    value=unquote(value)
    return unicodedata.normalize('NFC',value.replace('\\','/').rsplit('/',1)[-1]).casefold()

SOURCE_SPAN_ERROR='XML의 원본 인·아웃과 타임라인 길이가 달라요. 속도 변경 또는 시간 리매핑을 제거한 컷 버전을 사용하세요.'
SOURCE_GRID_ERROR='XML 원본 시작 위치를 현재 프로젝트 프레임 단위로 정확히 표현할 수 없어요.'
SOURCE_BOUND_ERROR='등록된 원본의 프레임 또는 샘플 범위를 XML 편집 구간이 벗어났어요.'
RELINK_CONFLICT='XML의 원본 경로 이름과 미디어 이름이 서로 다른 등록 파일을 가리켜요.'
NORMALIZED_TIMING_ERROR='XML 편집 구간을 현재 프로젝트에서 정확히 유지할 수 없어요. 원본 길이와 프레임 위치를 확인하세요.'
SEQUENCE_CLOCK_ERROR='XML 시퀀스 프레임 속도가 지원 범위와 맞지 않거나 모순돼요. 정수 24/25/30/50/60만 지원해요.'
SEQUENCE_GEOMETRY_ERROR='XML 시퀀스 해상도, 픽셀 비율 또는 필드 설정을 정확히 유지할 수 없어요.'
SEQUENCE_ORIGIN_ERROR='XML 시퀀스의 시작 타임코드를 정확히 유지할 수 없어요. 24/25/30fps 논드롭 시작값만 지원해요.'
SEQUENCE_LENGTH_ERROR='XML 시퀀스의 선언 길이와 유지되는 컷 또는 시작 타임코드가 맞지 않아요.'
ORIGIN_EXPORT_OTHER_ERROR='시작 타임코드를 이 교환 형식에 보존할 수 없어요. FCP 7 XML, 지원되는 OTIO 또는 오프라인 AAF를 사용하세요.'
NDF_ORIGIN_FPS=(24,25,30)


def _one(parent,tag,error,*,scalar=False):
    if parent is None:return None
    fields=parent.findall(tag)
    if len(fields)>1:raise ValueError(error)
    node=fields[0] if fields else None
    if node is not None and scalar and (node.attrib or len(node)):
        raise ValueError(error)
    return node


def _optional_text(node,tag,error):
    field=_one(node,tag,error,scalar=True)
    if field is None:return None
    if field.text is None or not field.text.strip():raise ValueError(error)
    return field.text.strip()


def _sequence_profile(seq):
    # Legacy absent sequence/rate/format declarations keep their existing
    # defaults. Explicit malformed or opposing fields must not be defaulted.
    try:clock=_clip_rate(seq,30)
    except ValueError:raise ValueError(SEQUENCE_CLOCK_ERROR) from None
    if clock.denominator!=1 or int(clock) not in FPS:raise ValueError(SEQUENCE_CLOCK_ERROR)
    fps=int(clock)
    media=_one(seq,'media',SEQUENCE_GEOMETRY_ERROR)
    video=_one(media,'video',SEQUENCE_GEOMETRY_ERROR)
    fmt=_one(video,'format',SEQUENCE_GEOMETRY_ERROR)
    characteristics=_one(fmt,'samplecharacteristics',SEQUENCE_GEOMETRY_ERROR)
    if characteristics is None:return 1920,1080,fps
    w,h=(_optional_text(characteristics,k,SEQUENCE_GEOMETRY_ERROR) for k in ('width','height'))
    w,h=(1920 if w is None else _int(w),1080 if h is None else _int(h))
    if (w,h) not in PROFILES:raise ValueError(SEQUENCE_GEOMETRY_ERROR)
    try:own=_clip_rate(characteristics,fps)
    except ValueError:raise ValueError(SEQUENCE_CLOCK_ERROR) from None
    if own!=fps:raise ValueError(SEQUENCE_CLOCK_ERROR)
    for field,allowed in (('anamorphic',{'FALSE','0','NO'}),('pixelaspectratio',{'SQUARE'}),
                          ('fielddominance',{'NONE'})):
        v=_optional_text(characteristics,field,SEQUENCE_GEOMETRY_ERROR)
        if v is not None and v.upper() not in allowed:raise ValueError(SEQUENCE_GEOMETRY_ERROR)
    return w,h,fps


def _tc_label(count,fps):
    seconds,frame=divmod(count,fps)
    hours,remaining=divmod(seconds,3600)
    minutes,seconds=divmod(remaining,60)
    return f'{hours:02}:{minutes:02}:{seconds:02}:{frame:02}'


def _sequence_origin(seq,fps):
    tc=_one(seq,'timecode',SEQUENCE_ORIGIN_ERROR)
    if tc is None:return 0
    # The exact, portable shape already written by the native xmeml writer.
    # Do not infer a conflicting clock from one of two different declarations.
    if (tc.attrib or (tc.text or '').strip() or
            sorted(c.tag for c in tc)!=['displayformat','frame','rate','string']):
        raise ValueError(SEQUENCE_ORIGIN_ERROR)
    rate_node=_one(tc,'rate',SEQUENCE_ORIGIN_ERROR)
    if (rate_node.attrib or (rate_node.text or '').strip() or
            sorted(c.tag for c in rate_node)!=['ntsc','timebase']):
        raise ValueError(SEQUENCE_ORIGIN_ERROR)
    try:clock=_clip_rate(tc,fps)
    except ValueError:raise ValueError(SEQUENCE_ORIGIN_ERROR) from None
    fmt=_optional_text(tc,'displayformat',SEQUENCE_ORIGIN_ERROR)
    label=_optional_text(tc,'string',SEQUENCE_ORIGIN_ERROR)
    frame_text=_optional_text(tc,'frame',SEQUENCE_ORIGIN_ERROR)
    count=int(frame_text) if frame_text and re.fullmatch(r'[0-9]{1,9}',frame_text) else -1
    if (clock!=fps or fmt!='NDF' or not 0<=count<86400*fps or
            label!=_tc_label(count,fps) or (count and fps not in NDF_ORIGIN_FPS)):
        raise ValueError(SEQUENCE_ORIGIN_ERROR)
    return count


def _project_origin(project,duration):
    if 'aafTimecode' not in project:return 0
    info=project['aafTimecode'];fps=project['fps']
    if (type(info) is not dict or set(info)!={'fps','startFrame'} or type(info['fps']) is not int
            or type(fps) is not int or info['fps']!=fps or fps not in NDF_ORIGIN_FPS or type(info['startFrame']) is not int
            or not 0<info['startFrame']<86400*fps or info['startFrame']+duration>86400*fps
            or project.get('edlExchange')):
        raise ValueError(SEQUENCE_ORIGIN_ERROR)
    return info['startFrame']


def _sequence_duration(seq,end,fps,origin,warnings):
    text=_optional_text(seq,'duration',SEQUENCE_LENGTH_ERROR)
    if text is None:duration=end
    else:
        duration=_int(text)
        if duration is None or not end<=duration<=1800*fps:raise ValueError(SEQUENCE_LENGTH_ERROR)
    if origin and (duration!=end or origin+duration>86400*fps):
        raise ValueError(SEQUENCE_LENGTH_ERROR)
    if duration!=end:
        # At zero origin the ordinary editor's end is the last retained
        # clip. Disclose the unrepresented tail and do not put markers there.
        warnings['xml-sequence-tail']+=1
    return end



def _clip_rate(ci,fps):
    error='소스 프레임 속도가 잘못됐어요.'
    rates=ci.findall('rate')
    if len(rates)>1:raise ValueError(error)
    if rates:
        for field in ('timebase','ntsc'):
            nodes=rates[0].findall(field)
            if len(nodes)>1 or any(n.attrib or len(n) for n in nodes):raise ValueError(error)
    own_fps=_int(ci.findtext('rate/timebase',str(fps)))
    ntsc=ci.findtext('rate/ntsc','FALSE').strip().upper()
    if own_fps is None or not 1<=own_fps<=240 or ntsc not in ('TRUE','1','YES','FALSE','0','NO'):
        raise ValueError(error)
    return Fraction(own_fps*1000,1001) if ntsc in ('TRUE','1','YES') else Fraction(own_fps)


def _registered_span_limit(asset,lane,source_end):
    """Use only already registered zero-origin timing metadata, not path checks.

    A clip's XML rate need not be the physical video rate (our exporter also
    uses the sequence rate); compare rational *seconds*, not frame numbers.
    Frame counts are declarations unless independently proved at registration.
    """
    limits=[]
    if asset['type']=='video':
        for key in ('reverseSource','rgbVideoSource'):
            if key not in asset:continue
            clock=asset[key]
            if (type(clock) is not dict or clock.keys()!={'fps','frames'}
                    or type(clock['fps']) is not int or not 1<=clock['fps']<=240
                    or type(clock['frames']) is not int or not 1<=clock['frames']<=999_999_999):
                raise ValueError(SOURCE_BOUND_ERROR)
            limits.append(Fraction(clock['frames'],clock['fps']))
        if lane=='audio' and 'reverseAudioSamples' in asset:
            count=asset['reverseAudioSamples']
            if type(count) is not int or not 0<count<=999_999_999:raise ValueError(SOURCE_BOUND_ERROR)
            limits.append(Fraction(count,48000))
    elif asset['type']=='audio':
        if 'nativeWavSamples' in asset:
            count=asset['nativeWavSamples']
            if type(count) is not int or count<=0:raise ValueError(SOURCE_BOUND_ERROR)
            limits.append(Fraction(count,48000))
        if 'aafPcmSource' in asset:
            clock=asset['aafPcmSource']
            if type(clock) is not dict or clock.keys()!={'samples'} or type(clock['samples']) is not int or clock['samples']<=0:
                raise ValueError(SOURCE_BOUND_ERROR)
            limits.append(Fraction(clock['samples'],48000))
    if any(source_end>limit for limit in limits):raise ValueError(SOURCE_BOUND_ERROR)


def _check_moving_span(ci,asset,lane,fps,linked=False):
    """Check declared straight-cut source geometry, before creating any clips."""
    if asset['type']=='image':return  # stills intentionally ignore source time
    error=LINKED_AUDIO_ERROR if linked else SOURCE_SPAN_ERROR
    for field in ('start','end','in','out'):
        nodes=ci.findall(field)
        if len(nodes)>1 or any(n.attrib or len(n) for n in nodes):raise ValueError(error)
    # FCP7's explicit timeremap effect cannot be reproduced as an ordinary
    # straight clip even when the two endpoint spans happen to match.
    if any((e.text or '').strip().casefold()=='timeremap' for e in ci.findall('filter/effect/effectid')):
        raise ValueError(error)
    own=_clip_rate(ci,fps)
    src=_int(ci.findtext('in','0'))
    start,end=(_int(ci.findtext(k)) for k in ('start','end'))
    source_in=Fraction(src)/own
    length=Fraction(end-start,fps)
    declared=ci.find('out')
    if declared is not None:
        source_out=_int(declared.text)
        if source_out is None or source_out<=src or Fraction(source_out-src)/own!=length:
            raise ValueError(error)
    # Ordinary project storage uses sequence frame positions including
    # sourceIn. Never silently round a non-integral source start.
    if (source_in*fps).denominator!=1:raise ValueError(SOURCE_GRID_ERROR)
    _registered_span_limit(asset,lane,source_in+length)


def _timing_snapshot(clips):
    fields=('trackId','kind','assetId','start','duration','sourceIn')
    return {c['id']:tuple(c.get(k) for k in fields) for c in clips}


def _preserve_timing(result,expected,w,h,fps):
    if (type(result) is not dict or (result.get('width'),result.get('height'),result.get('fps'))!=(w,h,fps)
            or type(result.get('clips')) is not list or len(result['clips'])!=len(expected)):
        raise ValueError(NORMALIZED_TIMING_ERROR)
    # Check the stored project the same way regardless of native/media route,
    # not the raw input object (validator may transform or mutate it).
    try:
        actual=_timing_snapshot(result['clips'])
    except (KeyError,TypeError,AttributeError):
        raise ValueError(NORMALIZED_TIMING_ERROR) from None
    if actual!=expected or any(type(c.get(k)) not in (int,float) for c in result['clips'] for k in ('start','duration','sourceIn')):
        raise ValueError(NORMALIZED_TIMING_ERROR)


def import_xml(payload,read_asset,validate,verify_linked=None):
    if not isinstance(payload,dict):raise ValueError('유효하지 않은 XML 요청이에요.')
    root=_parse(payload.get('xml'))
    sequences=[*root.findall('./sequence'),*root.findall('./project/children/sequence')]
    if len(sequences)!=1:raise ValueError('최상위 시퀀스가 정확히 하나인 XML만 지원해요.')
    seq=sequences[0]
    w,h,fps=_sequence_profile(seq)
    origin=_sequence_origin(seq,fps)
    track_locks={t:xml_track_lock(t) for lane in ('audio','video') for t in seq.findall(f'./media/{lane}/track')}
    ids=payload.get('assetIds')
    if not isinstance(ids,list) or len(ids)>500 or not all(isinstance(i,str) and ID.fullmatch(i) for i in ids):
        raise ValueError('미디어 목록이 올바르지 않아요.')
    refs={}; names=defaultdict(set)
    for uid in set(ids):
        info,path=read_asset(uid);refs[uid]=info
        for name in (path.name,info.get('name','')):
            key=_basename(name)
            if key:names[key].add(uid)
    files={}
    for f in root.iter('file'):
        fid=f.get('id')
        if fid and (f.find('name') is not None or f.find('pathurl') is not None):
            current=files.setdefault(fid,f)
            if (current.findtext('name'),current.findtext('pathurl'))!=(f.findtext('name'),f.findtext('pathurl')):
                raise ValueError('하나의 XML 파일 ID에 서로 다른 미디어가 지정됐어요.')
    def resolve(ci):
        file=ci.find('file')
        if file is None:raise ValueError('중첩 시퀀스, 텍스트 생성기 또는 미디어 없는 클립은 가져올 수 없어요.')
        fid=file.get('id','')
        file=files.get(fid,file)
        url=file.findtext('pathurl',''); name=file.findtext('name','') or ci.findtext('name','')
        keys=(_basename(url),_basename(name))
        by_path,by_name=(names.get(key,set()) for key in keys)
        if by_path and by_name and not by_path.intersection(by_name):
            raise ValueError(RELINK_CONFLICT)
        for key in keys:
            choices=names.get(key,set())
            if len(choices)==1:return next(iter(choices))
            if len(choices)>1:raise ValueError('같은 이름의 미디어가 여러 개예요. 필요한 파일만 남긴 프로젝트에서 가져오세요: '+name[:100])
        raise ValueError('현재 프로젝트에 원본 미디어를 먼저 가져오세요: '+(name[:100] or keys[0][:100]))
    separate=payload.get('preserveLinkedAudio',False)
    if type(separate) is not bool:raise ValueError(LINKED_AUDIO_ERROR)
    tracks=[]; clips=[]; passthrough_audio=[]; passthrough_locks=defaultdict(set); warnings=defaultdict(int)
    meta={};video_nodes={};pairs=[]
    def numbers(ci):
        if not _flag(ci,'enabled'):return None
        start,end,src=(_int(ci.findtext(k,'0' if k=='in' else None)) for k in ('start','end','in'))
        if start is None or end is None or start<0 or end<=start or src is None or src<0 or end>fps*1800:
            raise ValueError('XML의 클립 위치나 길이가 지원 범위를 벗어났어요. 전환이나 중첩을 제거하고 다시 내보내세요.')
        own=_clip_rate(ci,fps)
        return (start/fps,(end-start)/fps,float(Fraction(src)/own))
    for lane,prefix in [('audio','a'),('video','v')]:
        for j,track in enumerate(seq.findall(f'./media/{lane}/track'),1):
            tid=f'{prefix}{j}'
            muted=not _flag(track,'enabled');locked=track_locks[track]
            own=[];folded=False
            if track.findall('transitionitem'):raise ValueError('XML 전환 효과는 아직 가져올 수 없어요. 전환을 제거한 컷 버전을 사용하세요.')
            index=0
            for ci in track:
                if ci.tag not in ('generatoritem','clipitem'):continue
                if ci.tag=='clipitem':
                    index+=1
                    ident=ci.get('id')
                    if separate and ident:
                        if ident in meta or not ID.fullmatch(ident):raise ValueError(LINKED_AUDIO_ERROR)
                        meta[ident]=(lane,j,index)
                times=numbers(ci)
                if times is None:export_warning(warnings,'disabled-clip');continue
                start,dur,src=times
                if ci.tag=='generatoritem':
                    if lane!='video':export_warning(warnings,'title-generator');continue
                    title=import_title(ci,warnings)
                    if title is not None:own.append(dict(id=uuid.uuid4().hex,trackId=tid,kind='text',start=start,duration=dur,sourceIn=0,**title))
                    continue
                aid=resolve(ci);asset=refs[aid]
                kind=asset['type']
                _check_moving_span(ci,asset,lane,fps,separate and kind=='video' and bool(ci.findall('link')))
                filters=ci.findall('filter')
                gain=import_audio_gain(filters) if lane=='audio' and (kind=='audio' or separate and kind=='video') else None
                if filters and gain is None:warnings['audio-filter' if lane=='audio' else 'video-filter']+=len(filters)
                if lane=='audio' and kind=='video':
                    if separate:
                        if not asset.get('hasAudio') or round((src+dur)*fps)>math.floor(asset['duration']*fps+1e-6):
                            raise ValueError(LINKED_AUDIO_ERROR)
                        audio=dict(id=uuid.uuid4().hex,trackId=tid,assetId=aid,kind='audio',start=start,duration=dur,
                                   sourceIn=src,**({'volume':gain} if gain is not None else {}))
                        pairs.append((ci,audio));own.append(audio)
                    elif asset.get('hasAudio'):
                        key=(aid,*times,muted)
                        passthrough_audio.append(key);passthrough_locks[key].add(locked);folded=True
                    continue
                if (lane=='audio')!=(kind=='audio'):raise ValueError('XML 클립과 가져온 미디어 유형이 맞지 않아요.')
                if kind!='image' and src+dur>asset['duration']+max(.05,1/fps):
                    raise ValueError('가져온 미디어가 XML 편집 구간보다 짧아요: '+asset['name'][:100])
                clip=dict(id=uuid.uuid4().hex,trackId=tid,assetId=aid,kind=kind,start=start,duration=dur,
                          sourceIn=src if kind!='image' else 0,**({'volume':gain} if gain is not None else {}))
                if separate and kind=='video' and ci.get('id'):
                    video_nodes[ci.get('id')]=(ci,clip)
                own.append(clip)
            # Drop generated embedded-audio lane and empty tracks. Audio behavior is reconstructed below.
            if own:
                tracks.append(dict(id=tid,type='audio' if lane=='audio' else 'visual',name=track.findtext('name') or f'{lane} {j}',muted=muted,locked=locked))
                clips.extend(own)
            elif locked and not folded:raise ValueError(TRACK_LOCK_ERROR)
    paired=set()
    for node,audio in pairs:
        candidates=[l.findtext('linkclipref') for l in node.findall('link') if l.findtext('mediatype')=='video']
        if len(candidates)!=1 or candidates[0] not in video_nodes or candidates[0] in paired:
            raise ValueError(LINKED_AUDIO_ERROR)
        linked_lane_pair(video_nodes[candidates[0]],(node,audio),meta,fps)
        if verify_linked is not None:verify_linked(audio['assetId'],fps)
        paired.add(candidates[0])
    embedded=set(passthrough_audio); consumed=set()
    retained_locks={t['id']:t['locked'] for t in tracks}
    for c in clips:
        if c['kind']!='video' or not refs[c['assetId']].get('hasAudio'):continue
        key=(c['assetId'],c['start'],c['duration'],c['sourceIn'])
        on=(*key,False);off=(*key,True)
        # Legacy folded embedded audio has no independent native track. A
        # lock differing from its retained picture track cannot be kept.
        if any(passthrough_locks[k] and passthrough_locks[k]!={retained_locks[c['trackId']]} for k in (on,off)):
            raise ValueError(TRACK_LOCK_ERROR)
        if not c.get('avPeerId'):c['volume']=1 if on in embedded else 0
        consumed.update({on,off})
    if embedded-consumed:raise ValueError('영상과 독립적으로 잘린 연결 오디오는 아직 가져올 수 없어요.')
    if not clips or len(clips)>180 or len(tracks)>16:raise ValueError('지원하는 컷이 없거나 편집 개수가 범위를 넘었어요.')
    end=max(round((c['start']+c['duration'])*fps) for c in clips)
    duration=_sequence_duration(seq,end,fps,origin,warnings)
    markers=import_point_markers(root,seq,fps,duration,warnings)
    used={c['assetId'] for c in clips if 'assetId' in c}
    expected=_timing_snapshot(clips)
    clock={'aafTimecode':{'fps':fps,'startFrame':origin}} if origin else {}
    project=validate(dict(version=1,id=uuid.uuid4().hex,name=seq.findtext('name') or 'XML import',width=w,height=h,fps=fps,
        tracks=tracks,assets=[dict(id=uid) for uid in sorted(used)],clips=clips,markers=markers,**clock))
    _preserve_timing(project,expected,w,h,fps)
    preserve_track_locks(project,retained_locks)
    if _project_origin(project,end)!=origin:
        raise ValueError(SEQUENCE_ORIGIN_ERROR)
    return {'project':project,'ignoredFeatures':sum(warnings.values()),'omittedItems':dict(warnings)}

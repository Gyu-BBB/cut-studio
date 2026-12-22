"""Conservative CMX3600-style video cut exchange. References are labels, never paths to open."""
import math
import re
import unicodedata
import uuid
from collections import defaultdict

RATES=(24,25,30)
MAX_EDL_BYTES=220_000
MAX_EVENTS=180
ID=re.compile(r'[A-Za-z0-9_-]{1,64}\Z')
TC=re.compile(r'\d{2}:\d{2}:\d{2}:\d{2}\Z')
EVENT_PREFIX=r'(\d{1,3})\s+([A-Z0-9_][A-Z0-9_.-]{0,7})\s+V\s+C\s+'
def _event_pattern(code):
    return re.compile(EVENT_PREFIX+r'\s+'.join([f'({code})']*4)+r'\Z',re.ASCII|re.I)

EVENT=_event_pattern(r'\d{2}:\d{2}:\d{2}:\d{2}')
DF_CODE=r'[0-9]{2}:[0-9]{2}:[0-9]{2}[:;][0-9]{2}'
DF_TC=re.compile(DF_CODE+r'\Z')
DF_EVENT=_event_pattern(DF_CODE)
DF_RATE='30000/1001'
NAME=re.compile(r'\*\s*FROM (CLIP NAME|FILE):\s*(.*)\Z',re.I)
METADATA=re.compile(r'\*\s*CUT STUDIO (FPS|RECORD ORIGIN|SOURCE ORIGIN):\s*(.*)\Z',re.I)
TEXT_RE=re.compile(r'[\x00-\x1F\x7F-\x9F\u2028\u2029]')

def clean_text(value):
    return TEXT_RE.sub(' ',str(value or '')).strip()[:150]

def tc_parse(value,fps):
    if not isinstance(value,str) or not TC.fullmatch(value):
        raise ValueError('타임코드는 시:분:초:프레임(00:00:00:00) 형식이어야 해요.')
    h,m,s,f=map(int,value.split(':'))
    if h>=24 or m>=60 or s>=60 or f>=fps:
        raise ValueError('타임코드 숫자가 프레임 속도나 시각 범위를 벗어났어요: '+value)
    return ((h*60+m)*60+s)*fps+f

def tc(frames,fps):
    if not 0<=frames<24*60*60*fps:raise ValueError('EDL 타임코드는 24시간을 넘을 수 없어요.')
    secs,f=divmod(frames,fps)
    minutes,s=divmod(secs,60);h,m=divmod(minutes,60)
    return f'{h:02}:{m:02}:{s:02}:{f:02}'

def modifiers(c):
    defaults={'x':.5,'y':.5,'scale':1,'rotation':0,'opacity':1,'brightness':0,'contrast':1,
              'saturation':1,'maskShape':'none','endX':None,'endY':None,'fadeIn':0,'fadeOut':0}
    return any(c.get(k,v)!=v for k,v in defaults.items()) or any(c.get(k) for k in (
        'lutId','effects','moveKeys','motionKeys','maskKeys','transformKeys','transition',
        'cropLeft','cropRight','cropTop','cropBottom'))

def export_edl(project,read_asset):
    """Export a single enabled video lane. All display-only filters and audio are reported."""
    fps=project['fps']
    if fps not in RATES:raise ValueError('EDL은 논드롭 정수 24/25/30fps만 지원해요.')
    enabled={t['id'] for t in project['tracks'] if t['type']=='visual' and not t.get('muted')}
    videos=[c for c in project['clips'] if c['kind']=='video' and c['trackId'] in enabled]
    if not videos:raise ValueError('EDL로 내보낼 활성 영상 컷이 없어요.')
    if len({c['trackId'] for c in videos})!=1:
        raise ValueError('EDL은 활성 영상 트랙 하나만 지원해요. 필요한 트랙만 활성화하세요.')
    if len(videos)>MAX_EVENTS:raise ValueError('EDL은 최대 180개 컷을 지원해요.')
    lines=['TITLE: '+(clean_text(project.get('name')) or 'Cut Studio'),'FCM: NON-DROP FRAME','',
           f'* CUT STUDIO FPS: {fps}','* CUT STUDIO RECORD ORIGIN: 00:00:00:00',
           '* CUT STUDIO SOURCE ORIGIN: 00:00:00:00','']
    sorted_v=sorted(videos,key=lambda c:c['start'])
    reel_by_asset={};asset_info={};last=0;native_audio=0;labels={}
    for idx,clip in enumerate(sorted_v,1):
        aid=clip['assetId']
        if aid not in reel_by_asset:
            reel_by_asset[aid]=f'R{len(reel_by_asset)+1:07}'
            asset_info[aid]=read_asset(aid)[0]
            label=clean_text(asset_info[aid].get('name'))
            key=_label(label)
            if key in labels and labels[key]!=aid:
                raise ValueError('서로 다른 소스의 이름이 같아 EDL에 연결할 수 없어요: '+label)
            if not key:raise ValueError('EDL에 적을 소스 파일 이름이 없어요.')
            labels[key]=aid
        a=asset_info[aid]
        start,length,source=(math.floor(clip[k]*fps+.5+1e-8) for k in ('start','duration','sourceIn'))
        if length<=0 or source+length>math.floor(a['duration']*fps+1e-6):
            raise ValueError('소스 파일의 끝을 넘는 컷은 EDL로 내보낼 수 없어요.')
        if start<last:raise ValueError('서로 겹친 영상 컷은 EDL로 내보낼 수 없어요.')
        last=start+length
        lines.append(f'{idx:03}  {reel_by_asset[aid]} V     C        {tc(source,fps)} {tc(source+length,fps)} {tc(start,fps)} {tc(last,fps)}')
        lines.append('* FROM CLIP NAME: '+clean_text(a['name']))
        lines.append('')
        native_audio+=bool(a.get('hasAudio') and clip.get('volume',1)>0)
    return {'edl':'\r\n'.join(lines),'cuts':len(videos),
            'omittedClips':len(project['clips'])-len(videos),
            'omittedEffects':sum(bool(modifiers(c)) for c in videos),
            'omittedSourceAudio':native_audio,'omittedMarkers':len(project.get('markers',[])),
            'ignoredRange':bool(project.get('exportRange'))}

def _label(name):
    # A remote URL or absolute path is never opened; only its final literal label is inspected.
    return unicodedata.normalize('NFC',(name or '').strip().replace('\\','/').rsplit('/',1)[-1]).casefold()

def _parse(text, *, drop_report=False):
    if not isinstance(text,str) or len(text.encode('utf-8',errors='surrogatepass'))>MAX_EDL_BYTES:
        raise ValueError('EDL 파일은 220KB 이하만 지원해요.')
    if re.search(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\u2028\u2029\ud800-\udfff]',text):
        raise ValueError('EDL에 지원하지 않는 제어 문자가 있어요.')
    title='EDL import'; mode=None; metadata={}; events=[]; cur=None; ids=set(); seen_title=False
    for n,s in enumerate(text.lstrip('\ufeff').splitlines(),1):
        line=s.strip()
        if not line:continue
        if len(line)>1000:raise ValueError(f'EDL {n}행이 너무 길어요.')
        if line.upper().startswith('TITLE:'):
            if seen_title:raise ValueError('EDL TITLE은 하나만 지원해요.')
            seen_title=True;title=clean_text(line.split(':',1)[1]) or title;continue
        if line.upper().startswith('FCM:'):
            if mode is not None:raise ValueError('EDL FCM 선언은 하나만 지원해요.')
            mode=line.split(':',1)[1].strip().upper()
            if drop_report and mode!='DROP FRAME':raise ValueError('검사하려면 FCM: DROP FRAME을 명시하세요.')
            if not drop_report and mode!='NON-DROP FRAME':raise ValueError('드롭 프레임 EDL은 타임라인에 가져올 수 없어요. 읽기 전용 검사만 지원해요.')
            continue
        mm=METADATA.fullmatch(line)
        if mm:
            key,value=mm.groups()
            key=key.upper()
            if key in metadata:raise ValueError('EDL 설정 주석이 중복돼요: '+key)
            metadata[key]=value
            continue
        name=NAME.fullmatch(line)
        if name and cur is not None:
            key,value=name.groups()
            cur[2].setdefault(key.upper(),set()).add(_label(value))
            continue
        if line.startswith('*'):
            if line.upper().startswith(('* FREEZE FRAME','* REVERSE','* MOTION')):
                raise ValueError(f'EDL {n}행에 지원하지 않는 속도 변경이 있어요.')
            continue
        m=(DF_EVENT if drop_report else EVENT).fullmatch(line)
        if not m:
            raise ValueError(f'EDL {n}행을 지원하지 않아요. 단일 영상 V 트랙의 컷 C만 사용할 수 있어요.')
        eid,reel,*times=m.groups();i=int(eid)
        if i==0 or i in ids:raise ValueError(f'EDL {n}행의 편집 번호가 잘못됐어요.')
        ids.add(i)
        cur=(n,(reel.upper(),*times),{})
        events.append(cur)
        if len(events)>MAX_EVENTS:raise ValueError('EDL은 최대 180개 컷을 지원해요.')
    if not events or mode is None:
        fcm='DROP FRAME' if drop_report else 'NON-DROP FRAME'
        raise ValueError(f'FCM: {fcm} 및 영상 컷이 포함된 EDL이 필요해요.')
    return title,metadata,events

def df_frame(label):
    if not isinstance(label,str) or not DF_TC.fullmatch(label):
        raise ValueError('29.97 DF 타임코드 형식이 올바르지 않아요.')
    h,m,s,f=(int(label[i:i+2]) for i in (0,3,6,9))
    if h>=24 or m>=60 or s>=60 or f>=30:
        raise ValueError('29.97 DF 숫자가 시각·프레임 범위를 벗어났어요.')
    if m%10 and s==0 and f<2:
        raise ValueError('29.97 DF에서 건너뛰는 프레임 라벨이에요: '+label)
    minutes=h*60+m
    return ((minutes*60+s)*30+f)-2*(minutes-minutes//10)


def inspect_drop_frame(payload):
    """Read only; report absolute 30000/1001 frame indices. Never read or connect media."""
    if not isinstance(payload,dict) or set(payload)!={'edl'}:
        raise ValueError('올바른 EDL 검사 요청이 아니에요.')
    _title,metadata,events=_parse(payload['edl'],drop_report=True)
    if metadata.get('FPS',DF_RATE) not in {DF_RATE,'29.97'}:
        raise ValueError('29.97 (30000/1001) 드롭 프레임만 검사할 수 있어요.')
    separators={tc[8] for _,(_, *times),_ in events for tc in times}
    if len(separators)!=1:
        raise ValueError('콜론(:)과 세미콜론(;)이 섞인 29.97 DF 타임코드는 검사할 수 없어요.')
    sep=separators.pop()
    for key in ('SOURCE ORIGIN','RECORD ORIGIN'):
        if key in metadata:
            value=metadata[key]
            if len(value)!=11 or value[8]!=sep:
                raise ValueError('EDL 시작값의 타임코드 구분자가 컷과 달라요.')
            df_frame(value)
    rows=[];last=0
    for line,(reel,*times),_hints in events:
        try:si,so,ri,ro=(df_frame(tc) for tc in times)
        except ValueError as exc:raise ValueError(f'EDL {line}행: {exc}') from None
        if si>=so or ri>=ro or so-si!=ro-ri:
            raise ValueError(f'EDL {line}행의 소스·레코드 컷 길이가 일치하지 않아요.')
        if ri<last:
            raise ValueError(f'EDL {line}행의 레코드 구간이 겹치거나 시간순이 아니에요.')
        last=ro
        # Intentionally omit TITLE, source names, file comments and arbitrary metadata.
        rows.append({'line':line,'reel':reel,
                     'sourceLabels':times[:2],'recordLabels':times[2:],
                     'sourceFrames':[si,so],'recordFrames':[ri,ro],'frames':ro-ri})
    return {'mode':'dropFrameReadOnly','rate':DF_RATE,'rows':rows}


def import_edl(payload,read_asset,validate):
    if not isinstance(payload,dict):raise ValueError('올바른 EDL 요청이 아니에요.')
    title,metadata,events=_parse(payload.get('edl'))
    fps=payload.get('fps')
    if type(fps) is not int or fps not in RATES:raise ValueError('24/25/30fps를 직접 선택하세요.')
    if 'FPS' in metadata and metadata['FPS']!=str(fps):raise ValueError('선택한 프레임 속도와 EDL의 프레임 속도가 달라요.')
    rec_value=payload.get('recordOrigin','00:00:00:00')
    src_value=payload.get('sourceOrigin','00:00:00:00')
    rec_start,src_start=tc_parse(rec_value,fps),tc_parse(src_value,fps)
    for key,choice in [('RECORD ORIGIN',rec_value),('SOURCE ORIGIN',src_value)]:
        if key in metadata and metadata[key]!=choice:raise ValueError('선택한 타임코드 시작값과 EDL 값이 달라요: '+key)
    ids=payload.get('assetIds')
    if not isinstance(ids,list) or len(ids)>500 or not all(isinstance(i,str) and ID.fullmatch(i) for i in ids):
        raise ValueError('미디어 목록이 올바르지 않아요.')
    named=defaultdict(set);shortened=defaultdict(set); infos={}
    for aid in set(ids):
        asset,path=read_asset(aid)
        if asset['type']!='video':continue
        infos[aid]=asset
        for name in (asset.get('name'),path.name):
            if not name:continue
            key=_label(name)
            named[key].add(aid);shortened[key.rsplit('.',1)[0]].add(aid)
    ids_by_reel={}; clips=[]; last=0; black=0
    for line,(reel,si,so,ri,ro),hints in events:
        si,so,ri,ro=(tc_parse(x,fps) for x in (si,so,ri,ro))
        start,end=ri-rec_start,ro-rec_start
        length=end-start
        if length<=0 or start<last or not 0<=start<end<=fps*1800 or so-si!=length:
            raise ValueError(f'EDL {line}행에서 겹침, 길이 불일치 또는 타임라인 시작값을 확인하세요.')
        last=end
        if reel in ('BL','BLACK'):
            black+=1
            continue
        matches=set()
        for hint_type in ('FILE','CLIP NAME'):
            group=hints.get(hint_type,set())
            if len(group)>1:raise ValueError(f'EDL {line}행에 서로 다른 소스 이름이 있어요.')
            for hint in group:
                found=named.get(hint,set())
                if len(found)>1:raise ValueError(f'EDL {line}행: 현재 프로젝트에 같은 이름의 소스가 여러 개예요.')
                matches.update(found)
        if len(matches)>1:raise ValueError(f'EDL {line}행의 이름과 파일 참조가 다른 소스에 연결돼요.')
        if not matches and not hints:
            matches=set(named.get(reel.casefold(),set())|shortened.get(reel.casefold(),set()))
            if len(matches)>1:raise ValueError(f'EDL {line}행: 릴 이름에 맞는 소스가 여러 개예요.')
        prior=ids_by_reel.get(reel)
        if matches and prior and prior not in matches:
            raise ValueError(f'EDL {line}행에서 같은 릴이 서로 다른 소스에 연결돼요: {reel}')
        if not matches and prior and not hints:matches={prior}
        if not matches:
            hint=next(iter(hints.get('FILE') or hints.get('CLIP NAME') or {reel}))
            raise ValueError(f'EDL {line}행의 원본을 현재 프로젝트에 먼저 가져오세요: {clean_text(hint)}')
        (aid,)=matches;ids_by_reel[reel]=aid
        src=si-src_start;end_src=so-src_start
        if src<0 or end_src>math.floor(infos[aid]['duration']*fps+1e-6):
            raise ValueError(f'EDL {line}행의 소스 구간이 원본 길이를 벗어났어요. 소스 타임코드 시작값을 확인하세요.')
        clips.append({'id':uuid.uuid4().hex,'trackId':'edl-video','assetId':aid,'kind':'video','start':start/fps,
                      'duration':length/fps,'sourceIn':src/fps,'volume':0})
    if not clips:raise ValueError('EDL에 가져올 영상 컷이 없어요.')
    if black and last>round((clips[-1]['start']+clips[-1]['duration'])*fps):
        raise ValueError('마지막 검은 구간은 자동으로 보존할 수 없어요. EDL에서 제거한 뒤 다시 시도하세요.')
    return {'project':validate({'version':1,'id':uuid.uuid4().hex,'name':title,'width':payload.get('width',1920),
               'height':payload.get('height',1080),'fps':fps,'tracks':[{'id':'edl-video','type':'visual','name':'EDL V1'}],
               'assets':[{'id':aid} for aid in sorted({c['assetId'] for c in clips})],'clips':clips}),
            'cuts':len(clips),'blackGaps':black}

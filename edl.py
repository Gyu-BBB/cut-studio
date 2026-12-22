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
CODE=r'[0-9]{2}:[0-9]{2}:[0-9]{2}:[0-9]{2}'
TC=re.compile(CODE+r'\Z')
EVENT_PREFIX=r'(\d{1,3})\s+([A-Z0-9_][A-Z0-9_.-]{0,7})\s+V\s+C\s+'
def _event_pattern(code):
    return re.compile(EVENT_PREFIX+r'\s+'.join([f'({code})']*4)+r'\Z',re.ASCII|re.I)

EVENT=_event_pattern(CODE)
DF_CODE=r'[0-9]{2}:[0-9]{2}:[0-9]{2}[:;][0-9]{2}'
DF_TC=re.compile(DF_CODE+r'\Z')
DF_EVENT=_event_pattern(DF_CODE)
DF_RATE='30000/1001'
DF_CONFORM='29.97 DF는 프레임 순서를 유지해 30fps로 준비한 무음 CFR 영상만 연결할 수 있어요.'
DF_PROOF='연결한 영상에서 30fps 프레임 순서를 검증하지 못했어요. 29.97 원본이 아닌 30fps conform 파일을 선택하세요.'
DF_EXPORT='29.97 DF 내보내기는 검증한 영상만 있는 단일 트랙의 일반 하드컷을 지원해요.'
REEL=re.compile(r'[A-Z0-9_][A-Z0-9_.-]{0,7}\Z')
D_EVENT=re.compile(r'(\d{1,3})\s+([A-Z0-9_][A-Z0-9_.-]{0,7})\s+V\s+D\s+(\d{3})\s+'+
                   r'\s+'.join([f'({CODE})']*4)+r'\Z',re.ASCII|re.I)
TO_NAME=re.compile(r'\*\s*TO (CLIP NAME|FILE):\s*(.*)\Z',re.I)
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
              'saturation':1,'maskShape':'none','endX':None,'endY':None,'fadeIn':0,'fadeOut':0,
              'ratePercent':100,'blendMode':'normal'}
    return any(c.get(k,v)!=v for k,v in defaults.items()) or any(c.get(k) for k in (
        'lutId','effects','moveKeys','motionKeys','maskKeys','transformKeys','transition',
        'cropLeft','cropRight','cropTop','cropBottom','maskCompound','maskSimilarity','maskFrameEdits',
        'trackMatte','reverseVideo','speedCurve','frameInterpolation','stabilization')) or c.get('freezeAt') is not None

def exchange_meta(value,fps,assets):
    if not isinstance(value,dict) or value.get('fps')!=fps:return None
    if not isinstance(value.get('reels'),dict) or len(value['reels'])>MAX_EVENTS:return None
    rec,src=value.get('recordOrigin'),value.get('sourceOrigin')
    df=value.get('dfConform') is True
    if df and fps!=30:return None
    parse=(lambda code:df_frame(code)) if df else (lambda code:tc_parse(code,fps))
    try:parse(rec);parse(src)
    except ValueError:return None
    reels={}
    for aid,reel in value['reels'].items():
        if aid not in assets:continue
        if not isinstance(reel,str) or not REEL.fullmatch(reel) or reel in ('BL','BLACK') or reel in reels.values():
            return None
        reels[aid]=reel
    return {'fps':fps,'recordOrigin':semicolon(rec) if df else rec,'sourceOrigin':semicolon(src) if df else src,
            'reels':reels,**({'dfConform':True} if df else {})}


def export_edl(project,read_asset,*,df_source=None):
    """One NDF lane, or attested DF frame-count conform with hard cuts only."""
    from transitions import active_transition
    fps=project['fps']
    if fps not in RATES:raise ValueError('EDL은 논드롭 정수 24/25/30fps만 지원해요.')
    tracks={t['id']:t for t in project['tracks']}
    enabled={t['id'] for t in tracks.values() if t['type']=='visual' and not t.get('muted')}
    videos=[c for c in project['clips'] if c['kind']=='video' and c['trackId'] in enabled]
    if not videos:raise ValueError('EDL로 내보낼 활성 영상 컷이 없어요.')
    if len({c['trackId'] for c in videos})!=1:
        raise ValueError('EDL은 활성 영상 트랙 하나만 지원해요. 필요한 트랙만 활성화하세요.')
    if len(videos)>MAX_EVENTS:raise ValueError('EDL은 최대 180개 컷을 지원해요.')
    meta=exchange_meta(project.get('edlExchange'),fps,{c['assetId'] for c in videos}) or {}
    df=meta.get('dfConform') is True
    parse=df_frame if df else lambda code:tc_parse(code,fps)
    format_frame=df_label if df else lambda count:tc(count,fps)
    rec=meta.get('recordOrigin','00:00:00:00');src=meta.get('sourceOrigin','00:00:00:00')
    rec_f,src_f=parse(rec),parse(src)
    reels=dict(meta.get('reels',{}))
    lines=['TITLE: '+(clean_text(project.get('name')) or 'Cut Studio'),'FCM: DROP FRAME' if df else 'FCM: NON-DROP FRAME','',
           f'* CUT STUDIO FPS: {DF_RATE if df else fps}',f'* CUT STUDIO RECORD ORIGIN: {rec}',f'* CUT STUDIO SOURCE ORIGIN: {src}','']
    sv=sorted(videos,key=lambda c:c['start'])
    spans=[[round(c[k]*fps) for k in ('start','duration','sourceIn')] for c in sv]
    if df and (df_source is None or not reels or any(c['assetId'] not in reels or modifiers(c) for c in sv)):
        raise ValueError(DF_EXPORT)
    outs={};ins={};last=0
    for i,(c,(start,length,source)) in enumerate(zip(sv,spans)):
        t=active_transition(c,videos)
        if start<last or c.get('transition'):
            if df:raise ValueError(DF_EXPORT)
            n=last-start
            if (i<1 or not t or t['kind']!='dissolve' or t['fromId']!=sv[i-1]['id'] or not 1<=n<=length
                or abs(t['duration']*fps-n)>.00001 or i-1 in ins):
                raise ValueError('EDL은 두 클립의 겹친 구간에 적용된 일반 디졸브만 지원해요.')
            outs[i-1]=ins[i]=n
        last=start+length
    labels={};infos={};lengths={}
    def line(index,reel,op,si,so,ri,ro):
        return f'{index:03}  {reel} V     {op:<8} {format_frame(si+src_f)} {format_frame(so+src_f)} {format_frame(ri+rec_f)} {format_frame(ro+rec_f)}'
    def label(clip):return clean_text(infos[clip['assetId']]['name'])
    issued=0
    native_audio=0; audio_edits=0
    any_solo=any(t.get('audioSolo') and not t.get('muted') for t in tracks.values())
    for i,(c,(start,length,source)) in enumerate(zip(sv,spans)):
        aid=c['assetId']
        if aid not in infos:
            asset,path=read_asset(aid);infos[aid]=asset
            lengths[aid]=df_source(asset,path) if df else math.floor(asset['duration']*fps+1e-6)
            key=_label(label(c))
            if not key or key in labels:raise ValueError('EDL의 원본 이름이 같거나 비어 있어요.')
            labels[key]=aid
            if aid not in reels:
                while True:
                    issued+=1;proposed=f'R{issued:07}'
                    if proposed not in reels.values():break
                reels[aid]=proposed
        n=length-outs.get(i,0)
        if n<=0 or source+length>lengths[aid]:
            raise ValueError('검증된 컷과 디졸브에 필요한 원본 여유가 부족해요.')
        if i in ins:
            previous=sv[i-1]
            pstart,plen,psrc=spans[i-1]
            anchor=psrc+plen-ins[i]
            lines.append(line(i+1,reels[previous['assetId']],'C',anchor,anchor,start,start))
            lines.append(line(i+1,reels[aid],f'D {ins[i]:03}',source,source+n,start,start+n))
            lines.extend(['* BLEND, DISSOLVE','* FROM CLIP NAME: '+label(previous),'* TO CLIP NAME: '+label(c),''])
        else:
            lines.extend([line(i+1,reels[aid],'C',source,source+n,start,start+n),'* FROM CLIP NAME: '+label(c),''])
        if infos[aid].get('hasAudio'):
            native_audio+=c.get('volume',1)>0
            track=tracks[c['trackId']]
            audio_edits+=bool(c.get('volume',1)!=1 or any(c.get(k) for k in (
                'audioFadeIn','audioFadeOut','audioFX','audioCrossfade'))
                or track.get('audioGainDb') or any_solo)
    return {'edl':'\r\n'.join(lines),'dfConform':df,'cuts':len(videos),'dissolves':len(ins),
            'omittedClips':len(project['clips'])-len(videos),
            'omittedEffects':sum(bool(modifiers({k:v for k,v in c.items() if k!='transition'})) for c in videos),
            'omittedSourceAudio':native_audio,'omittedAudioEdits':audio_edits,'omittedMarkers':len(project.get('markers',[])),
            'ignoredRange':bool(project.get('exportRange'))}

def _label(name):
    # A remote URL or absolute path is never opened; only its final literal label is inspected.
    return unicodedata.normalize('NFC',(name or '').strip().replace('\\','/').rsplit('/',1)[-1]).casefold()

def _parse(text, *, drop_report=False):
    if not isinstance(text,str) or len(text.encode('utf-8',errors='surrogatepass'))>MAX_EDL_BYTES:
        raise ValueError('EDL 파일은 220KB 이하만 지원해요.')
    if re.search(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\u2028\u2029\ud800-\udfff]',text):
        raise ValueError('EDL에 지원하지 않는 제어 문자가 있어요.')
    title='EDL import'; mode=None; metadata={}; events=[]; cur=None; ids=set(); seen_title=False; last_id=None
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
            if not drop_report and mode!='NON-DROP FRAME':raise ValueError('드롭 프레임 EDL은 별도의 30fps 변환 소스 가져오기를 선택하세요.')
            continue
        mm=METADATA.fullmatch(line)
        if mm:
            key,value=mm.groups()
            key=key.upper()
            if key in metadata:raise ValueError('EDL 설정 주석이 중복돼요: '+key)
            metadata[key]=value
            continue
        to=TO_NAME.fullmatch(line)
        if to and cur is not None and '__dissolve' in cur[2]:
            key,value=to.groups();cur[2].setdefault('TO '+key.upper(),set()).add(_label(value));continue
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
            d=None if drop_report else D_EVENT.fullmatch(line)
            if d:
                eid,reel,duration,*times=d.groups()
                if int(eid)!=last_id or cur is not events[-1] or '__dissolve' in cur[2]:
                    raise ValueError(f'EDL {n}행: 같은 번호의 나가는 C 기준 행과 들어오는 D 행이 필요해요.')
                anchor=events.pop()
                cur=(n,(reel.upper(),*times),{'__dissolve':(int(duration),anchor)})
                events.append(cur);continue
            raise ValueError(f'EDL {n}행을 지원하지 않아요. 단일 영상 V 트랙의 컷 C 또는 제한된 디졸브가 필요해요.')
        eid,reel,*times=m.groups();i=int(eid)
        if i==0 or i in ids:raise ValueError(f'EDL {n}행의 편집 번호가 잘못됐어요.')
        ids.add(i);last_id=i
        cur=(n,(reel.upper(),*times),{'__event':i} if drop_report else {})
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


def semicolon(label):
    return label[:8]+';'+label[9:]


def df_label(index):
    """Inverse ST 12-1 label transform; input is actual zero-based frame ordinal."""
    if type(index) is not int or not 0<=index<24*6*17982:
        raise ValueError('EDL 타임코드는 24시간을 넘을 수 없어요.')
    block,within=divmod(index,17982)
    skipped=block*18+2*(max(0,within-2)//1798)
    return semicolon(tc(index+skipped,30))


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
    canonical=['TITLE: Cut Studio DF timing-only copy','FCM: DROP FRAME','',
               f'* CUT STUDIO FPS: {DF_RATE}','* TIMING ONLY - SOURCE NAMES AND PATHS OMITTED']
    for key in ('RECORD ORIGIN','SOURCE ORIGIN'):
        if key in metadata:
            canonical.append(f'* CUT STUDIO {key}: {semicolon(metadata[key])}')
    canonical.append('')
    rows=[];last=0
    for line,(reel,*times),hints in events:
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
        canonical.append(f"{hints['__event']:03}  {reel} V     C        "+' '.join(map(semicolon,times)))
    return {'mode':'dropFrameReadOnly','rate':DF_RATE,'rows':rows,
            'timingOnlyEdl':'\r\n'.join(canonical)+'\r\n'}


RELINK_MAX=32
RELINK_UNSUPPORTED='직접 연결은 릴 32개 이하의 논드롭 단순 영상 컷만 지원해요.'
RELINK_INVALID='릴에 연결할 현재 프로젝트의 등록 영상이 올바르지 않아요.'


def _plain_reels(events):
    reels={}
    for _line,(reel,*_timecodes),hints in events:
        if '__dissolve' in hints:raise ValueError(RELINK_UNSUPPORTED)
        if reel in ('BL','BLACK'):continue
        item=reels.setdefault(reel,{'reel':reel,'cuts':0})
        item['cuts']+=1
    if not 1<=len(reels)<=RELINK_MAX:raise ValueError(RELINK_UNSUPPORTED)
    return reels


def inspect_reels(payload):
    if not isinstance(payload,dict) or set(payload)!={'edl'} or not isinstance(payload['edl'],str):
        raise ValueError(RELINK_INVALID)
    df=bool(re.search(r'^\s*FCM:\s*DROP FRAME\s*$',payload['edl'],re.M|re.I))
    if df:inspect_drop_frame(payload)
    _,_,events=_parse(payload['edl'],drop_report=df)
    return {'reels':list(_plain_reels(events).values())}


def import_edl(payload,read_asset,validate,*,df_source=None):
    if not isinstance(payload,dict):raise ValueError('올바른 EDL 요청이 아니에요.')
    df=payload.get('conform29df') is True
    if df:
        if df_source is None or payload.get('fps')!=30:raise ValueError(DF_CONFORM)
        inspect_drop_frame({'edl':payload.get('edl')})
    title,metadata,events=_parse(payload.get('edl'),drop_report=df)
    fps=payload.get('fps')
    if type(fps) is not int or fps not in RATES:raise ValueError('24/25/30fps를 직접 선택하세요.')
    if not df and 'FPS' in metadata and metadata['FPS']!=str(fps):raise ValueError('선택한 프레임 속도와 EDL의 프레임 속도가 달라요.')
    rec_value=payload.get('recordOrigin','00:00:00:00')
    src_value=payload.get('sourceOrigin','00:00:00:00')
    parse=df_frame if df else lambda code:tc_parse(code,fps)
    rec_start,src_start=parse(rec_value),parse(src_value)
    for key,choice in [('RECORD ORIGIN',rec_value),('SOURCE ORIGIN',src_value)]:
        if key in metadata and parse(metadata[key])!=parse(choice):raise ValueError('선택한 타임코드 시작값과 EDL 값이 달라요: '+key)
    ids=payload.get('assetIds')
    if not isinstance(ids,list) or len(ids)>500 or not all(isinstance(i,str) and ID.fullmatch(i) for i in ids):
        raise ValueError('미디어 목록이 올바르지 않아요.')
    named=defaultdict(set);shortened=defaultdict(set); infos={}; paths={}; lengths={}
    for aid in set(ids):
        asset,path=read_asset(aid)
        if asset['type']!='video':continue
        infos[aid]=asset;paths[aid]=path
        for name in (asset.get('name'),path.name):
            if not name:continue
            key=_label(name)
            named[key].add(aid);shortened[key.rsplit('.',1)[0]].add(aid)
    mapping=payload.get('reelAssets',{})
    if (type(mapping) is not dict or len(mapping)>RELINK_MAX or
            any(type(aid) is not str or aid not in infos for aid in mapping.values()) or
            len(set(mapping.values()))!=len(mapping)):
        raise ValueError(RELINK_INVALID)
    if mapping and set(mapping)-_plain_reels(events).keys():
        raise ValueError(RELINK_INVALID)
    ids_by_reel={}; clips=[]; last=0; black=0
    dissolves=0
    last_reel=None
    for line,(reel,si,so,ri,ro),hints in events:
        hints=dict(hints)
        hints.pop('__event',None)
        paired=hints.pop('__dissolve',None)
        si,so,ri,ro=(parse(x) for x in (si,so,ri,ro))
        start,end=ri-rec_start,ro-rec_start
        length=end-start
        if length<=0 or start<last or not 0<=start<end<=fps*1800 or so-si!=length:
            raise ValueError(f'EDL {line}행에서 겹침, 길이 불일치 또는 타임라인 시작값을 확인하세요.')
        if paired:
            n,(_, (anchor_reel,*anchor_tc), anchor_hints)=paired
            old=clips[-1] if clips else None
            previous_src=(round((old['sourceIn']+old['duration'])*fps)+src_start) if old else -1
            anchor=[tc_parse(x,fps) for x in anchor_tc]
            if (not old or '__dissolve' in anchor_hints or reel in ('BL','BLACK') or not last_reel
                or old.get('transition') or anchor_reel!=last_reel or start!=last or not 1<=n<=min(8*fps,length)
                or anchor!=[previous_src,previous_src,ri,ri]):
                raise ValueError(f'EDL {line}행의 디졸브 기준점과 앞 컷이 일치하지 않아요.')
            if previous_src-src_start+n>math.floor(infos[old['assetId']]['duration']*fps+1e-6):
                raise ValueError(f'EDL {line}행의 디졸브에 필요한 앞 원본 여유가 부족해요.')
            for tag in ('FILE','CLIP NAME'):
                for hint in hints.get(tag,set())|anchor_hints.get(tag,set()):
                    if named.get(hint,set())!={old['assetId']}:
                        raise ValueError(f'EDL {line}행의 나가는 원본 이름이 앞 컷과 달라요.')
            hints={k[3:]:v for k,v in hints.items() if k.startswith('TO ')}
        last=end
        last_reel=reel
        if reel in ('BL','BLACK'):
            last_reel=None
            black+=1
            continue
        matches=set()
        manual=mapping.get(reel)
        for hint_type in ('FILE','CLIP NAME'):
            group=hints.get(hint_type,set())
            if len(group)>1:raise ValueError(f'EDL {line}행에 서로 다른 소스 이름이 있어요.')
            for hint in group:
                found=named.get(hint,set())
                if manual and found and manual not in found:
                    raise ValueError(f'EDL {line}행에서 지정한 릴과 일치하는 소스 이름이 달라요: {reel}')
                if len(found)>1 and not manual:raise ValueError(f'EDL {line}행: 현재 프로젝트에 같은 이름의 소스가 여러 개예요.')
                matches.update({manual} if manual else found)
        if len(matches)>1:raise ValueError(f'EDL {line}행의 이름과 파일 참조가 다른 소스에 연결돼요.')
        if not matches and not hints:
            matches=set(named.get(reel.casefold(),set())|shortened.get(reel.casefold(),set()))
            if manual and matches and manual not in matches:
                raise ValueError(f'EDL {line}행에서 지정한 릴의 이름이 이미 다른 원본과 일치해요: {reel}')
            if len(matches)>1 and not manual:raise ValueError(f'EDL {line}행: 릴 이름에 맞는 소스가 여러 개예요.')
        if manual:matches={manual}
        prior=ids_by_reel.get(reel)
        if matches and prior and prior not in matches:
            raise ValueError(f'EDL {line}행에서 같은 릴이 서로 다른 소스에 연결돼요: {reel}')
        if not matches and prior and not hints:matches={prior}
        if not matches:
            hint=next(iter(hints.get('FILE') or hints.get('CLIP NAME') or {reel}))
            raise ValueError(f'EDL {line}행의 원본을 현재 프로젝트에 먼저 가져오세요: {clean_text(hint)}')
        (aid,)=matches;ids_by_reel[reel]=aid
        src=si-src_start;end_src=so-src_start
        if aid not in lengths:lengths[aid]=df_source(infos[aid],paths[aid]) if df else math.floor(infos[aid]['duration']*fps+1e-6)
        if src<0 or end_src>lengths[aid]:
            raise ValueError(f'EDL {line}행의 소스 구간이 원본 길이를 벗어났어요. 소스 타임코드 시작값을 확인하세요.')
        clip={'id':uuid.uuid4().hex,'trackId':'edl-video','assetId':aid,'kind':'video','start':start/fps,
              'duration':length/fps,'sourceIn':src/fps,'volume':0}
        if paired:
            old['duration']=(round(old['duration']*fps)+n)/fps
            clip['transition']={'kind':'dissolve','fromId':old['id'],'duration':n/fps}
            dissolves+=1
        clips.append(clip)
    if not clips:raise ValueError('EDL에 가져올 영상 컷이 없어요.')
    if black and last>round((clips[-1]['start']+clips[-1]['duration'])*fps):
        raise ValueError('마지막 검은 구간은 자동으로 보존할 수 없어요. EDL에서 제거한 뒤 다시 시도하세요.')
    by_asset={aid:reel for reel,aid in ids_by_reel.items()}
    if len(by_asset)!=len(ids_by_reel):
        raise ValueError('같은 원본에 서로 다른 릴 이름을 지정한 EDL은 지원하지 않아요.')
    return {'project':validate({'version':1,'id':uuid.uuid4().hex,'name':title,'width':payload.get('width',1920),
               'height':payload.get('height',1080),'fps':fps,'tracks':[{'id':'edl-video','type':'visual','name':'EDL V1'}],
               'assets':[{'id':aid} for aid in sorted({c['assetId'] for c in clips})],'clips':clips,
               'edlExchange':{'fps':fps,'recordOrigin':rec_value,'sourceOrigin':src_value,'reels':by_asset,**({'dfConform':True} if df else {})}}),
            'cuts':len(clips),'blackGaps':black,'dissolves':dissolves}

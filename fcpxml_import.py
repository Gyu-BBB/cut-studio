"""Read the small, explicit single-spine subset of current Apple FCPXML.

Only project-local asset IDs are dereferenced through the caller's asset store.
An FCPXML URL contributes a filename label, never a file open or a network request.
"""
from collections import defaultdict
from fractions import Fraction
import re
import unicodedata
from urllib.parse import unquote, urlsplit
import uuid
import xml.etree.ElementTree as ET

from source_technical import validated as validate_technical

VERSIONS={f'1.{n}' for n in range(9,15)}
PROFILES={(1920,1080),(1080,1920),(1080,1080),(1280,720),(720,1280),(720,720),(3840,2160),(2160,3840)}
RATES={24,25,30,50,60}
ID=re.compile(r'[A-Za-z0-9_-]{1,64}\Z')
TIMECODE=re.compile(r'(-?(?:0|[1-9][0-9]{0,18}))(?:/([1-9][0-9]{0,9}))?s\Z')
METADATA={'note','marker','keyword','rating','analysis-marker','chapter-marker','metadata'}
CLIP_ATTRS={'ref','name','offset','start','duration','lane','enabled','srcEnable','format','tcStart','tcFormat','modDate',
            'audioRole','videoRole','audio-role','video-role','audioStart','audioDuration'}
SEQUENCE_ATTRS={'format','duration','tcStart','tcFormat','audioLayout','audioRate','renderFormat'}
GAP_ATTRS={'name','offset','start','duration','lane','enabled'}
PCM_ATTRS={'ref','name','offset','start','duration','lane','enabled','srcEnable','audioRole','audio-role'}
MAX_BYTES=1_000_000
MAX_CUTS=180

def rational(value, location):
    if isinstance(value,str):
        m=TIMECODE.fullmatch(value)
        if m:
            n,d=int(m[1]),int(m[2] or 1)
            if -(2**63)<=n<2**63 and 1<=d<2**31:
                return Fraction(n,d)
    raise ValueError(f'FCPXML {location}: 유효한 초 값(예: 41/25s)이 아니에요.')

def frame_exact(time, fps, location):
    count=time*fps
    if count.denominator!=1:
        raise ValueError(f'FCPXML {location}: 프레임 사이의 위치는 반올림하지 않아요.')
    return count.numerator

def _text(value):
    return ''.join(c if ord(c)>=32 and c not in '\x7f\u2028\u2029' else ' ' for c in str(value or ''))[:160].strip()

def _name(value, *, url=False):
    if not value:return ''
    if url:
        try: raw=urlsplit(value).path
        except ValueError:return ''
        raw=raw.replace('\\','/').rsplit('/',1)[-1]
        try: raw=unquote(raw,errors='strict')
        except UnicodeError:return ''
        if '/' in raw or '\\' in raw or '\x00' in raw:return ''
    else:
        raw=value.replace('\\','/').rsplit('/',1)[-1]
    return unicodedata.normalize('NFC',raw).casefold()

def _parse(text):
    if not isinstance(text,str) or len(text.encode('utf-8'))>MAX_BYTES:
        raise ValueError('FCPXML 파일은 UTF-8 텍스트 1MB 이하만 지원해요.')
    # Accept Apple's bare declaration, not any reference or internal subset.
    text=re.sub(r'<!DOCTYPE\s+fcpxml\s*>','',text,count=1)
    if re.search(r'<!\s*(DOCTYPE|ENTITY)\b',text,re.I):
        raise ValueError('외부 DTD와 XML 엔티티 선언은 열지 않아요.')
    try:root=ET.fromstring(text)
    except (ValueError,ET.ParseError) as exc:raise ValueError('FCPXML 문서를 읽을 수 없어요.') from exc
    if root.tag!='fcpxml' or root.get('version') not in VERSIONS:
        raise ValueError('Final Cut Pro FCPXML 1.9~1.14만 지원해요. FCP 7 XML은 기존 XML 메뉴를 사용하세요.')
    stack=[(root,0)];count=0
    while stack:
        node,depth=stack.pop();count+=1
        if count>14000 or depth>36:raise ValueError('FCPXML 문서가 너무 크거나 깊어요.')
        stack.extend((c,depth+1) for c in node)
    return root

def frame_rate(node, where):
    if node is None or node.tag!='format':raise ValueError(f'FCPXML {where}: format 리소스를 찾지 못했어요.')
    dur=rational(node.get('frameDuration'),where+' frameDuration')
    rate=1/dur if dur>0 else 0
    if rate not in RATES:
        raise ValueError(f'FCPXML {where}: 정수 24/25/30/50/60fps만 지원해요. 23.976/29.97/59.94 등은 가져오지 않아요.')
    return int(rate)

def check_format(node,where):
    cs=node.get('colorSpace','').strip().casefold()
    if cs and not re.fullmatch(r'1-1-1(?:\s*\(rec\.?\s*709\))?',cs):
        raise ValueError(f'FCPXML {where}: 명시된 색 공간이 Rec.709가 아니에요.')
    if node.get('fieldOrder','progressive') not in ('progressive','none'):
        raise ValueError(f'FCPXML {where}: 인터레이스 형식은 지원하지 않아요.')
    ph,pv=node.get('paspH','1'),node.get('paspV','1')
    if ph!=pv or not re.fullmatch(r'[1-9][0-9]{0,7}',ph):
        raise ValueError(f'FCPXML {where}: 정사각 픽셀만 지원해요.')

def registered_video_bounds(raw, declared_format, fps):
    """Reject known relink contradictions, not certify physical file identity.

    A saved nominal rate is not CFR proof. Legacy registrations may lack rate
    or video-frame count; preserve that existing timing-only path without
    pretending unknown facts have been independently verified.
    """
    if 'sourceTechnical' in raw:
        technical=validate_technical(raw['sourceTechnical'])
        if technical is None:
            raise ValueError('등록된 원본 영상의 기술 정보를 확인할 수 없어요.')
        rate=technical['declaredRate']
        if rate is not None and Fraction(rate)!=fps:
            raise ValueError('등록된 원본 영상 FPS와 FCPXML 시퀀스 FPS가 달라요.')
    if declared_format is not None:
        dims=(declared_format.get('width'),declared_format.get('height'))
        if dims!=(None,None):
            if not all(isinstance(v,str) and re.fullmatch(r'[1-9][0-9]{0,4}',v) and 2<=int(v)<=32768 for v in dims):
                raise ValueError('FCPXML 원본 영상 해상도 선언이 올바르지 않아요.')
            registered=(raw.get('width'),raw.get('height'))
            if registered!=(None,None) and (not all(type(v) is int and 2<=v<=32768 for v in registered)
                    or registered!=tuple(map(int,dims))):
                raise ValueError('등록된 원본 영상 해상도와 FCPXML 소스 해상도가 달라요.')
    if 'reverseSource' in raw:
        clock=raw['reverseSource']
        if (type(clock) is not dict or set(clock)!={'fps','frames'} or type(clock['fps']) is not int
                or type(clock['frames']) is not int or not 1<=clock['frames']<=999_999_999):
            raise ValueError('등록된 원본 영상 프레임 정보를 확인할 수 없어요.')
        if clock['fps']!=fps:
            raise ValueError('등록된 원본 영상 FPS와 FCPXML 시퀀스 FPS가 달라요.')
        return clock['frames']
    return None


def import_fcpxml(payload,read_asset,validate):
    if not isinstance(payload,dict):raise ValueError('올바른 FCPXML 요청이 아니에요.')
    preserve=payload.get('preserveNdfOrigin',False)
    if type(preserve) is not bool:raise ValueError('Invalid explicit FCPXML NDF origin option.')
    root=_parse(payload.get('xml'))
    projects=[*root.findall('project'),*root.findall('./event/project'),*root.findall('./library/event/project')]
    if len(projects)!=1:
        raise ValueError('FCPXML에 최상위 프로젝트가 정확히 하나 있어야 해요.')
    project=projects[0]; sequences=project.findall('sequence')
    if len(sequences)!=1 or len(project)!=1:raise ValueError('프로젝트 내 단일 시퀀스만 지원해요.')
    seq=sequences[0]
    if set(seq.attrib)-SEQUENCE_ATTRS:
        raise ValueError('지원하지 않는 FCPXML 시퀀스 설정: '+', '.join(sorted(set(seq.attrib)-SEQUENCE_ATTRS))[:160])
    if seq.get('tcFormat','NDF')!='NDF':raise ValueError('드롭 프레임 타임코드는 지원하지 않아요.')
    spines=seq.findall('spine')
    if len(spines)!=1 or any(c.tag not in METADATA|{'spine'} for c in seq):
        raise ValueError('한 개의 기본 스토리라인(spine)만 지원해요.')
    spine=spines[0]
    if set(spine.attrib)-{'name','lane'} or spine.get('lane','0')!='0':
        raise ValueError('기본 스토리라인에 배치 이동이나 추가 레인이 있어요.')
    resources=root.findall('resources'); index={}
    if len(resources)!=1:raise ValueError('FCPXML의 resources가 한 개 필요해요.')
    for node in resources[0]:
        rid=node.get('id')
        if rid:
            if not ID.fullmatch(rid) or rid in index:raise ValueError('FCPXML 리소스 ID가 잘못됐거나 중복돼요.')
            index[rid]=node
    f=index.get(seq.get('format'));fps=frame_rate(f,'sequence')
    check_format(f,'sequence')
    wh=(f.get('width'),f.get('height'))
    if not all(isinstance(x,str) and re.fullmatch(r'[0-9]{2,4}',x) for x in wh):
        raise ValueError('FCPXML format에 가로·세로 해상도가 필요해요.')
    width,height=map(int,wh)
    if (width,height) not in PROFILES:raise ValueError('이 해상도는 컷 스튜디오에서 자동 변환하지 않아요.')
    offset_base=rational(seq.get('tcStart','0s'),'sequence tcStart')
    declared=frame_exact(rational(seq.get('duration'),'sequence duration'),fps,'sequence duration') if seq.get('duration') is not None else None
    if declared is not None and not 0<declared<=fps*1800:raise ValueError('FCPXML 시퀀스 길이는 30분 이하여야 해요.')
    origin_frames=frame_exact(offset_base,fps,'sequence tcStart')
    if preserve and (origin_frames<0 or origin_frames>=86400*fps or
                     origin_frames and fps not in (24,25,30) or
                     declared is not None and origin_frames+declared>86400*fps):
        raise ValueError('FCPXML NDF origin requires supported 24/25/30fps and a bounded same-day sequence.')
    ids=payload.get('assetIds')
    if not isinstance(ids,list) or len(ids)>500 or not all(isinstance(i,str) and ID.fullmatch(i) for i in ids):
        raise ValueError('미디어 목록이 올바르지 않아요.')
    lookup=defaultdict(set);infos={};media_by_ref={}
    for aid in set(ids):
        raw,path=read_asset(aid)
        if raw['type'] not in ('video','audio'):continue
        infos[aid]=raw
        for key in {_name(raw.get('name')),_name(path.name)}-{''}:
            lookup[key].add(aid)

    def media(ref,kind='video'):
        cache_key=(ref,kind)
        if cache_key in media_by_ref:return media_by_ref[cache_key]
        asset=index.get(ref)
        if asset is None or asset.tag!='asset':
            raise ValueError('FCPXML 컷이 asset 리소스를 참조하지 않아요: '+_text(ref))
        if kind=='video' and asset.get('hasVideo','1')!='1':
            raise ValueError('FCPXML 영상 컷에 영상 원본이 필요해요.')
        if kind=='audio' and (asset.get('hasVideo','0')!='0' or asset.get('hasAudio')!='1'
                              or asset.get('audioSources','1')!='1' or asset.get('audioRate','48000')!='48000'
                              or asset.get('audioChannels','1') not in ('1','2') or asset.get('format')):
            raise ValueError('FCPXML 연결 오디오에는 48 kHz 오디오 전용 원본이 필요해요.')
        fmt=asset.get('format');src_format=None
        if fmt:
            src_format=index.get(fmt)
            if frame_rate(src_format,'asset '+_text(ref))!=fps:
                raise ValueError('FCPXML의 소스 FPS와 프로젝트 FPS가 달라요: '+_text(ref))
            check_format(src_format,'asset '+_text(ref))
        original=[m for m in asset.findall('media-rep') if m.get('kind')=='original-media']
        if len(original)>1 or (not original and asset.findall('media-rep') and not asset.get('src')):
            raise ValueError('프록시만 있거나 원본 참조가 여럿인 FCPXML 리소스는 지원하지 않아요.')
        src=original[0].get('src') if original else asset.get('src')
        if original and not src:raise ValueError('FCPXML 원본 파일 참조에 이름이 없어요.')
        key=_name(src,url=True) if src else _name(asset.get('name'))
        candidates={aid for aid in lookup.get(key,set()) if infos[aid]['type']==kind}
        if len(candidates)>1:
            raise ValueError('프로젝트에 동일한 이름의 원본이 여럿 있어요: '+_text(key))
        if len(candidates)!=1:
            raise ValueError('현재 프로젝트에 원본 미디어를 먼저 가져오세요: '+_text(key or ref))
        (aid,)=candidates
        registered_frames=registered_video_bounds(infos[aid],src_format,fps) if kind=='video' else None
        source_base=rational(asset.get('start','0s'),'asset start')
        frame_exact(source_base,48000 if kind=='audio' else fps,'asset start')
        d=rational(asset.get('duration'),'asset duration') if asset.get('duration') is not None else None
        if d is not None and d<=0:raise ValueError('FCPXML 원본의 길이가 올바르지 않아요.')
        media_by_ref[cache_key]=(aid,asset,source_base,d,registered_frames)
        return media_by_ref[cache_key]

    def connected_audio(node,parent_start,parent_length,parent_origin,where):
        if seq.get('audioLayout','stereo')!='stereo' or seq.get('audioRate','48k')!='48k':
            raise ValueError(f'FCPXML {where}: 시퀀스 오디오는 48 kHz 스테레오만 지원해요.')
        if (root.get('version')=='1.9' or len(node) or set(node.attrib)-PCM_ATTRS
                or node.get('lane')!='-1' or node.get('enabled','1')!='1'
                or node.get('srcEnable','all') not in ('all','audio')):
            raise ValueError(f'FCPXML {where}: lane -1의 효과 없는 연결 WAV 컷만 지원해요.')
        aid,asset,base,declared_duration,_=media(node.get('ref'),'audio')
        proof=infos[aid].get('aafPcmSource')
        if not isinstance(proof,dict) or type(proof.get('samples')) is not int or not 1<=proof['samples']<=86400*48000:
            raise ValueError(f'FCPXML {where}: 먼저 표준 48 kHz PCM16 WAV 원본을 가져오세요.')
        channels=infos[aid].get('sourceMetadata',{}).get('audio',[])
        declared_channels=asset.get('audioChannels')
        if (len(channels)!=1 or channels[0].get('channels') not in (1,2)
                or (declared_channels and int(declared_channels)!=channels[0]['channels'])):
            raise ValueError(f'FCPXML {where}: 원본 WAV와 선언된 채널 수가 맞지 않아요.')
        offset=rational(node.get('offset'),where+' offset')-parent_origin
        rel=frame_exact(offset,fps,where+' anchor offset')
        src=frame_exact(rational(node.get('start'),where+' start')-base,fps,where+' source start')
        length=frame_exact(rational(node.get('duration'),where+' duration'),fps,where+' duration')
        pos=parent_start+rel
        if (rel<0 or length<=0 or rel+length>parent_length or src<0
                or (src+length)*48000>proof['samples']*fps
                or (declared_duration is not None and Fraction(src+length,fps)>declared_duration)):
            raise ValueError(f'FCPXML {where}: 연결 WAV 컷의 위치나 원본 범위를 벗어났어요.')
        if pos*1000%fps:
            raise ValueError(f'FCPXML {where}: WAV 배치를 정밀하게 옮기려면 1 ms 경계가 필요해요.')
        clip={'id':uuid.uuid4().hex,'trackId':'fcpxml-a1','assetId':aid,'kind':'audio',
              'start':pos/fps,'duration':length/fps,'sourceIn':src/fps,'volume':1}
        return clip,('audioRole' in node.attrib or 'audio-role' in node.attrib)

    clips=[];audio=[];used=set();last=0;warnings={'mutedAudio':0,'omittedRoles':0,'omittedMetadata':sum(c.tag in METADATA for c in seq),'explicitGaps':0}
    for i,node in enumerate(spine,1):
        kind=node.tag;where=f'스토리라인 {i}'
        if kind not in ('asset-clip','gap'):
            raise ValueError(f'FCPXML {where}: {kind}는 지원하지 않아요. 기본 영상 컷과 빈 구간, 지원되는 연결 WAV만 가져올 수 있어요.')
        if node.get('lane','0')!='0' or node.get('enabled','1')!='1':
            raise ValueError(f'FCPXML {where}: 추가 레인이나 비활성 클립은 지원하지 않아요.')
        unknown=set(node.attrib)-(CLIP_ATTRS if kind=='asset-clip' else GAP_ATTRS)
        if unknown:raise ValueError(f'FCPXML {where}: 지원하지 않는 설정 '+', '.join(sorted(unknown))[:160])
        anchors=[]
        for child in node:
            if child.tag in METADATA:warnings['omittedMetadata']+=1
            elif kind=='asset-clip' and child.tag=='asset-clip':anchors.append(child)
            elif kind=='asset-clip' and child.tag in ('audio-channel-source','adjust-volume','filter-audio'):
                # All inherited source audio is intentionally muted; report omitted roles/routing.
                warnings['omittedRoles']+=1
            else:
                raise ValueError(f'FCPXML {where}: {child.tag}는 가져오지 않아요. 효과·전환·연결 클립을 제거한 버전을 사용하세요.')
        raw_offset=node.get('offset')
        if raw_offset is None and (i!=1 or offset_base!=0):
            raise ValueError(f'FCPXML {where}: 정확한 위치를 위해 offset이 필요해요.')
        start=frame_exact(rational(raw_offset or '0s',where+' offset')-offset_base,fps,where+' offset')
        if start<last or start<0:
            raise ValueError(f'FCPXML {where}: 편집이 겹치거나 시퀀스 시작 전이에요.')
        if kind=='asset-clip':
            if len(clips)>=MAX_CUTS:raise ValueError('FCPXML 영상 컷은 최대 180개만 지원해요.')
            aid,asset,source_base,source_duration,registered_frames=media(node.get('ref'))
            fmt=node.get('format')
            if fmt:
                clip_format=index.get(fmt)
                if frame_rate(clip_format,where)!=fps:raise ValueError(f'FCPXML {where}: 개별 컷 FPS 변경은 지원하지 않아요.')
                check_format(clip_format,where)
            if node.get('srcEnable','all') not in ('all','video'):
                raise ValueError(f'FCPXML {where}: 오디오 전용 컷은 지원하지 않아요.')
            origin=rational(node.get('start','0s'),where+' start')
            src=frame_exact(origin-source_base,fps,where+' source start')
            if src<0:raise ValueError(f'FCPXML {where}: 영상 구간이 원본 타임코드보다 앞이에요.')
            if node.get('duration') is None and source_duration is not None:
                length=frame_exact(source_duration,fps,where+' asset duration')
            else:length=frame_exact(rational(node.get('duration'),where+' duration'),fps,where+' duration')
            limit=Fraction(str(infos[aid]['duration']))*fps
            # File probe stores six decimals; tolerate a single microsecond, not a partial frame.
            if (registered_frames is not None and src+length>registered_frames) or src+length>limit+Fraction(fps,1_000_000) or (
                    source_duration is not None and Fraction(src+length,fps)>source_duration):
                raise ValueError(f'FCPXML {where}: 영상 구간이 원본 파일의 길이를 넘어요.')
            if node.get('srcEnable','all')=='all' and (infos[aid].get('hasAudio') or asset.get('hasAudio')=='1'):
                warnings['mutedAudio']+=1
            if any(k in node.attrib for k in ('audioRole','audio-role','videoRole','video-role','audioStart','audioDuration')):
                warnings['omittedRoles']+=1
            clips.append({'id':uuid.uuid4().hex,'trackId':'fcpxml-v1','assetId':aid,'kind':'video','start':start/fps,
                          'duration':length/fps,'sourceIn':src/fps,'volume':0})
            used.add(aid)
            if len(anchors)>2:
                raise ValueError(f'FCPXML {where}: 영상 컷에 연결 WAV 최대 두 개를 지원해요.')
            approved=sorted((connected_audio(anchor,start,length,origin,where+' WAV') for anchor in anchors),
                            key=lambda entry:entry[0]['start'])
            end_wav=start
            for clip,omitted in approved:
                at=round(clip['start']*fps)
                if at<end_wav:
                    raise ValueError(f'FCPXML {where}: 연결 WAV가 겹쳐요. 겹치지 않는 lane -1만 지원해요.')
                end_wav=at+round(clip['duration']*fps)
                audio.append(clip);used.add(clip['assetId']);warnings['omittedRoles']+=omitted
        else:
            length=frame_exact(rational(node.get('duration'),where+' duration'),fps,where+' duration')
            warnings['explicitGaps']+=1
        last=start+length
        if len(clips)+len(audio)>MAX_CUTS:raise ValueError('FCPXML 영상과 WAV 컷은 합계 최대 180개만 지원해요.')
        if length<=0 or last>fps*1800 or (declared is not None and last>declared):
            raise ValueError(f'FCPXML {where}: 컷 길이가 시퀀스 허용 범위를 벗어났어요.')
    if not clips:raise ValueError('FCPXML에 가져올 영상 컷이 없어요.')
    tail=round((clips[-1]['start']+clips[-1]['duration'])*fps)
    if max(last,declared or 0)>tail:
        raise ValueError('FCPXML 끝의 빈 구간은 보존할 수 없어요. 원본에서 제거한 뒤 다시 시도하세요.')
    tracks=[{'id':'fcpxml-v1','type':'visual','name':'FCPXML V1'}]
    if audio: tracks.append({'id':'fcpxml-a1','type':'audio','name':'FCPXML A1'})
    raw={'version':1,'id':uuid.uuid4().hex,'name':_text(project.get('name')) or 'FCPXML import',
         'width':width,'height':height,'fps':fps,'tracks':tracks,
         'assets':[{'id':aid} for aid in sorted(used)],'clips':clips+audio}
    if preserve and origin_frames:
        if origin_frames+tail>86400*fps:raise ValueError('FCPXML NDF origin crosses 24 hours.')
        raw['aafTimecode']={'fps':fps,'startFrame':origin_frames}
    verified=validate(raw)
    if preserve and verified.get('aafTimecode')!=raw.get('aafTimecode'):
        raise ValueError('FCPXML NDF origin could not be preserved.')
    got={c['id']:c for c in verified['clips']}
    for clip in clips+audio:
        current=got.get(clip['id'],{})
        if any(key not in current or round(current[key]*fps)!=round(clip[key]*fps) for key in ('start','duration','sourceIn')):
            raise ValueError('컷을 프레임 단위로 보존할 수 없어 가져오기를 중단했어요.')
    return {'project':verified,'cuts':len(clips),'audioCuts':len(audio),'version':root.get('version'),'warnings':warnings}

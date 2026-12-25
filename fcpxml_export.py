"""Export Cut Studio's primary video cuts as a local-reference FCPXML document."""
import math
from fractions import Fraction
from pathlib import Path
from xml.etree import ElementTree as ET

from aaf_export import pcm_metadata

RATES={24,25,30,50,60}
PROFILES={(1920,1080),(1080,1920),(1080,1080),(1280,720),(720,1280),(720,720),(3840,2160),(2160,3840)}
VERSION='1.14'
PCM_VERSION='1.10'
PCM_SCOPE=('FCPXML 영상 + WAV는 같은 영상 컷 안에 완전히 들어오는 48 kHz PCM16 WAV만 지원해요. '
           '오디오 트랙 하나, 영상 컷마다 겹치지 않는 WAV 최대 두 개, 효과·페이드·솔로·게인 변경 없는 음원만 내보내요.')
MAX_CUTS=180
MAX_TIME=1800
ORIGIN_BINDING='시작 타임코드와 AAF 원본 식별자가 함께 있는 프로젝트는 이 FCPXML 형식에 정확히 보존할 수 없어요.'

def _label(value,fallback):
    text=''.join(c for c in str(value or '') if (32<=ord(c)<=55295 or 57344<=ord(c)<=65533 or 65536<=ord(c)<=1114111))
    return text.strip()[:150] or fallback

def seconds(frames,fps):
    q=Fraction(frames,fps)
    return f'{q}s'

def _frames(value,fps,label):
    if isinstance(value,bool) or not isinstance(value,(float,int)) or not math.isfinite(value):
        raise ValueError(f'FCPXML {label}: 시간 값이 올바르지 않아요.')
    nearest=round(value*fps)
    if abs(nearest-value*fps)>1e-5:
        raise ValueError(f'FCPXML {label}: 프레임 사이의 컷은 반올림하지 않아요.')
    return nearest

def _effect(clip):
    baseline={'x':.5,'y':.5,'scale':1,'rotation':0,'opacity':1,'brightness':0,'contrast':1,
              'saturation':1,'maskShape':'none','endX':None,'endY':None,'fadeIn':0,'fadeOut':0}
    return any(clip.get(k,v)!=v for k,v in baseline.items()) or any(clip.get(k) for k in (
        'lutId','effects','motionKeys','maskKeys','transformKeys','transition',
        'cropLeft','cropRight','cropTop','cropBottom'))

def _audio_edit(clip,track):
    return clip.get('volume',1)!=1 or any(clip.get(k) for k in (
        'audioFadeIn','audioFadeOut','audioFX','audioCrossfade')) or any(track.get(k) for k in (
        'audioGainDb','audioSolo'))

def _as_fraction(v):
    if not isinstance(v,str) or len(v)>50:return None
    try:return Fraction(v)
    except (ValueError,ZeroDivisionError,OverflowError):return None

def video_fields(probe,asset,fps):
    """Check original media's advertised time base, nominal rates and dimensions."""
    streams=probe.get('streams',[])
    candidates=[s for s in streams if s.get('codec_type')=='video' and not s.get('disposition',{}).get('attached_pic')]
    label=_label(asset.get('name'),'영상')
    if len(candidates)!=1:raise ValueError('FCPXML에는 영상 스트림 하나로 된 원본만 사용할 수 있어요: '+label)
    v=candidates[0]
    if any(_as_fraction(v.get(k))!=fps for k in ('r_frame_rate','avg_frame_rate')):
        raise ValueError('FCPXML 원본과 타임라인의 정수 프레임 속도가 같아야 해요: '+label)
    if v.get('field_order') not in (None,'unknown','progressive'):
        raise ValueError('FCPXML에서 인터레이스 원본은 지원하지 않아요: '+label)
    if v.get('sample_aspect_ratio') not in (None,'N/A','0:1','1:1'):
        raise ValueError('FCPXML에는 정사각 픽셀 원본만 사용할 수 있어요: '+label)
    begins=(_as_fraction(v.get('start_time')),_as_fraction(probe.get('format',{}).get('start_time')))
    if any(t is not None and abs(t)>Fraction(1,1_000_000) for t in begins):
        raise ValueError('FCPXML 원본 시작 타임스탬프가 0인 미디어만 지원해요: '+label)
    for obj in [*streams,probe.get('format',{})]:
        for key,value in obj.get('tags',{}).items():
            if key.lower()=='timecode' and value not in ('00:00:00:00',''):
                raise ValueError('FCPXML은 00:00:00:00 이외의 원본 내장 타임코드를 보존하지 않아요: '+label)
    if v.get('color_transfer') in ('smpte2084','arib-std-b67') or v.get('color_primaries')=='bt2020':
        raise ValueError('FCPXML에서 HDR·BT.2020 원본은 지원하지 않아요: '+label)
    width,height=v.get('width'),v.get('height')
    if (width,height)!=(asset.get('width'),asset.get('height')) or any(
        item.get('rotation') for item in v.get('side_data_list',())):
        raise ValueError('FCPXML에서 회전 메타데이터가 적용된 원본은 지원하지 않아요: '+label)
    if not isinstance(width,int) or not isinstance(height,int) or not 2<=width<=32768 or not 2<=height<=32768:
        raise ValueError('FCPXML 원본 영상에서 프레임 크기를 확인하지 못했어요: '+label)
    tb=_as_fraction(v.get('time_base'))
    ts=v.get('duration_ts')
    duration=tb*ts if tb and type(ts) is int and ts>0 else _as_fraction(v.get('duration'))
    if duration is None or duration<=0:raise ValueError('FCPXML 원본 비디오 스트림의 정확한 길이를 알 수 없어요: '+label)
    return width,height,math.floor(duration*fps)

def export_fcpxml(project,read_asset,inspect,*,include_wav=False,offline_source=None,preserve_ndf_origin=False):
    # The separately scoped timing-only output has no physical file to probe.
    # It uses a trusted, local stored-clock descriptor adapter, never caller XML.
    if offline_source is not None and (inspect is not None or include_wav):
        raise ValueError('Offline timing-only FCPXML cannot include inspected or connected media.')
    fps=project.get('fps')
    if fps not in RATES or (project.get('width'),project.get('height')) not in PROFILES:
        raise ValueError('FCPXML은 지원 해상도의 정수 24/25/30/50/60fps 프로젝트만 내보내요.')
    all_tracks={t['id']:t for t in project['tracks']}
    active={t['id'] for t in project['tracks'] if t['type']=='visual' and not t.get('muted')}
    cuts=[c for c in project['clips'] if c['kind']=='video' and c['trackId'] in active]
    if not cuts:raise ValueError('FCPXML로 내보낼 활성 영상 컷이 없어요.')
    if len(cuts)>MAX_CUTS or len({c['trackId'] for c in cuts})!=1:
        raise ValueError('FCPXML은 활성 영상 트랙 하나와 최대 180개 컷만 내보내요.')
    wav_clips=[c for c in project['clips'] if c['kind']=='audio'] if include_wav else []
    if include_wav and (
            not wav_clips or len(cuts)+len(wav_clips)>MAX_CUTS
            or len({c['trackId'] for c in wav_clips})!=1
            or any(t.get('audioSolo') for t in all_tracks.values())
            or any(c.get('kind')=='video' and c['trackId'] not in active and not all_tracks[c['trackId']].get('muted')
                   for c in project['clips'])):
        raise ValueError(PCM_SCOPE)
    selected=[]
    last=0
    for c in sorted(cuts,key=lambda c:c['start']):
        start,length,source=(_frames(c[k],fps,k) for k in ('start','duration','sourceIn'))
        if length<=0 or start<0 or start+length>MAX_TIME*fps or source<0:
            raise ValueError('FCPXML 컷 길이 또는 소스 위치가 지원 범위를 벗어났어요.')
        if start<last:raise ValueError('같은 트랙에서 영상 컷이 겹쳐서 FCPXML로 내보낼 수 없어요.')
        selected.append((c,start,length,source))
        last=start+length

    origin=0
    if preserve_ndf_origin:
        if offline_source is not None:raise ValueError('FCPXML NDF origin is not an offline timing-only export.')
        from exchange import _project_origin
        origin=_project_origin(project,last)
        # The FCPXML resource represents local URLs, not authored AAF
        # material/source identity, even when a bound asset is unused here.
        if origin and 'aafReferenceBinding' in project:raise ValueError(ORIGIN_BINDING)
    version=PCM_VERSION if include_wav else VERSION
    root=ET.Element('fcpxml',version=version)
    res=ET.SubElement(root,'resources')
    formats={}
    next_id=1
    def new_id():
        nonlocal next_id
        i='r'+str(next_id);next_id+=1;return i
    def format_id(w,h):
        fid=formats.get((w,h))
        if fid:return fid
        fid=new_id(); formats[(w,h)]=fid
        ET.SubElement(res,'format',id=fid,frameDuration=seconds(1,fps),width=str(w),height=str(h))
        return fid

    seq_id=format_id(project['width'],project['height'])
    # An active cut can repeat an asset; the export probes and describes that source only once.
    refs={}
    claims={}
    descriptors=[]; pcm_refs={}; connected={}
    for c,start,length,source in selected:
        aid=c['assetId']
        if aid not in refs:
            asset,path=read_asset(aid)
            if asset.get('type')!='video' or asset.get('id')!=aid or not isinstance(path,Path) or not path.is_absolute():
                raise ValueError('FCPXML에서 확인된 로컬 영상 파일만 참조할 수 있어요.')
            # The media store resolved this path; never consult an external EDL/XML/file URL.
            label=_label(asset.get('name'),'영상')
            key=path.name.casefold()
            if key in claims and claims[key]!=aid:
                raise ValueError('FCPXML에 같은 파일 이름으로 서로 다른 원본을 넣을 수 없어요: '+label)
            claims[key]=aid
            if offline_source is None:
                observed=inspect(path)
                w,h,available=video_fields(observed,asset,fps)
            else:
                w,h,available=offline_source(aid)
                if asset.get('hasAudio') is not False or (w,h)!=(asset.get('width'),asset.get('height')):
                    raise ValueError('Unverified offline FCPXML source geometry.')
            if include_wav and any(st.get('codec_type')=='audio' for st in observed.get('streams',[]))!=bool(asset.get('hasAudio')):
                raise ValueError('FCPXML 영상 원본의 현재 오디오 구조가 등록 정보와 달라요.')
            if available<=0:raise ValueError('FCPXML에 넣을 원본 프레임이 없어요: '+label)
            source_id=format_id(w,h);rid=new_id()
            refs[aid]=(asset,path,label,available,source_id,rid)
        asset,path,label,available,source_id,rid=refs[aid]
        if source+length>available:raise ValueError('FCPXML 컷의 소스 범위가 원본 비디오 스트림보다 길어요: '+label)
        if include_wav and asset.get('hasAudio') and c.get('volume',1)!=0:
            raise ValueError('FCPXML 영상 + WAV에서는 영상 원본의 내장 오디오를 먼저 음소거해야 해요.')
        descriptors.append((rid,label,start,length,source,c['id']))
    for c in sorted(wav_clips,key=lambda c:c['start']):
        track=all_tracks[c['trackId']]
        if (track['type']!='audio' or track.get('muted') or _audio_edit(c,track)
                or c.get('audioDetached') or c.get('audioFromVideo') or c.get('speedCurve')
                or c.get('reverseVideo') or c.get('ratePercent',100)!=100 or c.get('freezeAt') is not None):
            raise ValueError(PCM_SCOPE)
        start,length,source=(_frames(c[k],fps,'WAV '+k) for k in ('start','duration','sourceIn'))
        parents=[(video,begin,source_in) for video,begin,n,source_in in selected
                 if begin<=start and start+length<=begin+n]
        if len(parents)!=1 or source<0 or length<=0 or start*1000%fps:
            raise ValueError(PCM_SCOPE)
        parent,begin,parent_in=parents[0]
        group=connected.setdefault(parent['id'],[])
        offset=parent_in+(start-begin)
        if len(group)>=2 or (group and offset<group[-1][2]+group[-1][3]):
            raise ValueError(PCM_SCOPE)
        aid=c['assetId']
        if aid not in pcm_refs:
            asset,path=read_asset(aid)
            if (asset.get('id')!=aid or asset.get('type')!='audio' or not isinstance(path,Path)
                    or not path.is_absolute() or path.suffix.lower()!='.wav'):
                raise ValueError(PCM_SCOPE)
            label=_label(asset.get('name'),'WAV')
            key=path.name.casefold()
            if key in claims and claims[key]!=aid:
                raise ValueError('FCPXML에 같은 파일 이름으로 서로 다른 원본을 넣을 수 없어요: '+label)
            claims[key]=aid
            probe=inspect(path)
            proof=pcm_metadata(probe,'audio','.wav')
            if proof is None or asset.get('aafPcmSource')!=proof:
                raise ValueError(PCM_SCOPE)
            channels=probe['streams'][0]['channels']
            pcm_refs[aid]=(path,label,proof['samples'],channels,new_id())
        path,label,samples,channels,rid=pcm_refs[aid]
        if (source+length)*48000>samples*fps:
            raise ValueError('FCPXML에 넣을 WAV의 컷 범위가 원본 샘플 수를 넘어요.')
        group.append((rid,label,offset,length,source))

    for asset,path,label,available,source_id,rid in refs.values():
        node=ET.SubElement(res,'asset',id=rid,name=label,start='0s',duration=seconds(available,fps),
                           hasVideo='1',hasAudio='1' if asset.get('hasAudio') else '0',format=source_id)
        ET.SubElement(node,'media-rep',kind='original-media',src=path.as_uri())

    for path,label,samples,channels,rid in pcm_refs.values():
        node=ET.SubElement(res,'asset',id=rid,name=label,start='0s',duration=seconds(samples,48000),
                           hasVideo='0',hasAudio='1',audioSources='1',audioRate='48000',audioChannels=str(channels))
        ET.SubElement(node,'media-rep',kind='original-media',src=path.as_uri())
    lib=ET.SubElement(root,'library')
    event=ET.SubElement(lib,'event',name='Cut Studio')
    p=ET.SubElement(event,'project',name=_label(project.get('name'),'Cut Studio'))
    seq=ET.SubElement(p,'sequence',format=seq_id,duration=seconds(last,fps),tcStart=seconds(origin,fps),tcFormat='NDF')
    if include_wav:seq.attrib.update(audioLayout='stereo',audioRate='48k')
    spine=ET.SubElement(seq,'spine')
    end=0
    for rid,label,start,length,src,cid in descriptors:
        if start>end:ET.SubElement(spine,'gap',name='Gap',offset=seconds(origin+end,fps),start='0s',duration=seconds(start-end,fps))
        primary=ET.SubElement(spine,'asset-clip',ref=rid,name=label,offset=seconds(origin+start,fps),
                      start=seconds(src,fps),duration=seconds(length,fps),srcEnable='video')
        for aref,alabel,offset,alen,asrc in connected.get(cid,()):
            ET.SubElement(primary,'asset-clip',ref=aref,name=alabel,lane='-1',offset=seconds(offset,fps),
                          start=seconds(asrc,fps),duration=seconds(alen,fps),srcEnable='audio')
        end=start+length
    ET.indent(root)
    xml='<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE fcpxml>\n'+ET.tostring(root,encoding='unicode')+'\n'
    # Preserve local filename information but never copy the referenced media bytes into the XML.
    connected_count=sum(map(len,connected.values()))
    return {'xml':xml,'version':version,'cuts':len(cuts),'audioCuts':connected_count,
            'omittedClips':len(project['clips'])-len(cuts)-connected_count,
            'omittedEffects':sum(bool(_effect(c)) for c in cuts),'omittedMarkers':len(project.get('markers',[])),
            'omittedAudioCuts':sum(bool(refs[c['assetId']][0].get('hasAudio')) for c in cuts),'ignoredRange':bool(project.get('exportRange')),
            'omittedAudioEdits':sum(bool(_audio_edit(c,all_tracks[c['trackId']])) for c in cuts)}

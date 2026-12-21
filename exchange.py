"""Cut-only Final Cut Pro 7 XML (xmeml) interchange. Never opens a referenced path."""
from pathlib import PurePath
from urllib.parse import unquote, urlsplit
from collections import defaultdict
import re, unicodedata, uuid, xml.etree.ElementTree as ET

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

def export_xml(project, read_asset):
    fps=project['fps']; frame=lambda s:round(s*fps)
    root=ET.Element('xmeml',version='5')
    seq=child(root,'sequence',id='cut-studio-sequence')
    child(seq,'name',project['name'])
    child(seq,'duration',max((frame(c['start']+c['duration']) for c in project['clips']),default=0))
    rate(seq,fps)
    tc=child(seq,'timecode');rate(tc,fps);child(tc,'string','00:00:00:00');child(tc,'frame',0);child(tc,'displayformat','NDF')
    media=child(seq,'media');v=child(media,'video');a=child(media,'audio')
    settings(child(v,'format'),project['width'],project['height'],fps)
    am=child(child(a,'format'),'samplecharacteristics');child(am,'depth',16);child(am,'samplerate',48000);child(a,'numOutputChannels',2)
    asset_cache={}; full_files=set(); effects=0; titles=0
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
                au=child(m,'audio');ch=child(au,'samplecharacteristics');child(ch,'depth',16);child(ch,'samplerate',48000);child(au,'channelcount',2)
        if ca['type']=='image':child(node,'stillframe','TRUE')
        st=child(node,'sourcetrack');child(st,'mediatype',lane);child(st,'trackindex',1)
        return node
    tracks={'visual':0,'audio':0}; audio_seen=False; native_audio=[]
    descriptors={}
    for t in project['tracks']:
        lane='video' if t['type']=='visual' else 'audio'
        tr=child(v if lane=='video' else a,'track')
        tracks[t['type']]+=1;ti=tracks[t['type']]
        child(tr,'name',t['name']);child(tr,'enabled','FALSE' if t.get('muted') else 'TRUE');child(tr,'locked','FALSE')
        for c in sorted((c for c in project['clips'] if c['trackId']==t['id']),key=lambda c:c['start']):
            if c['kind']=='text':titles+=1;continue
            aid=c['assetId']
            if aid not in asset_cache:asset_cache[aid]=read_asset(aid)
            if any(c.get(k,default)!=default and (k not in ('keyframes','motionKeys','maskPath') or c.get(k)) for k,default in FEATURES.items()):effects+=1
            identity='cut-'+c['id']; ci=len(tr.findall('clipitem'))+1
            ni=item(tr,c,lane,ti,identity);descriptors[identity]=(ni,lane,ti,ci)
            if lane=='video' and asset_cache[aid][0].get('hasAudio') and c.get('volume',1)>0:
                native_audio.append((t,c,identity))
    for t,c,identity in native_audio:
        if t['id'] not in source_audio:
            atr=child(a,'track'); tracks['audio']+=1
            source_audio[t['id']]=(atr,tracks['audio'])
            child(atr,'name',t['name']+' · Source audio');child(atr,'enabled','FALSE' if t.get('muted') else 'TRUE');child(atr,'locked','FALSE')
        atr,ai=source_audio[t['id']]; aci=len(atr.findall('clipitem'))+1
        a_id='source-audio-'+c['id']
        an=item(atr,c,'audio',ai,a_id);descriptors[a_id]=(an,'audio',ai,aci)
        for owner in (identity,a_id):
            for linked in (identity,a_id):
                _,ml,ti,ci=descriptors[linked]
                l=child(descriptors[owner][0],'link')
                for key,val in [('linkclipref',linked),('mediatype',ml),('trackindex',ti),('clipindex',ci)]:child(l,key,val)
    if not descriptors:raise ValueError('내보낼 영상·이미지·오디오 컷이 없어요.')
    ET.indent(root)
    body='<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE xmeml>\n'+ET.tostring(root,encoding='unicode')
    return {'xml':body,'titlesOmitted':titles,'effectsOmitted':effects}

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

def import_xml(payload,read_asset,validate):
    if not isinstance(payload,dict):raise ValueError('유효하지 않은 XML 요청이에요.')
    root=_parse(payload.get('xml'))
    sequences=[*root.findall('./sequence'),*root.findall('./project/children/sequence')]
    if len(sequences)!=1:raise ValueError('최상위 시퀀스가 정확히 하나인 XML만 지원해요.')
    seq=sequences[0]
    fps=_int(seq.findtext('rate/timebase','30'))
    if fps not in FPS or _flag(seq,'rate/ntsc','FALSE'):raise ValueError('지원하지 않는 시퀀스 프레임 속도예요. 정수 24/25/30/50/60만 지원해요.')
    fmt=seq.find('./media/video/format/samplecharacteristics')
    w,h=(_int(fmt.findtext('width'),1920),_int(fmt.findtext('height'),1080)) if fmt is not None else (1920,1080)
    if (w,h) not in PROFILES:raise ValueError('지원하지 않는 시퀀스 해상도예요.')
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
        for key in keys:
            choices=names.get(key,set())
            if len(choices)==1:return next(iter(choices))
            if len(choices)>1:raise ValueError('같은 이름의 미디어가 여러 개예요. 필요한 파일만 남긴 프로젝트에서 가져오세요: '+name[:100])
        raise ValueError('현재 프로젝트에 원본 미디어를 먼저 가져오세요: '+(name[:100] or keys[0][:100]))
    tracks=[]; clips=[]; passthrough_audio=[]; discarded=0
    def numbers(ci):
        if not _flag(ci,'enabled'):return None
        start,end,src=(_int(ci.findtext(k,'0' if k=='in' else None)) for k in ('start','end','in'))
        if start is None or end is None or start<0 or end<=start or src is None or src<0 or end>fps*1800:
            raise ValueError('XML의 클립 위치나 길이가 지원 범위를 벗어났어요. 전환이나 중첩을 제거하고 다시 내보내세요.')
        own_fps=_int(ci.findtext('rate/timebase',str(fps)))
        if own_fps is None or not 1<=own_fps<=240:raise ValueError('소스 프레임 속도가 잘못됐어요.')
        own=own_fps*(1000/1001 if _flag(ci,'rate/ntsc','FALSE') else 1)
        return (start/fps,(end-start)/fps,src/own)
    for lane,prefix in [('audio','a'),('video','v')]:
        for j,track in enumerate(seq.findall(f'./media/{lane}/track'),1):
            tid=f'{prefix}{j}'
            muted=not _flag(track,'enabled')
            own=[]
            if track.findall('transitionitem'):raise ValueError('XML 전환 효과는 아직 가져올 수 없어요. 전환을 제거한 컷 버전을 사용하세요.')
            for ci in track.findall('clipitem'):
                times=numbers(ci)
                if times is None:discarded+=1;continue
                aid=resolve(ci);asset=refs[aid]
                kind=asset['type']
                discarded+=int(ci.find('filter') is not None)
                if lane=='audio' and kind=='video':
                    if asset.get('hasAudio'):passthrough_audio.append((aid,*times,muted))
                    continue
                if (lane=='audio')!=(kind=='audio'):raise ValueError('XML 클립과 가져온 미디어 유형이 맞지 않아요.')
                start,dur,src=times
                if kind!='image' and src+dur>asset['duration']+max(.05,1/fps):
                    raise ValueError('가져온 미디어가 XML 편집 구간보다 짧아요: '+asset['name'][:100])
                own.append(dict(id=uuid.uuid4().hex,trackId=tid,assetId=aid,kind=kind,start=start,duration=dur,sourceIn=src if kind!='image' else 0))
            # Drop generated embedded-audio lane and empty tracks. Audio behavior is reconstructed below.
            if own:
                tracks.append(dict(id=tid,type='audio' if lane=='audio' else 'visual',name=track.findtext('name') or f'{lane} {j}',muted=muted))
                clips.extend(own)
    embedded=set(passthrough_audio); consumed=set()
    for c in clips:
        if c['kind']!='video' or not refs[c['assetId']].get('hasAudio'):continue
        key=(c['assetId'],c['start'],c['duration'],c['sourceIn'])
        on=(*key,False);off=(*key,True)
        c['volume']=1 if on in embedded else 0
        consumed.update({on,off})
    if embedded-consumed:raise ValueError('영상과 독립적으로 잘린 연결 오디오는 아직 가져올 수 없어요.')
    if not clips or len(clips)>180 or len(tracks)>16:raise ValueError('지원하는 컷이 없거나 편집 개수가 범위를 넘었어요.')
    used={c['assetId'] for c in clips}
    return {'project':validate(dict(version=1,id=uuid.uuid4().hex,name=seq.findtext('name') or 'XML import',width=w,height=h,fps=fps,
        tracks=tracks,assets=[dict(id=uid) for uid in sorted(used)],clips=clips)),'ignoredFeatures':discarded}

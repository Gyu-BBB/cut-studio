"""Strict documented elementary MLT playlist -> editable silent native cuts.

No MLT execution, external paths, host claims or direct project publication.
"""
import base64,hashlib,json,math,re,subprocess,threading,time
import xml.etree.ElementTree as ET
from pathlib import Path
import premiere_cut_import as clock

PROFILE='cut-studio-mlt-elementary-v1'
PROFILE_V2='cut-studio-mlt-elementary-native-profiles-v2'
MAX_XML=128*1024
MAX_REQUEST=200*1024
MAX_SOURCE_FRAMES=10800
MAX_CUTS=64
MAX_SOURCES=4
SIZES={(1280,720),(1920,1080)}
RATES={24,25,30}
NATIVE_SIZES={(2560,1440),(1920,1080),(1080,1920),(1080,1080),(1280,720),(720,1280),(720,720),(3840,2160),(2160,3840)}
NATIVE_RATES={24,25,30,50,60}
ERROR='Unsupported elementary MLT playlist or selected source.'
ID=re.compile(r'[A-Za-z][A-Za-z0-9_-]{0,63}\Z')
RESOURCE=re.compile(r'[A-Za-z0-9_-]{1,80}\.(?:mp4|mov)\Z',re.I)
ASSET=re.compile(r'[A-Za-z0-9_-]{1,64}\Z')
_SCAN=threading.BoundedSemaphore(1)

def need(ok):
    if not ok:raise ValueError(ERROR)
def profile_aspect(profile,w,h,fps):
    # v1 remains the exact historical HD-only grammar. v2 is explicitly
    # selected and adds only native integer clocks and square-pixel sizes.
    need(type(profile)is str and profile in (PROFILE,PROFILE_V2))
    need(all(type(v)is int for v in (w,h,fps)))
    if profile==PROFILE:
        need((w,h) in SIZES and fps in RATES);return '16','9'
    need((w,h) in NATIVE_SIZES and fps in NATIVE_RATES)
    divisor=math.gcd(w,h)
    return str(w//divisor),str(h//divisor)

def sha(raw):return hashlib.sha256(raw).hexdigest()
def unique(rows):
    out=dict(rows);need(len(out)==len(rows));return out
def number(v,maximum=MAX_SOURCE_FRAMES):
    need(type(v) is str and re.fullmatch(r'(?:0|[1-9][0-9]{0,7})',v) is not None)
    result=int(v);need(result<=maximum);return result

def xml(raw):
    need(type(raw)is bytes and 0<len(raw)<=MAX_XML)
    source=raw.decode('utf-8',errors='strict')
    source=re.sub(r'\A<\?xml\s+version=(["\'])1\.0\1\s+encoding=(["\'])UTF-8\2\s*\?>','',source,count=1,flags=re.I)
    need('<?' not in source and '<!' not in source and '&' not in source and '\x00' not in source)
    p=ET.XMLPullParser(('start','end'));root=None;depth=0;count=0
    try:
        for off in range(0,len(source),4096):
            p.feed(source[off:off+4096])
            for event,node in p.read_events():
                if event=='start':
                    depth+=1;count+=1
                    need(depth<=4 and count<=320 and len(node.attrib)<=12 and ':' not in node.tag and '{' not in node.tag)
                    if depth==1:need(root is None);root=node
                else:depth-=1
        p.close()
    except ET.ParseError:raise ValueError(ERROR) from None
    need(depth==0 and root is not None and root.tag=='mlt' and not root.attrib)
    return root

def container(node,attrs):
    need(node.attrib.keys()==set(attrs) and not (node.text or '').strip() and not (node.tail or '').strip())
    return node

def leaf(node,attrs):
    container(node,attrs);need(not len(node));return node

def parse(raw,form=PROFILE):
    root=xml(raw);container(root,());children=list(root)
    need(3<=len(children)<=MAX_SOURCES+2 and children[0].tag=='profile' and children[-1].tag=='playlist' and all(n.tag=='producer' for n in children[1:-1]))
    profile=leaf(children[0],('width','height','progressive','sample_aspect_num','sample_aspect_den','display_aspect_num','display_aspect_den','frame_rate_num','frame_rate_den','colorspace'))
    w,h=(number(profile.get(k),3840) for k in ('width','height'));fps=number(profile.get('frame_rate_num'),60)
    dar_num,dar_den=profile_aspect(form,w,h,fps)
    need(all(profile.get(k)==v for k,v in {'progressive':'1','sample_aspect_num':'1','sample_aspect_den':'1','display_aspect_num':dar_num,'display_aspect_den':dar_den,'frame_rate_den':'1','colorspace':'709'}.items()))
    sources={};resources=set()
    for i,node in enumerate(children[1:-1],1):
        container(node,('id',));ident=node.get('id');need(ID.fullmatch(ident) and ident not in sources)
        props={}
        for p in node:
            need(p.tag=='property' and p.attrib.keys()=={'name'} and not len(p) and type(p.text)is str and 0<len(p.text)<=100 and not (p.tail or '').strip())
            key=p.get('name');need(key not in props);props[key]=p.text
        need(props.keys()=={'resource','mlt_service','length','audio_index','video_index'})
        resource=props['resource'];need(RESOURCE.fullmatch(resource) and resource.casefold() not in resources and props['mlt_service']=='avformat' and props['audio_index']=='-1' and props['video_index']=='0')
        resources.add(resource.casefold());extent=number(props['length']);need(extent>0)
        sources[ident]={'sourceOrdinal':i,'declaredFrames':extent}
    playlist=container(children[-1],('id',));ident=playlist.get('id');need(ID.fullmatch(ident) and ident not in sources)
    need(1<=len(playlist)<=MAX_CUTS*2)
    cuts=[];cursor=0;gaps=0;used=set();gap=False
    for item in playlist:
        if item.tag=='blank':
            leaf(item,('length',));span=number(item.get('length'),1800*fps);need(span>0 and not gap);gap=True;gaps+=1
        else:
            need(item.tag=='entry');leaf(item,('producer','in','out'));ref=item.get('producer');need(ref in sources)
            a,b=number(item.get('in')),number(item.get('out'));src=sources[ref];need(a<=b<src['declaredFrames'] and len(cuts)<MAX_CUTS)
            span=b-a+1;used.add(ref);cuts.append({'sourceOrdinal':src['sourceOrdinal'],'startFrame':cursor,'endFrameExclusive':cursor+span,'sourceInFrame':a,'sourceOutFrameExclusive':b+1});gap=False
        cursor+=span;need(cursor<=1800*fps)
    # A trailing blank would change project duration; refuse rather than drop.
    need(cuts and not gap and used==set(sources))
    return {'profile':form,'projectSha256':sha(raw),'width':w,'height':h,'fps':fps,'sources':list(sources.values()),'cuts':cuts,'gapCount':gaps,'frames':cursor,'gapTimingOnly':True,'originalPathsUsed':False,'sourceIdentityVerified':False,'hostVerified':False,'renderParityVerified':False}

def request(raw,preview=False):
    need(type(raw)is bytes and 0<len(raw)<=MAX_REQUEST)
    obj=json.loads(raw.decode('utf-8'),object_pairs_hook=unique,parse_constant=lambda _:need(False))
    expected={'profile','projectBase64','projectSha256'}|({'mapping','assetIds','acknowledged'} if preview else set())
    need(type(obj)is dict and obj.keys()==expected and type(obj['profile'])is str and obj['profile'] in (PROFILE,PROFILE_V2))
    enc=obj['projectBase64'];need(type(enc)is str and 0<len(enc)<=4*((MAX_XML+2)//3))
    data=base64.b64decode(enc,validate=True);need(0<len(data)<=MAX_XML and base64.b64encode(data).decode('ascii')==enc and obj['projectSha256']==sha(data))
    return obj,data

def inspect(raw):
    try:obj,data=request(raw);return parse(data,obj['profile'])
    except (ValueError,UnicodeError,TypeError,KeyError,ArithmeticError,RecursionError):raise ValueError(ERROR) from None

def _probe_selected(path,ffprobe,deadline,*,packets):
    # This new route accepts only registered MOV/MP4 media. Do not auto-detect
    # a disguised playlist/image/other demuxer or reinterpret any XML resource.
    path=Path(path);need(path.is_absolute() and path.suffix.lower() in ('.mov','.mp4'))
    timeout=min(5,deadline-time.monotonic());need(timeout>0)
    options=(['-read_intervals',f'%+#{MAX_SOURCE_FRAMES+1}','-select_streams','v:0',
              '-show_entries','packet=pts,duration','-of','csv=p=0'] if packets else ['-show_streams','-of','json'])
    result=subprocess.run([ffprobe,'-v','error','-f','mov','-protocol_whitelist','file',
        '-enable_drefs','0','-use_absolute_path','0',*options,str(path)],capture_output=True,check=True,timeout=timeout)
    need(len(result.stdout)<=512*1024);return result.stdout


def stream_probe(path,ffprobe,deadline):
    return json.loads(_probe_selected(path,ffprobe,deadline,packets=False))


def packet_probe(path,ffprobe,deadline):
    return _probe_selected(path,ffprobe,deadline,packets=True)


def preview(raw,read_asset,probe,packets,validate):
    try:
        obj,data=request(raw,preview=True);report=parse(data,obj['profile'])
        need(obj['acknowledged'] is True);rows=obj['mapping'];ids=obj['assetIds'];n=len(report['sources'])
        need(type(ids)is list and 1<=len(ids)<=500 and all(type(x)is str and ASSET.fullmatch(x) for x in ids) and len(set(ids))==len(ids))
        need(type(rows)is list and len(rows)==n)
        mapping={}
        for row in rows:
            need(type(row)is dict and row.keys()=={'sourceOrdinal','assetId'} and type(row['sourceOrdinal'])is int and 1<=row['sourceOrdinal']<=n and row['sourceOrdinal'] not in mapping and type(row['assetId'])is str and row['assetId'] in ids)
            mapping[row['sourceOrdinal']]=row['assetId']
        need(set(mapping)==set(range(1,n+1)) and len(set(mapping.values()))==n)
        need(_SCAN.acquire(blocking=False))
        try:
            for source in report['sources']:
                aid=mapping[source['sourceOrdinal']];asset,path=read_asset(aid);path=Path(path)
                need(path.is_absolute() and asset.get('id')==aid and asset.get('type')=='video' and asset.get('hasAudio')is False)
                def silent(path):
                    result=probe(path);need(type(result)is dict and type(result.get('streams'))is list and len(result['streams'])==1 and type(result['streams'][0])is dict and result['streams'][0].get('codec_type')=='video')
                    if obj['profile']==PROFILE_V2:need(result['streams'][0].get('sample_aspect_ratio')=='1:1' and result['streams'][0].get('field_order')=='progressive')
                    return result
                capacity=clock.media_capacity(asset,path,silent,packets,report['fps'],report['width'],report['height'])
                need(capacity==source['declaredFrames'])
        finally:_SCAN.release()
        fps=report['fps'];clips=[]
        for i,c in enumerate(report['cuts'],1):
            clips.append({'id':f'mlt-{i}','trackId':'v1','kind':'video','assetId':mapping[c['sourceOrdinal']], 'start':c['startFrame']/fps,'sourceIn':c['sourceInFrame']/fps,'duration':(c['endFrameExclusive']-c['startFrame'])/fps})
        project=validate({'version':1,'name':'MLT picture cuts','width':report['width'],'height':report['height'],'fps':fps,'tracks':[{'id':'v1','name':'V1','type':'visual'}],'clips':clips,'assets':[{'id':mapping[i]} for i in range(1,n+1)]})
        need((project['width'],project['height'],project['fps'])==(report['width'],report['height'],fps) and len(project['clips'])==len(clips) and len(project['tracks'])==1 and project['tracks'][0]['id']=='v1' and {a['id'] for a in project['assets']}==set(mapping.values()) and len(project['assets'])==n)
        need(all(all(after[k]==before[k] for k in ('id','trackId','kind','assetId','start','sourceIn','duration')) for before,after in zip(clips,project['clips'],strict=True)))
        return {**report,'project':project,'selectedSourceClockVerified':True,'sourceMappingOperatorDeclared':True,'projectSaved':False}
    except (ValueError,OSError,UnicodeError,TypeError,KeyError,ArithmeticError,RecursionError):raise ValueError(ERROR) from None

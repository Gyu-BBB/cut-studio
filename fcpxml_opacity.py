"""Explicit static normal picture opacity in a closed FCPXML 1.14 profile."""
from decimal import Decimal
from fractions import Fraction
import math,re,json,os,stat,time,hashlib,threading,subprocess,selectors
from contextlib import contextmanager,ExitStack
from pathlib import Path
from xml.etree import ElementTree as ET
from urllib.parse import urlsplit

import fcpxml_import as reader
import fcpxml_export as writer
import premiere_declared_clock_draft as held
import premiere_cut_import as clock
from source_technical import validated as technical_validated

PROFILE='fcpxml-static-normal-opacity-v1'
ERROR='Unsupported or lossy FCPXML static normal opacity profile.'
_SCAN=threading.BoundedSemaphore(1)
MAX_SOURCES=8
VALUE=re.compile(r'(?:0(?:\.[0-9]{1,3})?|1(?:\.0{1,3})?)\Z')

def need(ok):
    if not ok:raise ValueError(ERROR)

def fraction_value(value):
    need(type(value) in (int,float) and 0<=value<=1 and math.isfinite(value))
    d=Decimal(str(value));need(not d.is_signed() and 0<=d<=1 and d*1000==(d*1000).to_integral_value())
    return d

def opacity_node(node):
    need(node.tag=='adjust-blend' and node.attrib.keys()=={'amount','mode'}
         and not len(node) and not (node.text or '').strip() and not (node.tail or '').strip()
         and node.get('mode') in ('0','0 (Normal)') and VALUE.fullmatch(node.get('amount','')) is not None)
    return float(Decimal(node.get('amount')))

def equivalent(value,expected):
    if type(value) in (int,float) and type(expected) in (int,float):
        return value==expected and (type(value)is int or math.isfinite(value)) and (type(expected)is int or math.isfinite(expected))
    if type(value) is not type(expected):return False
    if type(value)is dict:return value.keys()==expected.keys() and all(equivalent(v,expected[k]) for k,v in value.items())
    if type(value)is list:return len(value)==len(expected) and all(equivalent(a,b) for a,b in zip(value,expected,strict=True))
    return value==expected

def subset(raw,expected):
    need(type(raw)is dict and all(k in expected and equivalent(v,expected[k]) for k,v in raw.items()))

def neutral_project(raw,validate,known=None):
    """Raw loss refusal plus exact native validation (no silent normalization)."""
    required={'version','id','name','width','height','fps','tracks','assets','clips'}
    extra={'markers','exportRange','aafTimecode'}
    need(type(raw)is dict and required<=raw.keys()<=required|extra and type(raw['version'])is int and raw['version']==1
         and type(raw['id'])is str and reader.ID.fullmatch(raw['id']) and type(raw['name'])is str and 1<=len(raw['name'])<=150
         and type(raw['fps'])is int and raw['fps'] in reader.RATES and all(type(raw[k])is int for k in ('width','height'))
         and (raw['width'],raw['height']) in reader.PROFILES and raw.get('markers',[])==[] and raw.get('exportRange',{})=={})
    tracks=raw['tracks'];clips=raw['clips'];assets=raw['assets']
    need(type(tracks)is list and len(tracks)==1 and type(tracks[0])is dict and tracks[0].get('type')=='visual'
         and type(tracks[0].get('id'))is str and reader.ID.fullmatch(tracks[0]['id'])
         and type(tracks[0].get('name'))is str and 1<=len(tracks[0]['name'])<=150)
    tid=tracks[0]['id']
    need(type(clips)is list and 1<=len(clips)<=reader.MAX_CUTS and type(assets)is list and 1<=len(assets)<=reader.MAX_CUTS)
    ids=[]
    for a in assets:
        need(type(a)is dict and type(a.get('id'))is str and reader.ID.fullmatch(a['id']) and a['id'] not in ids);ids.append(a['id'])
    minimal=[];used=set();seen=set()
    for c in clips:
        keys={'id','trackId','kind','assetId','start','duration','sourceIn'}
        need(type(c)is dict and keys<=c.keys() and type(c['id'])is str and reader.ID.fullmatch(c['id']) and c['id'] not in seen
             and c['trackId']==tid and c['kind']=='video' and c['assetId'] in ids)
        seen.add(c['id']);used.add(c['assetId'])
        for k in ('start','duration','sourceIn'):
            need(type(c[k]) in (int,float) and 0<=c[k]<=1800 and math.isfinite(c[k]))
            n=writer._frames(c[k],raw['fps'],k);need(c[k]==n/raw['fps'])
        need(c['duration']>0 and type(c.get('volume',1)) in (int,float) and c.get('volume',1)==1)
        fraction_value(c.get('opacity',1))
        minimal.append({**{k:c[k] for k in keys},'opacity':c.get('opacity',1),'volume':1})
    need(used==set(ids))
    base={k:raw[k] for k in required-{'tracks','clips','assets'}}
    base.update(tracks=[{'id':tid,'type':'visual','name':tracks[0]['name']}],clips=minimal,assets=[{'id':aid} for aid in ids])
    if 'aafTimecode' in raw:base['aafTimecode']=raw['aafTimecode']
    expected=validate(base);actual=validate(raw)
    need(equivalent(actual,expected))
    for key in required-{'tracks','clips','assets'}:need(equivalent(raw[key],expected[key]))
    for key in extra&raw.keys():need(key in expected and equivalent(raw[key],expected[key]))
    need(len(expected['tracks'])==1 and len(expected['clips'])==len(clips) and len(expected['assets'])==len(assets))
    subset(tracks[0],expected['tracks'][0])
    for c,n in zip(clips,expected['clips'],strict=True):subset(c,n)
    for a,n in zip(assets,expected['assets'],strict=True):subset(a,n if known is None else known[a['id']])
    need(all(a.get('type')=='video' and a.get('hasAudio') is False and (a.get('width'),a.get('height'))==(actual['width'],actual['height']) for a in actual['assets']))
    return actual

def export(payload,read_asset,inspect,validate,*,known=None):
    need(type(payload)is dict and payload.keys()=={'profile','project'} and payload['profile']==PROFILE)
    p=neutral_project(payload['project'],validate,known)
    ordered=sorted(p['clips'],key=lambda c:c['start'])
    neutral={**p,'clips':[dict(c,opacity=1) for c in p['clips']]}
    sources={}
    def verified_asset(aid):
        a,path=read_asset(aid)
        need(a.get('type')=='video' and a.get('id')==aid and a.get('hasAudio') is False and (a.get('width'),a.get('height'))==(p['width'],p['height']))
        need(path not in sources or sources[path]['id']==aid);sources[path]=a
        return a,path
    def verified_probe(path):
        data=inspect(path);streams=data.get('streams')
        need(type(streams)is list and len(streams)==1 and streams[0].get('codec_type')=='video'
             and streams[0].get('field_order')=='progressive' and streams[0].get('sample_aspect_ratio')=='1:1'
             and writer._as_fraction(streams[0].get('duration')) is not None)
        v=streams[0];a=sources[path];tb=writer._as_fraction(v.get('time_base'));ts=v.get('duration_ts')
        need(tb is not None and tb>0 and type(ts)is int and ts>0)
        duration=tb*ts;frames=duration*p['fps'];stored=a.get('duration')
        need(frames.denominator==1 and type(stored) in (int,float) and 0<stored<=86400 and math.isfinite(stored)
             and abs(duration-Fraction(str(stored)))<=Fraction(1,1_000_000)
             and abs(duration-writer._as_fraction(v['duration']))<=Fraction(1,1_000_000))
        return data
    result=writer.export_fcpxml(neutral,verified_asset,verified_probe,preserve_ndf_origin='aafTimecode' in p)
    need(all(not result[k] for k in ('omittedClips','omittedEffects','omittedMarkers','omittedAudioCuts','ignoredRange','omittedAudioEdits')))
    root=reader._parse(result['xml']);spine=root.find('./library/event/project/sequence/spine')
    spine.set('name',p['tracks'][0]['name'])
    nodes=spine.findall('asset-clip');need(len(nodes)==len(ordered))
    for node,clip in zip(nodes,ordered,strict=True):
        d=fraction_value(clip['opacity'])
        if d!=1:ET.SubElement(node,'adjust-blend',amount=format(d,'f'),mode='0')
    ET.indent(root)
    xml='<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE fcpxml>\n'+ET.tostring(root,encoding='unicode')+'\n'
    shape,track,ops,_=strict_xml(xml)
    need(shape.find('./library/event/project').get('name')==p['name'] and track==p['tracks'][0]['name'] and ops==[c['opacity'] for c in ordered])
    resource_map(shape,{a['id']:(a,path) for path,a in sources.items()},(p['width'],p['height']))
    return {**result,'xml':xml,'profile':PROFILE,'opacityCuts':sum(o!=1 for o in ops),'hostVerified':False}

def shell(node,attrs,children=None):
    need(node is not None and set(node.attrib)==set(attrs) and not (node.text or '').strip() and not (node.tail or '').strip())
    if children is not None:need([c.tag for c in node]==children)

def strict_xml(text):
    """Closed wire shape; no inherited audio, metadata or unsupported edits."""
    need(type(text)is str and '<!--' not in text)
    body=re.sub(r"\A<\?xml\s+version=[\"']1\.0[\"']\s+encoding=[\"']UTF-8[\"']\s*\?>",'',text,count=1,flags=re.I)
    need('<?' not in body)
    root=reader._parse(text);shell(root,('version',),['resources','library']);need(root.get('version')=='1.14')
    resources,library=root;shell(resources,());shell(library,(),['event'])
    event=library[0];shell(event,('name',),['project']);need(event.get('name')=='Cut Studio')
    p=event[0];shell(p,('name',),['sequence']);need(0<len(p.get('name',''))<=150)
    seq=p[0];shell(seq,('format','duration','tcStart','tcFormat'),['spine']);need(seq.get('tcFormat')=='NDF')
    spine=seq[0];shell(spine,('name',));need(0<len(spine.get('name',''))<=150)
    formats={};assets={}
    for n in resources:
        ident=n.get('id','');need(reader.ID.fullmatch(ident) and ident not in formats and ident not in assets)
        if n.tag=='format':
            shell(n,('id','frameDuration','width','height'),[]);formats[ident]=n
        else:
            need(n.tag=='asset');shell(n,('id','name','start','duration','hasVideo','hasAudio','format'),['media-rep'])
            need(n.get('start')=='0s' and n.get('hasVideo')=='1' and n.get('hasAudio')=='0' and 0<len(n.get('name',''))<=150)
            media=n[0];shell(media,('kind','src'),[]);src=media.get('src','')
            need(media.get('kind')=='original-media' and src.startswith('file:///') and 0<len(src)<=4096)
            u=urlsplit(src);need(u.scheme=='file' and not u.netloc and not u.query and not u.fragment and reader._name(src,url=True))
            assets[ident]=n
    need(1<=len(assets)<=reader.MAX_CUTS and len(formats)==1 and seq.get('format') in formats)
    fmt=formats[seq.get('format')];fps=reader.frame_rate(fmt,'opacity sequence');dims=(fmt.get('width'),fmt.get('height'));need(all(type(v)is str and re.fullmatch('[0-9]{2,4}',v) for v in dims) and tuple(map(int,dims)) in reader.PROFILES)
    need(all(f.attrib.keys()==fmt.attrib.keys() and reader.frame_rate(f,'opacity source')==fps and (f.get('width'),f.get('height'))==dims for f in formats.values()))
    need(all(reader.frame_exact(reader.rational(a.get('duration'),'source duration'),fps,'source duration')>0 for a in assets.values()))
    need(all(a.get('format') in formats for a in assets.values()) and set(formats)=={seq.get('format'),*(a.get('format') for a in assets.values())})
    # Canonical sequence with explicit gaps; no missing intervals or tails.
    origin=reader.frame_exact(reader.rational(seq.get('tcStart'),'origin'),fps,'origin')
    end=origin;ops=[];used=set();previous_gap=False
    for n in spine:
        if n.tag=='gap':
            need(not previous_gap);previous_gap=True
            shell(n,('name','offset','start','duration'),[]);need(n.get('name')=='Gap' and n.get('start')=='0s')
        else:
            previous_gap=False
            need(n.tag=='asset-clip');shell(n,('ref','name','offset','start','duration','srcEnable'))
            a=assets.get(n.get('ref'));need(a is not None and n.get('name')==a.get('name') and n.get('srcEnable')=='video' and len(n)<=1)
            used.add(n.get('ref'));ops.append(opacity_node(n[0]) if len(n) else 1.)
            if len(n):n.remove(n[0])
        at=reader.frame_exact(reader.rational(n.get('offset'),'offset'),fps,'offset')
        length=reader.frame_exact(reader.rational(n.get('duration'),'duration'),fps,'duration')
        need(at==end and length>0);end+=length
    need(used==set(assets) and 1<=len(ops)<=reader.MAX_CUTS and spine[-1].tag=='asset-clip'
         and end-origin==reader.frame_exact(reader.rational(seq.get('duration'),'sequence duration'),fps,'sequence duration'))
    return root,spine.get('name'),ops,(int(dims[0]),int(dims[1]))

def resource_map(root,registered,dims):
    used=set()
    for resource in root.findall('./resources/asset'):
        key=reader._name(resource.find('media-rep').get('src'),url=True)
        matches=[a for a,path in registered.values() if key in (reader._name(a.get('name')),reader._name(path.name))]
        need(len(matches)==1 and (matches[0].get('width'),matches[0].get('height'))==dims
             and matches[0]['id'] not in used and resource.get('name')==writer._label(matches[0].get('name'),'영상'))
        used.add(matches[0]['id'])
        duration=matches[0].get('duration')
        need(type(duration) in (int,float) and 0<duration<=86400 and math.isfinite(duration)
             and abs(Fraction(str(duration))-reader.rational(resource.get('duration'),'source duration'))<=Fraction(1,1_000_000))
    return used

def import_project(payload,read_asset,validate,*,verify=None,known=None):
    need(type(payload)is dict and payload.keys()=={'profile','xml','assetIds'} and payload['profile']==PROFILE)
    root,track,ops,dims=strict_xml(payload['xml'])
    ids=payload['assetIds'];need(type(ids)is list and 1<=len(ids)<=500 and all(type(i)is str and reader.ID.fullmatch(i) for i in ids) and len(ids)==len(set(ids)))
    registered={}
    def selected(aid):
        if aid not in registered:
            a,path=read_asset(aid)
            need(a.get('id')==aid and a.get('type')=='video' and a.get('hasAudio') is False)
            registered[aid]=(a,path)
        return registered[aid]
    for aid in ids:selected(aid)
    used=resource_map(root,registered,dims)
    if verify is not None:
        fps=reader.frame_rate(root.find('./resources/format'),'opacity source')
        for aid in sorted(used):verify(aid,fps,dims)
    def restore(p):
        need(len(p['tracks'])==1 and len(p['clips'])==len(ops) and p['name']==root.find('./library/event/project').get('name'))
        q={**p,'tracks':[dict(p['tracks'][0],name=track)],'clips':[dict(c,opacity=o,volume=1) for c,o in zip(p['clips'],ops,strict=True)]}
        return neutral_project(q,validate,known)
    result=reader.import_fcpxml({'xml':ET.tostring(root,encoding='unicode'),'assetIds':ids,'preserveNdfOrigin':True},selected,restore)
    need(result['audioCuts']==0 and all(v==0 for k,v in result['warnings'].items() if k!='explicitGaps'))
    need([c['opacity'] for c in result['project']['clips']]==ops)
    return {**result,'profile':PROFILE,'opacityCuts':sum(o!=1 for o in ops),'hostVerified':False,'projectSaved':False}


def rehash(fd,size,expected,check,deadline):
    check();os.lseek(fd,0,os.SEEK_SET);digest=hashlib.sha256();remaining=size
    while remaining:
        need(time.monotonic()<deadline)
        data=os.read(fd,min(1<<20,remaining));need(data)
        digest.update(data);remaining-=len(data)
    need(not os.read(fd,1) and digest.hexdigest()==expected);check()

def probe_opacity_fd(fd,ffprobe,deadline,packets):
    # Same previously approved held-FD packet probe. For the new profile
    # only, also inspect container metadata because timecode/start/color
    # acceptance must agree in both import and export.
    if packets:return held.probe_fd(fd,ffprobe,deadline,True)
    limit=min(deadline,time.monotonic()+5)
    need(time.monotonic()<limit);os.lseek(fd,0,os.SEEK_SET)
    cmd=[ffprobe,'-v','error','-f','mov','-protocol_whitelist','file','-enable_drefs','0','-use_absolute_path','0',
         '-show_streams','-show_format','-of','json',f'/dev/fd/{fd}']
    with subprocess.Popen(cmd,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,pass_fds=(fd,),close_fds=True) as proc:
        try:
            with selectors.DefaultSelector() as sel:
                sel.register(proc.stdout,selectors.EVENT_READ);sel.register(proc.stderr,selectors.EVENT_READ)
                data=bytearray();error=bytearray()
                while sel.get_map():
                    left=limit-time.monotonic();need(left>0)
                    for key,_ in sel.select(left):
                        chunk=os.read(key.fileobj.fileno(),65536)
                        if not chunk:sel.unregister(key.fileobj);continue
                        target=data if key.fileobj is proc.stdout else error
                        need(len(target)+len(chunk)<=held.MAX_OUTPUT);target.extend(chunk)
                need(proc.wait(timeout=max(.001,limit-time.monotonic()))==0 and not error)
            return bytes(data)
        finally:
            if proc.poll() is None:proc.kill();proc.wait(timeout=2)

@contextmanager
def registry(media,ids,ffprobe,validate,probe):
    """Exact captured source/metadata FDs; no global registry reread."""
    need(type(ids)is list and 1<=len(ids)<=MAX_SOURCES and all(type(i)is str and reader.ID.fullmatch(i) for i in ids)
         and len(set(ids))==len(ids) and _SCAN.acquire(blocking=False))
    deadline=time.monotonic()+15
    try:
        root=Path(media);owner=root.lstat()
        need(root.is_absolute() and root.resolve()==root and stat.S_ISDIR(owner.st_mode) and owner.st_uid==os.geteuid() and not owner.st_mode&0o022)
        with ExitStack() as stack:
            directory=os.open(root,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC);stack.callback(os.close,directory)
            def current():
                need(time.monotonic()<deadline and held.stamp(owner)==held.stamp(os.fstat(directory))==held.stamp(root.lstat()))
            current();total=0;records={};known={};isolated={};by_path={};checks=[];observed={}
            for aid in ids:
                mfd,mhash,msize,meta,mcheck=stack.enter_context(held.captured(directory,aid+'.json',held.MAX_META,deadline,contents=True))
                a=json.loads(meta,object_pairs_hook=reader_unique,parse_constant=lambda _:need(False))
                need(type(a)is dict and a.get('id')==aid and a.get('type')=='video' and a.get('hasAudio') is False
                     and a.get('filename') in (aid+'.mp4',aid+'.mov') and a.get('url')=='/media/'+aid
                     and type(a.get('name'))is str and 0<len(a['name'])<=160 and type(a.get('duration')) in (int,float)
                     and 0<a['duration']<=86400 and math.isfinite(a['duration'])
                     and all(type(a.get(k))is int and 2<=a[k]<=32768 for k in ('width','height')))
                filename=a['filename'];path=root/filename
                fd,digest,size,_,check=stack.enter_context(held.captured(directory,filename,min(held.MAX_BYTES,held.MAX_TOTAL-total),deadline));total+=size
                need(total<=held.MAX_TOTAL and path not in by_path)
                public={k:a[k] for k in ('id','name','type','duration','width','height','hasAudio','url')}
                original={k:v for k,v in a.items() if k not in ('filename','previewFilename')}
                if 'sourceTechnical' in original:
                    technical=technical_validated(original.pop('sourceTechnical'));need(technical is not None);original['sourceTechnical']=technical
                records[aid]=(a,path);known[aid]=original;isolated[aid]=(public,path);by_path[path]=(aid,fd)
                checks.extend(((mfd,msize,mhash,mcheck),(fd,size,digest,check)))
            current()
            def read(aid):
                need(aid in records);return records[aid]
            def native(raw):return validate(raw,isolated_assets=isolated)
            def verify(aid,fps,dims):
                need(aid in records and type(fps)is int and fps in reader.RATES)
                a,path=records[aid];need((a['width'],a['height'])==dims)
                _,fd=by_path[path]
                key=(aid,fps,dims)
                if key in observed:return observed[key]
                raw=probe(fd,ffprobe,deadline,False);need(type(raw)is bytes and 0<len(raw)<=held.MAX_OUTPUT)
                info=json.loads(raw,object_pairs_hook=reader_unique,parse_constant=lambda _:need(False))
                streams=info.get('streams');need(type(streams)is list and len(streams)==1 and type(streams[0])is dict)
                v=streams[0]
                need(v.get('codec_type')=='video' and v.get('sample_aspect_ratio')=='1:1' and v.get('field_order')=='progressive' and v.get('codec_name') in ('h264','prores'))
                def packets(_):
                    value=probe(fd,ffprobe,deadline,True);need(type(value)is bytes and 0<len(value)<=held.MAX_OUTPUT);return value
                count=clock.media_capacity(a,path,lambda _:info,packets,fps,*dims)
                need(abs(Fraction(str(a['duration']))-Fraction(count,fps))<=Fraction(1,1_000_000))
                container=info.get('format')
                need(type(container)is dict and writer._as_fraction(container.get('start_time'))==0
                     and writer._as_fraction(v.get('start_time'))==0)
                # Exactly the shared writer check on BOTH directions:
                # HDR/BT.2020, nonzero timecode/start, rotation and source
                # geometry/rate must not pass import but fail export.
                need(writer.video_fields(info,a,fps)==(*dims,count))
                # Actual fixed probe already verified exact packet count/rate;
                # writer uses same captured stream descriptor, not a second probe.
                observed[key]=info;return info
            yield read,native,known,verify,by_path
            for fd,size,sha,check in checks:rehash(fd,size,sha,check,deadline)
            current()
    finally:_SCAN.release()

def reader_unique(rows):
    out=dict(rows);need(len(out)==len(rows));return out

def export_registered(payload,media,ffprobe,validate,*,probe=probe_opacity_fd):
    try:
        need(type(payload)is dict and payload.keys()=={'project','profile'} and payload['profile']==PROFILE and type(payload['project'])is dict)
        p=payload['project'];need('assetTags' not in p);assets=p.get('assets');need(type(assets)is list and all(type(a)is dict for a in assets))
        ids=[a.get('id') for a in assets];dims=(p.get('width'),p.get('height'));fps=p.get('fps')
        need(type(fps)is int and fps in reader.RATES and all(type(n)is int for n in dims) and dims in reader.PROFILES)
        with registry(media,ids,ffprobe,validate,probe) as (read,native,known,verify,by_path):
            result=export(payload,read,lambda path:verify(by_path[path][0],fps,dims),native,known=known)
            return {**result,'selectedRegistryClockVerified':True,'originalSourceIdentityVerified':False}
    except (ValueError,OSError,UnicodeError,TypeError,KeyError,ArithmeticError,RecursionError,AttributeError,subprocess.SubprocessError):
        raise ValueError(ERROR) from None

def import_registered(payload,media,ffprobe,validate,*,probe=probe_opacity_fd):
    try:
        need(type(payload)is dict and payload.keys()=={'profile','xml','assetIds'} and payload['profile']==PROFILE)
        # Closed XML refusal precedes registry reads.
        strict_xml(payload['xml'])
        with registry(media,payload['assetIds'],ffprobe,validate,probe) as (read,native,known,verify,_):
            result=import_project(payload,read,native,verify=verify,known=known)
            return {**result,'selectedRegistryClockVerified':True,'originalSourceIdentityVerified':False}
    except (ValueError,OSError,UnicodeError,TypeError,KeyError,ArithmeticError,RecursionError,AttributeError,subprocess.SubprocessError):
        raise ValueError(ERROR) from None

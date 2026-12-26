"""Explicit, bounded portable ZIP containing only directly referenced ordinary media."""
import contextlib,hashlib,json,math,os,re,stat,time,zipfile
from pathlib import Path
import project_package as native
import premiere_declared_clock_draft as held

ERROR='사용 미디어만 포함하는 패키지는 검증된 일반 타임라인에서만 지원해요.'
STALE='패키지 미리보기 이후 프로젝트 또는 원본이 변경됐어요.'
MAX_BODY=2*1024**2
MAX_TOTAL=64*1024**2
EXT={'.mp4','.mov','.wav','.png'}
PROJECT={'version','id','name','width','height','fps','tracks','assets','clips','markers','exportRange'}
TRACK={'id','name','type','muted','locked','syncRipple','role','audioGainDb','audioSolo'}
CLIP=set('id trackId kind assetId start duration sourceIn x y scale opacity rotation volume brightness cropLeft cropRight cropTop cropBottom maskShape maskX maskY maskWidth maskHeight maskFeather maskInvert contrast saturation fadeIn fadeOut audioFadeIn audioFadeOut endX endY text fontSize fontFamily textAlign lineSpacing color audioDetached audioFromVideo avOriginId avPeerId'.split())
ASSET=set('id name type duration width height hasAudio url filename previewFilename previewUrl nativeWebmClock nativeWebmAudioClock nativeWavSamples nativeAacSamples integerVfrSeek originalClockPreview reverseSource reverseAudioSamples rgbVideoSource aafPcmSource aafMonoSource aafStereoSource aafStereoPcmSource appleEqPcmSource sourceMetadata sourceTechnical sourceColor'.split())
HEX=re.compile(r'[0-9a-f]{64}')

def need(ok):
    if not ok:raise ValueError(ERROR)

def ident(v):return type(v)is str and native.ID.fullmatch(v) is not None
def canonical(v):return json.dumps(v,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
def unique(rows):
    d=dict(rows);need(len(d)==len(rows));return d
def decode(raw):
    need(type(raw)is bytes and 0<len(raw)<=MAX_BODY)
    return json.loads(raw,object_pairs_hook=unique,parse_constant=lambda _:need(False))

def equivalent(a,b):
    if type(a) in (float,int) and type(b) in (float,int):
        return math.isfinite(a) and math.isfinite(b) and a==b
    if type(a)is not type(b):return False
    if type(a)is dict:return a.keys()==b.keys() and all(equivalent(v,b[k]) for k,v in a.items())
    if type(a)is list:return len(a)==len(b) and all(equivalent(x,y) for x,y in zip(a,b,strict=True))
    return a==b

def subset(a,b):
    need(type(a)is dict and all(k in b and equivalent(v,b[k]) for k,v in a.items()))

def graph(raw):
    required=PROJECT-{'markers','exportRange'}
    need(type(raw)is dict and required<=raw.keys()<=PROJECT and type(raw['version'])is int and raw['version']==1 and ident(raw['id']))
    need(type(raw['assets'])is list and 1<=len(raw['assets'])<=native.MAX_COUNT and type(raw['clips'])is list and 1<=len(raw['clips'])<=180
         and type(raw['tracks'])is list and 1<=len(raw['tracks'])<=16)
    ids=[]
    for a in raw['assets']:
        need(type(a)is dict and set(a)<=ASSET-{'filename','previewFilename'} and ident(a.get('id')) and a['id'] not in ids);ids.append(a['id'])
    for t in raw['tracks']:need(type(t)is dict and set(t)<=TRACK)
    used=set()
    for c in raw['clips']:
        need(type(c)is dict and set(c)<=CLIP and {'id','trackId','kind','start','duration','sourceIn'}<=c.keys())
        need(all(type(v) in (str,int,float,bool,type(None)) for v in c.values()))
        if c['kind']=='text':need('assetId' not in c and not any(k in c for k in ('avPeerId','avOriginId','audioDetached','audioFromVideo')))
        else:
            need(c['kind'] in ('image','video','audio') and c.get('assetId') in ids);used.add(c['assetId'])
    # Explicit scope: if no timeline media or no exclusions, use ordinary export.
    need(0<len(used)<len(ids))
    return ids,used

def validated_graph(raw,validate,records):
    all_ids,used=graph(raw)
    normalized=validate(raw,isolated_assets=records)
    need(set(normalized)<=PROJECT)
    for k in raw.keys()-{'assets','tracks','clips'}:need(equivalent(raw[k],normalized.get(k)))
    for k in ('assets','tracks','clips'):
        need(len(raw[k])==len(normalized[k]))
        for a,b in zip(raw[k],normalized[k],strict=True):subset(a,b)
    check_ids,check_used=graph(normalized);need(check_ids==all_ids and check_used==used)
    filtered={**normalized,'assets':[a for a in normalized['assets'] if a['id'] in used]}
    verified=validate(filtered,isolated_assets={aid:records[aid] for aid in used})
    need(equivalent(verified,filtered))
    return filtered

@contextlib.contextmanager
def capture(raw,media,validate,dependencies):
    ids,used=graph(raw);deadline=time.monotonic()+15
    root=Path(media);owner=root.lstat()
    need(root.is_absolute() and root.resolve()==root and stat.S_ISDIR(owner.st_mode) and owner.st_uid==os.geteuid() and not owner.st_mode&0o022)
    with contextlib.ExitStack() as stack:
        directory=os.open(root,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC);stack.callback(os.close,directory)
        def current():
            need(time.monotonic()<deadline and held.stamp(owner)==held.stamp(os.fstat(directory))==held.stamp(root.lstat()))
        current();records={};checks=[];files={};hashes=[];total=0
        for aid in ids:
            fd,digest,size,meta,check=stack.enter_context(held.captured(directory,aid+'.json',64*1024,deadline,contents=True))
            checks.append((fd,size,digest,check));a=decode(meta)
            need(type(a)is dict and set(a)<=ASSET and a.get('id')==aid and a.get('type') in ('video','image','audio')
                 and a.get('url')=='/media/'+aid and type(a.get('filename'))is str and type(a.get('name'))is str
                 and 1<=len(a['name'])<=100 and not any(ord(c)<32 or c in '/\\' for c in a['name']))
            ext=Path(a['filename']).suffix.lower()
            need(ext in EXT and a['filename']==aid+ext)
            public={k:v for k,v in a.items() if k not in ('filename','previewFilename')}
            records[aid]=(public,root/a['filename'])
            hashes.append({'id':aid,'meta':digest})
            if aid in used:
                fd,digest,size,_,check=stack.enter_context(held.captured(directory,a['filename'],MAX_TOTAL-total,deadline))
                total+=size;checks.append((fd,size,digest,check));files[aid]=(fd,size,digest,check,ext,a['name'])
                hashes[-1]['source']=digest;hashes[-1]['bytes']=size
        # No hidden graph fields or normalization loss; existing dependency rule
        # still applied to all registry assets before removal and filtered graph.
        dependencies(raw)
        dependencies({'assets':[a for a,_ in records.values()],'clips':raw['clips']})
        reduced=validated_graph(raw,validate,records);dependencies(reduced)
        manifest={'kind':'cut-studio-project-package','version':1,
                  'project':{**reduced,'assets':[{'id':a['id']} for a in reduced['assets']]},
                  'media':[{'id':aid,'name':files[aid][5],'file':f'media/{i:03d}'+files[aid][4]} for i,aid in enumerate(a for a in ids if a in used)]}
        body=canonical(manifest);need(len(body)<=native.MAX_PROJECT)
        revision=held.sha(canonical({'raw':raw,'manifest':manifest,'sources':hashes}))
        current()
        yield {'included':len(used),'omitted':len(ids)-len(used),'includedBytes':total,'revision':revision},body,manifest,files,deadline
        for fd,size,digest,check in checks:
            # Rehash even unchanged metadata; same capture and no pathname reopen.
            check();os.lseek(fd,0,os.SEEK_SET);h=hashlib.sha256();left=size
            while left:
                need(time.monotonic()<deadline);part=os.read(fd,min(1<<20,left));need(part);h.update(part);left-=len(part)
            need(not os.read(fd,1) and h.hexdigest()==digest);check()
        current()

def preview(raw,media,validate,dependencies):
    try:
        with capture(raw,media,validate,dependencies) as (summary,*_):result=summary
        return result
    except (ValueError,OSError,KeyError,TypeError,RecursionError,OverflowError):
        raise ValueError(ERROR) from None

def export(target,request,media,validate,dependencies):
    try:
        need(type(request)is dict and set(request)=={'project','revision','approved'} and request['approved'] is True
             and type(request['revision'])is str and HEX.fullmatch(request['revision']))
        with capture(request['project'],media,validate,dependencies) as (summary,body,manifest,files,deadline):
            if summary['revision']!=request['revision']:raise ValueError(STALE)
            with zipfile.ZipFile(target,'x',compression=zipfile.ZIP_STORED) as z:
                z.writestr('manifest.json',body)
                for row in manifest['media']:
                    fd,size,digest,check,_,_=files[row['id']]
                    check();os.lseek(fd,0,os.SEEK_SET);h=hashlib.sha256();left=size
                    with z.open(row['file'],'w',force_zip64=False) as out:
                        while left:
                            need(time.monotonic()<deadline);part=os.read(fd,min(1<<20,left));need(part);out.write(part);h.update(part);left-=len(part)
                    need(not os.read(fd,1) and h.hexdigest()==digest);check()
            need(target.stat().st_size<=native.MAX_PACKAGE)
    except (ValueError,OSError,KeyError,TypeError,RecursionError,OverflowError) as exc:
        raise ValueError(STALE if str(exc)==STALE else ERROR) from None

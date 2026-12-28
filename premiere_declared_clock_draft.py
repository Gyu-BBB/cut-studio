"""Explicit native draft of the strict synthetic declared-clock graph only."""
import base64, hashlib, json, math, os, re, selectors, stat, subprocess, threading, time
from contextlib import ExitStack, contextmanager
from pathlib import Path
import premiere_declared_clock_plan as planner
import premiere_cut_import as clock

PROFILE='cut-studio-premiere-declared-clock-native-draft-v1'
MULTI_PROFILE='cut-studio-premiere-declared-clock-native-draft-v2-multitrack'
ERROR='Unsupported or changed selected source for declared Premiere native draft.'
MAX_REQUEST=planner.MAX_REQUEST
MAX_BYTES=64*1024**2
MAX_TOTAL=128*1024**2
MAX_META=2*1024**2
MAX_OUTPUT=512*1024
ID=re.compile(r'[A-Za-z0-9_-]{1,64}\Z')
HEX=re.compile(r'[0-9a-f]{64}\Z')
_SCAN=threading.BoundedSemaphore(1)

def need(ok):
    if not ok:raise ValueError(ERROR)

def canonical(value):
    return json.dumps(value,sort_keys=True,separators=(',',':'),allow_nan=False).encode()

def sha(raw):return hashlib.sha256(raw).hexdigest()

def stamp(st):
    return (st.st_dev,st.st_ino,st.st_uid,st.st_mode,st.st_nlink,st.st_size,st.st_mtime_ns,st.st_ctime_ns)

@contextmanager
def captured(directory,name,cap,deadline,*,contents=False):
    before=os.stat(name,dir_fd=directory,follow_symlinks=False)
    need(stat.S_ISREG(before.st_mode) and before.st_uid==os.geteuid() and before.st_nlink==1 and not before.st_mode&0o022 and 0<before.st_size<=cap)
    fd=os.open(name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC,dir_fd=directory)
    try:
        need(stamp(before)==stamp(os.fstat(fd)))
        digest=hashlib.sha256();remaining=before.st_size;chunks=[]
        while remaining:
            need(time.monotonic()<deadline)
            part=os.read(fd,min(remaining,1024*1024));need(part)
            digest.update(part);remaining-=len(part)
            if contents:chunks.append(part)
        need(not os.read(fd,1))
        def verify():
            need(time.monotonic()<deadline and stamp(before)==stamp(os.fstat(fd))==stamp(os.stat(name,dir_fd=directory,follow_symlinks=False)))
        verify();os.lseek(fd,0,os.SEEK_SET)
        yield fd,digest.hexdigest(),before.st_size,b''.join(chunks) if contents else None,verify
        verify()
    finally:os.close(fd)

def probe_fd(fd,ffprobe,deadline,packets,*,include_format=False):
    """Probe the already-held regular file, not a re-resolved registry path."""
    limit=min(deadline,time.monotonic()+5)
    need(time.monotonic()<limit);os.lseek(fd,0,os.SEEK_SET)
    options=(['-read_intervals',f'%+#{planner.MAX_SOURCE_FRAMES+1}','-select_streams','v:0','-show_entries','packet=pts,duration','-of','csv=p=0']
             if packets else ['-show_streams',*(['-show_format'] if include_format else []),'-of','json'])
    cmd=[ffprobe,'-v','error','-f','mov','-protocol_whitelist','file','-enable_drefs','0','-use_absolute_path','0',*options,f'/dev/fd/{fd}']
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
                        need(len(target)+len(chunk)<=MAX_OUTPUT);target.extend(chunk)
                need(proc.wait(timeout=max(.001,limit-time.monotonic()))==0 and not error)
            return bytes(data)
        finally:
            if proc.poll() is None:proc.kill();proc.wait(timeout=2)

def describe(raw,*,multitrack=False):
    profile=MULTI_PROFILE if multitrack else PROFILE
    """Bounded strict synthetic graph shape; no registry access or assumptions."""
    try:
        need(type(raw)is bytes and 0<len(raw)<=MAX_REQUEST)
        obj=json.loads(raw.decode('utf8'),object_pairs_hook=planner.unique,parse_constant=lambda _:need(False))
        need(type(obj)is dict and obj.keys()=={'profile','projectBase64','projectSha256'} and obj['profile']==profile)
        enc=obj['projectBase64'];need(type(enc)is str and 0<len(enc)<=4*((planner.MAX_SOURCE+2)//3))
        project=base64.b64decode(enc,validate=True)
        need(0<len(project)<=planner.MAX_SOURCE and base64.b64encode(project).decode('ascii')==enc and obj['projectSha256']==sha(project))
        step,revision,items,n=planner.strict_graph(project,multitrack=multitrack)
        ranges=[]
        for ordinal in range(1,n+1):
            selected=[c for c in items if c['mediaObjectOrdinal']==ordinal];need(selected)
            ranges.append({'mediaObjectOrdinal':ordinal,'minDeclaredSourceInTicks':str(min(int(c['declaredSourceInTicks']) for c in selected)),
                           'maxDeclaredSourceOutTicks':str(max(int(c['declaredSourceOutTicks']) for c in selected))})
        return {'profile':profile,**({'trackCount':max(c['trackOrdinal'] for c in items)} if multitrack else {}),'projectSha256':obj['projectSha256'],'projectRevision':revision,
                'fps':planner.TICKS_PER_SECOND//step,'mediaObjectCount':n,'cutCount':len(items),'sources':ranges,
                'sourceOriginsOperatorDeclared':True,'mediaOpened':False,'hostVerified':False,'projectSaved':False}
    except (ValueError,OSError,UnicodeError,TypeError,KeyError,ArithmeticError,RecursionError,AttributeError):
        raise ValueError(ERROR) from None

def request(raw,confirmed,*,multitrack=False):
    profile=MULTI_PROFILE if multitrack else PROFILE
    need(type(raw)is bytes and 0<len(raw)<=MAX_REQUEST)
    obj=json.loads(raw.decode('utf8'),object_pairs_hook=planner.unique,parse_constant=lambda _:need(False))
    keys={'profile','declaredPlan','planDigest','width','height','mapping','acknowledged'}
    if multitrack:keys.add('trackOrder')
    if confirmed:keys.add('confirmationDigest')
    need(type(obj)is dict and obj.keys()==keys and obj['profile']==profile and obj['acknowledged'] is True)
    if multitrack:need(obj['trackOrder']=='bottom-first')
    need(type(obj['declaredPlan'])is dict and type(obj['planDigest'])is str and HEX.fullmatch(obj['planDigest']))
    plan=planner.preview_request(canonical(obj['declaredPlan']),multitrack=multitrack)
    need(plan['planDigest']==obj['planDigest'])
    w,h=obj['width'],obj['height'];need(type(w)is int and type(h)is int and (w,h) in clock.SIZES)
    rows=obj['mapping'];n=plan['mediaObjectCount']
    need(type(rows)is list and len(rows)==n);mapping={}
    for row in rows:
        need(type(row)is dict and row.keys()=={'mediaObjectOrdinal','assetId'})
        oid=row['mediaObjectOrdinal'];aid=row['assetId']
        need(type(oid)is int and 1<=oid<=n and oid not in mapping and type(aid)is str and ID.fullmatch(aid))
        mapping[oid]=aid
    need(len(set(mapping.values()))==n)
    if confirmed:need(type(obj['confirmationDigest'])is str and HEX.fullmatch(obj['confirmationDigest']))
    return obj,plan,mapping

def draft(raw,media,ffprobe,validate,*,confirmed=False,probe=probe_fd,multitrack=False,asset_binding=None):
    """Return an unsaved new draft only after exact explicit consent."""
    try:
        profile=MULTI_PROFILE if multitrack else PROFILE
        obj,plan,mapping=request(raw,confirmed,multitrack=multitrack);fps=plan['fps'];w,h=obj['width'],obj['height']
        need(_SCAN.acquire(blocking=False));deadline=time.monotonic()+15
        try:
            root=Path(media);rst=root.lstat()
            need(root.is_absolute() and stat.S_ISDIR(rst.st_mode) and rst.st_uid==os.geteuid() and not rst.st_mode&0o022 and root.resolve()==root)
            declarations={r['mediaObjectOrdinal']:r for r in obj['declaredPlan']['sourceClocks']}
            bindings=[];assets={};checks=[];total=0
            with ExitStack() as stack:
                directory=os.open(root,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC)
                stack.callback(os.close,directory)
                need(stamp(rst)==stamp(os.fstat(directory)))
                for ordinal,aid in sorted(mapping.items()):
                    _,meta_sha,_,meta,meta_check=stack.enter_context(captured(directory,aid+'.json',MAX_META,deadline,contents=True))
                    asset=json.loads(meta,object_pairs_hook=planner.unique,parse_constant=lambda _:need(False))
                    need(type(asset)is dict and asset.get('id')==aid and asset.get('type')=='video' and asset.get('hasAudio') is False and (asset.get('width'),asset.get('height'))==(w,h))
                    filename=asset.get('filename');need(filename in (aid+'.mp4',aid+'.mov'))
                    path=root/filename
                    fd,source_sha,size,_,source_check=stack.enter_context(captured(directory,filename,min(MAX_BYTES,MAX_TOTAL-total),deadline));total+=size
                    need(total<=MAX_TOTAL)
                    observed=[]
                    def stream(_):
                        info=json.loads(probe(fd,ffprobe,deadline,False),object_pairs_hook=planner.unique,parse_constant=lambda _:need(False))
                        stream=info.get('streams');need(type(stream)is list and len(stream)==1 and type(stream[0])is dict)
                        v=stream[0];need(v.get('codec_type')=='video' and v.get('sample_aspect_ratio')=='1:1' and v.get('field_order')=='progressive' and v.get('codec_name') in ('h264','prores'))
                        observed.append(info);return info
                    frames=clock.media_capacity(asset,path,stream,lambda _:probe(fd,ffprobe,deadline,True),fps,w,h)
                    duration=asset.get('duration');need(type(duration) in (int,float) and math.isfinite(duration) and abs(duration-frames/fps)<=.00000051 and frames==declarations[ordinal]['frameCount'])
                    if asset_binding is not None:
                        need(callable(asset_binding) and len(observed)==1)
                        asset_binding(asset,path.suffix,observed[0],frames)
                    # Use only ordinary public fields needed by native validation,
                    # never disclose the registry filename or private metadata.
                    need(type(asset.get('name')) is str and 0<len(asset['name'])<=160 and asset.get('url')=='/media/'+aid)
                    public={k:asset[k] for k in ('id','name','type','duration','width','height','hasAudio','url')}
                    assets[aid]=(public,path)
                    bindings.append({'mediaObjectOrdinal':ordinal,'assetId':aid,'metadataSha256':meta_sha,'sourceSha256':source_sha,'byteCount':size,'frameCount':frames})
                    checks.extend((meta_check,source_check))
                digest=sha(canonical({'profile':profile,'planDigest':plan['planDigest'],'width':w,'height':h,'sources':bindings}))
                result={'profile':profile,**({'trackCount':plan['trackCount'],'trackOrder':'bottom-first'} if multitrack else {}),'planDigest':plan['planDigest'],'confirmationDigest':digest,
                        'width':w,'height':h,'fps':fps,'cuts':plan['cuts'],'sources':bindings,
                        'selectedRegistryBytesAndClockVerified':True,'sourceOriginsAndAssociationOperatorDeclared':True,
                        'originalAdobeSourceIdentityVerified':False,'hostVerified':False,'projectSaved':False}
                if confirmed:
                    need(obj['confirmationDigest']==digest)
                    clips=[dict(id=f'picture-{i}',trackId=f"v{c['trackOrdinal']}" if multitrack else 'v1',kind='video',assetId=mapping[c['mediaObjectOrdinal']],
                          start=c['startFrame']/fps,sourceIn=c['declaredSourceInFrame']/fps,
                          duration=(c['endFrameExclusive']-c['startFrame'])/fps,volume=0)
                          for i,c in enumerate(plan['cuts'],1)]
                    tracks=[{'id':f'v{i}','type':'visual','name':f'V{i}'} for i in range(1,plan.get('trackCount',1)+1)] if multitrack else [{'id':'v1','name':'V1','type':'visual'}]
                    candidate={'version':1,'name':'Declared picture draft','width':w,'height':h,'fps':fps,
                               'tracks':tracks,
                               'clips':clips,'assets':[{'id':mapping[i]} for i in sorted(mapping)]}
                    expected=[dict(c) for c in clips];expected_tracks=[(t['id'],t['type']) for t in tracks]
                    project=validate(candidate,isolated_assets=assets)
                    need((project['width'],project['height'],project['fps'])==(w,h,fps) and type(project['id'])is str and ID.fullmatch(project['id']))
                    need([(t['id'],t['type']) for t in project['tracks']]==expected_tracks
                         and len(project['assets'])==len(assets) and {a['id'] for a in project['assets']}==set(assets)
                         and len(project['clips'])==len(clips))
                    need(all(all(after.get(k)==v for k,v in before.items()) for before,after in zip(expected,project['clips'],strict=True)))
                    result['project']=project
                for check in checks:check()
                need(stamp(rst)==stamp(root.lstat())==stamp(os.fstat(directory)))
            return result
        finally:_SCAN.release()
    except (ValueError,OSError,UnicodeError,TypeError,KeyError,ArithmeticError,RecursionError,AttributeError,subprocess.SubprocessError):
        raise ValueError(ERROR) from None

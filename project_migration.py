"""Read-only native project review and revision-pinned migration to a new copy."""
import hashlib
import json
import math
import os
import stat
import threading
import time
from pathlib import Path
from audio_copy_provenance import same_recipe
import re
import uuid

MAX_BYTES=2*1024**2
MAX_DETAILS=100
FIELDS=('version','id','name','width','height','fps','tracks','assets','clips')
ARRAYS={'tracks':16,'assets':500,'clips':180,'markers':100}
# Labels are fixed public schema vocabulary only. Unknown legacy keys are
# compared too, but their names and values never enter the asset report.
ASSET_LABELS=frozenset(('id','name','type','width','height','duration','hasAudio','url','previewUrl','proxyUrl',
    'sourceMetadata','sourceTechnical','sourceColor','colorConversion','reverseSource','reverseAudioSamples',
    'nativeWebmClock','nativeWebmAudioClock','nativeWavSamples','nativeAacSamples','nativeHdr10',
    'integerVfrSeek','originalClockPreview','rgbVideoSource','aafPcmSource','aafMonoSource','aafStereoSource',
    'aafStereoPcmSource','appleEqPcmSource','fixedVst3Gain','appleEq','appleHighpass','appleDynamics',
    'container','videoCodec','videoProfile','declaredRate','clockStatus','audioTrackCount','audioCodecs',
    'frameCount','digest','trimStartFrames','sourceId','gainDb','mode','mastering'))
INVALID='지원하는 컷 스튜디오 프로젝트 JSON을 선택하세요.'
STALE='검수한 원본과 달라요. 다시 검수하세요.'
BLOCKED='누락 또는 비호환 항목 때문에 사본을 만들지 않았어요.'
REVISION=re.compile(r'[0-9a-f]{64}')

def _disallow(_):
    raise ValueError(INVALID)

def _finite_float(token):
    value=float(token)
    if not math.isfinite(value):raise ValueError(INVALID)
    return value

def _unique(pairs):
    result=dict(pairs)
    if len(result)!=len(pairs):raise ValueError(INVALID)
    return result

def parse(data):
    if not 0<len(data)<=MAX_BYTES:raise ValueError(INVALID)
    try:
        document=json.loads(data.decode('utf-8-sig'),object_pairs_hook=_unique,parse_constant=_disallow,parse_float=_finite_float)
    except (ValueError,UnicodeError,RecursionError) as exc:
        raise ValueError(INVALID) from exc
    if not isinstance(document,dict):raise ValueError(INVALID)
    return document

def _compare(a,b,where,issues,depth=0,*,asset=False):
    """Only existing authored values are binding. Missing newer defaults may be added."""
    if len(issues)>MAX_DETAILS:return
    # A deep authored asset value cannot be proved safe using Python's
    # recursive equality (e.g. True == 1). Do not approve an opaque tail.
    if asset and depth>=12 and isinstance(a,(dict,list)):
        issues.append({'kind':'invalid','name':where,'block':True});return
    if isinstance(a,dict) and isinstance(b,dict) and depth<12:
        for i,(key,value) in enumerate(a.items(),1):
            if len(issues)>MAX_DETAILS:break
            name=key if (key in ASSET_LABELS if asset else re.fullmatch(r'[A-Za-z][A-Za-z0-9]{0,45}',key)) else f'field{i}'
            target=f'{where}.{name}' if where else name
            if key in b:_compare(value,b[key],target,issues,depth+1,asset=asset)
            else:issues.append({'kind':'field','name':target,'reason':'omitted','block':True})
    elif isinstance(a,list) and isinstance(b,list) and len(a)==len(b) and depth<12:
        for i,(first,second) in enumerate(zip(a,b),1):
            if len(issues)>MAX_DETAILS:break
            _compare(first,second,f'{where}[{i}]',issues,depth+1,asset=asset)
    elif a!=b or type(a) is not type(b) and (type(a) not in (int,float) or type(b) not in (int,float)):
        issues.append({'kind':'field','name':where,'reason':'changed','block':True})

# Explicit native validate() can turn an *omitted* interior numeric default
# from int into the equal float when validating a complete saved snapshot.
# Only these six known ordinary clip defaults may undergo that representation
# change while migrating. Do not canonicalize arbitrary authored data.
_GROUP_INTERIOR_DEFAULTS={'scale':1,'rotation':0,'volume':1,'brightness':0,'contrast':1,'saturation':1}

def _group_canonical(doc):
    from clip_groups import need
    data=json.dumps(doc,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode('utf-8')
    need(0<len(data)<=MAX_BYTES)
    return data

def _stable_group_review(src,ready,validate):
    import clip_groups as groups
    first=_group_canonical(ready)
    stable=validate(json.loads(first))
    groups.need(type(stable)is dict and type(stable.get('clips'))is list)
    groups.raw_scope(stable)
    groups.authored_safe(ready,stable)
    groups.authored_safe(src,stable)
    groups.normalize(stable.get(groups.KEY),stable['clips'],stable['tracks'],stable['fps'],raw_clips=src['clips'])
    expected=json.loads(first)
    authored={c['id']:c for c in src['clips']}
    groups.need(len(expected['clips'])==len(stable['clips']))
    for clip,again in zip(expected['clips'],stable['clips'],strict=True):
        groups.need(type(again)is dict and clip['id']==again.get('id') and clip['id'] in authored)
        for field,value in _GROUP_INTERIOR_DEFAULTS.items():
            if (field not in authored[clip['id']] and type(clip.get(field)) is int and clip[field]==value
                    and type(again.get(field)) is float and again[field]==value):
                clip[field]=float(value)
    # Exact canonical bytes enforce no other type/value/key/order changes,
    # including all asset metadata. Third pass proves an actual fixed point.
    stable_bytes=_group_canonical(stable)
    groups.need(stable_bytes==_group_canonical(expected))
    final=validate(json.loads(stable_bytes))
    groups.need(_group_canonical(final)==stable_bytes)
    return json.loads(stable_bytes)

def review(data,inspect_project,validate,*,allow_grouped=False):
    src=parse(data)
    issues=[];missing=[];ready=None
    report={'revision':hashlib.sha256(data).hexdigest(),'sourceVersion':None,
            'targetVersion':1,'comparison':'not-run','missing':missing,'issues':issues,'addedDefaults':[],'canCopy':False}
    if isinstance(src.get('version'),int) and not isinstance(src['version'],bool) and abs(src['version'])<=10000:report['sourceVersion']=src['version']
    grouped=report['sourceVersion']==2 and allow_grouped is True
    if report['sourceVersion']!=1 and not grouped:
        issues.append({'kind':'format','block':True});return report,None
    if grouped:
        import clip_groups
        clip_groups.need(clip_groups.VERSION==2)
        report['targetVersion']=clip_groups.VERSION
    if (any(k not in src for k in FIELDS) or not re.fullmatch(r'[A-Za-z0-9_-]{1,64}',str(src.get('id',''))) or not isinstance(src.get('id'),str)
        or any(k in src and (not isinstance(src[k],list) or len(src[k])>limit or any(not isinstance(t,dict) for t in src[k])) for k,limit in ARRAYS.items())):
        issues.append({'kind':'invalid','block':True});return report,None
    if grouped:
        try:
            clip_groups.raw_scope(src)
            clip_groups.normalize(src.get(clip_groups.KEY),src['clips'],src['tracks'],src['fps'],raw_clips=src['clips'])
        except (ValueError,KeyError,TypeError,AttributeError,RecursionError,OverflowError):
            issues.append({'kind':'invalid','block':True});return report,None
    source_report=inspect_project(src)
    missing.extend(source_report['missing'])
    issues.extend({**item,'block':True} for item in source_report['issues'])
    if missing or issues:return report,None
    try:ready=validate(src)
    except (ValueError,KeyError,TypeError,RecursionError,OverflowError):
        issues.append({'kind':'invalid','block':True});return report,None
    if grouped:
        try:
            clip_groups.need(type(ready) is dict and type(ready.get('version')) is int and ready['version']==clip_groups.VERSION)
            clip_groups.raw_scope(ready)
            clip_groups.normalize(ready.get(clip_groups.KEY),ready['clips'],ready['tracks'],ready['fps'],raw_clips=src['clips'])
            clip_groups.authored_safe(src,ready)
            ready=_stable_group_review(src,ready,validate)
        except (ValueError,KeyError,TypeError,AttributeError,RecursionError,OverflowError):
            issues.append({'kind':'invalid','block':True});return report,None
    # validate() replaces every saved asset with authoritative local
    # registration metadata. Compare every existing authored public field,
    # including unknown legacy fields, before declaring a lossless copy.
    # Additional registry defaults are permitted; no supplied field may be
    # silently omitted or normalized to a different semantic value.
    if len(src['assets'])!=len(ready['assets']):issues.append({'kind':'invalid','block':True})
    for i,(old,new) in enumerate(zip(src['assets'],ready['assets']),1):
        if len(issues)>MAX_DETAILS:break
        where=f'assets[{i}]'
        if not isinstance(new,dict) or old.get('id')!=new.get('id') or not same_recipe(old,new):
            # Fixed materialized-audio provenance remains stricter than
            # ordinary numeric equality. Report an ordinal, not asset ID.
            issues.append({'kind':'asset','name':where,'block':True})
        _compare(old,new,where,issues,asset=True)
    _compare({k:v for k,v in src.items() if k!='assets'},{k:v for k,v in ready.items() if k!='assets'},'',issues)
    report['comparison']='limited' if len(issues)>MAX_DETAILS else 'complete'
    del issues[MAX_DETAILS:]
    report['addedDefaults']=[k for k in ('markers','exportRange') if k not in src]
    report['canCopy']=not issues
    return report,ready if report['canCopy'] else None

def make_copy(ready, project_dir, write_json):
    result={**ready,'id':uuid.uuid4().hex}
    # The temp and destination share a filesystem. No replacement of an existing file.
    tmp=project_dir/('.migration-'+uuid.uuid4().hex)
    try:
        write_json(tmp,result)
        (project_dir/(result['id']+'.cutstudio.json')).hardlink_to(tmp)
    finally:
        tmp.unlink(missing_ok=True)
    return result


GROUP_COPY_UNCERTAIN='그룹 사본 저장 결과를 확인할 수 없어요. 프로젝트 목록을 확인하세요.'
GROUP_COPY_REFUSED='그룹 사본을 안전하게 만들 수 없어요. 기존 프로젝트는 덮어쓰지 않아요.'

def _identity(info):
    return info.st_dev,info.st_ino,info.st_uid,info.st_mode

def _private_project_directory(info):
    return (stat.S_ISDIR(info.st_mode) and info.st_uid==os.geteuid()
            and stat.S_IMODE(info.st_mode)&0o700==0o700 and not info.st_mode&0o022)

def grouped_payload(ready,new_id):
    # The source has already passed the operator-approved migration review.
    # Independently refuse malformed grouped topology and noncanonical output.
    import clip_groups
    clip_groups.need(type(ready) is dict and type(ready.get('version')) is int and ready['version']==clip_groups.VERSION
                     and type(new_id) is str and re.fullmatch(r'[a-f0-9]{32}',new_id) and new_id!=ready.get('id'))
    clip_groups.raw_scope(ready)
    clip_groups.normalize(ready.get(clip_groups.KEY),ready['clips'],ready['tracks'],ready['fps'],raw_clips=ready['clips'])
    clip_groups.authored_safe(ready,ready)
    result={**ready,'id':new_id}
    encoded=json.dumps(result,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode('utf-8')
    clip_groups.need(0<len(encoded)<=MAX_BYTES)
    token=clip_groups.revision(result)
    clip_groups.need(hashlib.sha256(encoded).hexdigest()==token)
    return json.loads(encoded.decode('utf-8')),encoded,token

GROUP_MODE='preserve-v2'
GROUP_PERMIT_TTL=120
GROUP_PERMIT_CAP=64
GROUP_PERMIT_REFUSED='그룹 사본 승인이 없거나 만료됐어요. 다시 검수하세요.'

def group_root_stamp(project_dir):
    import clip_groups
    root=Path(project_dir)
    clip_groups.need(root.is_absolute() and root==root.resolve(strict=True))
    info=root.lstat();clip_groups.need(_private_project_directory(info))
    return (str(root),*_identity(info))

class GroupMigrationPermits:
    """Process-local exact checked-graph approval (not a persistent/reusable token)."""
    def __init__(self,*,clock=time.monotonic,token_factory=lambda:uuid.uuid4().hex):
        self.clock=clock;self.token_factory=token_factory;self.lock=threading.Lock();self.rows={}

    @staticmethod
    def binding(report,ready,project_dir):
        import clip_groups
        if (type(report) is not dict or report.get('canCopy') is not True
                or type(report.get('sourceVersion')) is not int or report['sourceVersion']!=clip_groups.VERSION
                or type(report.get('targetVersion')) is not int or report['targetVersion']!=clip_groups.VERSION
                or type(report.get('revision')) is not str or not REVISION.fullmatch(report['revision'])
                or type(ready) is not dict or type(ready.get('version')) is not int or ready['version']!=clip_groups.VERSION):
            raise ValueError(GROUP_PERMIT_REFUSED)
        try:return (GROUP_MODE,report['revision'],clip_groups.revision(ready),group_root_stamp(project_dir))
        except (ValueError,OSError,KeyError,TypeError):raise ValueError(GROUP_PERMIT_REFUSED) from None

    def _prune(self,now):
        for key,(_,deadline) in list(self.rows.items()):
            if now>=deadline:del self.rows[key]

    def issue(self,report,ready,project_dir):
        value=self.binding(report,ready,project_dir)
        with self.lock:
            now=self.clock();self._prune(now)
            if len(self.rows)>=GROUP_PERMIT_CAP:raise ValueError(GROUP_PERMIT_REFUSED)
            token=self.token_factory()
            if type(token) is not str or re.fullmatch(r'[a-f0-9]{32}',token) is None or token in self.rows:
                raise ValueError(GROUP_PERMIT_REFUSED)
            self.rows[token]=(value,now+GROUP_PERMIT_TTL)
            return token

    def take(self,token):
        """Burn the permit at explicit grouped-copy entry, before body/validation."""
        if type(token) is not str or re.fullmatch(r'[a-f0-9]{32}',token) is None:
            raise ValueError(GROUP_PERMIT_REFUSED)
        with self.lock:
            self._prune(self.clock())
            row=self.rows.pop(token,None)
        if row is None:raise ValueError(GROUP_PERMIT_REFUSED)
        return row

    def verify_taken(self,row,report,ready,project_dir):
        # Internal receipt only; the token is already absent even if binding,
        # revision, body parsing or publication fails. Never expose the row.
        if self.binding(report,ready,project_dir)!=row[0] or self.clock()>=row[1]:
            raise ValueError(GROUP_PERMIT_REFUSED)
        return row[0]

    def consume(self,token,report,ready,project_dir):
        return self.verify_taken(self.take(token),report,ready,project_dir)

GROUP_PERMITS=GroupMigrationPermits()

def _file_stamp(info):
    return (*_identity(info),info.st_nlink,info.st_size,info.st_mtime_ns,info.st_ctime_ns)

def _read_exact_fd(fd,expected):
    import clip_groups
    os.lseek(fd,0,os.SEEK_SET);offset=0
    while offset<len(expected):
        part=os.read(fd,min(65536,len(expected)-offset))
        clip_groups.need(bool(part) and part==expected[offset:offset+len(part)])
        offset+=len(part)
    clip_groups.need(os.read(fd,1)==b'')

def make_group_copy(ready,project_dir,binding):
    """Exclusive exact bytes under a trusted owner-operated directory.

    Descriptor checks and exclusive link prevent accidental overwrite; basename
    stat->link/unlink cannot be atomic against a hostile process running as the
    same owner. This is not adversarial TOCTOU or crash-durability certification.
    On uncertain publication/cleanup, never remove a possibly completed result.
    """
    import clip_groups
    try:
        clip_groups.need(type(binding) is tuple and len(binding)==4 and binding[0]==GROUP_MODE and
                         type(binding[1]) is str and REVISION.fullmatch(binding[1]) and clip_groups.revision(ready)==binding[2]
                         and group_root_stamp(project_dir)==binding[3])
        source_id=ready['id'];result,encoded,token=grouped_payload(ready,uuid.uuid4().hex)
        clip_groups.need(clip_groups.revision({**result,'id':source_id})==binding[2])
    except (OSError,ValueError,KeyError,TypeError,RecursionError):
        raise ValueError(GROUP_COPY_REFUSED) from None
    root=Path(project_dir)
    stage='.migration-group-'+uuid.uuid4().hex+'.pending';final=result['id']+'.cutstudio.json'
    directory=None;stage_fd=None;owned=None;published=False;failure=False;cleanup=True
    try:
        clip_groups.need(group_root_stamp(root)==binding[3])
        before=root.lstat()
        directory=os.open(root,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC)
        def directory_current():
            now=os.fstat(directory)
            return _private_project_directory(now) and (str(root),*_identity(now))==binding[3] and _identity(now)==_identity(before)==_identity(root.lstat())
        def file_current(name,links):
            info=os.fstat(stage_fd);leaf=os.stat(name,dir_fd=directory,follow_symlinks=False)
            clip_groups.need(directory_current() and _identity(info)==owned and _file_stamp(info)==_file_stamp(leaf)
                             and stat.S_ISREG(info.st_mode) and stat.S_IMODE(info.st_mode)==0o600
                             and info.st_uid==os.geteuid() and info.st_nlink==links and info.st_size==len(encoded))
            return _file_stamp(info)
        clip_groups.need(directory_current())
        stage_fd=os.open(stage,os.O_RDWR|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC,0o600,dir_fd=directory)
        owned=_identity(os.fstat(stage_fd))
        remaining=memoryview(encoded)
        while remaining:
            n=os.write(stage_fd,remaining)
            clip_groups.need(type(n) is int and 0<n<=len(remaining));remaining=remaining[n:]
        os.fsync(stage_fd)
        before_read=file_current(stage,1);_read_exact_fd(stage_fd,encoded)
        clip_groups.need(file_current(stage,1)==before_read)
        # The only publication operation is an exclusive link to a generated
        # fixed basename under the held owner directory; no replacement API.
        os.link(stage,final,src_dir_fd=directory,dst_dir_fd=directory,follow_symlinks=False)
        published=True
        after_link=file_current(final,2);_read_exact_fd(stage_fd,encoded)
        clip_groups.need(file_current(final,2)==after_link)
    except (OSError,ValueError):
        failure=True
    finally:
        if stage_fd is not None:
            if directory is None or owned is None:cleanup=False
            else:
                try:
                    if _identity(os.stat(stage,dir_fd=directory,follow_symlinks=False))!=owned:cleanup=False
                    else:os.unlink(stage,dir_fd=directory)
                except OSError:cleanup=False
            if published and cleanup:
                try:
                    final_stamp=file_current(final,1);_read_exact_fd(stage_fd,encoded)
                    clip_groups.need(file_current(final,1)==final_stamp)
                except (OSError,ValueError):cleanup=False
            try:os.close(stage_fd)
            except OSError:cleanup=False
        if directory is not None:
            try:os.close(directory)
            except OSError:cleanup=False
    if failure or not cleanup:
        # Never remove, overwrite or retry a potentially published output;
        # the caller must inspect its project list after any uncertainty.
        raise ValueError(GROUP_COPY_UNCERTAIN if published or not cleanup else GROUP_COPY_REFUSED)
    return {'project':result,'groupRevision':token}

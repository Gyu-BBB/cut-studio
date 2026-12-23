"""Private append-only mask-extent documents and explicit source binding."""
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import tempfile
import threading
import uuid

import mask_extent_workbench as core

MODE='CUT_STUDIO_EXPERIMENTAL_MASK_EXTENT'
ROOT='mask-extent-projects-v1'
SOURCE_ROOT='mask-extent-sources-v1'
MAX_PROJECTS=40
MAX_REVISIONS=32
MAX_RECORD=16384
MAX_MEDIA=16*1024*1024
MAX_METADATA=65536
ID=re.compile(r'[a-f0-9]{32}\Z')
SHA=re.compile(r'[a-f0-9]{64}\Z')
RECORD=re.compile(r'([a-f0-9]{32})\.([1-9][0-9]?)\.json\Z')
LOCK=threading.RLock()
RENDER=threading.BoundedSemaphore(1)
READ_FLAGS=os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK
ERROR='MASK_EXTENT_REQUEST_INVALID'


def _need(ok,code=ERROR):
    if not ok:raise ValueError(code)


def _id(value):return type(value) is str and ID.fullmatch(value) is not None

def _sha(value):return type(value) is str and SHA.fullmatch(value) is not None

def _revision(value):return type(value) is int and 1<=value<=MAX_REVISIONS


def _pairs(pairs):
    d=dict(pairs)
    _need(len(d)==len(pairs))
    return d


def decode(raw):
    try:return json.loads(raw.decode('utf8'),object_pairs_hook=_pairs,parse_constant=lambda _: _need(False))
    except (ValueError,UnicodeError,RecursionError):raise ValueError(ERROR) from None


def _dir(path,private):
    fd=os.open(path,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    info=os.fstat(fd)
    if (info.st_uid!=os.geteuid() or (stat.S_IMODE(info.st_mode)!=0o700 if private else stat.S_IMODE(info.st_mode)&0o022)):
        os.close(fd);raise ValueError('MASK_EXTENT_DIRECTORY_UNSAFE')
    return fd


def _root(data,create=False):
    path=data/ROOT
    if create:
        try:path.mkdir(mode=0o700)
        except FileExistsError:pass
    try:return _dir(path,True)
    except FileNotFoundError:
        if not create:return None
        raise


def _sig(st):return (st.st_dev,st.st_ino,st.st_uid,st.st_nlink,st.st_mode,st.st_size,st.st_mtime_ns)


def _read(fd,name,cap,private=False):
    with os.fdopen(os.open(name,READ_FLAGS,dir_fd=fd),'rb') as stream:
        st=os.fstat(stream.fileno())
        _need(stat.S_ISREG(st.st_mode) and st.st_uid==os.geteuid() and st.st_nlink==1
              and 0<st.st_size<=cap and not stat.S_IMODE(st.st_mode)&(0o077 if private else 0o022),
              'MASK_EXTENT_FILE_UNSAFE')
        raw=stream.read(cap+1)
        _need(len(raw)==st.st_size and _sig(os.fstat(stream.fileno()))==_sig(st),'MASK_EXTENT_FILE_CHANGED')
    _need(_sig(os.stat(name,dir_fd=fd,follow_symlinks=False))==_sig(st),'MASK_EXTENT_FILE_CHANGED')
    return raw


def _metadata_and_bytes(data,asset_id):
    _need(_id(asset_id),'MASK_EXTENT_SOURCE_ID_INVALID')
    fd=_dir(data/SOURCE_ROOT,True)
    try:
        raw=_read(fd,asset_id+'.json',MAX_METADATA,True)
        asset=decode(raw)
        _need(type(asset) is dict and asset.get('id')==asset_id,'MASK_EXTENT_SOURCE_SCOPE')
        name=asset.get('filename')
        ext=Path(name).suffix.lower() if type(name) is str else ''
        _need(ext in ('.png','.mp4','.mov') and name==asset_id+ext
              and ((asset.get('type')=='image' and ext=='.png') or (asset.get('type')=='video' and ext!='.png')),
              'MASK_EXTENT_SOURCE_SCOPE')
        try:os.stat(asset_id+'.proxy.mp4',dir_fd=fd,follow_symlinks=False)
        except FileNotFoundError:pass
        else:raise ValueError('MASK_EXTENT_SOURCE_PROXY_REFUSED')
        body=_read(fd,name,MAX_MEDIA,True)
        _need(_read(fd,asset_id+'.json',MAX_METADATA,True)==raw,'MASK_EXTENT_SOURCE_CHANGED')
        token=hashlib.sha256(b'cut-studio-mask-extent-source-v1\0'+hashlib.sha256(raw).digest()+hashlib.sha256(body).digest()).hexdigest()
        return asset,ext,body,token
    finally:os.close(fd)


def _source_request(raw,keys):
    _need(type(raw) is dict and set(raw)==set(keys.split()) and raw.get('approve') is True)


def _source_doc(asset,asset_id,source_in=0,duration=2,shape='rectangle',keys=None,ident=None):
    if keys is None:keys=[dict(t=0,x=.5,y=.5,width=.5,height=.5),dict(t=1,x=.5,y=.5,width=.5,height=.5)]
    return core.validate(dict(schema=core.SCHEMA,version=core.VERSION,id=ident or 'source-check',assetId=asset_id,
        width=asset.get('width'),height=asset.get('height'),fps=30,sourceInFrame=source_in,durationFrames=duration,
        shape=shape,keys=keys),asset)


def register_source(data,body,kind,ffmpeg,ffprobe):
    """Explicit fresh upload into dedicated private source root, never ordinary media."""
    _need(type(body) is bytes and 0<len(body)<=MAX_MEDIA and kind in ('png','mp4'),'MASK_EXTENT_SOURCE_SCOPE')
    import mask_extent_render
    with LOCK, tempfile.TemporaryDirectory(prefix='cut-mask-extent-register-',dir=data) as tmp:
        path=Path(tmp)/('source.'+kind)
        with path.open('xb') as out:out.write(body)
        path.chmod(0o600)
        asset=mask_extent_render.inspect_source(path,ffmpeg=ffmpeg,ffprobe=ffprobe,source_sha256=hashlib.sha256(body).hexdigest())
        ident=uuid.uuid4().hex
        asset={**asset,'id':ident,'filename':ident+'.'+kind}
        _source_doc(asset,ident)
        root=data/SOURCE_ROOT
        try:root.mkdir(mode=0o700)
        except FileExistsError:pass
        fd=_dir(root,True)
        created=[]
        try:
            with os.scandir(fd) as entries:
                for i,_ in enumerate(entries):
                    _need(i<MAX_PROJECTS*2,'MASK_EXTENT_SOURCE_LIMIT')
            for name,value in ((asset['filename'],body),(ident+'.json',json.dumps(asset,allow_nan=False,sort_keys=True).encode())):
                out=os.open(name,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600,dir_fd=fd)
                created.append(name)
                with os.fdopen(out,'wb') as stream:
                    stream.write(value);stream.flush();os.fsync(stream.fileno())
            os.fsync(fd)
        except BaseException:
            for name in created:
                try:os.unlink(name,dir_fd=fd)
                except FileNotFoundError:pass
            raise
        finally:os.close(fd)
        return inspect_source(data,{'assetId':ident,'approve':True})


def inspect_source(data,raw):
    _source_request(raw,'assetId approve')
    asset,_,_,token=_metadata_and_bytes(data,raw['assetId'])
    doc=_source_doc(asset,raw['assetId'])
    return {'assetId':doc['assetId'],'width':doc['width'],'height':doc['height'],'fps':30,
            'frames':asset['reverseSource']['frames'] if asset['type']=='video' else core.MAX_FRAMES,
            'type':asset['type'],'sourceToken':token}


def _index(fd):
    result={}
    with os.scandir(fd) as entries:
        for i,entry in enumerate(entries):
            if i>=MAX_PROJECTS*MAX_REVISIONS*2:raise ValueError('MASK_EXTENT_STORE_LIMIT')
            m=RECORD.fullmatch(entry.name)
            if m:
                ident,rev=m.group(1),int(m.group(2))
                _need(_revision(rev),'MASK_EXTENT_STORE_INVALID')
                result[ident]=max(result.get(ident,0),rev)
    _need(len(result)<=MAX_PROJECTS,'MASK_EXTENT_STORE_LIMIT')
    return result


def _read_record(fd,ident,rev):
    _need(_id(ident) and _revision(rev))
    raw=decode(_read(fd,f'{ident}.{rev}.json',MAX_RECORD,True))
    _need(type(raw) is dict and set(raw)=={'id','revision','document','sourceToken'}
          and raw['id']==ident and type(raw['revision']) is int and raw['revision']==rev and _sha(raw['sourceToken']),
          'MASK_EXTENT_STORE_INVALID')
    doc=core.validate_document(raw['document'])
    _need(doc['id']==ident and _id(doc['assetId']),'MASK_EXTENT_STORE_INVALID')
    return {**raw,'document':doc}


def _public(record):return {k:record[k] for k in ('id','revision','document')}


def _latest(fd,ident):
    _need(_id(ident))
    rev=_index(fd).get(ident)
    _need(rev is not None,'MASK_EXTENT_PROJECT_NOT_FOUND')
    return _read_record(fd,ident,rev)


def _publish(fd,record):
    ident,revision=record['id'],record['revision']
    body=(json.dumps(record,ensure_ascii=False,sort_keys=True,allow_nan=False)+'\n').encode()
    _need(len(body)<=MAX_RECORD)
    tmp='.'+uuid.uuid4().hex+'.tmp'
    dest=f'{ident}.{revision}.json'
    try:
        f=os.open(tmp,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600,dir_fd=fd)
        with os.fdopen(f,'wb') as stream:
            stream.write(body);stream.flush();os.fsync(stream.fileno())
        # Hard-link publication is exclusive; never replace an existing revision.
        os.link(tmp,dest,src_dir_fd=fd,dst_dir_fd=fd,follow_symlinks=False)
        os.unlink(tmp,dir_fd=fd)
        os.fsync(fd)
    except FileExistsError:
        raise ValueError('MASK_EXTENT_REVISION_CHANGED') from None
    finally:
        try:os.unlink(tmp,dir_fd=fd)
        except FileNotFoundError:pass


def list_projects(data):
    with LOCK:
        fd=_root(data)
        if fd is None:return []
        try:return [_public(_read_record(fd,ident,rev)) for ident,rev in sorted(_index(fd).items())]
        finally:os.close(fd)


def open_project(data,ident):
    with LOCK:
        fd=_root(data)
        _need(fd is not None,'MASK_EXTENT_PROJECT_NOT_FOUND')
        try:return _public(_latest(fd,ident))
        finally:os.close(fd)


def new_project(data,raw):
    _source_request(raw,'assetId sourceToken sourceInFrame durationFrames shape keys approve')
    _need(_sha(raw['sourceToken']))
    with LOCK:
        asset,_,_,token=_metadata_and_bytes(data,raw['assetId'])
        _need(token==raw['sourceToken'],'MASK_EXTENT_SOURCE_CHANGED')
        ident=uuid.uuid4().hex
        doc=_source_doc(asset,raw['assetId'],raw['sourceInFrame'],raw['durationFrames'],raw['shape'],raw['keys'],ident)
        fd=_root(data,True)
        try:
            _need(len(_index(fd))<MAX_PROJECTS,'MASK_EXTENT_STORE_LIMIT')
            _need(_metadata_and_bytes(data,raw['assetId'])[3]==token,'MASK_EXTENT_SOURCE_CHANGED')
            record={'id':ident,'revision':1,'document':doc,'sourceToken':token}
            _publish(fd,record)
            return _public(record)
        finally:os.close(fd)


def save_project(data,raw):
    _source_request(raw,'projectId expectedRevision shape keys approve')
    _need(_id(raw['projectId']) and _revision(raw['expectedRevision']))
    with LOCK:
        fd=_root(data)
        _need(fd is not None,'MASK_EXTENT_PROJECT_NOT_FOUND')
        try:
            old=_latest(fd,raw['projectId'])
            _need(old['revision']==raw['expectedRevision'],'MASK_EXTENT_REVISION_CHANGED')
            _need(old['revision']<MAX_REVISIONS,'MASK_EXTENT_STORE_LIMIT')
            asset,_,_,token=_metadata_and_bytes(data,old['document']['assetId'])
            _need(token==old['sourceToken'],'MASK_EXTENT_SOURCE_CHANGED')
            doc=core.validate({**old['document'],'shape':raw['shape'],'keys':raw['keys']},asset)
            record={**old,'revision':old['revision']+1,'document':doc}
            _need(_metadata_and_bytes(data,doc['assetId'])[3]==token,'MASK_EXTENT_SOURCE_CHANGED')
            _publish(fd,record)
            return _public(record)
        finally:os.close(fd)


def render_frame(data,raw,ffmpeg,ffprobe,*,preview=False):
    return _render_saved(data,raw,ffmpeg,ffprobe,preview=preview)

def render_sequence(data,raw,ffmpeg,ffprobe):
    """New ephemeral protected PNG ZIP, guarded by the same revision/source lock."""
    return _render_saved(data,raw,ffmpeg,ffprobe,sequence=True)

def _render_saved(data,raw,ffmpeg,ffprobe,*,preview=False,sequence=False):
    _source_request(raw,'projectId expectedRevision approve' if sequence else 'projectId expectedRevision frame approve')
    _need(_id(raw['projectId']) and _revision(raw['expectedRevision']))
    if not RENDER.acquire(blocking=False):raise ValueError('MASK_EXTENT_RENDER_BUSY')
    try:
        with LOCK:
            fd=_root(data)
            _need(fd is not None,'MASK_EXTENT_PROJECT_NOT_FOUND')
            try:record=_latest(fd,raw['projectId'])
            finally:os.close(fd)
            _need(record['revision']==raw['expectedRevision'],'MASK_EXTENT_REVISION_CHANGED')
            doc=record['document']
            if not sequence:core.sample(doc,raw['frame'])
            asset,ext,body,token=_metadata_and_bytes(data,doc['assetId'])
            _need(token==record['sourceToken'],'MASK_EXTENT_SOURCE_CHANGED')
            core.validate(doc,asset)
        import mask_extent_render
        with tempfile.TemporaryDirectory(prefix='cut-mask-extent-',dir=data) as scratch:
            source=Path(scratch)/('source'+ext)
            with source.open('xb') as dst:dst.write(body)
            source.chmod(0o600)
            options=dict(ffmpeg=ffmpeg,ffprobe=ffprobe,source_sha256=hashlib.sha256(body).hexdigest())
            if sequence:
                output=Path(scratch)/'sequence.zip'
                receipt=mask_extent_render.render(doc,asset,source,output,**options)
                fd=_dir(Path(scratch),True)
                try:result=_read(fd,output.name,mask_extent_render.MAX_ARCHIVE_BYTES,True)
                finally:os.close(fd)
                _need(receipt==dict(width=doc['width'],height=doc['height'],frameCount=doc['durationFrames'],fps=30,
                    sourceInFrame=doc['sourceInFrame'],format='pngSequence',sizeBytes=len(result)),'MASK_EXTENT_RENDER_FAILED')
                from io import BytesIO
                from zipfile import ZIP_STORED,ZipFile,BadZipFile
                try:
                    with ZipFile(BytesIO(result)) as archive:
                        entries=archive.infolist()
                        _need([r.filename for r in entries]==[f'frame_{i:08d}.png' for i in range(doc['durationFrames'])],
                            'MASK_EXTENT_RENDER_FAILED')
                        for row in entries:
                            _need(row.compress_type==ZIP_STORED and not row.flag_bits&1
                                and row.compress_size==row.file_size and 0<row.file_size<=mask_extent_render.MAX_PNG_BYTES,
                                'MASK_EXTENT_RENDER_FAILED')
                            _need(archive.read(row).startswith(b'\x89PNG\r\n\x1a\n'),'MASK_EXTENT_RENDER_FAILED')
                except (BadZipFile,RuntimeError,NotImplementedError):raise ValueError('MASK_EXTENT_RENDER_FAILED') from None
            else:
                render=mask_extent_render.preview_frame if preview else mask_extent_render.render_frame
                result=render(doc,asset,source,raw['frame'],**options)
                _need(type(result) is bytes and result.startswith(b'\x89PNG\r\n\x1a\n') and len(result)<=4*1024*1024,'MASK_EXTENT_RENDER_FAILED')
        with LOCK:
            fd=_root(data)
            _need(fd is not None,'MASK_EXTENT_PROJECT_NOT_FOUND')
            try:_need(_latest(fd,record['id'])==record,'MASK_EXTENT_REVISION_CHANGED')
            finally:os.close(fd)
            _need(_metadata_and_bytes(data,doc['assetId'])[3]==token,'MASK_EXTENT_SOURCE_CHANGED')
        return result
    finally:RENDER.release()

"""Content fingerprints of library assets, kept in ``media-index`` beside the media library.

They let a file that is chosen later be recognised by its content even when it was renamed, and
show that a library file was changed after its import.  Records are only a cache: a missing or
damaged one means "unknown" and is written again.
"""
import hashlib
import json
import re

SAMPLE=1024**2
HEX=re.compile(r'[0-9a-f]{64}')
CHANGED='파일이 확인한 뒤 바뀌었어요. 다시 찾아 주세요.'


def sample_spans(size):
    """Byte ranges read for the quick digest: a small file whole, a large one in three places."""
    if size<=3*SAMPLE:return [(0,size)]
    return [(0,SAMPLE),((size-SAMPLE)//2,SAMPLE),(size-SAMPLE,SAMPLE)]


def quick_digest(stream,size):
    """SHA-256 of the size and the samples.  static/relink-review.js computes the same value."""
    digest=hashlib.sha256(size.to_bytes(8,'big'))
    for at,length in sample_spans(size):
        stream.seek(at)
        while length:
            part=stream.read(min(length,SAMPLE))
            if not part:raise ValueError(CHANGED)
            digest.update(part);length-=len(part)
    return digest.hexdigest()


def fingerprint(path):
    before=path.stat();full=hashlib.sha256()
    with path.open('rb') as stream:
        quick=quick_digest(stream,before.st_size)
        stream.seek(0)
        while part:=stream.read(SAMPLE):full.update(part)
    after=path.stat()
    if (before.st_size,before.st_mtime_ns)!=(after.st_size,after.st_mtime_ns):raise ValueError(CHANGED)
    return {'version':1,'size':before.st_size,'mtimeNs':before.st_mtime_ns,'quick':quick,'sha256':full.hexdigest()}


def index_path(app,asset_id):
    return app.DATA/'media-index'/(asset_id+'.json')


def recorded(app,asset_id):
    """The stored fingerprint, or None.  A damaged record only means "unknown"."""
    path=index_path(app,asset_id)
    try:
        if path.is_symlink() or path.stat().st_size>4096:return None
        row=json.loads(path.read_text(encoding='utf-8'))
    except (OSError,ValueError,RecursionError):return None
    if (type(row) is not dict or set(row)!={'version','size','mtimeNs','quick','sha256'} or row['version']!=1
            or any(type(row[k]) is not int or row[k]<0 for k in ('size','mtimeNs'))
            or any(type(row[k]) is not str or not HEX.fullmatch(row[k]) for k in ('quick','sha256'))):return None
    return row


def record(app,asset_id):
    _,path=app.read_asset(asset_id)
    row=fingerprint(path)
    app.write_json(index_path(app,asset_id),row)
    return row


def state_of(app,asset_id):
    """'ok', 'missing', 'changed' or 'damaged', with the stored fingerprint when there is one."""
    known=recorded(app,asset_id)
    try:_,path=app.read_asset(asset_id)
    except FileNotFoundError:return 'missing',known,None
    except (OSError,ValueError,KeyError,TypeError):return 'damaged',known,None
    now=path.stat()
    if known and (now.st_size,now.st_mtime_ns)!=(known['size'],known['mtimeNs']):
        with path.open('rb') as stream:
            if now.st_size!=known['size'] or quick_digest(stream,now.st_size)!=known['quick']:return 'changed',known,path
    return 'ok',known,path

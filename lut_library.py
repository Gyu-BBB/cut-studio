"""Bounded local catalog over immutable, content-addressed .cube files."""
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import threading
import unicodedata
import uuid

from lut_io import parse_cube

PALETTE_ID=re.compile('[0-9a-f]{64}\\Z')
DIMENSION=re.compile(rb'LUT_3D_SIZE (\d{1,2})\n')
MAX_CUBE=1_500_000
MAX_CATALOG=400_000
MAX_ITEMS=500
LOCK=threading.RLock()

def _key(s):
    return unicodedata.normalize('NFKC',s).casefold()

def _label(value, max_len, default=''):
    if not isinstance(value,str):value=''
    # Do not permit control characters or direction overrides in local catalog labels.
    value=''.join(c if unicodedata.category(c)[0]!='C' else ' ' for c in value)
    value=' '.join(unicodedata.normalize('NFC',value).split()).strip()
    return value[:max_len].rstrip() or default

def _id(value):
    if not isinstance(value,str) or not PALETTE_ID.fullmatch(value):
        raise ValueError('유효하지 않은 LUT예요.')
    return value

def _folder(data,create=False):
    folder=Path(data)/'luts'
    if folder.is_symlink() or (folder.exists() and not folder.is_dir()):
        raise ValueError('LUT 보관함 위치가 올바르지 않아요.')
    if create:folder.mkdir(parents=True,exist_ok=True)
    return folder

def _read(path,max_bytes):
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,'rb') as f:
        st=os.fstat(f.fileno())
        if not stat.S_ISREG(st.st_mode) or st.st_size>max_bytes:
            raise ValueError('LUT 라이브러리 파일의 크기나 형식이 올바르지 않아요.')
        body=f.read(max_bytes+1)
        if len(body)>max_bytes:raise ValueError('LUT 라이브러리 파일의 크기나 형식이 올바르지 않아요.')
        return body

def _write(path,body):
    temporary=path.with_name('.'+path.name+'.'+uuid.uuid4().hex)
    try:
        with temporary.open('xb') as f:f.write(body)
        os.replace(temporary,path)
    finally:
        temporary.unlink(missing_ok=True)

def _prefix_size(path):
    # First-run bootstrap does not read all of a retained LUT.
    try:
        fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
        with os.fdopen(fd,'rb') as f:
            st=os.fstat(f.fileno())
            if not stat.S_ISREG(st.st_mode) or not 0<st.st_size<=MAX_CUBE:return None
            found=DIMENSION.match(f.read(24))
    except OSError:return None
    n=int(found[1]) if found else None
    return n if n and 2<=n<=33 else None

def _legacy(folder):
    if not folder.is_dir():return {}
    result={}
    # Bound even pathological directories; later explicit registration remains possible.
    with os.scandir(folder) as listing:
        for i,entry in enumerate(listing):
            if i>=4000 or len(result)>=MAX_ITEMS:break
            if not entry.name.endswith('.cube') or not PALETTE_ID.fullmatch(entry.name[:-5]):continue
            n=_prefix_size(Path(entry.path))
            if n:
                key=entry.name[:-5]
                result[key]={'id':key,'name':'LUT '+key[:12],'category':'','size':n,'legacy':True}
    return result

def _catalog(folder):
    path=folder/'catalog.json'
    if path.is_symlink():raise ValueError('LUT 보관함 위치가 올바르지 않아요.')
    try:data=json.loads(_read(path,MAX_CATALOG))
    except FileNotFoundError:return _legacy(folder)
    except (ValueError,UnicodeError) as e:raise ValueError('LUT 라이브러리 목록을 읽지 못했어요.') from e
    if not isinstance(data,dict) or data.get('version')!=1 or not isinstance(data.get('items'),list) or len(data['items'])>MAX_ITEMS:
        raise ValueError('LUT 라이브러리 목록을 읽지 못했어요.')
    result={}
    for row in data['items']:
        if (not isinstance(row,dict) or not isinstance(row.get('id'),str) or not PALETTE_ID.fullmatch(row['id'])
                or not isinstance(row.get('name'),str) or not isinstance(row.get('category'),str)
                or type(row.get('size')) is not int or not 2<=row['size']<=33):
            raise ValueError('LUT 라이브러리 목록을 읽지 못했어요.')
        if row['id'] in result:raise ValueError('LUT 라이브러리 목록을 읽지 못했어요.')
        result[row['id']]={'id':row['id'],'name':_label(row['name'],80,'LUT'),
                           'category':_label(row['category'],40),'size':row['size'],'legacy':row.get('legacy') is True}
    return result

def _save(folder,catalog):
    _write(folder/'catalog.json',(json.dumps({'version':1,'items':list(catalog.values())},
                                                  ensure_ascii=False,separators=(',',':'))+'\n').encode())

def _unique(catalog,name,exclude=None,allow_suffix=False):
    used={_key(v['name']) for k,v in catalog.items() if k!=exclude}
    if _key(name) not in used:return name
    if not allow_suffix:raise ValueError('같은 이름의 LUT가 이미 있어요.')
    for i in range(2,MAX_ITEMS+2):
        suffix=f' ({i})';candidate=name[:80-len(suffix)].rstrip()+suffix
        if _key(candidate) not in used:return candidate
    raise ValueError('같은 이름의 LUT가 이미 있어요.')

def _public(folder,row):
    path=folder/(row['id']+'.cube')
    return {'id':row['id'],'name':row['name'],'category':row['category'],'size':row['size'],
            'available':not path.is_symlink() and path.is_file()}

def entries(data):
    with LOCK:
        folder=_folder(data)
        result=[_public(folder,r) for r in _catalog(folder).values()]
        return {'items':sorted(result,key=lambda r:(_key(r['name']),r['id']))}

def _verify(folder,ident):
    key=_id(ident)
    p=folder/(key+'.cube')
    if p.is_symlink():raise ValueError('유효하지 않은 LUT예요.')
    try:blob=_read(p,MAX_CUBE)
    except FileNotFoundError as e:raise ValueError('LUT 원본 파일이 없어요.') from e
    if hashlib.sha256(blob).hexdigest()!=key:raise ValueError('LUT 원본의 내용이 다르거나 손상됐어요.')
    try:return parse_cube(blob.decode('ascii'))
    except UnicodeError as e:raise ValueError('유효하지 않은 LUT예요.') from e

def read_profile(data,ident):
    return _verify(_folder(data),ident)

def _new(catalog,key,name,category,size):
    if len(catalog)>=MAX_ITEMS:raise ValueError('LUT 라이브러리에는 500개까지 등록할 수 있어요.')
    row={'id':key,'name':_unique(catalog,name,allow_suffix=True),'category':category,'size':size,'legacy':False}
    catalog[key]=row
    return row

def upload(data,request):
    if not isinstance(request,dict) or not isinstance(request.get('cube'),str):
        raise ValueError('유효하지 않은 LUT예요.')
    text=request['cube']
    if len(text.encode('utf-8'))>MAX_CUBE:raise ValueError('LUT 파일은 1.5 MB 이하여야 해요.')
    size,rows=parse_cube(text)
    # Preserve the exact canonical formatting and IDs already used by clips/presets.
    safe=('LUT_3D_SIZE '+str(size)+'\n'+'\n'.join(' '.join(f'{v:.8f}' for v in row) for row in rows)+'\n').encode('ascii')
    if len(safe)>MAX_CUBE:raise ValueError('LUT 파일은 1.5 MB 이하여야 해요.')
    key=hashlib.sha256(safe).hexdigest()
    name=_label(request.get('name'),80,'LUT '+key[:12])
    category=_label(request.get('category'),40)
    with LOCK:
        folder=_folder(data,create=True);p=folder/(key+'.cube')
        catalog=_catalog(folder);old=catalog.get(key)
        if p.is_symlink():raise ValueError('유효하지 않은 LUT예요.')
        if old and not old['legacy']:
            # Restoring a missing blob from the same truthful upload is safe.
            if p.exists():_verify(folder,key)
            else:_write(p,safe)
            return {'item':_public(folder,old),'duplicate':True}
        if old:
            old['name']=_unique(catalog,name,key,allow_suffix=True);old['category']=category
            old['legacy']=False;row=old
        else:row=_new(catalog,key,name,category,size)
        if p.exists():_verify(folder,key)
        else:_write(p,safe)
        _save(folder,catalog)
        return {'item':_public(folder,row),'duplicate':bool(old)}

def handle(data,d):
    if not isinstance(d,dict) or not isinstance(d.get('action'),str):
        raise ValueError('LUT 라이브러리 요청이 올바르지 않아요.')
    action=d['action']
    if action=='upload':return upload(data,d)
    if action not in {'remember','rename','remove','resolve'}:raise ValueError('LUT 라이브러리 요청이 올바르지 않아요.')
    key=_id(d.get('id'))
    with LOCK:
        folder=_folder(data);cat=_catalog(folder);row=cat.get(key)
        if action=='remember':
            size,_=_verify(folder,key)
            name=_label(d.get('name'),80,'LUT '+key[:12])
            category=_label(d.get('category'),40)
            if row and not row['legacy']:return {'item':_public(folder,row),'duplicate':True}
            if row:
                row.update(name=_unique(cat,name,key,allow_suffix=True),category=category,legacy=False)
            else:row=_new(cat,key,name,category,size)
            _save(folder,cat)
            return {'item':_public(folder,row),'duplicate':False}
        if row is None:raise ValueError('LUT가 라이브러리에 없어요.')
        if action=='resolve':
            _verify(folder,key)
            return {'item':_public(folder,row)}
        if action=='rename':
            name=_label(d.get('name'),80)
            if not name:raise ValueError('LUT 이름을 입력하세요.')
            row.update(name=_unique(cat,name,key),category=_label(d.get('category'),40),legacy=False)
            _save(folder,cat)
            return {'item':_public(folder,row)}
        # Catalog-only removal: never touch immutable LUT files or project references.
        del cat[key];_save(folder,cat)
        return {'removed':key}

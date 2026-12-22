"""Read-only projection of a bounded linked sequence into a native render copy.

The returned timeline is a snapshot, not an editable nested Cut Studio file.
No project or media is written by this adapter.
"""
from hashlib import sha256
import json
import re

import nested_sequences

INPUT = '중첩 시퀀스 미리보기의 설정이 올바르지 않아요.'
MEDIA = '중첩 시퀀스 미리보기는 프로젝트에 등록한 정지 PNG만 지원해요. 동영상·오디오는 생략하지 않고 거부합니다.'
END = '중첩 시퀀스 미리보기의 마지막 구간에는 정지 이미지가 있어야 해요.'
MAX_ASSETS = 32
MAX_HEADER = 128 * 1024
_ID = re.compile(r'[A-Za-z0-9_-]{1,64}')
_SIZES = frozenset(((1280,720),(720,1280),(720,720),(1920,1080),(1080,1920),(1080,1080)))


def static_png(path):
    if path.suffix.lower()!='.png':
        return False
    try:
        with path.open('rb') as f:
            if f.read(8)!=b'\x89PNG\r\n\x1a\n':
                return False
            first=True
            while f.tell()<MAX_HEADER:
                header=f.read(8)
                if len(header)!=8:return False
                size=int.from_bytes(header[:4],'big')
                kind=header[4:]
                if first and (kind!=b'IHDR' or size!=13):return False
                first=False
                if kind in (b'acTL',b'fcTL',b'fdAT',b'IEND'):return False
                if kind==b'IDAT':return size>0
                if size>MAX_HEADER or f.tell()+size+4>MAX_HEADER:return False
                f.seek(size+4,1)
    except OSError:
        return False
    return False


def read_request(blob):
    if type(blob) is not bytes or not 1<=len(blob)<=nested_sequences.MAX_BYTES:
        raise ValueError(INPUT)
    def pairs(items):
        out={}
        for k,v in items:
            if k in out:raise ValueError(INPUT)
            out[k]=v
        return out
    def invalid(_):
        raise ValueError(INPUT)
    try:
        return json.loads(blob.decode(),object_pairs_hook=pairs,parse_constant=invalid)
    except (UnicodeError,ValueError,RecursionError) as e:
        raise ValueError(INPUT) from e


def _validate_recipe(request, read_asset):
    if type(request) is not dict or set(request)!={'graph','assetIds','width','height'}:
        raise ValueError(INPUT)
    w,h=request['width'],request['height']
    ids=request['assetIds'];g=request['graph']
    if (type(w) is not int or type(h) is not int or (w,h) not in _SIZES
        or type(ids) is not list or not 1<=len(ids)<=MAX_ASSETS
        or any(type(x) is not str or not _ID.fullmatch(x) for x in ids)
        or len(set(ids))!=len(ids)
        or type(g) is not dict or type(g.get('fps')) is not int or g['fps'] not in nested_sequences.FPS):
        raise ValueError(INPUT)
    for ident in ids:
        # Only app-owned media selected by ID. No caller-supplied path or
        # codec/capability claims are accepted from the nested document.
        try:
            asset,path=read_asset(ident)
        except (OSError,ValueError) as e:
            raise ValueError(MEDIA) from e
        if asset.get('type')!='image' or asset.get('hasAudio') is not False or not static_png(path):
            raise ValueError(MEDIA)
    fps=g['fps']
    return nested_sequences.parse(g,{ident:nested_sequences.MAX_SECONDS*fps for ident in ids})


def project(request, read_asset):
    graph=_validate_recipe(request,read_asset)
    fps=graph.fps;w,h=request['width'],request['height']
    leaves=nested_sequences.resolve(graph)
    if not leaves or leaves[-1].start_frame+leaves[-1].length_frames!=graph.nodes[graph.root_id].duration:
        # The existing native renderer ends at its last clip, and cannot
        # represent a prescribed blank tail without synthetic media.
        raise ValueError(END)
    revision=graph.revision
    key=sha256(f'{w}:{h}:{revision}'.encode()).hexdigest()[:24]
    generated=[]
    for leaf in leaves:
        instance=sha256(json.dumps(leaf.instance_path,separators=(',',':')).encode()).hexdigest()[:24]
        generated.append({'id':'nc-'+instance,'trackId':'nested-visual','kind':'image','assetId':leaf.asset_id,
                          'start':leaf.start_frame/fps,'duration':leaf.length_frames/fps})
    if len({c['id'] for c in generated})!=len(generated):raise ValueError(INPUT)
    # sourceFrame represents a timing window of a still. The only image is
    # invariant across that window; native still sourceIn is always zero.
    snapshot={'version':1,'id':'nested-preview-'+key,'name':'중첩 미리보기 '+key[:8],
              'width':w,'height':h,'fps':fps,'tracks':[{'id':'nested-visual','name':'Nested preview','type':'visual','locked':True}],
              'clips':generated,'assets':[{'id':item} for item in sorted({f.asset_id for f in leaves})]}
    return snapshot,revision


def edit_recipe(request,read_asset):
    # Optimistic guard on the submitted document, not a server-side lock.
    # The separate editor owns its working copy and serializes writes.
    if type(request) is not dict or set(request)!={'recipe','expectedRevision','node','assetIds'}:
        raise ValueError(INPUT)
    recipe=request['recipe']
    graph=_validate_recipe(recipe,read_asset)
    if request['expectedRevision']!=graph.revision:
        raise ValueError(nested_sequences.STALE)
    node=request['node']
    if type(node) is not dict or type(node.get('id')) is not str or node['id'] not in graph.nodes:
        raise ValueError(INPUT)
    document=graph.document()
    document['nodes']=[node if n['id']==node['id'] else n for n in document['nodes']]
    candidate={**recipe,'graph':document,'assetIds':request['assetIds']}
    edited=_validate_recipe(candidate,read_asset)
    candidate['graph']=edited.document()
    snapshot,revision=project(candidate,read_asset)
    return candidate,snapshot,revision

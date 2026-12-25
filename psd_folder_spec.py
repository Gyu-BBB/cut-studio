"""Data-only origin geometry and one-level PSD folder membership on raster tracks."""
import re

BAD='Invalid PSD folder or original raster rectangle.'
KEY=re.compile(r'[A-Za-z0-9_-]{1,64}')


def name_ok(name):
    return (type(name) is str and bool(name) and name.strip()==name and all(c.isprintable() for c in name)
            and len(name.encode('utf-16-be'))<=160)


def normalize(value,w,h):
    if type(value) is not dict or value.keys() not in ({'bounds','folder'},{'bounds','folderPath'},{'bounds','ordinaryExact'},{'bounds','positionedMaskDefault'}):
        raise ValueError(BAD)
    b=value['bounds'];f=value.get('folder')
    if type(b) is not list or len(b)!=4 or any(type(v) is not int for v in b):
        raise ValueError(BAD)
    x,y,sw,sh=b
    if x<0 or y<0 or sw<1 or sh<1 or x+sw>w or y+sh>h:
        raise ValueError(BAD)
    if 'positionedMaskDefault' in value:
        d=value['positionedMaskDefault']
        if type(d) is not int or d not in (0,255) or b==[0,0,w,h]:raise ValueError(BAD)
        return {'bounds':b.copy(),'positionedMaskDefault':d}
    if 'ordinaryExact' in value:
        if value['ordinaryExact'] is not True:raise ValueError(BAD)
        return {'bounds':b.copy(),'ordinaryExact':True}
    if 'folderPath' in value:
        path=value['folderPath']
        if type(path) is not list or len(path)>2:raise ValueError(BAD)
        checked=[]
        for node in path:
            if (type(node) is not dict or node.keys()!={'id','name','closed'} or type(node['id']) is not str
                or not KEY.fullmatch(node['id']) or not name_ok(node['name']) or type(node['closed']) is not bool
                or any(old['id']==node['id'] for old in checked)):
                raise ValueError(BAD)
            checked.append(node.copy())
        return {'bounds':b.copy(),'folderPath':checked}
    if f is not None and (type(f) is not dict or f.keys()!={'id','name','closed'} or type(f['id']) is not str
            or not KEY.fullmatch(f['id']) or not name_ok(f['name']) or type(f['closed']) is not bool):
        raise ValueError(BAD)
    return {'bounds':b.copy(),'folder':f.copy() if f else None}


def validate_nested_tracks(tracks):
    # Same folder ID is the same named node under the same parent. A group
    # may not disappear and then reopen later in the paint order.
    positioned=[t for t in tracks if 'positionedMaskDefault' in t.get('psdRaster',{})]
    if positioned and (len(positioned)!=1 or sum('psdRaster' in t for t in tracks)!=1):raise ValueError(BAD)
    ordinary=any(t.get('psdRaster',{}).get('ordinaryExact') is True for t in tracks)
    if ordinary and any('psdRaster' in t and t['psdRaster'].get('ordinaryExact') is not True for t in tracks):
        raise ValueError(BAD)
    nodes={};closed=set();current=[];nested=False
    for track in tracks:
        psd=track.get('psdRaster')
        if not psd or 'folderPath' not in psd:
            path=[]
        else:
            nested=True
            path=psd['folderPath']
        ids=[n['id'] for n in path]
        common=0
        while common<min(len(ids),len(current)) and ids[common]==current[common]:common+=1
        closed.update(current[common:])
        for i,n in enumerate(path):
            ident=n['id'];value=(tuple(ids[:i]),n['name'],n['closed'])
            if ident in closed or ident in nodes and nodes[ident]!=value:raise ValueError(BAD)
            nodes[ident]=value
        current=ids
    if nested and (len(nodes)>4 or any('psdRaster' in t and 'folderPath' not in t['psdRaster'] for t in tracks)):
        raise ValueError(BAD)

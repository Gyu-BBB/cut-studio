"""Data-only origin geometry and one-level PSD folder membership on raster tracks."""
import re

BAD='Invalid PSD folder or original raster rectangle.'
KEY=re.compile(r'[A-Za-z0-9_-]{1,64}')


def name_ok(name):
    return (type(name) is str and bool(name) and name.strip()==name and all(c.isprintable() for c in name)
            and len(name.encode('utf-16-be'))<=160)


def normalize(value,w,h):
    if type(value) is not dict or value.keys()!={'bounds','folder'}:
        raise ValueError(BAD)
    b=value['bounds'];f=value['folder']
    if type(b) is not list or len(b)!=4 or any(type(v) is not int for v in b):
        raise ValueError(BAD)
    x,y,sw,sh=b
    if x<0 or y<0 or sw<1 or sh<1 or x+sw>w or y+sh>h:
        raise ValueError(BAD)
    if f is not None and (type(f) is not dict or f.keys()!={'id','name','closed'} or type(f['id']) is not str
            or not KEY.fullmatch(f['id']) or not name_ok(f['name']) or type(f['closed']) is not bool):
        raise ValueError(BAD)
    return {'bounds':b.copy(),'folder':f.copy() if f else None}

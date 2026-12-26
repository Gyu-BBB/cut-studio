"""Held strict MOT9 syntax only, no normalized labels or quantitative scoring.

Official author card describes frame,track_id,x,y,w,h,conf,class,visibility
and conf=1 valid boxes. Coordinate origin, class and visibility conventions
still need independently pinned authoritative evidence before adaptation to
normalized Row records. No source I/O or tracker access in this module.
"""
from dataclasses import dataclass
from decimal import Decimal
import re

def need(ok):
    if not ok:raise ValueError('GORILLA_MOT9_REFUSED')

@dataclass(frozen=True)
class MOT9:
    frame:int
    track_id:int
    x:Decimal
    y:Decimal
    w:Decimal
    h:Decimal
    conf:Decimal
    class_id:Decimal
    visibility:Decimal

def integer(s):
    need(re.fullmatch(r'-?(?:0|[1-9][0-9]{0,8})',s))
    return int(s)

def decimal(s):
    need(re.fullmatch(r'-?(?:0|[1-9][0-9]{0,8})(?:\.[0-9]{1,12})?',s))
    d=Decimal(s);need(d.is_finite() and abs(d)<=1000000)
    return d

def parse_mot9(raw,length):
    need(type(raw) is bytes and 0<len(raw)<=4*1024**2 and type(length) is int and 1<=length<=10000)
    try:text=raw.decode('ascii')
    except UnicodeError:raise ValueError('GORILLA_MOT9_REFUSED') from None
    lines=text.splitlines();need(0<len(lines)<=100000)
    out=[];seen=set()
    for line in lines:
        fields=line.split(',');need(len(fields)==9)
        fields=[x.strip(' \t') for x in fields]
        frame,track=map(integer,fields[:2]);need(1<=frame<=length and (frame,track) not in seen)
        values=list(map(decimal,fields[2:]));need(values[4] in (0,1))
        if values[4]==1:need(track>0 and values[2]>0 and values[3]>0)
        seen.add((frame,track));out.append(MOT9(frame,track,*values))
    return tuple(out)

def parse_seqinfo(raw,expected_name,expected_length):
    """Standard exact named Sequence fields, hold on a different layout."""
    need(type(raw) is bytes and 0<len(raw)<=4096)
    try:lines=raw.decode('ascii').splitlines()
    except UnicodeError:raise ValueError('GORILLA_MOT9_REFUSED') from None
    lines=[x.strip(' \t') for x in lines if x.strip(' \t')]
    need(lines and lines[0]=='[Sequence]')
    values={}
    for line in lines[1:]:
        key,sep,value=line.partition('=');need(sep=='=' and key not in values)
        values[key]=value
    need(set(values)=={'name','imDir','frameRate','seqLength','imWidth','imHeight','imExt'}
         and values['name']==expected_name and values['imDir']=='img1' and values['imExt']=='.jpg')
    rate,length,w,h=(integer(values[k]) for k in ('frameRate','seqLength','imWidth','imHeight'))
    need(rate==25 and length==expected_length and 47<=length<=10000 and 1<=w<=10000 and 1<=h<=10000)
    return {'fps':rate,'length':length,'width':w,'height':h,'annotationSchemaVerified':False}

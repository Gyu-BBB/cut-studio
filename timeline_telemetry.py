"""Stores the results of the timeline speed measurement, as numbers only.

The browser measures and sends counts and times. Names, media and the project itself are never
part of a record. Everything stays in the data folder of this computer.
"""
from __future__ import annotations
import json
import time
from threading import Lock

FOLDER,FILE='telemetry','timeline-performance.json'
KINDS=('selection','zoom','drag')
KEEP=40
MAX_FILE=64*1024
INVALID='측정 결과 형식이 올바르지 않아요.'


def _whole(value,low,high):
    if type(value) is not int or not low<=value<=high:raise ValueError(INVALID)
    return value


def _number(value,high):
    if type(value) not in (int,float) or not 0<=value<=high:raise ValueError(INVALID)
    return round(float(value),1)


def clean_record(raw):
    """Copy the known numbers of one measurement and refuse everything else."""
    if type(raw) is not dict or set(raw)!={'clips','tracks','seconds','runs','kinds'} or type(raw['kinds']) is not dict or set(raw['kinds'])!=set(KINDS):
        raise ValueError(INVALID)
    kinds={}
    for kind in KINDS:
        row=raw['kinds'][kind]
        if type(row) is not dict or set(row)!={'count','p50','p95','max'}:raise ValueError(INVALID)
        count=_whole(row['count'],0,100000)
        if not count:
            if any(row[key] is not None for key in ('p50','p95','max')):raise ValueError(INVALID)
            kinds[kind]={'count':0,'p50':None,'p95':None,'max':None};continue
        p50,p95,top=(_number(row[key],60000) for key in ('p50','p95','max'))
        if not p50<=p95<=top:raise ValueError(INVALID)
        kinds[kind]={'count':count,'p50':p50,'p95':p95,'max':top}
    return {'clips':_whole(raw['clips'],0,180),'tracks':_whole(raw['tracks'],0,16),'seconds':_number(raw['seconds'],1800),
            'runs':_whole(raw['runs'],1,20),'kinds':kinds}


def read_records(path):
    try:
        if path.stat().st_size>MAX_FILE:return []
        rows=json.loads(path.read_text(encoding='utf-8'))['records']
    except (OSError,ValueError,KeyError,TypeError):return []
    out=[]
    for row in rows if type(rows) is list else []:
        try:out.append({'at':_whole(row['at'],0,1<<40),**clean_record({key:value for key,value in row.items() if key!='at'})})
        except (ValueError,KeyError,TypeError,AttributeError):continue
    return out[-KEEP:]


class Telemetry:
    def __init__(self,app):
        self.app=app;self.lock=Lock()

    @property
    def path(self):return self.app.DATA/FOLDER/FILE

    def read(self,_request):
        return {'records':read_records(self.path)}

    def add(self,request):
        record=clean_record(request.json(4096))
        with self.lock:
            records=[*read_records(self.path),{'at':int(time.time()),**record}][-KEEP:]
            self.app.write_json(self.path,{'records':records})
        return {'ok':True}


def register(registry):
    telemetry=Telemetry(registry.app)
    registry.get('timeline-performance',telemetry.read)
    registry.post('timeline-performance',telemetry.add)

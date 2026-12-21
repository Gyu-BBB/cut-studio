"""Synthetic PSD import report fixtures; no account or Photoshop needed."""
import struct
import tempfile
from pathlib import Path

import psd_io
import psd_layers
import psd_report


def fixture(*,complex_layers=False,color_mode=3,depth=8,profile=False,outside=False):
    size=lambda b: struct.pack('>I',len(b))+b
    records=[];pixels=[]
    for idx,name in enumerate(('스타일', 'Text structure') if complex_layers else ('Red pixel', 'Green pixel')):
        name8=name.encode('mac_roman','replace')
        name16=name.encode('utf-16-be')
        extra=size(b'')+size(b'')+bytes([len(name8)])+name8+bytes((-(1+len(name8)))%4)
        extra+=b'8BIMluni'+size(struct.pack('>I',len(name16)//2)+name16)
        if complex_layers:extra+=b'8BIM'+(b'lfx2' if idx==0 else b'TySh')+size(bytes(4))
        b=bytes([255,0,0,255]) if idx==0 else bytes([0,0,0,128])
        channels=[bytes(2)+bytes([c])*16 for c in b]
        records.append(struct.pack('>iiiiH',0,-1 if outside and idx==0 else 0,4,3 if outside and idx==0 else 4,4)
                       +b''.join(struct.pack('>hI',k,len(p)) for k,p in zip((0,1,2,-1), channels))
                       +b'8BIM'+(b'mul ' if complex_layers and idx==0 else b'norm')
                       +bytes([255,1 if complex_layers and idx==1 else 0,0,0])+size(extra))
        pixels.extend(channels)
    layer=struct.pack('>h',len(records))+b''.join(records+pixels)
    layer+=bytes(len(layer)%2)
    embedded=psd_io.encode_rgb_psd(4,4,bytes([19,23,27,255])*16)
    h=psd_io.HEADER.pack(b'8BPS',1,bytes(6),3,4,4,depth,color_mode)
    res=b'8BIM'+struct.pack('>H',1039)+bytes(2)+size(b'fake') if profile else b''
    return h+size(b'')+size(res)+size(size(layer)+size(b''))+embedded[psd_io.HEADER.size+12:]


class Response:
    def __init__(self,path,data,headers=None):
        self.path=path;self.bytes=data;self.headers=headers or {}
    def data(self,n):return self.bytes
    def payload(self,status,body):return status,body


def run():
    audit=psd_report.inspect(fixture(complex_layers=True,color_mode=4,depth=16,profile=True),16)
    assert audit['mode']=='CMYK' and audit['depth']==16 and audit['layerCount']==2
    names={(d['code'],d.get('name')) for d in audit['issues']}
    assert names.issuperset({('color_mode',None),('depth',None),('icc',None),('layer_style','스타일'),
        ('blend_mode','스타일'),('text','Text structure'),('clipping','Text structure')})
    assert psd_report.blocked(audit)
    wrote=[]
    def store(p,*args):
        wrote.append(p.read_bytes());return {'type':'image'}
    r=Response('/api/psd/layers',fixture(complex_layers=True))
    assert psd_layers.dispatch(r,store)[0]==422 and not wrote
    r=Response('/api/psd/import',fixture(complex_layers=True))
    assert psd_io.dispatch(r,store,'/opt/homebrew/bin/ffmpeg')[0]==409 and not wrote
    r.headers['X-PSD-Confirm-Loss']='1'
    assert psd_io.dispatch(r,store,'/opt/homebrew/bin/ffmpeg')[0]==201 and len(wrote)==1
    r=Response('/api/psd/layers',fixture(profile=True,outside=True))
    result=psd_layers.dispatch(r,store)
    assert result[0]==409 and len(wrote)==1
    assert {d['code'] for d in result[1]['report']['issues']}=={'icc','off_canvas'}
    r.headers['X-PSD-Confirm-Loss']='1'
    assert psd_layers.dispatch(r,store)[0]==201 and len(wrote)==3
    r=Response('/api/psd/import',b'not a psd')
    assert psd_io.dispatch(r,store,'/opt/homebrew/bin/ffmpeg')[0]==422 and len(wrote)==3
    print('PASS: PSD multi-issue reports, CMYK/16-bit, notices, no write before consent, confirmed import, malformed file')


if __name__=='__main__':
    run()

from __future__ import annotations
import argparse, struct, subprocess, tempfile, zlib
from pathlib import Path
from psd_io import encode_rgb_psd
from psd_layers import rasterize, decode_channel, HEADER


def size(data):
    return struct.pack('>I',len(data))+data


def channel(raw,w,h,kind):
    if kind==0:return b'\0\0'+raw
    if kind==1:
        rows=[bytes((w-1,))+raw[y*w:(y+1)*w] for y in range(h)]
        return b'\0\1'+struct.pack('>'+('H'*len(rows)),*(len(r) for r in rows))+b''.join(rows)
    if kind==2:return b'\0\2'+zlib.compress(raw)
    enc=bytearray(raw)
    for y in range(h):
        for x in range(w-1,0,-1):
            i=y*w+x;enc[i]=(enc[i]-enc[i-1])%256
    return b'\0\3'+zlib.compress(enc)


def fixture(*,unsupported=False, mask=False):
    recs=[]; pixels=[]
    for top,left,w,h,name,rgb,alp,opacity,flags,mode in [
      (2,3,6,5,'초록 위',(0,255,0),160,128,0,1),
      (-1,5,4,4,'Hidden blue',(0,0,255),97,255,2,2),
      (0,-2,8,7,'Red base',(255,0,0),255,255,0,0)]:
        chans=[]
        for k,q in zip((0,1,2,-1),(*rgb,alp)):
            raw=bytes((q,))*(w*h)
            payload=channel(raw,w,h,mode)
            chans.append(struct.pack('>hI',k,len(payload)))
            pixels.append(payload)
        record=struct.pack('>iiiiH',top,left,top+h,left+w,len(chans))
        combo=b'8BIM'+(b'mul ' if unsupported else b'norm')+bytes((opacity,0,flags,0))
        uni=struct.pack('>I',len(name))+name.encode('utf-16-be')
        display=name.encode('mac_roman','replace')
        extra=(size(b'MASK' if mask else b'')+size(b'')+bytes((len(display),))+display+
             bytes((-(len(display)+1))%4)+b'8BIMluni'+size(uni))
        recs.append(record+b''.join(chans)+combo+size(extra))
    data=struct.pack('>h',len(recs))+b''.join(recs+pixels)
    data+=bytes(len(data)%2)
    merged=encode_rgb_psd(16,12,bytes((19,23,27,255))*(16*12))
    return merged[:HEADER.size+8]+size(size(data)+size(b''))+merged[HEADER.size+12:]


def test():
    with tempfile.TemporaryDirectory(prefix='qa-psd-layers-') as td:
        root=Path(td)
        raw=fixture()
        records=rasterize(raw,root,3)
        assert [(l['name'],l['visible']) for l in records]==[('Red base',True),('Hidden blue',False),('초록 위',True)]
        def rgba(path,x,y):
            obtained=subprocess.run(['/opt/homebrew/bin/ffmpeg','-v','error','-i',str(path),'-f','rawvideo','-pix_fmt','rgba','-'],capture_output=True,check=True).stdout
            return tuple(obtained[(y*16+x)*4:(y*16+x+1)*4])
        red,blue,green=(item['path'] for item in records)
        assert rgba(red,0,0)==(255,0,0,255)
        assert rgba(red,5,6)==(255,0,0,255)
        assert rgba(red,6,6)==(0,0,0,0)
        assert rgba(blue,5,0)==(0,0,255,97)
        assert rgba(green,3,2)==(0,255,0,80)
        assert rgba(green,2,2)==(0,0,0,0)
        for source,max_layers in [(raw,2),(raw[:200],3),(fixture(unsupported=True),3),(fixture(mask=True),3)]:
            try:rasterize(source,root,max_layers)
            except ValueError:pass
            else:raise AssertionError('unsupported layout accepted')
        a=bytes((5,6,4,0,255,9,90,0))
        assert bytes(decode_channel(channel(a,4,2,3),4,2))==a
        for invalid in (b'\0\2'+zlib.compress(bytes(1000)),b'\0\1\0\2\xff\x28'):
            try:decode_channel(invalid,1,1)
            except ValueError:pass
            else:raise AssertionError('invalid channel accepted')
    print('PASS: PSD raw, PackBits, ZIP and ZIP-prediction; Unicode/order/visibility/offset/transparency; malformed/unsupported limits')


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--fixture',type=Path)
    arg=p.parse_args()
    if arg.fixture:arg.fixture.write_bytes(fixture())
    else:test()

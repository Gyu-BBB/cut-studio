"""Independent test-only RGB8 PSB planar wire writer; no product decoder.

PSB RLE row tables use uint32, not the PSD test helper's uint16. The raw and
ZIP-difference streams have the same semantics but this encoder keeps exact
PSB framing explicit for all modes and fault injection.
"""
import struct
import zlib
from qa.positioned_psd_wire import literal

RAW=((0,0,0,0),0)
PROFILES=(((1,1,1,1),1),((2,2,2,2),2),((0,1,2,3),3))
CASES=('leafRawTrailing','leafRleNarrow','leafRleWide','leafRleTable','leafRleShort',
       'leafZipShort','leafZipLong','leafZipTrailing','leafZipConcat','leafZipTruncated',
       'leafUnknown','mergedRleNarrow','mergedRleTable','mergedZipTrailing','mergedPredictCarry','groupCompressed')


def stream(data,w,h,code,problem=None):
    assert w>0 and h>0 and len(data)==w*h
    rows=[data[i:i+w] for i in range(0,len(data),w)]
    prefix=struct.pack('>H',code)
    if problem=='Unknown':return b'\0\4'+data
    if code==0:
        assert problem in (None,'RawTrailing')
        return prefix+data+(b'\0' if problem else b'')
    if code==1:
        assert problem in (None,'RleNarrow','RleWide','RleTable','RleShort')
        packets=[literal(r[:-1] if i==0 and problem=='RleShort' else r) for i,r in enumerate(rows)]
        sizes=list(map(len,packets))
        if problem=='RleTable':sizes[0]+=1
        if problem=='RleWide':sizes[0]=2**31+sizes[0]
        return prefix+struct.pack('>'+str(h)+('H' if problem=='RleNarrow' else 'I'),*sizes)+b''.join(packets)
    if code==3:
        assert problem in (None,'PredictCarry')
        if problem=='PredictCarry':rows=[data]
        data=b''.join(r[:1]+bytes((b-a)&255 for a,b in zip(r[:-1],r[1:],strict=True)) for r in rows)
    else:
        assert code==2 and problem in (None,'ZipShort','ZipLong','ZipTrailing','ZipConcat','ZipTruncated')
        if problem=='ZipShort':data=data[:-1]
        if problem=='ZipLong':data+=b'\0'
    packed=zlib.compress(data)
    if problem=='ZipTrailing':packed+=b'\0'
    if problem=='ZipConcat':packed+=zlib.compress(b'')
    if problem=='ZipTruncated':packed=packed[:-1]
    return prefix+packed


def leaf_streams(raw,w,h,codes,invalid=None):
    assert len(raw)==4*w*h and len(codes)==4
    problem=invalid[4:] if invalid in CASES and invalid.startswith('leaf') else None
    if problem:
        code=0 if problem.startswith('Raw') or problem=='Unknown' else 1 if problem.startswith('Rle') else 2
        codes=(*codes[:3],code)
    return [stream(raw[k::4],w,h,codes[k],problem if k==3 else None) for k in range(4)]


def merged_stream(data,w,h,code,invalid=None):
    assert len(data)==3*w*h
    problem=invalid[6:] if invalid in CASES and invalid.startswith('merged') else None
    if problem:code=1 if problem.startswith('Rle') else 3 if problem=='PredictCarry' else 2
    return stream(data,w,3*h,code,problem)

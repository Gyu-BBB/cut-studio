"""Independent RGB8 positioned-mask PSD wire authoring for synthetic tests.

No product decoder is used. The PackBits encoder uses literal packets and
prediction is byte-difference encoding with an independent reset each row.
"""
import struct
import zlib

RAW=((0,0,0,0,0),0)
PROFILES=(((1,1,1,1,1),1),((2,2,2,2,2),2),((0,1,2,3,3),3))
COMPRESSED_CASES=('maskRawTrailing','maskRleTable','maskRleShort','maskZipShort',
    'maskZipLong','maskZipTrailing','maskZipConcat','maskZipTruncated','maskUnknown',
    'mergedRleTable','mergedZipTrailing','mergedPredictCarry')


def literal(row):
    return b''.join(bytes((len(row[i:i+128])-1,))+row[i:i+128] for i in range(0,len(row),128))


def stream(data,w,h,code,invalid=None):
    assert len(data)==w*h and w>0 and h>0
    rows=[data[i:i+w] for i in range(0,len(data),w)]
    prefix=struct.pack('>H',code)
    if invalid=='Unknown':
        return b'\x00\x04'+data
    if code==0:
        assert invalid in (None,'RawTrailing')
        return prefix+data+(b'\x00' if invalid else b'')
    if code==1:
        assert invalid in (None,'RleTable','RleShort')
        packets=[literal(row[:-1] if i==0 and invalid=='RleShort' else row) for i,row in enumerate(rows)]
        lengths=[len(row) for row in packets]
        if invalid=='RleTable':lengths[0]+=1
        return prefix+struct.pack('>'+str(h)+'H',*lengths)+b''.join(packets)
    assert code in (2,3)
    if code==3:
        if invalid=='PredictCarry':
            # A deliberately wrong predictor, never reset at row/plane boundaries.
            raw=data[:1]+bytes((b-a)&255 for a,b in zip(data[:-1],data[1:],strict=True))
        else:
            assert invalid is None
            raw=b''.join(row[:1]+bytes((b-a)&255 for a,b in zip(row[:-1],row[1:],strict=True)) for row in rows)
    else:
        assert invalid in (None,'ZipShort','ZipLong','ZipTrailing','ZipConcat','ZipTruncated')
        raw=data[:-1] if invalid=='ZipShort' else data+b'\x00' if invalid=='ZipLong' else data
    packed=zlib.compress(raw)
    if invalid=='ZipTrailing':packed+=b'\x00'
    if invalid=='ZipConcat':packed+=zlib.compress(b'')
    if invalid=='ZipTruncated':packed=packed[:-1]
    return prefix+packed


def channels(base,mask,rgb,w,h,sw,sh,compression=RAW,invalid=None):
    assert len(base)==4*w*h and len(mask)==sw*sh and len(rgb)==3*w*h
    codes,merged_code=compression
    assert len(codes)==5
    mask_invalid=invalid[4:] if invalid and invalid.startswith('mask') and invalid in COMPRESSED_CASES else None
    merged_invalid=invalid[6:] if invalid and invalid.startswith('merged') and invalid in COMPRESSED_CASES else None
    if mask_invalid:
        # All intentionally malformed streams have a valid original code
        # corresponding to the intended compression corruption. The rest
        # of the file, including the declared channel length, remains valid.
        code=0 if mask_invalid.startswith('Raw') or mask_invalid=='Unknown' else 1 if mask_invalid.startswith('Rle') else 2
        codes=(*codes[:4],code)
    if merged_invalid:
        merged_code=1 if merged_invalid.startswith('Rle') else 3 if merged_invalid=='PredictCarry' else 2
    planes=[stream(base[k::4],w,h,codes[k]) for k in range(4)]
    planes.append(stream(mask,sw,sh,codes[4],mask_invalid))
    return planes,stream(rgb,w,3*h,merged_code,merged_invalid)

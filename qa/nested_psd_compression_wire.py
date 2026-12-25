"""Independent compact nested-PSD compressed wire construction.

Uses the already authored test-only RGB8 stream encoder, not any product
decoder. Folder marker planes are kept exactly empty RAW except for a
deliberate invalid marker test.
"""
from qa.positioned_psd_wire import stream

RAW=((0,0,0,0),0)
PROFILES=(((1,1,1,1),1),((2,2,2,2),2),((0,1,2,3),3))
COMPRESSED_CASES=('leafRawTrailing','leafRleTable','leafRleShort','leafZipShort',
    'leafZipLong','leafZipTrailing','leafZipConcat','leafZipTruncated','leafUnknown',
    'mergedRleTable','mergedZipTrailing','mergedPredictCarry','groupCompressed')


def leaf_streams(raw,w,h,codes,*,invalid=None):
    assert len(raw)==w*h*4 and len(codes)==4
    # The malformed stream is confined to the alpha channel of one cropped
    # leaf. Other channels, record framing and composite remain intact.
    problem=invalid[4:] if invalid in COMPRESSED_CASES and invalid.startswith('leaf') else None
    if problem:
        code=0 if problem.startswith('Raw') or problem=='Unknown' else 1 if problem.startswith('Rle') else 2
        codes=(*codes[:3],code)
    return [stream(raw[k::4],w,h,codes[k],problem if k==3 else None) for k in range(4)]


def merged_stream(rgb,w,h,code,*,invalid=None):
    assert len(rgb)==3*w*h
    problem=invalid[6:] if invalid in COMPRESSED_CASES and invalid.startswith('merged') else None
    if problem:code=1 if problem.startswith('Rle') else 3 if problem=='PredictCarry' else 2
    return stream(rgb,w,3*h,code,problem)

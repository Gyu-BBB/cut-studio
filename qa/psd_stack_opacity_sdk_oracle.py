"""Independent fixed synthetic opacity-stack oracle, no SDK import/entrypoint."""
from fractions import Fraction
import io

W,H=9,7
CASES=((255,0),(255,128),(255,1,254),(255,0,255,127,83),(255,1,254,73,0,255,129,83))

def need(ok):
    if not ok:raise RuntimeError('external opacity stack proof refused')

def layers_for(ops):
    return [('Upper '+str(k) if k!=1 else '한글 opacity',
             bytes(v for i in range(W*H) for v in ((0,0,0,0) if k and (i+k)%3==0 else
                   ((25+19*k+i)%256,(200-17*k+2*i)%256,(4+31*k+3*i)%256,255))),op)
            for k,op in enumerate(ops)]

def oracle(layers):
    # Reverse visibility-weight sum, no product forward recurrence and no
    # intermediate quantization. All arithmetic exactly rational.
    result=bytearray()
    for i in range(W*H):
        residual=Fraction(1);acc=[Fraction(0)]*3
        for _,raw,op in reversed(layers):
            eff=Fraction(op*raw[4*i+3],65025);weight=residual*eff;residual*=1-eff
            for k in range(3):acc[k]+=weight*raw[4*i+k]
        need(residual==0);result.extend([round(x) for x in acc]+[255])
    return bytes(result)

def compare(expected,actual):
    need(type(expected) is bytes and type(actual) is bytes and len(expected)==len(actual)==W*H*4)
    need(expected[3::4]==actual[3::4]==bytes((255,))*(W*H))
    diffs=[abs(a-b) for i,(a,b) in enumerate(zip(expected,actual,strict=True)) if i%4!=3]
    count=sum(d!=0 for d in diffs)
    return {'rgbSamples':len(diffs),'differentRGBSamples':count,'maxRGBByteDelta':max(diffs),'exact':count==0}

def verify(PSDImage,Resource,normal_blend,writer,legacy_writer,profile):
    observations=[]
    for ops in CASES:
        layers=layers_for(ops);expected=oracle(layers)
        data=writer(W,H,layers);need(type(data) is bytes and 0<len(data)<512*1024)
        doc=PSDImage.open(io.BytesIO(data));doc.max_alloc_bytes=2*1024**2
        need(doc.size==(W,H) and doc.version==1 and doc.channels==3 and doc.depth==8 and doc.image_resources.get_data(Resource.ICC_PROFILE)==profile)
        need(len(doc)==len(ops) and [layer.name for layer in doc]==[name for name,_,_ in layers])
        for layer,(name,raw,op) in zip(doc,layers,strict=True):
            need(layer.name==name and layer.kind=='pixel' and layer.bbox==(0,0,W,H) and layer.opacity==op and layer.visible and layer.blend_mode==normal_blend)
            for k in (0,1,2,-1):
                im=layer.topil(channel=k,apply_icc=False)
                need(im is not None and im.size==(W,H) and im.mode=='L' and im.tobytes()==raw[(3 if k==-1 else k)::4])
        cached=doc.topil(apply_icc=False)
        need(cached is not None and cached.size==(W,H) and cached.mode=='RGB' and cached.tobytes()==bytes(v for i,v in enumerate(expected) if i%4!=3))
        # Forced independent compositor can use different internal float or
        # quantization. Report every fixed case rather than relaxing exact
        # source planes or cached preview and never call a difference exact.
        forced=doc.composite(ignore_preview=True,apply_icc=False)
        need(forced is not None and forced.size==(W,H) and forced.mode in ('RGB','RGBA'))
        measurement=compare(expected,forced.convert('RGBA').tobytes())
        observations.append({'opacityBytes':list(ops),**measurement})
        # On each case's original source stack, all255 new output must be
        # byte-identical to unchanged old writer, not a tolerance comparison.
        need(writer(W,H,[(name,raw,255) for name,raw,_ in layers])==legacy_writer(W,H,[(name,raw) for name,raw,_ in layers]))
    need(len(observations)==5 and all(r['rgbSamples']==W*H*3 for r in observations))
    return {'opacityStackCases':len(observations),'maxLayers':8,'opacityBytesExact':True,'sourcePlanesExact':True,'cachedPreviewExact':True,
            'forcedExactCaseCount':sum(r['exact'] for r in observations),'forcedAllExact':all(r['exact'] for r in observations),
            'forcedMaxRGBByteDelta':max(r['maxRGBByteDelta'] for r in observations),'forcedDifferentRGBSamples':sum(r['differentRGBSamples'] for r in observations),
            'forcedCases':observations,'all255WriterBytesExactCases':5}

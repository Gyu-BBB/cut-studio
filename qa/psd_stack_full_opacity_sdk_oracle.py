"""Prospective independent psd-tools oracle, no entrypoint or SDK import.
Call only in a separately approved pinned SDK disposable isolation witness.
"""
import io
W,H=9,7

def need(v):
    if not v:raise RuntimeError('stack external SDK proof refused')

def layers_for(count,opaque_upper=False):
    result=[]
    for k in range(count):
        raw=bytes(v for i in range(W*H) for v in ((0,0,0,0) if k and not (opaque_upper and k==count-1) and (i+k)%4 else (11+23*k,50+17*k,(39+41*k)%256,255)))
        result.append(('Layer '+str(k) if k!=1 else '한글 layer',raw))
    return result

def verify_stack(PSDImage,Resource,normal_blend,writer,profile):
    # Independent oracle: choose topmost opaque source at each pixel.
    # The future guarded caller pins actual SDK identities and synthetic ICC.
    tested=[]
    for count,opaque in ((2,False),(3,False),(5,False),(8,False),(8,True)):
        layers=layers_for(count,opaque)
        expected=bytes(v for i in range(W*H) for v in next(raw[4*i:4*i+4] for _,raw in reversed(layers) if raw[4*i+3]))
        data=writer(W,H,layers);need(type(data) is bytes and 0<len(data)<512*1024)
        doc=PSDImage.open(io.BytesIO(data));doc.max_alloc_bytes=2*1024**2
        need(doc.size==(W,H) and doc.version==1 and doc.channels==3 and doc.depth==8 and doc.image_resources.get_data(Resource.ICC_PROFILE)==profile)
        need(len(doc)==count and [layer.name for layer in doc]==[name for name,_ in layers])
        for layer,(name,raw) in zip(doc,layers,strict=True):
            need(layer.name==name and layer.kind=='pixel' and layer.bbox==(0,0,W,H) and layer.opacity==255 and layer.visible and layer.blend_mode==normal_blend)
            for k in (0,1,2,-1):
                im=layer.topil(channel=k,apply_icc=False);need(im is not None and im.size==(W,H) and im.mode=='L' and im.tobytes()==raw[(3 if k==-1 else k)::4])
        im=doc.topil(apply_icc=False);need(im is not None and im.size==(W,H) and im.mode=='RGB' and im.tobytes()==bytes(v for i,v in enumerate(expected) if i%4!=3))
        # Force compositing, not cached merged preview.
        actual=doc.composite(ignore_preview=True,apply_icc=False);need(actual is not None and actual.size==(W,H) and actual.mode in ('RGB','RGBA') and actual.convert('RGBA').tobytes()==expected)
        tested.append((count,opaque))
    need(tested==[(2,False),(3,False),(5,False),(8,False),(8,True)])
    return {'flatStackCases':len(tested),'maxLayers':8,'sourcePlanesExact':True,'cachedPreviewExact':True,'forcedLayerRecomposeExact':True,'photoshopHostVerified':False,'qaCompleted':False}

"""Closed aggregate diagnostic of both immutable physical PSB record orders."""
import io
import psb_ordinary_sdk_oracle as top
import psb_ordinary_bottom_first_wire as bottom
W,H=bottom.W,bottom.H

def diagnostic_rows():
    rows=bottom.source(3)
    for i,r in enumerate(rows):
        rgba=r['rgba'];out=bytearray()
        for j in range(0,len(rgba),4):
            if i==0 or rgba[j+3]:out.extend(rgba[j:j+3]+b'\xff')
            else:out.extend(b'\0'*4)
        r['rgba']=bytes(out)
    return rows

def measure(PSDImage,Resource,normal,raw,rows,profile):
    """Return only closed aggregate outcomes, never raw data/names/errors."""
    result={'opened':False,'headerExact':False,'layerCount':None,'countExact':False,
            'forwardNamesExact':False,'reverseNamesExact':False,'sourcePlanesExact':False,
            'cachedRGBExact':False,'forced':None}
    try:doc=PSDImage.open(io.BytesIO(raw));doc.max_alloc_bytes=2*1024**2
    except Exception:return result
    result['opened']=True
    try:result['headerExact']=(doc.size==(W,H) and doc.version==2 and doc.channels==3 and doc.depth==8 and doc.image_resources.get_data(Resource.ICC_PROFILE)==profile)
    except Exception:pass
    try:
        layers=list(doc)
        result['layerCount']=len(layers);result['countExact']=len(layers)==len(rows)
        actual=[l.name for l in layers];expected=[r['name'] for r in rows]
        result['forwardNamesExact']=actual==expected
        result['reverseNamesExact']=actual==expected[::-1]
    except Exception:layers=[]
    try:
        # Use independent known names only to associate source planes, not
        # to change order or reinterpret the failed strict SDK assertion.
        byname={r['name']:r for r in rows}
        if len(layers)==len(rows) and len({l.name for l in layers})==len(rows) and {l.name for l in layers}==set(byname):
            exact=True
            for l in layers:
                r=byname[l.name];x,y,w,h=r['bounds']
                exact=exact and l.kind=='pixel' and l.bbox==(x,y,x+w,y+h) and l.opacity==r['opacity'] and l.visible and l.blend_mode==normal
                exact=exact and set(int(c.id) for c in l._record.channel_info)=={0,1,2,-1}
                for k in (0,1,2,-1):
                    im=l.topil(channel=k,apply_icc=False)
                    exact=exact and im is not None and im.size==(w,h) and im.mode=='L' and im.tobytes()==r['rgba'][(3 if k==-1 else k)::4]
            result['sourcePlanesExact']=bool(exact)
    except Exception:pass
    want=bottom.cached(rows)
    try:
        p=doc.topil(apply_icc=False)
        result['cachedRGBExact']=p is not None and p.size==(W,H) and p.mode=='RGB' and p.tobytes()==bytes(v for i,v in enumerate(want) if i%4!=3)
    except Exception:pass
    try:
        p=doc.composite(ignore_preview=True,apply_icc=False)
        if p is not None and p.size==(W,H) and p.mode in ('RGB','RGBA'):
            raw=p.convert('RGBA').tobytes()
            if len(raw)==len(want):
                ds=[abs(a-b) for i,(a,b) in enumerate(zip(raw,want,strict=True)) if i%4!=3]
                result['forced']={'opaqueAlphaExact':raw[3::4]==want[3::4],
                    'differentRGBSamples':sum(d!=0 for d in ds),'maxRGBByteDelta':max(ds),'rgbExact':not any(ds)}
    except Exception:pass
    return result

def diagnostic(PSDImage,Resource,normal,profile):
    rows=diagnostic_rows()
    # Same fixed source rows, exactly same cached combined RGB, explicit
    # alpha and RAW only: physical record/channel order is the only change.
    measurements={}
    for name,author in (('topDown',top.author),('bottomFirst',bottom.author)):
        raw=author(rows,'raw',False,profile)
        measurements[name]=measure(PSDImage,Resource,normal,raw,rows,profile)
    return measurements

def gate(observations):
    # Predeclared hypothesis. Neither an unexpected result nor inability to
    # inspect all fields authorizes an alternate order or further fixtures.
    if set(observations)!={'topDown','bottomFirst'}:return False
    for name,r in observations.items():
        if not all(r[k] is True for k in ('opened','headerExact','countExact','sourcePlanesExact','cachedRGBExact')) or r['layerCount']!=3 or r['forced'] is None:return False
        forced=r['forced']
        if (type(forced) is not dict or set(forced)!={'opaqueAlphaExact','differentRGBSamples','maxRGBByteDelta','rgbExact'}
                or forced['opaqueAlphaExact'] is not True or type(forced['differentRGBSamples']) is not int
                or not 0<=forced['differentRGBSamples']<=W*H*3 or type(forced['maxRGBByteDelta']) is not int
                or not 0<=forced['maxRGBByteDelta']<=255
                or forced['rgbExact'] is not (forced['differentRGBSamples']==0)
                or (forced['maxRGBByteDelta']==0)!=(forced['differentRGBSamples']==0)):return False
        if r['forwardNamesExact'] is not (name=='bottomFirst') or r['reverseNamesExact'] is not (name=='topDown'):return False
    return True

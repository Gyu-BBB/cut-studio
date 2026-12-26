"""Independent fixed PSB v2 author and SDK/native oracle. No SDK import."""
from fractions import Fraction
import io
import struct
import zlib

W,H=12,8
MODES={'raw':((0,0,0,0),0),'rle':((1,1,1,1),1),'zip':((2,2,2,2),2),
       'prediction':((3,3,3,3),3),'mixed':((0,1,2,3),3)}
CASES=tuple((n,m,b) for n in (3,5) for m in MODES for b in (False,True))
BAD=('wrongMerged','hidden','wideLength','narrowTable','zipTrailing','hiddenRGB','wrongOrder','negativeCount','untagged','wrongBaseOpacity')

def need(ok):
    if not ok: raise RuntimeError('external PSB oracle refused')

def source(n):
    rows=[]
    for i in range(n):
        x,y,w,h=(0,0,W,H) if i<2 else (i-1,1,W-i,H-2)
        raw=bytearray()
        for yy in range(h):
            for xx in range(w):
                a=255 if i==0 else (0 if (xx+yy+i)%4==0 else (255 if (xx+yy)%3==0 else 101+i*17))
                raw.extend(((17+i*19+xx)%256,(201-i*23+yy)%256,(71+i*5+xx+yy)%256,a) if a else (0,0,0,0))
        rows.append({'name':'한글 PSB' if i==1 else 'Layer '+str(i),'bounds':(x,y,w,h),'opacity':255 if i==0 else 128+i*19,'rgba':bytes(raw)})
    return rows

def expand(row):
    x,y,w,h=row['bounds'];raw=row['rgba'];plane=bytearray(W*H*4)
    for j in range(h):plane[4*((j+y)*W+x):4*((j+y)*W+x+w)]=raw[j*w*4:(j+1)*w*4]
    return bytes(plane)

def cached(rows):
    # Product's per-layer nearest integer contract, derived independently
    # with exact rational arithmetic rather than product integer formula.
    layers=[expand(r) for r in rows];out=bytearray()
    for p in range(W*H):
        a=list(layers[0][p*4:p*4+3])
        for r,l in zip(rows[1:],layers[1:],strict=True):
            f=Fraction(l[p*4+3]*r['opacity'],255**2)
            a=[round(Fraction(v)*(1-f)+Fraction(l[p*4+k])*f) for k,v in enumerate(a)]
        out.extend((*a,255))
    return bytes(out)

def sect(b):return struct.pack('>I',len(b))+b

def stream(data,w,code,bad=None):
    need(len(data)%w==0)
    rows=[data[i:i+w] for i in range(0,len(data),w)]
    if code==0:body=data
    elif code==1:
        # Literal PackBits, PSB uint32 row table independently authored.
        packets=[bytes((len(r)-1,))+r for r in rows]
        body=b''.join(struct.pack('>H' if bad=='narrowTable' else '>I',len(r)) for r in packets)+b''.join(packets)
    else:
        need(code in (2,3))
        encoded=data if code==2 else b''.join(r[:1]+bytes((b-a)%256 for a,b in zip(r[:-1],r[1:],strict=True)) for r in rows)
        body=zlib.compress(encoded)+(b'\0' if bad=='zipTrailing' else b'')
    return struct.pack('>H',code)+body

def author(rows,mode,rgb_base,profile,bad=None):
    codes,cmerge=MODES[mode];preview=cached(rows);records=[]
    for i,r in reversed(list(enumerate(rows))):
        x,y,w,h=r['bounds'];rgba=r['rgba'];op=r['opacity']
        if i==0 and bad=='wrongBaseOpacity':op=254
        if i==2 and bad=='hiddenRGB':
            j=next(j for j in range(0,len(rgba),4) if rgba[j+3]==0);rgba=rgba[:j]+b'\x01'+rgba[j+1:]
        keys=(0,1,2) if i==0 and rgb_base else (0,1,2,-1)
        planes=[]
        for j,k in enumerate(keys):
            fault=bad if i==2 and j==0 else None
            code=1 if fault=='narrowTable' else 2 if fault=='zipTrailing' else codes[j]
            p=stream(rgba[j::4],w,code,fault);planes.append((k,p))
        legacy=r['name'].encode('mac_roman','replace');name=r['name'].encode('utf-16-be')
        extra=bytes(8)+bytes((len(legacy),))+legacy+bytes((-(len(legacy)+1))%4)+b'8BIMluni'+sect(struct.pack('>I',len(name)//2)+name)
        rec=struct.pack('>iiiiH',y,x,y+h,x+w,len(keys))+b''.join(struct.pack('>hQ',k,len(p)+(2**32 if bad=='wideLength' and i==2 and k==0 else 0)) for k,p in planes)
        rec+=b'8BIMnorm'+bytes((op,0,2 if i==2 and bad=='hidden' else 0,0))+sect(extra)
        records.append((rec,b''.join(p for _,p in planes)))
    if bad=='wrongOrder':records.reverse()
    info=struct.pack('>h',-len(records) if bad=='negativeCount' else len(records))+b''.join(r for r,_ in records)+b''.join(p for _,p in records)
    info+=bytes((-len(info))%4)
    icc=b'8BIM'+struct.pack('>HBBI',1039,0,0,len(profile))+profile+bytes(len(profile)%2)
    flat=b''.join(preview[k::4] for k in range(3))
    if bad=='wrongMerged':flat=bytes((flat[0]^1,))+flat[1:]
    return struct.pack('>4sH6sHIIHH',b'8BPS',2,bytes(6),3,H,W,8,3)+bytes(4)+sect(b'' if bad=='untagged' else icc)+struct.pack('>QQ',len(info)+12,len(info))+info+bytes(4)+stream(flat,W,cmerge)

def canonical_wire(data,rows,profile):
    # Exact independent RAW author, with product wire spelling also checked
    # separately by actual independent SDK reread; no native decoder needed.
    return data==author(rows,'raw',False,profile)

def native_equal(rows,got):
    need(len(rows)==len(got))
    for r,g in zip(rows,got,strict=True):
        need((r['name'],r['bounds'],r['opacity'])==(g['name'],g['bounds'],g['opacity']))
        need(all(g['channels'][k]==r['rgba'][j::4] for j,k in enumerate((0,1,2,-1))))

def sdk_verify(PSDImage,Resource,normal,data,rows,profile,implicit):
    doc=PSDImage.open(io.BytesIO(data));doc.max_alloc_bytes=2*1024**2
    need(doc.size==(W,H) and doc.version==2 and doc.channels==3 and doc.depth==8 and doc.image_resources.get_data(Resource.ICC_PROFILE)==profile)
    need(len(doc)==len(rows) and [l.name for l in doc]==[r['name'] for r in rows])
    for i,(layer,r) in enumerate(zip(doc,rows,strict=True)):
        x,y,w,h=r['bounds']
        need(layer.kind=='pixel' and layer.bbox==(x,y,x+w,y+h) and layer.opacity==r['opacity'] and layer.visible and layer.blend_mode==normal)
        # RGB-only authored base explicitly has no alpha channel. Native
        # importer adds opaque alpha; canonical re-export includes it.
        expected=(0,1,2) if i==0 and implicit else (0,1,2,-1)
        need(set(int(c.id) for c in layer._record.channel_info)==set(expected))
        for k in expected:
            im=layer.topil(channel=k,apply_icc=False)
            need(im is not None and im.size==(w,h) and im.mode=='L' and im.tobytes()==r['rgba'][(3 if k==-1 else k)::4])
    preview=doc.topil(apply_icc=False);want=cached(rows)
    need(preview is not None and preview.size==(W,H) and preview.mode=='RGB' and preview.tobytes()==bytes(v for i,v in enumerate(want) if i%4!=3))
    forced=doc.composite(ignore_preview=True,apply_icc=False);need(forced is not None and forced.size==(W,H) and forced.mode in ('RGB','RGBA'))
    actual=forced.convert('RGBA').tobytes();need(actual[3::4]==want[3::4]==b'\xff'*(W*H))
    ds=[abs(a-b) for i,(a,b) in enumerate(zip(actual,want,strict=True)) if i%4!=3]
    return {'differentRGBSamples':sum(d!=0 for d in ds),'maxRGBByteDelta':max(ds),'exact':not any(ds)}

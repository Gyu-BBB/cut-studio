"""Actual product writers, independent PSD SDK, fixed synthetic pixels only."""
import hashlib,io,json,os,re,struct,sys,zlib
from pathlib import Path
sys.path.insert(0,'/app')
from psd_linux_product_pins import PINS
from psd_linux_elf import elf,closure,SYS
from psd_linux_isolation import confine
APP=Path('/app');SDK=Path('/sdk');SCRATCH=Path('/scratch');W,H=8,6
def need(v):
    if not v:raise RuntimeError('external PSD proof refused')
def sha(b):return hashlib.sha256(b).hexdigest()
def files():
    receipt=json.loads((APP/'sdk-receipt.json').read_bytes());expected=receipt['files']
    actual={str(p.relative_to(SDK)) for p in SDK.rglob('*') if p.is_file()}
    need(actual==set(expected) and all(sha((SDK/n).read_bytes())==h for n,h in expected.items()))
    native={n:elf((SDK/n).read_bytes(),name=n) for n in receipt['native']};need(closure(native))
    # Same immutable OCI system root already allowed by the proven kernel
    # policy. Verify each needed system identity is a regular ARM64 ELF,
    # never resolve via environment/loader discovery or additional paths.
    root=Path('/usr/lib/aarch64-linux-gnu')
    for name in {d for deps,_,_ in native.values() for d in deps if d in SYS}:
        p=(root/name).resolve(strict=True)
        need(p.is_relative_to(root) and p.is_file())
        with p.open('rb') as f:b=f.read(20)
        need(b[:7]==b'\x7fELF\x02\x01\x01' and int.from_bytes(b[18:20],'little')==183)
    for n,h in PINS.items():need(sha((APP/n).read_bytes())==h)
    return len(native),len(actual)
def pixel(mode):
    return bytes(v for y in range(H) for x in range(W) for v in ((0,0,0,0) if mode=='binary' and (x+2*y)%4==0 else ((17+11*x)%256,(23+19*y)%256,(111+x+y)%256,255) if mode!='top' else ((201-y)%256,(15+9*x)%256,66,255)))
def png(raw,profile):
    def chunk(k,v):return struct.pack('>I',len(v))+k+v+struct.pack('>I',zlib.crc32(k+v))
    scan=b''.join(b'\0'+raw[4*y*W:4*(y+1)*W] for y in range(H))
    return b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',W,H,8,6,0,0,0))+chunk(b'iCCP',b'Synthetic sRGB\0\0'+zlib.compress(profile))+chunk(b'IDAT',zlib.compress(scan))+chunk(b'IEND',b'')
def exact_image(im,raw,*,rgba=True):
    need(im is not None and im.size==(W,H))
    expected=raw if rgba else bytes(v for i,v in enumerate(raw) if i%4!=3)
    need(im.mode==('RGBA' if rgba else 'RGB') and im.tobytes()==expected)
def read_doc(PSDImage,Resource,b,profile):
    need(len(b)<512*1024)
    doc=PSDImage.open(io.BytesIO(b));doc.max_alloc_bytes=2*1024**2
    need(doc.size==(W,H) and doc.version==1 and doc.depth==8 and doc.image_resources.get_data(Resource.ICC_PROFILE)==profile)
    return doc
def exact_layer(layer,raw,name):
    need(layer.name==name and layer.bbox==(0,0,W,H) and layer.opacity==255 and layer.visible)
    for k in (0,1,2,-1):
        im=layer.topil(channel=k,apply_icc=False)
        need(im is not None and im.mode=='L' and im.size==(W,H) and im.tobytes()==raw[(3 if k==-1 else k)::4])
def main():
    need(sys.path==['/usr/local/lib/python313.zip','/usr/local/lib/python3.13','/usr/local/lib/python3.13/lib-dynload'] or sys.path==['/app','/usr/local/lib/python313.zip','/usr/local/lib/python3.13','/usr/local/lib/python3.13/lib-dynload'])
    need(all(os.environ.get(k)=='1' for k in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS')))
    need(not any(k in sys.modules for k in ('numpy','PIL','psd_tools','attrs','attr')))
    guard=confine();need(all(guard.values()));native_count,file_count=files()
    sys.path.insert(0,str(SDK));import numpy,PIL,psd_tools,attrs
    from PIL import Image,ImageCms
    from psd_tools import PSDImage
    from psd_tools.constants import Resource
    for module,version in ((numpy,'2.5.5'),(PIL,'13.0.0'),(psd_tools,'1.29.0')):
        need(module.__version__==version and Path(module.__file__).is_relative_to(SDK))
    need(Path(attrs.__file__).is_relative_to(SDK))
    import psd_icc,psd_smart_exact,psd_bottom_first_pair
    # Independent LittleCMS-generated sRGB fixture, bound to all exact bytes
    # within this run. Apple profile not accessed, cloned or redistributed.
    # Only test provider is injected; production writer logic is unmodified.
    profile=ImageCms.ImageCmsProfile(ImageCms.createProfile('sRGB')).tobytes()
    meta=psd_icc.header(profile);need(meta and meta['space']=='RGB' and meta['class']=='display')
    psd_icc.srgb=lambda:profile
    smart_count=0;transparencies=[]
    for mode in ('binary','opaque'):
        raw=pixel(mode);source=png(raw,profile);name='Proof smart '+mode
        data=psd_smart_exact.write(W,H,name,source,raw)
        doc=read_doc(PSDImage,Resource,data,profile);need(len(doc)==1 and doc.channels==(4 if mode=='binary' else 3))
        layer=doc[0];need(layer.kind=='smartobject')
        exact_layer(layer,raw,name)
        smart=layer.smart_object;need(smart.kind=='data' and smart.filename=='Embedded.png' and smart.data==source)
        with Image.open(io.BytesIO(smart.data)) as im:
            need(im.format=='PNG' and im.info.get('icc_profile')==profile);exact_image(im,raw)
        exact_image(doc.topil(apply_icc=False),raw,rgba=mode=='binary')
        transparencies.append(raw[3::4].count(0));smart_count+=1
    need(transparencies==[12,0])
    base,top=pixel('opaque'),pixel('top')
    binary=bytes(v for i in range(W*H) for v in ((0,0,0,0) if i%4==0 else top[i*4:i*4+4]))
    need(base!=top and binary[3::4].count(0)==12)
    pairs=[]
    for upper,smart in ((top,False),(binary,False),(top,True),(binary,True)):
        expected=bytes(v for i in range(W*H) for v in (upper[4*i:4*i+4] if upper[4*i+3]==255 else base[4*i:4*i+4]))
        source=png(upper,profile) if smart else None
        data=psd_bottom_first_pair.write(W,H,'Proof base',base,'Proof top',upper,source)
        doc=read_doc(PSDImage,Resource,data,profile);need(doc.channels==3 and len(doc)==2)
        # Original independent public oracle, unchanged order and plane identity.
        need([l.name for l in doc]==['Proof base','Proof top'])
        exact_layer(doc[0],base,'Proof base');exact_layer(doc[1],upper,'Proof top')
        need(doc[0].kind=='pixel' and doc[1].kind==('smartobject' if smart else 'pixel'))
        if smart:
            linked=doc[1].smart_object;need(linked.kind=='data' and linked.filename=='Embedded.png' and linked.data==source)
            with Image.open(io.BytesIO(linked.data)) as im:
                need(im.format=='PNG' and im.info.get('icc_profile')==profile);exact_image(im,upper)
        exact_image(doc.topil(apply_icc=False),expected,rgba=False)
        # Explicitly force independent SDK layer compositing; do NOT use
        # the cached merged preview for this assertion. Smart cache only,
        # no dynamic embedded document rerender claim.
        recomposed=doc.composite(ignore_preview=True,apply_icc=False)
        need(recomposed is not None and recomposed.mode in ('RGB','RGBA'))
        exact_image(recomposed.convert('RGBA'),expected)
        pairs.append((smart,upper[3::4].count(0)))
    need(pairs==[(False,0),(False,12),(True,0),(True,12)])
    need(not list(SCRATCH.iterdir()))
    print(json.dumps({'schema':'cut-studio.external-psd-fixed-proof.v1','guard':guard,'sdkVersion':psd_tools.__version__,'wheelFiles':file_count,'nativeELF':native_count,'smartSources':smart_count,'binaryAlphaPixels':12,'embeddedPngExact':True,'cachedPlanesExact':True,'mergedPixelsExact':True,'ordinaryLayers':2,'bottomFirstPairs':4,'forcedLayerRecomposeExact':True,'smartPairEmbeddedExact':True,'syntheticIccSha256':sha(profile),'syntheticProfileOnly':True,'photoshopHostVerified':False,'macProfileVerified':False,'colorFidelityVerified':False,'smartRerenderVerified':False,'httpVerified':False,'mcpVerified':False,'qaCompleted':False},sort_keys=True))
if __name__=='__main__':main()

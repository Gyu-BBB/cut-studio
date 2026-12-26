"""Exact raster opacity stack writer, independent PSD SDK, fixed synthetic pixels only."""
import hashlib,json,os,sys
from pathlib import Path
sys.path.insert(0,'/app')
from psb_bottom_linux_product_pins import PINS
from psd_linux_elf import elf,closure,SYS
from psd_linux_isolation import confine
APP=Path('/app');SDK=Path('/sdk');SCRATCH=Path('/scratch')
def need(v):
    if not v:raise RuntimeError('external PSB proof refused')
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
def main():
    need(sys.path==['/usr/local/lib/python313.zip','/usr/local/lib/python3.13','/usr/local/lib/python3.13/lib-dynload'] or sys.path==['/app','/usr/local/lib/python313.zip','/usr/local/lib/python3.13','/usr/local/lib/python3.13/lib-dynload'])
    need(all(os.environ.get(k)=='1' for k in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS')))
    need(not any(k in sys.modules for k in ('numpy','PIL','psd_tools','attrs','attr')))
    guard=confine();need(all(guard.values()));native_count,file_count=files()
    sys.path.insert(0,str(SDK));import numpy,PIL,psd_tools,attrs
    from PIL import ImageCms
    from psd_tools import PSDImage
    from psd_tools.constants import Resource,BlendMode
    for module,version in ((numpy,'2.5.5'),(PIL,'13.0.0'),(psd_tools,'1.29.0')):
        need(module.__version__==version and Path(module.__file__).is_relative_to(SDK))
    need(Path(attrs.__file__).is_relative_to(SDK))
    import psd_icc,psd_bottom_first_stack,psb_ordinary_exact as native
    import psd_layers,psd_normal_matte
    from PIL import Image
    from psd_stack_full_opacity_sdk_oracle import verify_stack
    from psb_ordinary_bottom_first_wire import (CASES,BAD,W,H,source,author,cached,expand,native_equal,canonical_wire)
    from psb_ordinary_sdk_oracle import sdk_verify
    from psb_order_split_sdk_oracle import diagnostic,gate
    import io
    profile=ImageCms.ImageCmsProfile(ImageCms.createProfile('sRGB')).tobytes()
    meta=psd_icc.header(profile);need(meta and meta['space']=='RGB' and meta['class']=='display')
    psd_icc.srgb=lambda:profile
    need((file_count,native_count)==(620,47))
    split=diagnostic(PSDImage,Resource,BlendMode.NORMAL,profile)
    split_ok=gate(split)
    print(json.dumps({'schema':'cut-studio.external-psb-physical-order-diagnostic.v1','observations':split,
        'predeclaredOrderHypothesisPassed':split_ok,'nextFixedCasesAuthorized':split_ok,
        'actualPhotoshopHostVerified':False,'qaCompleted':False},sort_keys=True),flush=True)
    # A disagreed or incomplete fixed diagnostic stops the run before any
    # next fixture; no adaptive selection or retry is permitted.
    need(split_ok)
    legacy=verify_stack(PSDImage,Resource,BlendMode.NORMAL,psd_bottom_first_stack.write,profile)
    need(legacy=={'flatStackCases':5,'maxLayers':8,'sourcePlanesExact':True,'cachedPreviewExact':True,'forcedLayerRecomposeExact':True,'photoshopHostVerified':False,'qaCompleted':False})
    observations=[];pngs=0
    for count,mode,implicit in CASES:
        rows=source(count);raw=author(rows,mode,implicit,profile);need(0<len(raw)<512*1024)
        measured=sdk_verify(PSDImage,Resource,BlendMode.NORMAL,raw,rows,profile,implicit)
        w,h,got=native.read(raw,5,(str(W),str(H)),bottom_first=True);need((w,h)==(W,H));native_equal(rows,got)
        # Exact native registration encoder, not the whole store transaction:
        # unchanged kernel policy forbids mkdir/link. Only one scratch file
        # is owned at a time, with both independent and native PNG decode.
        path=SCRATCH/'registered-source.png';need(not path.exists())
        for row,g in zip(rows,got,strict=True):
            psd_layers.image(path,w,h,{**g,'opacity':255},g['channels'],profile)
            try:
                b=path.read_bytes();want=expand(row)
                need(psd_normal_matte.decode_bytes(b,w,h)==want)
                with Image.open(io.BytesIO(b)) as im:
                    need(im.mode=='RGBA' and im.size==(w,h) and im.info.get('icc_profile')==profile and im.tobytes()==want)
                pngs+=1
            finally:path.unlink()
        out=io.BytesIO();native.write(out,w,h,got,bottom_first=True);wire=out.getvalue()
        need(canonical_wire(wire,rows,profile))
        _,_,again=native.read(wire,5,(str(W),str(H)),bottom_first=True);native_equal(rows,again)
        repeat=sdk_verify(PSDImage,Resource,BlendMode.NORMAL,wire,rows,profile,False)
        observations.append({'layers':count,'compression':mode,'implicitBaseAlpha':implicit,'authoredForced':measured,'canonicalForced':repeat})
    for bad in BAD:
        try:native.read(author(source(4),'mixed',True,profile,bad),5,(str(W),str(H)),bottom_first=True)
        except ValueError:pass
        else:need(False)
    need(len(observations)==20 and pngs==80 and not list(SCRATCH.iterdir()))
    print(json.dumps({'schema':'cut-studio.external-bottom-first-ordinary-psb-proof.v1','guard':guard,'sdkVersion':psd_tools.__version__,'wheelFiles':file_count,'nativeELF':native_count,
        'orderDiagnostic':split,'cases':observations,'caseCount':20,'nativeRegistrationEncoderPngCases':pngs,'refusals':len(BAD),'sourcePlanesExact':True,'cachedRGBExact':True,'canonicalRAWExact':True,
        'forcedExactObservations':sum(m[k]['exact'] for m in observations for k in ('authoredForced','canonicalForced')),
        'forcedMaxRGBByteDelta':max(m[k]['maxRGBByteDelta'] for m in observations for k in ('authoredForced','canonicalForced')),
        'legacyFullOpacitySDKExactCases':5,'syntheticIccSha256':sha(profile),'syntheticProfileOnly':True,
        'registrationTransactionVerified':False,'httpVerified':False,'macProfileVerified':False,'browserVerified':False,'mcpVerified':False,'photoshopHostVerified':False,'qaCompleted':False},sort_keys=True))
if __name__=='__main__':main()

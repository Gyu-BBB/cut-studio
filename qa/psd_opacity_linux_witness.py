"""Exact raster opacity stack writer, independent PSD SDK, fixed synthetic pixels only."""
import hashlib,json,os,sys
from pathlib import Path
sys.path.insert(0,'/app')
from psd_opacity_linux_product_pins import PINS
from psd_linux_elf import elf,closure,SYS
from psd_linux_isolation import confine
APP=Path('/app');SDK=Path('/sdk');SCRATCH=Path('/scratch')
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
    import psd_icc,psd_bottom_first_stack,psd_bottom_first_stack_opacity
    from psd_stack_full_opacity_sdk_oracle import verify_stack
    from psd_stack_opacity_sdk_oracle import verify,layers_for,W,H
    # Independent LittleCMS-generated sRGB fixture, bound to all exact bytes
    # within this run. Apple profile not accessed, cloned or redistributed.
    # Only test provider is injected; production writer logic is unmodified.
    profile=ImageCms.ImageCmsProfile(ImageCms.createProfile('sRGB')).tobytes()
    meta=psd_icc.header(profile);need(meta and meta['space']=='RGB' and meta['class']=='display')
    psd_icc.srgb=lambda:profile
    need((file_count,native_count)==(620,47))
    # Preserve and rerun the previous exact full-opacity independent SDK
    # acceptance oracle; its forced result must still equal every byte.
    legacy=verify_stack(PSDImage,Resource,BlendMode.NORMAL,psd_bottom_first_stack.write,profile)
    need(legacy=={'flatStackCases':5,'maxLayers':8,'sourcePlanesExact':True,'cachedPreviewExact':True,'forcedLayerRecomposeExact':True,'photoshopHostVerified':False,'qaCompleted':False})
    proof=verify(PSDImage,Resource,BlendMode.NORMAL,psd_bottom_first_stack_opacity.write,psd_bottom_first_stack.write,profile)
    # Seven explicit unsupported requests, no public/source output.
    rows=layers_for((255,128));name,raw,op=rows[1]
    bad=[[(rows[0][0],rows[0][1],254),rows[1]], [rows[0],(name,raw,256)],
         [rows[0],(name,raw,-1)],[rows[0],(name,raw,True)],
         [rows[0],(name,bytes((1,2,3,254))*(W*H),op)],
         [rows[0],(name,bytes((1,2,3,0))+raw[4:],op)],
         [rows[0],(name,bytes(W*H*4),op)]]
    for layers in bad:
        try:psd_bottom_first_stack_opacity.write(W,H,layers)
        except ValueError:pass
        else:need(False)
    need(not list(SCRATCH.iterdir()))
    print(json.dumps({'schema':'cut-studio.external-psd-opacity-stack-proof.v1','guard':guard,'sdkVersion':psd_tools.__version__,'wheelFiles':file_count,'nativeELF':native_count,**proof,'oldFullOpacitySDKExactCases':5,'refusals':len(bad),'syntheticIccSha256':sha(profile),'syntheticProfileOnly':True,'macProfileVerified':False,'colorFidelityVerified':False,'httpVerified':False,'browserVerified':False,'mcpVerified':False,'photoshopHostVerified':False,'qaCompleted':False},sort_keys=True))
if __name__=='__main__':main()

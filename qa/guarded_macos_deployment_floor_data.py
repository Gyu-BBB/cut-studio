"""Fixed synthetic deployment-target data witness; no runtime inspection."""
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys
import types

ROOT=Path('/private/tmp/cut-offline-macos-floor-190')
PREFIX=Path('/opt/homebrew/Cellar/python@3.13/3.13.3/Frameworks/Python.framework/Versions/3.13')
MODE='CUT_STUDIO_QA_MACOS_FLOOR_DATA'
APPROVE='--approve-fixed-macos-floor-data'
ENV={'PATH':'/usr/bin:/bin','LC_ALL':'C','LANG':'C',MODE:'1'}
SOURCE='qa/offline_macos_deployment_floor.py'
PIN='01ef11340ce2256493d7f051f1585f53372aa35210d82ed8688e6ead9113c442'
ERROR='MACOS_FLOOR_DATA_WITNESS_REFUSED'
EXPECTED={'syntheticArm64Artifacts':4,'maximumFloor':'13.3.1',
          'destinationCases':5,'validLegacyAndModern':True,
          'malformedDeclarationsRefused':16,'bindingRefusals':7,
          'runtimeExecuted':False,'actualArtifactBytesVerified':False,
          'actualObservationCollected':False,'actualHostMeasured':False,
          'sdkExecuted':False,'cleanMacInstallVerified':False,'redistributionRightsVerified':False}


def need(ok):
    if not ok:raise ValueError(ERROR)


def sha(raw):return hashlib.sha256(raw).hexdigest()


def encode(value):return json.dumps(value,sort_keys=True,separators=(',',':')).encode('ascii')


def boundary():
    f=sys.flags
    actual=dict(os.environ)
    hint=actual.pop('__CF_USER_TEXT_ENCODING',None)
    if hint is not None:
        match=re.fullmatch(r'0x([0-9A-Fa-f]{1,8}):0x[0-9A-Fa-f]{1,8}:0x[0-9A-Fa-f]{1,8}',hint)
        need(match is not None and int(match[1],16)==os.geteuid())
    need(actual==ENV and sys.argv[1:]==[APPROVE] and sys.platform=='darwin'
         and os.uname().machine=='arm64' and sys.implementation.name=='cpython'
         and sys.version_info[:3]==(3,13,3) and f.isolated and f.no_site
         and f.no_user_site and f.dont_write_bytecode and f.ignore_environment
         and f.safe_path and not f.optimize and 'site' not in sys.modules
         and Path(sys.executable).resolve(strict=True)==PREFIX/'bin/python3.13'
         and Path(sys._base_executable).resolve(strict=True)==PREFIX/'bin/python3.13'
         and all(Path(v)==PREFIX for v in (sys.prefix,sys.base_prefix,sys.exec_prefix,sys.base_exec_prefix))
         and sys.path==[str(PREFIX/'lib/python313.zip'),str(PREFIX/'lib/python3.13'),str(PREFIX/'lib/python3.13/lib-dynload')]
         and Path.cwd()==ROOT and Path(__file__).resolve(strict=True)==ROOT/'qa/guarded_macos_deployment_floor_data.py')
    os.environ.pop('__CF_USER_TEXT_ENCODING',None)
    need(dict(os.environ)==ENV)


def source_bytes():
    path=ROOT/SOURCE
    need(ROOT==ROOT.resolve(strict=True) and path==path.resolve(strict=True))
    st=ROOT.lstat();need(stat.S_ISDIR(st.st_mode) and st.st_uid==os.geteuid() and not st.st_mode&0o022)
    stamp=lambda x:(x.st_dev,x.st_ino,x.st_mode,x.st_nlink,x.st_uid,x.st_size,x.st_mtime_ns,x.st_ctime_ns)
    with os.fdopen(os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK),'rb') as f:
        before=os.fstat(f.fileno())
        need(stat.S_ISREG(before.st_mode) and before.st_uid==os.geteuid() and before.st_nlink==1
             and not before.st_mode&0o022 and 0<before.st_size<=32*1024)
        raw=f.read(32*1024+1)
        need(len(raw)==before.st_size and stamp(before)==stamp(os.fstat(f.fileno()))==stamp(path.lstat())
             and sha(raw)==PIN)
    return raw


def audit_only():
    # Trusted Python diagnostic assertion, not system-call containment.
    denied=[]
    def audit(event,args):
        if (event=='open' or event.startswith(('socket.','subprocess.','ctypes.','os.','shutil.','glob.','pty.'))):
            denied.append(event);raise RuntimeError(ERROR)
    sys.addaudithook(audit)
    return denied


def modern(platform,minimum):
    return 'synthetic arm64 listing:\nLoad command 0\n cmd LC_UUID\nLoad command 1\n cmd LC_BUILD_VERSION\n platform '+platform+'\n minos '+minimum+'\n sdk 15.0\n ntools 1\n tool LD\n version 1000.0\n'


LEGACY='synthetic arm64 listing:\nLoad command 0\n cmd LC_VERSION_MIN_MACOSX\n version 11.2\n sdk 12.0\n'


def fixture():
    rows={'bin/python':('1'*64,LEGACY),'bin/ffmpeg':('2'*64,modern('MACOS','12.4')),
          'bin/ffprobe':('3'*64,modern('1','12.0')),'lib/codec.dylib':('4'*64,modern('macos','13.3.1'))}
    manifest={'format':'cut-studio.arm64-runtime-manifest-v1','files':{
        **{name:{'sha256':pin,'component':'synthetic','kind':'mach-o'} for name,(pin,_) in rows.items()},
        'NOTICE':{'sha256':'5'*64,'component':'synthetic','kind':'license'}},
        'entries':{role:{'path':'bin/'+role} for role in ('python','ffmpeg','ffprobe')},
        'components':{},'system_roots':[]}
    report={'format':'cut-studio.macos-arm64-deployment-observation-v1','manifestSha256':sha(encode(manifest)),
        'architecture':'arm64','observations':{name:{'artifactSha256':pin,'arm64LoadCommands':text} for name,(pin,text) in rows.items()}}
    return manifest,report


def observe(module):
    manifest,report=fixture()
    a,b=encode(manifest),encode(report)
    def check(destination):return module.review(a,sha(a),b,sha(b),destination)
    def refusal(fn):
        try:fn()
        except ValueError:return 1
        raise ValueError(ERROR)
    # Independent exact oracle: the dylib's 13.3.1 exceeds the three entry
    # points' 11.2, 12.4 and 12.0; compare explicit numeric boundaries.
    for v,expected,canonical in [('12.99',False,'12.99.0'),('13.3',False,'13.3.0'),
          ('13.3.1',True,'13.3.1'),('13.10',True,'13.10.0'),('14.0',True,'14.0.0')]:
        r=check(v)
        need(r=={'format':'cut-studio.macos-arm64-deployment-observation-v1',
            'manifestSha256':sha(a),'observationSha256':sha(b),'declaredMacOSMinimum':'13.3.1',
            'destinationVersionDeclared':canonical,'arm64ArtifactCount':4,'declaredVersionGatePassed':expected,
            'artifactBytesVerified':False,'staticClosureVerified':False,'runtimeExecuted':False,
            'destinationHostMeasured':False,'independentRuntimeVerified':False,'cleanMacInstallVerified':False,
            'redistributionRightsVerified':False})
    need(module.minimum(LEGACY)==(11,2,0))
    for platform in ('MACOS','macos','1'):
        need(module.minimum(modern(platform,'12.4'))==(12,4,0))
    good=modern('MACOS','12.4')
    bad=(modern('IOS','12.4'),modern('MACOS','9.0'),modern('MACOS','12.04'),
         modern('MACOS','12.4.256'),good.replace('cmd LC_BUILD_VERSION','cmd LC_BUILD_VERSION\n cmd LC_UUID extra'),
         good.replace('cmd LC_BUILD_VERSION','cmd LC_BUILD_VERSION\n cmd'),
         good.replace('platform MACOS','platform MACOS\n platform IOS extra'),
         good.replace('platform MACOS','platform MACOS\n platform'),
         good.replace('minos 12.4','minos 12.4\n minos 99.0 extra'),
         good.replace('minos 12.4','minos 12.4\n minos'),
         LEGACY.replace('version 11.2','version 11.2\n version 99.0 extra'),
         LEGACY.replace('version 11.2','version 11.2\n version'),
         LEGACY.replace('MACOSX','IPHONEOS'),good.replace('Load command 1','Load command 0'),
         good+'Load command 2\n cmd LC_VERSION_MIN_MACOSX\n version 11.2\n',
         'synthetic:\nLoad command 0\n cmd LC_UUID\n')
    malformed=sum(refusal(lambda t=t:module.minimum(t)) for t in bad)
    binding=0
    for case in ('missing','extra','artifact','architecture','manifest'):
        _,changed=fixture();rows=changed['observations']
        if case=='missing':del rows['lib/codec.dylib']
        elif case=='extra':rows['NOTICE']=rows['bin/python']
        elif case=='artifact':rows['bin/python']['artifactSha256']='0'*64
        elif case=='architecture':changed['architecture']='x86_64'
        else:changed['manifestSha256']='0'*64
        raw=encode(changed)
        binding+=refusal(lambda:module.review(a,sha(a),raw,sha(raw),'13.3.1'))
    binding+=refusal(lambda:module.review(a,'0'*64,b,sha(b),'13.3.1'))
    binding+=refusal(lambda:module.review(a,sha(a),b,'0'*64,'13.3.1'))
    need(malformed==16 and binding==7)
    return dict(EXPECTED)


def main():
    boundary()
    raw=source_bytes()
    # No imported application/runtime module or inherited data path. Execute
    # only the exact independently pinned Python QA source in a fresh namespace.
    denied=audit_only()
    module=types.ModuleType('pinned_deployment_floor')
    exec(compile(raw,SOURCE,'exec'),module.__dict__)
    result=observe(module)
    need(not denied)
    print(json.dumps(result,sort_keys=True))


if __name__=='__main__':
    main()

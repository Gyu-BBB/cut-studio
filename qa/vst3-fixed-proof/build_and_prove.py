"""Build/reverify only app-owned fixed gain sources using exact official header."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile

from proof import prove

ROOT=Path(__file__).resolve().parent
SDK_COMMIT='93a116f7c6c52a317ec3aaee9b13789068b5234e'
SDK_HEADER_SHA='9f2069dea71abdd49b4b3233e90c7c485f682d1130f8bfa4c51d9fbe26797b6b'
SDK_NOTICE_SHA='facf3001018f7b873c04f24e41d903a3cd85154ed53206d74ef044d612bbfe54'
OWN={
 'gain.c':'54e66ce0c5262dd7cbbd73052cf09dfede1b4995ae867033ce43c7de3ef9e30a',
 'host.c':'88058937398567f6f8bcbe816b5880ab7b34525f10e4bd277e67b635d490e7fe',
 'Info.plist':'8f23dd53f4ca37f790e375cdd0e244ed2d55dcefe178f1dfa0e33c91699110ce',
}
ARTIFACTS=('HostProof','GainProof.vst3/Contents/MacOS/GainProof',
           'GainProof.vst3/Contents/Info.plist','GainProof.vst3/Contents/_CodeSignature/CodeResources')


def digest(raw):return hashlib.sha256(raw).hexdigest()


def read_exact(path,expected):
    # A header is compiler input, not a trusted build script. Read bounded
    # ordinary local file, then copy exact bytes to the private build folder.
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,'rb') as f:
        before=os.fstat(f.fileno())
        if not stat.S_ISREG(before.st_mode) or not 0<before.st_size<=1024**2:
            raise ValueError('fixed source unavailable')
        raw=f.read(before.st_size+1)
        after=os.fstat(f.fileno())
    if (len(raw)!=before.st_size or (before.st_ino,before.st_mtime_ns,before.st_ctime_ns)!=
        (after.st_ino,after.st_mtime_ns,after.st_ctime_ns) or digest(raw)!=expected):
        raise ValueError('fixed source digest mismatch')
    return raw


def build(sdk,work):
    header=read_exact(sdk/'vst3_c_api.h',SDK_HEADER_SHA)
    notice=read_exact(sdk/'LICENSE.txt',SDK_NOTICE_SHA)
    assert notice==read_exact(ROOT/'SDK-NOTICE.txt',SDK_NOTICE_SHA)
    (work/'vst3_c_api.h').write_bytes(header);(work/'SDK-NOTICE.txt').write_bytes(notice)
    content=work/'GainProof.vst3'/'Contents';(content/'MacOS').mkdir(parents=True)
    for name,sha in OWN.items():
        target=content/name if name=='Info.plist' else work/name
        target.write_bytes(read_exact(ROOT/name,sha))
    def command(args):
        subprocess.run(args,cwd=work,env={'PATH':'/usr/bin:/bin','HOME':str(work),'LC_ALL':'C'},
                       check=True,timeout=20)
    command(['/usr/bin/clang','-std=c11','-arch','arm64','-O2','-fvisibility=hidden','-bundle',
             '-I.','gain.c','-o','GainProof.vst3/Contents/MacOS/GainProof'])
    command(['/usr/bin/clang','-std=c11','-arch','arm64','-O2','-I.','host.c',
             '-framework','CoreFoundation','-o','HostProof'])
    command(['/usr/bin/codesign','--force','--sign','-','--timestamp=none','GainProof.vst3'])
    command(['/usr/bin/codesign','--verify','--strict','GainProof.vst3'])
    command(['/usr/bin/codesign','--verify','--strict','HostProof'])
    return {f:digest((work/f).read_bytes()) for f in ARTIFACTS}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--sdk-dir',type=Path,required=True,help='Explicit local directory of the pinned official C ABI header and license.')
    p.add_argument('--register-fixed-copy',action='store_true',help='Explicit registration of only certified artifact hashes in this checkout after strict proof.')
    p.add_argument('--repeat',action='store_true',help='Rebuild separately and check artifact hashes are equal on this toolchain.')
    args=p.parse_args()
    with tempfile.TemporaryDirectory(prefix='cut-vst3-fixed-build-') as d:
        work=Path(d).resolve();pins=build(args.sdk_dir,work)
        result=prove(work,pins)
        result['officialSdkCommit']=SDK_COMMIT
        result['officialHeaderSha256']=SDK_HEADER_SHA
        result['noticeSha256']=SDK_NOTICE_SHA
        result['artifactSha256']=pins
        if args.repeat:
            with tempfile.TemporaryDirectory(prefix='cut-vst3-fixed-build-repeat-') as repeat:
                result['repeatBuildIdentical']=build(args.sdk_dir,Path(repeat).resolve())==pins
                assert result['repeatBuildIdentical']
        if args.register_fixed_copy:
            sys.path.insert(0,str(ROOT.parents[1]))
            import fixed_vst3_local
            fixed_vst3_local.register_certified_build(work,pins,(work/'SDK-NOTICE.txt').read_bytes())
            result['registeredFixedCopy']=True
        print(json.dumps(result,sort_keys=True))
if __name__=='__main__':main()

"""Build/prove only the app-owned selectable gain copy candidate.

Uses the already pinned parameter-queue fixture source and existing local
SDK header; no download, vendor host, or registration without exact pins.
"""
from pathlib import Path
import argparse
import hashlib
import importlib.util
import json
import os
import struct
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parent
PREVIOUS=ROOT.parent/'vst3-parameter-proof'
spec=importlib.util.spec_from_file_location('_cut_parameter_queue_proof',PREVIOUS/'build_and_probe.py')
prior=importlib.util.module_from_spec(spec);spec.loader.exec_module(prior)
HOST_SHA='258e874b09365176a17f565127dfedeffc17329be0fa55cb28d7a175902dd53e'
FRAMES=24000


def source_check():
    prior.source_check()
    prior.read_exact(ROOT/'host.c',HOST_SHA)


def build(sdk,work):
    source_check()
    if sys.platform!='darwin' or os.uname().machine!='arm64' or not prior.SANDBOX.is_file():
        raise ValueError('strict Mac ARM64 proof prerequisites unavailable')
    (work/'vst3_c_api.h').write_bytes(prior.read_exact(sdk/'vst3_c_api.h',prior.SDK_HEADER_SHA))
    notice=prior.read_exact(sdk/'LICENSE.txt',prior.SDK_NOTICE_SHA)
    if notice!=prior.read_exact(prior.FIXED/'SDK-NOTICE.txt',prior.SDK_NOTICE_SHA):raise ValueError('license mismatch')
    (work/'SDK-NOTICE.txt').write_bytes(notice)
    contents=work/'GainProof.vst3'/'Contents';(contents/'MacOS').mkdir(parents=True)
    (work/'gain.c').write_bytes(prior.read_exact(PREVIOUS/'gain.c',prior.OWN['gain.c']))
    (contents/'Info.plist').write_bytes(prior.read_exact(PREVIOUS/'Info.plist',prior.OWN['Info.plist']))
    (work/'host.c').write_bytes(prior.read_exact(ROOT/'host.c',HOST_SHA))
    def command(args):
        subprocess.run(args,cwd=work,env={'PATH':'/usr/bin:/bin','HOME':str(work),'LC_ALL':'C'},check=True,timeout=20)
    command(['/usr/bin/clang','-std=c11','-arch','arm64','-O2','-fvisibility=hidden','-bundle',
             '-I.','gain.c','-o','GainProof.vst3/Contents/MacOS/GainProof'])
    command(['/usr/bin/clang','-std=c11','-arch','arm64','-O2','-I.','host.c',
             '-framework','CoreFoundation','-o','HostProof'])
    command(['/usr/bin/codesign','--force','--sign','-','--timestamp=none','GainProof.vst3'])
    command(['/usr/bin/codesign','--verify','--strict','GainProof.vst3'])
    command(['/usr/bin/codesign','--verify','--strict','HostProof'])
    return {f:hashlib.sha256((work/f).read_bytes()).hexdigest() for f in prior.ARTIFACTS}


def vectors(step):
    if type(step) is not int or not 0<=step<=3:raise ValueError('invalid test step')
    original=bytearray();expected=bytearray(b'CSG1'+bytes((step+1,0,0,0)))
    for i in range(FRAMES):
        samples=((i*19%65521-32760)/32768,(i*47%65519-32759)/32768)
        original.extend(struct.pack('<ff',*samples))
        expected.extend(struct.pack('<ff',*(x*(step+1)/4 for x in samples)))
    return bytes(original),bytes(expected)


def prove(work,pins):
    # The previous exact queue+state proof is re-run against this new host;
    # host candidate must pass both that proof and all copy-specific steps.
    receipt=prior.prove(work,pins)
    with tempfile.TemporaryDirectory(prefix='cut-vst3-parameter-copy-stage-') as d:
        stage=Path(d).resolve()
        for f,pin in pins.items():
            raw=prior.read_pinned(work/f,pin)
            path=stage/f;path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
            mode=0o500 if f in ('HostProof','GainProof.vst3/Contents/MacOS/GainProof') else 0o400
            fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,mode)
            with os.fdopen(fd,'wb') as out:out.write(raw)
        for step in range(4):
            original,expected=vectors(step)
            result=prior.run(stage,pins,['copy-step',str(step)],input_data=original)
            assert result.returncode==0 and not result.stderr and result.stdout==expected
        original,expected=vectors(2)
        result=prior.run(stage,pins,['copy-step-fail','2'],input_data=original)
        assert result.returncode==73 and result.stdout==expected
        try:prior.run(stage,pins,['copy-step-timeout','2'],timeout=1,input_data=original)
        except subprocess.TimeoutExpired as exc:assert exc.stdout==expected
        else:raise AssertionError('timeout accepted')
        for args,payload in ((['copy-step','4'],original),(['copy-step','2'],original[:-1]),
                             (['copy-step','2'],original+b'a'),(['copy-step','2'],struct.pack('<f',.1234567)+original[4:])):
            result=prior.run(stage,pins,args,input_data=payload)
            assert result.returncode!=0 and not result.stdout
        restored=prior.run(stage,pins,['copy-step','2'],input_data=original)
        assert restored.returncode==0 and not restored.stderr and restored.stdout==expected
    return {**receipt,'copyStepsExact':[0,1,2,3],'copyFrames':FRAMES,'copyInputRejected':4,
            'copyFailedAfterValidOutputRejected':True,'copyTimedOutAfterValidOutputRejected':True,
            'copyRetryExact':True,'nativeApplicationChanged':False}


def main(argv=None):
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--sdk-dir',type=Path,required=True)
    cli.add_argument('--register-fixed-parameter-copy',action='store_true',help='Only exact separately certified artifact pins after proof, isolated checkout.')
    args=cli.parse_args(argv)
    with tempfile.TemporaryDirectory(prefix='cut-vst3-parameter-copy-build-') as d:
        work=Path(d).resolve();pins=build(args.sdk_dir,work)
        receipt=prove(work,pins)
        receipt.update(artifactSha256=pins,officialSdkCommit=prior.SDK_COMMIT,
                       officialHeaderSha256=prior.SDK_HEADER_SHA,noticeSha256=prior.SDK_NOTICE_SHA)
        if args.register_fixed_parameter_copy:
            sys.path.insert(0,str(ROOT.parents[1]))
            import fixed_vst3_parameter_local
            fixed_vst3_parameter_local.register_certified_build(work,pins,(work/'SDK-NOTICE.txt').read_bytes())
            receipt['registeredFixedParameterCopy']=True
        print(json.dumps(receipt,sort_keys=True))


if __name__=='__main__':main()

"""Opt-in independent authored preset CLI witness; no output files or SDK.

Only the reviewed codec source is compiled in isolated trusted CPython child
processes. This source candidate has no native plugin/host access.
"""
from __future__ import annotations
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import sys

MODE='CUT_STUDIO_QA_AUTHORED_VSTPRESET_CLI_WITNESS'
PREFIX=Path('/opt/homebrew/Cellar/python@3.13/3.13.3/Frameworks/Python.framework/Versions/3.13')
EXE=PREFIX/'bin/python3.13'
SOURCE_SHA='8a49f0f260872a3f0d871418245089526149026a6db7d65aa7c10cdb8cf959a5'
CAP=4096
TIMEOUT=3
ERROR=b'AUTHORED_VSTPRESET_SCOPE\n'
START=bytes.fromhex('5653543301000000')+b'91D09C91CA16480CBBA784211956D903'+bytes.fromhex('4000000000000000')
END=bytes.fromhex('4c69737402000000436f6d7030000000000000000800000000000000436f6e7438000000000000000800000000000000')
FIXTURES=tuple(START+b'CSG1'+bytes((n,0,0,0))+b'CSE1'+bytes((n,0,0,0))+END for n in range(1,5))


def need(ok):
    if not ok:raise ValueError('AUTHORED_VSTPRESET_CLI_WITNESS_REFUSED')


def digest(raw):return hashlib.sha256(raw).hexdigest()


def boundary():
    flags=sys.flags
    need(sys.platform=='darwin' and os.uname().machine=='arm64' and sys.version_info[:3]==(3,13,3)
         and sys.implementation.name=='cpython' and Path(sys.executable).resolve(strict=True)==EXE
         and Path(sys._base_executable).resolve(strict=True)==EXE
         and all(Path(p)==PREFIX for p in (sys.prefix,sys.base_prefix,sys.exec_prefix,sys.base_exec_prefix))
         and flags.isolated==flags.no_site==flags.no_user_site==flags.dont_write_bytecode==flags.ignore_environment==1
         and flags.safe_path and not flags.optimize and 'site' not in sys.modules
         and sys.path==[str(PREFIX/'lib/python313.zip'),str(PREFIX/'lib/python3.13'),str(PREFIX/'lib/python3.13/lib-dynload')])


def source(root):
    path=root/'authored_vstpreset.py';st=root.lstat()
    need(root.is_absolute() and root==root.resolve(strict=True) and root.parent==Path('/private/tmp')
         and stat.S_ISDIR(st.st_mode) and st.st_uid==os.geteuid() and not st.st_mode&0o022)
    need(path==path.resolve(strict=True))
    stamp=lambda s:(s.st_dev,s.st_ino,s.st_uid,s.st_gid,s.st_mode,s.st_nlink,s.st_size,s.st_mtime_ns,s.st_ctime_ns)
    with os.fdopen(os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC),'rb') as f:
        before=os.fstat(f.fileno())
        need(stat.S_ISREG(before.st_mode) and before.st_uid==os.geteuid() and before.st_nlink==1
             and not before.st_mode&0o022 and 0<before.st_size<=16384)
        raw=f.read(16385)
        need(len(raw)==before.st_size and stamp(before)==stamp(os.fstat(f.fileno()))==stamp(path.lstat())
             and digest(raw)==SOURCE_SHA)
    return raw


def child_code(raw):
    need(type(raw) is bytes and digest(raw)==SOURCE_SHA)
    # Embed verified bytes rather than reopen a mutable script pathname in
    # the child. The codec has no file paths or external imports.
    return ('import sys,os\nfrom pathlib import Path\n'
            'assert sys.platform=="darwin" and os.uname().machine=="arm64" and sys.version_info[:3]==(3,13,3)\n'
            f'assert Path(sys.executable).resolve(strict=True)==Path({str(EXE)!r})\n'
            'assert sys.flags.isolated and sys.flags.no_site and sys.flags.no_user_site and sys.flags.ignore_environment and sys.flags.dont_write_bytecode and not sys.flags.optimize\n'
            'assert "site" not in sys.modules\n'
            f'exec(compile({raw!r},"authored_vstpreset.py","exec"),globals())')


def cases():
    for i,fixture in enumerate(FIXTURES):
        yield ('write',('write',str(i),'--approve-authored-preset-write'),b'',fixture,i)
        yield ('inspect',('inspect',digest(fixture),'--approve-authored-preset-inspect'),fixture,None,i)
    f=FIXTURES[1]
    yield ('refuse',('write','1'),b'',None,None)
    yield ('refuse',('inspect',digest(f)),f,None,None)
    yield ('refuse',('inspect','0'*64,'--approve-authored-preset-inspect'),f,None,None)
    for bad in (f[:39]+b'4'+f[40:],f[:60]+b'\x03'+f[61:],f+b'x'):
        yield ('refuse',('inspect',digest(bad),'--approve-authored-preset-inspect'),bad,None,None)


def expected_inspection(index):
    return {'format':'cut-studio.authored-vstpreset-inspection-v1','fileBytes':112,
            'processorClassId':'91D09C91CA16480CBBA784211956D903','containerVersion':1,
            'stepIndex':index,'linearGainNumerator':index+1,'linearGainDenominator':4,
            'componentControllerStateMatched':True,'authoredFixtureOnly':True,
            'externalPresetCompatibilityVerified':False,'pluginLoaded':False,
            'controllerMutated':False,'projectWritten':False,'grantsApproval':False}


def unique(pairs):
    out={}
    for k,v in pairs:need(k not in out);out[k]=v
    return out


def check(result,kind,fixture,index):
    need(type(result.stdout) is bytes and type(result.stderr) is bytes and
         len(result.stdout)<=CAP and len(result.stderr)<=CAP and type(result.returncode) is int)
    if kind=='refuse':need(result.returncode==1 and result.stdout==b'' and result.stderr==ERROR);return
    need(result.returncode==0 and result.stderr==b'')
    if kind=='write':need(result.stdout==fixture);return
    need(kind=='inspect' and result.stdout.endswith(b'\n'))
    parsed=json.loads(result.stdout,object_pairs_hook=unique);expected=expected_inspection(index)
    need(type(parsed) is dict and parsed.keys()==expected.keys() and
         all(type(parsed[k]) is type(v) and parsed[k]==v for k,v in expected.items()))


def observe(raw,root,runner=subprocess.run):
    code=child_code(raw);counts={'write':0,'inspect':0,'refuse':0}
    for kind,args,data,fixture,index in cases():
        need(len(data)<=113)
        result=runner([str(EXE),'-I','-S','-B','-c',code,*args],input=data,capture_output=True,
                      timeout=TIMEOUT,check=False,cwd=root,env={'PATH':'/usr/bin:/bin','LC_ALL':'C','LANG':'C'})
        check(result,kind,fixture,index);counts[kind]+=1
    need(counts=={'write':4,'inspect':4,'refuse':6})
    return {'format':'cut-studio.authored-vstpreset-cli-witness-v1','sourceSha256':SOURCE_SHA,
            'writeFixtureCount':4,'inspectFixtureCount':4,'refusedCount':6,
            'isolatedCLIObserved':True,'literalFixtureBytesMatched':True,'outputFilesRequested':False,
            'sdkLoaded':False,'pluginLoaded':False,'controllerMutated':False,'projectWritten':False,
            'externalPresetCompatibilityVerified':False,'publishingPermitted':False}


def main(argv=None):
    try:
        need((sys.argv[1:] if argv is None else argv)==['--approve-authored-preset-cli-witness']
             and os.environ.get(MODE)=='1')
        boundary();root=Path(__file__).resolve(strict=True).parent.parent;raw=source(root)
        report=observe(raw,root);need(source(root)==raw)
    except (ValueError,OSError,TypeError,subprocess.SubprocessError):
        print(json.dumps({'format':'cut-studio.authored-vstpreset-cli-witness-v1','status':'blocked',
                          'reason':'exact isolated authored CLI witness refused','isolatedCLIObserved':False}));return 1
    print(json.dumps(report,sort_keys=True));return 0


if __name__=='__main__':raise SystemExit(main())

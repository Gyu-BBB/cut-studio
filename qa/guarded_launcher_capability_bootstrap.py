"""Source-only bootstrap. Reviewer supplies exact commit and both source SHAs."""
import hashlib
import os
from pathlib import Path
import re
import stat
import subprocess
import sys

ROOT=Path('/private/tmp/cut-qa04-toolchain-capability-199')
QA=ROOT/'qa'
SELF=QA/'guarded_launcher_capability_bootstrap.py'
WITNESS=QA/'guarded_launcher_capability_actual.py'
PY=Path('/opt/homebrew/Cellar/python@3.13/3.13.3/Frameworks/Python.framework/Versions/3.13/bin/python3.13')
PREFIX=PY.parent.parent
MODE='CUT_STUDIO_QA_CAPABILITY_ACTUAL'
ERROR='CAPABILITY_BOOTSTRAP_REFUSED'
STAGE_PREFIX='CUT_CAPABILITY_STAGE:'
BOOTSTRAP_STAGES=('bootstrapEntry','bootstrapBoundary','selfPin','ownedStage','witnessPin')


def need(v):
    if not v:raise ValueError(ERROR)


def capture(path,pin):
    need(path.resolve(strict=True)==path)
    stamp=lambda s:(s.st_dev,s.st_ino,s.st_size,s.st_mode,s.st_uid,s.st_nlink,s.st_mtime_ns,s.st_ctime_ns)
    with os.fdopen(os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK),'rb') as f:
        before=os.fstat(f.fileno())
        need(stat.S_ISREG(before.st_mode) and before.st_uid==os.geteuid() and not before.st_mode&0o022
             and 0<before.st_size<=64*1024 and stamp(before)==stamp(path.lstat()))
        raw=f.read(64*1024+1)
        need(len(raw)==before.st_size and hashlib.sha256(raw).hexdigest()==pin
             and stamp(before)==stamp(os.fstat(f.fileno()))==stamp(path.lstat()))
        return raw


def clean_head(head):
    env={'PATH':'/usr/bin:/bin','LC_ALL':'C','LANG':'C','GIT_CONFIG_NOSYSTEM':'1',
         'GIT_CONFIG_GLOBAL':'/dev/null','GIT_OPTIONAL_LOCKS':'0'}
    base=['/usr/bin/git','--no-optional-locks','-c','core.fsmonitor=false','-c','core.untrackedCache=false','-c','core.hooksPath=/dev/null','-C',str(ROOT)]
    for args,expected in ((['rev-parse','--verify','HEAD'],head.encode()+b'\n'),
                          (['status','--porcelain=v1','--untracked-files=all'],b'')):
        result=subprocess.run([*base,*args],env=env,stdin=subprocess.DEVNULL,capture_output=True,timeout=5,check=False)
        need(result.returncode==0 and result.stdout==expected and not result.stderr)


def child_stage(name):
    need(name in BOOTSTRAP_STAGES)
    print(STAGE_PREFIX+name,file=sys.stderr,flush=True)


def main():
    child_mode=len(sys.argv)>1 and sys.argv[1]=='--child'
    if child_mode:child_stage('bootstrapEntry')
    need(len(sys.argv)==6 and sys.argv[1] in ('--parent','--child') and os.environ.get(MODE)=='1')
    mode,head,boot_pin,witness_pin,last=sys.argv[1:]
    need(re.fullmatch('[a-f0-9]{40}',head) is not None and all(re.fullmatch('[a-f0-9]{64}',p) is not None for p in (boot_pin,witness_pin)))
    flags=sys.flags
    need(Path(__file__)==SELF and Path.cwd()==ROOT and ROOT.resolve(strict=True)==ROOT and
         all(p.stat().st_uid==os.geteuid() and not p.stat().st_mode&0o022 for p in (ROOT,QA)) and
         sys.platform=='darwin' and os.uname().machine=='arm64' and
         sys.version_info[:3]==(3,13,3) and Path(sys.executable).resolve(strict=True)==PY and
         flags.isolated and flags.no_site and flags.no_user_site and flags.dont_write_bytecode and
         flags.ignore_environment and flags.safe_path and not flags.optimize and 'site' not in sys.modules and
         sys.path==[str(PREFIX/'lib/python313.zip'),str(PREFIX/'lib/python3.13'),str(PREFIX/'lib/python3.13/lib-dynload')])
    if child_mode:child_stage('bootstrapBoundary')
    capture(SELF,boot_pin)
    if child_mode:child_stage('selfPin')
    if mode=='--parent':
        need(last=='--approve-fixed-capability-actual')
        clean_head(head)
        args=[last]
    else:
        owned=Path(last)
        need(owned.parent==Path('/private/tmp') and owned.name.startswith('cut-capability-owned-')
             and owned.resolve(strict=True)==owned and owned.stat().st_uid==os.geteuid()
             and stat.S_IMODE(owned.stat().st_mode)==0o700)
        child_stage('ownedStage')
        args=['--child',last]
    raw=capture(WITNESS,witness_pin)
    if child_mode:child_stage('witnessPin')
    sys.argv=[str(WITNESS),*args]
    scope={'__name__':'__main__','__file__':str(WITNESS),'BOOTSTRAP_BINDING':(head,boot_pin,witness_pin)}
    exec(compile(raw,str(WITNESS),'exec'),scope)


if __name__=='__main__':
    try:main()
    except (ValueError,RuntimeError,OSError,subprocess.SubprocessError):raise SystemExit(ERROR) from None

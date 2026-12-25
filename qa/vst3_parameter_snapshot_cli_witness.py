"""Source-only opt-in isolated synthetic snapshot CLI witness; no plugin/data paths."""
from __future__ import annotations
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import sys

MODE='CUT_STUDIO_QA_VST3_SNAPSHOT_CLI_WITNESS'
PREFIX=Path('/opt/homebrew/Cellar/python@3.13/3.13.3/Frameworks/Python.framework/Versions/3.13')
EXE=PREFIX/'bin/python3.13'
PINS={'audio_plugin_parameter_contract.py':'a2e75837f7909877fc51a7c07eacb74ddb6c2d2897fa656ea2d5376c3ba83447',
      'audio_plugin_parameter_snapshot.py':'9c59ccf417a20693abfe87e19687d6dc943481f711d2e04178d18bff67bba8cf'}
INV='1'*64
CID='A1B2C3D4A1B2C3D4A1B2C3D4A1B2C3D4'
OTHER='B1B2C3D4A1B2C3D4A1B2C3D4A1B2C3D4'
APPROVAL='--approve-data-only-parameter-snapshot'
ERROR=b'VST3_PARAMETER_SNAPSHOT_SCOPE\n'
CAP=65536
TIMEOUT=3
FORMAT='cut-studio.vst3-parameter-snapshot-cli-witness-v1'


def need(ok):
    if not ok:raise ValueError('VST3_SNAPSHOT_CLI_WITNESS_REFUSED')


def canonical(value):return json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=True,allow_nan=False).encode('ascii')
def digest(raw):return hashlib.sha256(raw).hexdigest()


def boundary():
    f=sys.flags
    need(sys.platform=='darwin' and os.uname().machine=='arm64' and sys.version_info[:3]==(3,13,3)
         and sys.implementation.name=='cpython' and Path(sys.executable).resolve(strict=True)==EXE
         and Path(sys._base_executable).resolve(strict=True)==EXE
         and all(Path(p)==PREFIX for p in (sys.prefix,sys.base_prefix,sys.exec_prefix,sys.base_exec_prefix))
         and f.isolated==f.no_site==f.no_user_site==f.dont_write_bytecode==f.ignore_environment==1
         and f.safe_path and not f.optimize and 'site' not in sys.modules
         and sys.path==[str(PREFIX/'lib/python313.zip'),str(PREFIX/'lib/python3.13'),str(PREFIX/'lib/python3.13/lib-dynload')])


def sources(root):
    st=root.lstat();need(root.is_absolute() and root==root.resolve(strict=True) and root.parent==Path('/private/tmp')
                        and stat.S_ISDIR(st.st_mode) and st.st_uid==os.geteuid() and not st.st_mode&0o022)
    stamp=lambda s:(s.st_dev,s.st_ino,s.st_uid,s.st_gid,s.st_mode,s.st_nlink,s.st_size,s.st_mtime_ns,s.st_ctime_ns)
    result={}
    for name,pin in PINS.items():
        path=root/name;need(path==path.resolve(strict=True))
        with os.fdopen(os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC),'rb') as f:
            before=os.fstat(f.fileno())
            need(stat.S_ISREG(before.st_mode) and before.st_uid==os.geteuid() and before.st_nlink==1
                 and not before.st_mode&0o022 and 0<before.st_size<=CAP)
            raw=f.read(CAP+1)
            need(len(raw)==before.st_size and stamp(before)==stamp(os.fstat(f.fileno()))==stamp(path.lstat()) and digest(raw)==pin)
        result[name]=raw
    return result


def child_code(raw):
    need(type(raw) is dict and raw.keys()==PINS.keys() and all(type(v) is bytes and digest(v)==PINS[k] for k,v in raw.items()))
    # Execute only verified app-owned source bytes. No worktree on sys.path
    # or path reopening; install the exact dependency module in memory.
    return ('import sys,os,types\nfrom pathlib import Path\n'
            'assert sys.platform=="darwin" and os.uname().machine=="arm64" and sys.version_info[:3]==(3,13,3)\n'
            f'assert Path(sys.executable).resolve(strict=True)==Path({str(EXE)!r})\n'
            'assert sys.flags.isolated and sys.flags.no_site and sys.flags.no_user_site and sys.flags.ignore_environment and sys.flags.dont_write_bytecode and not sys.flags.optimize\n'
            'assert "site" not in sys.modules\n'
            'm=types.ModuleType("audio_plugin_parameter_contract");sys.modules[m.__name__]=m\n'
            f'exec(compile({raw["audio_plugin_parameter_contract.py"]!r},"audio_plugin_parameter_contract.py","exec"),m.__dict__)\n'
            f'exec(compile({raw["audio_plugin_parameter_snapshot.py"]!r},"audio_plugin_parameter_snapshot.py","exec"),globals())')


def declaration(count=3):
    return {'schema':'cut-studio.audio-parameter-declaration.v1','format':'vst3','addressScope':'global-only',
            'inventorySHA256':INV,'parameters':[{'id':i,'discreteSteps':3 if i==0 else 0,'defaultIndex':0,
              'readOnly':i==2,'automatable':i!=2} for i in range(count)]}


def values(nums):return [{'id':i,'valueIndex':v} for i,v in enumerate(nums)]


def binding(d,cid=CID):return {'format':'vst3','addressScope':'global-only','inventorySHA256':INV,
                               'declarationSHA256':digest(canonical(d)),'processorClassId':cid,'provenance':'operator-declared-only'}


def snapshot(d,rows,cid=CID):return canonical({'schema':'cut-studio.vst3-parameter-snapshot.v1',**binding(d,cid),'values':rows})


def expected_transfer(d,old,new,changes):
    bind=binding(d);inner={'schema':'cut-studio.audio-parameter-plan.v1','format':'vst3','addressScope':'global-only',
                          'inventorySHA256':INV,'declarationSHA256':bind['declarationSHA256'],'changes':changes}
    body={'schema':'cut-studio.vst3-parameter-snapshot-transfer.v1',**bind,
          'currentSnapshotSHA256':digest(old),'desiredSnapshotSHA256':digest(new),'noChanges':not changes,
          'changes':changes,'parameterPlanSHA256':digest(canonical(inner)) if changes else None}
    return canonical({**body,'transferPlanSHA256':digest(canonical(body)),
                      'operatorDeclarationOnly':True,'processorClassVerified':False,'inventoryDigestRechecked':False,
                      'parameterDiscoveryVerified':False,'actualStateVerified':False,'hostSupported':False,
                      'automationSupported':False,'workerExecuted':False,'projectWritten':False,'grantsApproval':False})


def export_args(d,cid=CID,approved=True):
    return ('export',INV,digest(canonical(d)),cid,*([APPROVAL] if approved else []))


def compare_args(d,old,new,cid=CID,approved=True,oldpin=None):
    return ('compare',INV,digest(canonical(d)),cid,oldpin or digest(old),digest(new),*([APPROVAL] if approved else []))


def export_body(d,rows):return canonical({'declaration':d,'values':rows})
def compare_body(d,old,new):return canonical({'declaration':d,'current':old.decode('ascii'),'desired':new.decode('ascii')})


def cases():
    d=declaration();a=values((0,0,7));b=values((1,125000,7));old=snapshot(d,a);new=snapshot(d,b)
    yield ('export',export_args(d),export_body(d,a),old)
    yield ('export',export_args(d),export_body(d,list(reversed(b))),new)
    changes=[{'id':0,'valueIndex':1,'normalizedNumerator':1,'normalizedDenominator':3},
             {'id':1,'valueIndex':125000,'normalizedNumerator':1,'normalizedDenominator':8}]
    yield ('compare',compare_args(d,old,new),compare_body(d,old,new),expected_transfer(d,old,new,changes))
    yield ('compare',compare_args(d,old,old),compare_body(d,old,old),expected_transfer(d,old,old,[]))
    badread=snapshot(d,values((1,125000,8)));badformat=new+b'\n'
    for args,body in ((export_args(d,approved=False),export_body(d,a)),
                      (export_args(d,cid=CID.lower()),export_body(d,a)),
                      (export_args(d),export_body(d,a[:-1])),
                      (compare_args(d,old,new,approved=False),compare_body(d,old,new)),
                      (compare_args(d,old,new,cid=OTHER),compare_body(d,old,new)),
                      (compare_args(d,old,new,oldpin='0'*64),compare_body(d,old,new)),
                      (compare_args(d,old,badread),compare_body(d,old,badread)),
                      (compare_args(d,old,badformat),compare_body(d,old,badformat))):
        yield ('refuse',args,body,None)
    big=declaration(35);before=snapshot(big,values([0]*35));after=snapshot(big,values([1,1,0]+[1]*32))
    yield ('refuse',compare_args(big,before,after),compare_body(big,before,after),None)


def check(result,kind,expected):
    need(type(result.stdout) is bytes and type(result.stderr) is bytes and len(result.stdout)<=CAP
         and len(result.stderr)<=CAP and type(result.returncode) is int)
    if kind=='refuse':need(result.returncode==1 and result.stdout==b'' and result.stderr==ERROR)
    else:need(kind in ('export','compare') and result.returncode==0 and result.stderr==b'' and result.stdout==expected)


def observe(raw,root,runner=subprocess.run):
    code=child_code(raw);counts={'export':0,'compare':0,'refuse':0}
    for kind,args,body,expected in cases():
        need(0<len(body)<=CAP)
        result=runner([str(EXE),'-I','-S','-B','-c',code,*args],input=body,capture_output=True,
                      timeout=TIMEOUT,check=False,cwd=root,env={'PATH':'/usr/bin:/bin','LC_ALL':'C','LANG':'C'})
        check(result,kind,expected);counts[kind]+=1
    need(counts=={'export':2,'compare':2,'refuse':9})
    return {'format':FORMAT,'sourcePins':PINS,'exportCount':2,'compareCount':2,'refusedCount':9,
            'isolatedCLIObserved':True,'exactCanonicalBytesMatched':True,'outputFilesRequested':False,
            'operatorDeclarationOnly':True,'sdkLoaded':False,'pluginLoaded':False,'actualStateVerified':False,
            'workerExecuted':False,'projectWritten':False,'publishingPermitted':False}


def main(argv=None):
    try:
        need((sys.argv[1:] if argv is None else argv)==['--approve-vst3-snapshot-cli-witness'] and os.environ.get(MODE)=='1')
        boundary();root=Path(__file__).resolve(strict=True).parent.parent;raw=sources(root)
        report=observe(raw,root);need(sources(root)==raw)
    except (ValueError,OSError,TypeError,subprocess.SubprocessError):
        print(json.dumps({'format':FORMAT,'status':'blocked','isolatedCLIObserved':False}));return 1
    print(json.dumps(report,sort_keys=True));return 0


if __name__=='__main__':raise SystemExit(main())

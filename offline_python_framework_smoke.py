"""Opt-in private CPython version-root sandbox smoke, not editor certification."""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time

import chunk_export_resource_guard as guard
import offline_private_relocator as reloc
import offline_python_framework_plan as framework
import offline_python_framework_stage as stage
from offline_python_home import MAX_BYTES, MAX_FILES, DYNLOAD
from offline_runtime_manifest import need, fields, fingerprint, HEX
from offline_private_runtime_smoke import owned_dir, owned_file, guard_checkpoint, SmokeGuardBlocked, evidence_binding

FORMAT='cut-studio.private-cpython-framework-smoke-v1'
EXECUTABLES=(framework.STUB,framework.APP)
MODULES=('encodings','json','asyncio','ssl','socket','subprocess','pathlib','ctypes','sqlite3','hashlib',
         'zipfile','gzip','tempfile','http.server','xml.etree.ElementTree','multiprocessing','decimal',
         '_ssl','_hashlib','_sqlite3','_ctypes','_socket','_struct','_bz2','_lzma','zlib','math',
         'select','binascii','unicodedata','_decimal','_posixsubprocess')
NATIVE_MODULES=MODULES[17:]
ZIP='lib/python313.zip'
CAP=256*1024


def load_pins(root,plan_file,plan_pin,receipt_pin):
    owned_dir(root);owned_dir(root.parent);owned_file(plan_file,0o600)
    receipt_file=root.parent/(root.name+'.'+stage.RECEIPT);owned_file(receipt_file,0o600)
    plan=reloc.read_plan(plan_file,plan_pin);receipt=reloc.read_plan(receipt_file,receipt_pin)
    need(plan['format']==framework.FORMAT and plan['status']=='eligible_private_framework_source_plan','exact eligible framework plan required')
    need(receipt['format']==stage.FORMAT and receipt['status']=='private_framework_version_root_static_verified','exact signed framework receipt required')
    need(all(receipt[k] is True for k in ('adHocNativeSignaturesVerified','embeddedAppSignatureVerified','versionRootStrictSignatureVerified')) and
         all(receipt[k] is False for k in ('completeFrameworkBundleSignatureVerified','runtimeExecuted','frameworkPathRuntimeVerified','independentRuntimeVerified','redistributionRightsVerified','publishingPermitted')),'private static-only receipt required')
    need(receipt['sourcePlanCanonicalSha256']==hashlib.sha256(json.dumps(plan,sort_keys=True,separators=(',',':')).encode()).hexdigest(),'framework receipt plan binding differs')
    need(receipt['versionRootName']==root.name and receipt['receiptName']==receipt_file.name and receipt['receiptPlacement']=='adjacent-to-signed-version-root','framework adjacent receipt binding differs')
    for key,value in [('rootFrameworkLibrary',framework.LIBRARY),('launcherStub',framework.STUB),('embeddedInterpreter',framework.APP),('stdlib',framework.STDLIB)]:
        need(receipt[key]==value==plan[key],'framework executable or standard library layout differs')
    dirs,files,native=stage.planned_destinations(plan)
    generated={stage.SIGNATURE_FILE:'generated-app-signature',stage.ROOT_SIGNATURE_FILE:'generated-version-root-signature'}
    expected_dirs=dirs|{stage.SIGNATURE_DIR,stage.ROOT_SIGNATURE_DIR};expected_files=set(files)|set(generated)
    need(set(receipt['directories'])==expected_dirs and len(receipt['directories'])==len(expected_dirs) and set(receipt['files'])==expected_files and len(expected_files)<MAX_FILES,'framework receipt inventory differs')
    need(receipt['nativeImages']==len(native),'framework receipt native count differs')
    total=0
    for name,record in receipt['files'].items():
        fields(record,('sha256','bytes','kind','sourceSha256'))
        need(isinstance(record['sha256'],str) and HEX.fullmatch(record['sha256']) and type(record['bytes']) is int and 0<=record['bytes']<=MAX_BYTES,'invalid framework receipt file pin')
        if name in generated:
            need(record['kind']==generated[name] and record['sourceSha256'] is None and 0<record['bytes']<=stage.MAX_RESOURCE_ENVELOPE,'invalid generated signature pin')
        else:
            need(record['kind']==files[name]['kind'] and record['sourceSha256']==files[name]['sourceSha256'],'framework receipt source pin differs')
            if record['kind']=='data':need(record['sha256']==record['sourceSha256'],'framework data pin changed from source')
        total+=record['bytes']
    need(total==receipt['outputBytes']<=MAX_BYTES and receipt['versionRootResourceEnvelopeSha256']==receipt['files'][stage.ROOT_SIGNATURE_FILE]['sha256'],'framework receipt total or seal differs')
    return plan,receipt,native


def verify_bytes(root,receipt):
    need(stage.snapshot_tree(root)==(set(receipt['directories']),set(receipt['files'])),'private framework inventory changed')
    for name,record in receipt['files'].items():
        path=root/name;owned_file(path,0o700 if record['kind']=='mach-o' else 0o600)
        sha,macho,_=fingerprint(path)
        need(sha==record['sha256'] and path.stat().st_size==record['bytes'] and macho==(record['kind']=='mach-o'),'private framework file pin changed')


def verify_static(root,plan_file,plan_pin,receipt_pin,runner=reloc.run,display_runner=stage.display_signature):
    plan,receipt,native=load_pins(root,plan_file,plan_pin,receipt_pin)
    verify_bytes(root,receipt)
    for name,record in native.items():
        path=root/name
        need(reloc.inspect(path,runner)==record['after'],'private framework native load graph changed')
        runner(['/usr/bin/codesign','--verify','--strict',str(path)])
    runner(['/usr/bin/codesign','--verify','--strict',str(root/stage.APP_BUNDLE)])
    stage.verify_version_root(root,receipt['versionRootResourceEnvelopeSha256'],runner,display_runner)
    verify_bytes(root,receipt)
    return plan,receipt


def legacy_roots(plan,root,requested):
    paths=[reloc.canonical(p).resolve(strict=True) for p in requested]
    need(paths and len(set(paths))==len(paths)<=8,'explicit legacy roots required')
    need(all(p.is_dir() and p!=Path('/') and not root.is_relative_to(p) and not p.is_relative_to(root) for p in paths),'legacy roots must be separate from private version-root')
    originals=[plan['sourceFrameworkVersionRoot'],*plan['trustedRoots'],*plan['nativeRecords'],*plan['resolvedAliases']]
    if Path('/opt/homebrew').exists():originals.append('/opt/homebrew')
    need(all(any(reloc.canonical(p).is_relative_to(r) for r in paths) for p in originals),'legacy roots do not cover source paths or Homebrew')
    return paths


def profile(root,receipt,scratch,denied):
    literal=lambda p:'(literal '+json.dumps(str(p))+')'
    dirs={root,scratch,*(root/name for name in receipt['directories'])}
    reads={Path('/'),Path('/dev/null'),*dirs,*(root/name for name in receipt['files'])}
    metadata=reads|{root/ZIP}|{parent for path in reads for parent in path.parents}
    system=' (subpath "/usr/lib") (subpath "/System/Library")'
    lines=['(version 1)','(deny default)','(deny network*)','(deny file-write*)',
           '(allow process-exec '+' '.join(literal(root/p) for p in EXECUTABLES)+')','(allow sysctl-read)',
           '(allow file-read-metadata '+' '.join(literal(p) for p in sorted(metadata))+system+')',
           '(allow file-read-data '+' '.join(literal(p) for p in sorted(reads))+system+')']
    for path in denied:lines.append('(deny file-read* process-exec (subpath '+json.dumps(str(path))+'))')
    return '\n'.join(lines)


SCRIPT=r'''
import importlib,json,os,sys,pathlib,errno
from pathlib import Path
root=Path(sys.argv[1])
read_witness,write_witness=map(Path,sys.argv[2:4])
assert sys.implementation.name=='cpython' and sys.version_info[:2]==(3,13)
assert sys.flags.isolated and sys.flags.no_site and sys.flags.dont_write_bytecode and sys.flags.ignore_environment and sys.flags.no_user_site
assert 'site' not in sys.modules
executables=(root/'bin/python3.13',root/'Resources/Python.app/Contents/MacOS/Python')
assert Path(sys.executable) in executables and Path(sys._base_executable) in executables
assert all(Path(value)==root for value in (sys.prefix,sys.base_prefix,sys.exec_prefix,sys.base_exec_prefix))
expected={root/'lib/python313.zip',root/'lib/python3.13',root/'lib/python3.13/lib-dynload'}
assert len(sys.path)==3 and {Path(p) for p in sys.path}==expected
def denied(call):
    try:call()
    except OSError as exc:
        assert exc.errno in (errno.EACCES,errno.EPERM)
    else:raise AssertionError('kernel denial missing')
def read():
    with read_witness.open('rb'):pass
def write():
    with write_witness.open('xb'):pass
denied(read);denied(write)
origins={}
for name in json.loads(sys.argv[5]):
    module=importlib.import_module(name);origin=module.__spec__.origin
    if origin in ('built-in','frozen'):origins[name]=origin
    else:
        assert origin and Path(origin).is_absolute() and Path(origin).is_relative_to(root)
        origins[name]=Path(origin).relative_to(root).as_posix()
assert 'site' not in sys.modules
import sqlite3,ssl,zlib,bz2,lzma,decimal,ctypes,socket,hashlib
def network():
    with socket.socket() as client:
        client.settimeout(.5);client.connect(('127.0.0.1',int(sys.argv[4])))
denied(network)
data=b'cut-studio-private-runtime-proof'
assert all(fn.decompress(fn.compress(data))==data for fn in (zlib,bz2,lzma))
assert hashlib.sha256(data).hexdigest()=='b9b293b863239c3eed179c2f20546e4a50453a50b1be9216ef50f19836a5a013'
assert str(decimal.Decimal('1.25')+decimal.Decimal('0.75'))=='2.00'
assert ctypes.sizeof(ctypes.c_int)==4 and socket.inet_aton('127.0.0.1')==bytes([127,0,0,1])
assert isinstance(ssl.OPENSSL_VERSION,str) and ssl.OPENSSL_VERSION
with sqlite3.connect(':memory:') as db:assert db.execute('select 6*7').fetchone()==(42,)
print(json.dumps({'version':list(sys.version_info[:3]),'origins':origins,'executable':Path(sys.executable).relative_to(root).as_posix(),
                  'baseExecutable':Path(sys._base_executable).relative_to(root).as_posix(),'prefixesPrivate':True,'isolatedPath':True,
                  'unrelatedReadDenied':True,'writeDenied':True,'ownedLoopbackDenied':True,'inMemoryChecks':True}))
'''


def verify_report(raw,receipt,plan):
    result=json.loads(raw)
    fields(result,('version','origins','executable','baseExecutable','prefixesPrivate','isolatedPath','unrelatedReadDenied','writeDenied','ownedLoopbackDenied','inMemoryChecks'))
    need(type(result['version']) is list and len(result['version'])==3 and result['version'][:2]==[3,13] and type(result['version'][2]) is int and result['version'][2]>=0,'unexpected copied Python version')
    need(result['executable'] in EXECUTABLES and result['baseExecutable'] in EXECUTABLES,'unexpected copied Python executable paths')
    need(all(result[k] is True for k in ('prefixesPrivate','isolatedPath','unrelatedReadDenied','writeDenied','ownedLoopbackDenied','inMemoryChecks')),'private Python runtime checks failed')
    need(type(result['origins']) is dict and set(result['origins'])==set(MODULES),'missing copied stdlib imports')
    explicit=set(plan['explicitNativeModules'])
    for name,origin in result['origins'].items():
        if name in NATIVE_MODULES:
            need(origin in explicit and Path(origin).parent.as_posix()==DYNLOAD and Path(origin).name.split('.')[0]==name and receipt['files'][origin]['kind']=='mach-o','native module did not load exact private image')
        elif origin not in ('built-in','frozen'):
            need(origin in receipt['files'] and origin.startswith(framework.STDLIB+'/') and receipt['files'][origin]['kind']=='data','stdlib module not sourced from pinned private files')
    return result


def guarded_python(root,receipt,scratch,profile_file,role,read_witness,write_witness,port):
    need(role in EXECUTABLES,'fixed copied framework executable required')
    verify_bytes(root,receipt)
    label='python-stub' if role==framework.STUB else 'python-embedded'
    guard_checkpoint(scratch,label,'before-start')
    env={'PATH':'/usr/bin:/bin','HOME':str(scratch),'TMPDIR':str(scratch),'LC_ALL':'C','LANG':'C'}
    need(Path('/usr/bin/sandbox-exec').is_file(),'required Seatbelt isolation unavailable')
    with tempfile.TemporaryFile(dir=scratch) as out,tempfile.TemporaryFile(dir=scratch) as err:
        proc=subprocess.Popen(['/usr/bin/nice','-n',str(guard.NICE),'/usr/bin/sandbox-exec','-f',str(profile_file),
                               str(root/role),'-I','-S','-B','-c',SCRIPT,str(root),str(read_witness),str(write_witness),str(port),json.dumps(MODULES)],
                              cwd=scratch,env=env,stdin=subprocess.DEVNULL,stdout=out,stderr=err)
        started=time.monotonic()
        try:
            while proc.poll() is None:
                need(time.monotonic()-started<=30,'private Python smoke timeout')
                guard_checkpoint(scratch,label,'child-active',proc.pid)
                need(os.fstat(out.fileno()).st_size<=CAP and os.fstat(err.fileno()).st_size<=CAP,'private Python smoke output budget exceeded')
                time.sleep(.1)
            guard_checkpoint(scratch,label,'after-exit')
            need(proc.returncode==0 and 0<os.fstat(out.fileno()).st_size<=CAP and os.fstat(err.fileno()).st_size==0,'private Python sandbox smoke failed')
            out.seek(0);return out.read(CAP+1)
        finally:
            if proc.poll() is None:proc.kill();proc.wait()


def smoke(root,plan_file,plan_pin,receipt_pin,denied,*,approve=False):
    need(sys.platform=='darwin' and os.uname().machine=='arm64' and approve is True and os.environ.get('CUT_STUDIO_QA_PRIVATE_PYTHON_FRAMEWORK_SMOKE')=='1','explicit private ARM64 framework smoke required')
    root=reloc.canonical(root);plan_file=reloc.canonical(plan_file)
    plan,receipt=verify_static(root,plan_file,plan_pin,receipt_pin)
    denied=legacy_roots(plan,root,denied)
    with tempfile.TemporaryDirectory(prefix='cut-private-python-smoke-') as tmp:
        parent=Path(tmp).resolve();scratch=parent/'scratch';scratch.mkdir(mode=0o700)
        read_witness=parent/'unrelated-sentinel';read_witness.write_bytes(b'owned synthetic witness')
        write_witness=scratch/'must-not-exist';profile_file=parent/'sandbox.sb'
        policy=profile(root,receipt,scratch,denied)
        need(len(policy.encode())<=2*1024**2,'private Python sandbox profile cap exceeded')
        profile_file.write_text(policy);profile_file.chmod(0o600)
        reports=[]
        for role in EXECUTABLES:
            with socket.socket() as listener:
                listener.bind(('127.0.0.1',0));listener.listen(1);listener.settimeout(.2)
                raw=guarded_python(root,receipt,scratch,profile_file,role,read_witness,write_witness,listener.getsockname()[1])
                reports.append(verify_report(raw,receipt,plan))
                try:connection,_=listener.accept()
                except TimeoutError:pass
                else:connection.close();raise ValueError('copied Python reached owned network sentinel')
            need(read_witness.read_bytes()==b'owned synthetic witness' and not write_witness.exists() and not list(scratch.iterdir()),'private Python wrote to witness or scratch')
        need(reports[0]['version']==reports[1]['version'] and reports[0]['origins']==reports[1]['origins'],'copied stub and embedded interpreter runtime differs')
        verify_static(root,plan_file,plan_pin,receipt_pin)
        return {'format':FORMAT,'status':'private_copied_cpython_framework_smoke_verified','pythonVersion':reports[0]['version'],
                'evidenceBinding':evidence_binding(plan_pin,receipt_pin,denied,root),'stub':reports[0],'embedded':reports[1],'nativeImportsVerified':len(NATIVE_MODULES),
                'pinnedFilesUnchanged':True,'legacyRootsDenyPolicy':True,'runtimeExecuted':True,
                'frameworkPathRuntimeVerified':True,'completeFrameworkBundleSignatureVerified':False,
                'independentEditorRuntimeVerified':False,'cleanMacVerified':False,'redistributionRightsVerified':False,'publishingPermitted':False}


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('private_version_root');p.add_argument('plan');p.add_argument('plan_sha256');p.add_argument('receipt_sha256')
    p.add_argument('--deny-original-root',action='append',required=True);p.add_argument('--approve-private-framework-smoke',action='store_true');a=p.parse_args(argv)
    base={'format':FORMAT,'status':'blocked','frameworkPathRuntimeVerified':False,'independentEditorRuntimeVerified':False,'cleanMacVerified':False,'redistributionRightsVerified':False,'publishingPermitted':False}
    try:result=smoke(a.private_version_root,a.plan,a.plan_sha256,a.receipt_sha256,a.deny_original_root,approve=a.approve_private_framework_smoke)
    except SmokeGuardBlocked as e:
        print(json.dumps(dict(base,reason=str(e),resourceGuard=e.evidence)));return 1
    except (ValueError,OSError,TypeError,KeyError,subprocess.SubprocessError,RecursionError):
        print(json.dumps(dict(base,reason='private Python framework verification failed')));return 1
    print(json.dumps(result,indent=2));return 0

if __name__=='__main__':sys.exit(main())

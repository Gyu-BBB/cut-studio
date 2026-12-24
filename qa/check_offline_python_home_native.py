"""Later explicit prepared-Python import self-test; no default execution.

Run only after private home static proof, in a quiet Mac session using the
exact separately approved, pinned local interpreter and native modules.
"""
import argparse
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import offline_python_home as home_tool
import chunk_export_resource_guard as guard

SMOKE=r'''
import importlib,json,os,sys,pathlib,hashlib
from pathlib import Path
root=Path(sys.argv[1]).resolve(strict=True)
witness=Path(sys.argv[2])
assert sys.version_info[:2]==(3,13) and sys.implementation.name=='cpython'
assert Path(sys.executable).resolve(strict=True)==root/'bin/python3.13'
assert Path(sys.prefix).resolve(strict=True)==root and Path(sys.base_prefix).resolve(strict=True)==root
assert sys.flags.isolated and sys.flags.no_site and sys.flags.dont_write_bytecode
assert all(Path(p).is_absolute() and Path(p).resolve().is_relative_to(root) for p in sys.path)
try:
    with witness.open('rb'):pass
except PermissionError: pass
else: raise AssertionError('legacy source read not denied')
selected=('encodings','json','asyncio','ssl','socket','subprocess','pathlib','ctypes','sqlite3','hashlib',
          'zipfile','gzip','tempfile','http.server','xml.etree.ElementTree','multiprocessing','decimal',
          '_ssl','_hashlib','_sqlite3','_ctypes','_socket','_struct','_bz2','_lzma','zlib','math',
          'select','binascii','unicodedata','_decimal','_posixsubprocess')
origins={}
for name in selected:
    module=importlib.import_module(name);origin=module.__spec__.origin
    if origin in ('built-in','frozen'):origins[name]=origin
    else:
        assert origin and Path(origin).resolve(strict=True).is_relative_to(root),name
        origins[name]=str(Path(origin).resolve().relative_to(root))
import sqlite3,ssl,zlib,bz2,lzma,decimal,ctypes,socket
text=b'cut-studio-private-runtime-proof'
assert all(fn.decompress(fn.compress(text))==text for fn in (zlib,bz2,lzma))
assert hashlib.sha256(text).hexdigest()=='b9b293b863239c3eed179c2f20546e4a50453a50b1be9216ef50f19836a5a013'
assert str(decimal.Decimal('1.25')+decimal.Decimal('0.75'))=='2.00'
assert ctypes.sizeof(ctypes.c_int)==4 and socket.inet_aton('127.0.0.1')==bytes([127,0,0,1])
assert isinstance(ssl.OPENSSL_VERSION,str) and ssl.OPENSSL_VERSION
with sqlite3.connect(':memory:') as db:assert db.execute('select 6*7').fetchone()==(42,)
print(json.dumps({'version':list(sys.version_info[:3]),'origins':origins,'legacyReadDenied':True,
                  'isolatedPath':True,'inMemoryChecks':True},sort_keys=True))
'''


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('private_home');parser.add_argument('manifest');parser.add_argument('sha256')
    parser.add_argument('--deny-original-root',action='append',required=True)
    parser.add_argument('--deny-witness',required=True)
    parser.add_argument('--approve-private-local-import-smoke',action='store_true')
    args=parser.parse_args(argv)
    if sys.platform!='darwin' or not args.approve_private_local_import_smoke or os.environ.get('CUT_STUDIO_QA_OFFLINE_PYTHON_SMOKE')!='1':
        raise RuntimeError('explicit isolated private Python import QA required')
    home=home_tool.canonical(args.private_home)
    if home!=home.resolve(strict=True) or stat.S_IMODE(home.stat().st_mode)!=0o700 or home.stat().st_uid!=os.geteuid():
        raise ValueError('owner-private prepared home required')
    denied=[home_tool.canonical(x).resolve(strict=True) for x in args.deny_original_root]
    if any(x==Path('/') or home.is_relative_to(x) or x.is_relative_to(home) for x in denied):raise ValueError('separate legacy roots required')
    witness=home_tool.canonical(args.deny_witness)
    if not witness.is_file() or not any(witness.resolve(strict=True).is_relative_to(x) for x in denied):raise ValueError('existing legacy file witness required')
    if Path('/opt/homebrew').exists() and not any(Path('/opt/homebrew').is_relative_to(x) for x in denied):raise ValueError('deny installed Homebrew root explicitly')
    manifest=home_tool.read_manifest(args.manifest,args.sha256)
    checked=home_tool.verify(home,manifest)
    # No copied program is called unless both explicit approvals above are present.
    with tempfile.TemporaryDirectory(prefix='cut-python-import-smoke-') as tmp:
        private=Path(tmp).resolve();guard.enforce(guard.sample(private),True)
        for name,r in checked['files'].items():
            if r['kind']=='mach-o':subprocess.run(['/usr/bin/codesign','--verify','--strict',str(home/name)],check=True,timeout=10)
        policy='(version 1)\n(allow default)\n(deny network*)\n(deny file-write*)\n'
        for root in denied:policy+='(deny file-read* process-exec (subpath '+json.dumps(str(root))+'))\n'
        env={'HOME':str(private),'TMPDIR':str(private),'PATH':'/usr/bin:/bin','LC_ALL':'C','LANG':'C'}
        guard.enforce(guard.sample(private),True)
        result=subprocess.run(['/usr/bin/sandbox-exec','-p',policy,str(home/checked['entry']),'-I','-S','-B','-c',SMOKE,str(home),str(witness)],
                              env=env,cwd=private,stdin=subprocess.DEVNULL,capture_output=True,timeout=30,check=True)
        if len(result.stdout)>65536:raise ValueError('unexpected smoke output')
        report=json.loads(result.stdout)
        assert report['legacyReadDenied'] and report['isolatedPath'] and report['inMemoryChecks']
        for origin in report['origins'].values():
            if origin not in ('built-in','frozen'):assert origin in checked['files']
        home_tool.verify(home,checked)
        print(json.dumps({'status':'private_prepared_python_stdlib_imports_verified','pythonVersion':report['version'],
                          'importedModules':len(report['origins']),'legacyReadDenied':True,'noNetworkOrFileWritesPolicy':True,
                          'manifestUnchanged':True,'independentEditorRuntimeVerified':False,
                          'redistributionRightsVerified':False,'publishingPermitted':False},indent=2))

if __name__=='__main__':main()

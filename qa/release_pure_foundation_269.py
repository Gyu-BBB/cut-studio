"""Held exact 16-method foundation regression; disposable hosted runner only."""
import errno, hashlib, importlib.abc, importlib.util, io, json, os, platform
import resource, socket, stat, subprocess, sys, unittest
from pathlib import Path

BASE='2c1369f10b0c8f4faaa79073b5c43809e66c7d22'
PIN='d6aa161a74e6453398572de227c49a498c6598db8f441a5d4a107ca58e90cc1d'
FILES=('clip_groups.py','edit_preflight.py','marker_placement.py','marker_range.py',
       'project_notes.py','sequence_still_clock.py','qa/test_clip_groups_native.py',
       'qa/test_marker_range.py','qa/test_project_notes.py','qa/test_sequence_still_clock.py',
       'server.py','static/editor.js','static/index.html','static/project-notes.js')
TEST_MODULES=('qa.test_sequence_still_clock','qa.test_clip_groups_native','qa.test_marker_range','qa.test_project_notes')
CAP=4*1024*1024

def need(ok):
    if not ok:raise ValueError('foundation refused')

def sha(raw):return hashlib.sha256(raw).hexdigest()
def unique(pairs):
    out=dict(pairs);need(len(out)==len(pairs));return out

def capture(root,rel):
    path=root/rel;need(path.resolve(strict=True)==path)
    fd=os.open(path,os.O_RDONLY|os.O_NONBLOCK|os.O_NOFOLLOW|os.O_CLOEXEC)
    try:
        a=os.fstat(fd);need(stat.S_ISREG(a.st_mode) and a.st_uid==os.geteuid() and not a.st_mode&0o022 and a.st_nlink==1 and 0<a.st_size<=CAP)
        stamp=lambda x:(x.st_dev,x.st_ino,x.st_uid,x.st_mode,x.st_nlink,x.st_size,x.st_mtime_ns,x.st_ctime_ns)
        with os.fdopen(fd,'rb',closefd=False) as f:data=f.read(a.st_size+1)
        need(len(data)==a.st_size and stamp(a)==stamp(os.fstat(fd))==stamp(path.lstat()))
        return data
    finally:os.close(fd)

def pinned(root):
    raw=capture(root,'qa/release_pure_foundation_269_pins.json');need(sha(raw)==PIN)
    manifest=json.loads(raw,object_pairs_hook=unique)
    need(set(manifest)=={'product','files','tests'} and manifest['product']==BASE
         and tuple(sorted(manifest['files']))==tuple(sorted(FILES)) and type(manifest['tests']) is list
         and len(manifest['tests'])==len(set(manifest['tests']))==16)
    captured={name:capture(root,name) for name in FILES}
    need(all(sha(captured[name])==manifest['files'][name] for name in FILES))
    return manifest,captured

def deny_network():
    with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as sock:
        try:sock.bind(('127.0.0.1',0))
        except OSError as exc:need(exc.errno in (errno.EPERM,errno.EACCES))
        else:raise ValueError('network denial not demonstrated')

CHILD="import errno,socket\ns=socket.socket(socket.AF_INET,socket.SOCK_STREAM)\ntry:\n s.bind(('127.0.0.1',0))\nexcept OSError as e:\n raise SystemExit(0 if e.errno in (errno.EPERM,errno.EACCES) else 2)\nelse:\n raise SystemExit(3)\nfinally:\n s.close()"
def child_denied():
    result=subprocess.run([sys.executable,'-I','-S','-B','-c',CHILD],stdin=subprocess.DEVNULL,
                          stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=5,check=False)
    need(result.returncode==0 and result.stdout==result.stderr==b'')

class Loader(importlib.abc.InspectLoader):
    def __init__(self,root,name,rel,raw):self.root=root;self.name=name;self.rel=rel;self.raw=raw
    def is_package(self,name):return False
    def get_filename(self,name):
        need(name==self.name);return str(self.root/self.rel)
    def get_source(self,name):
        need(name==self.name);return importlib.util.decode_source(self.raw)
    def get_code(self,name):
        need(name==self.name);return compile(self.raw,self.get_filename(name),'exec',dont_inherit=True)

class Finder(importlib.abc.MetaPathFinder):
    def __init__(self,root,captured):
        self.root=root
        self.modules={rel.removesuffix('.py').replace('/','.'):(rel,captured[rel])
                      for rel in FILES if rel.endswith('.py') and rel!='server.py'}
    def find_spec(self,name,path=None,target=None):
        if name=='qa':
            spec=importlib.util.spec_from_loader(name,loader=None,is_package=True);spec.submodule_search_locations=[];return spec
        if name in self.modules:
            rel,raw=self.modules[name];loader=Loader(self.root,name,rel,raw)
            return importlib.util.spec_from_file_location(name,str(self.root/rel),loader=loader)
        if name.startswith('qa.') or name in ('server','edit_split_copy'):
            raise ModuleNotFoundError('source module not in exact admitted closure')
        return None

def main():
    need(len(sys.argv)==3 and os.environ.get('CUT_RELEASE_PURE_FOUNDATION_269')=='1')
    root=Path(sys.argv[1]);expected=Path(sys.argv[2])
    need(root.is_absolute() and root.resolve(strict=True)==root and expected.is_absolute()
         and expected.resolve(strict=True)==Path(sys.executable).resolve(strict=True)
         and sys.version_info[:3]==(3,13,17) and platform.system()=='Darwin' and platform.machine()=='arm64'
         and sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode and not sys.flags.optimize)
    need(not any(str(root) in entry for entry in sys.path) and 'qa' not in sys.modules)
    print('FOUNDATION_STAGE environment',flush=True)
    # No automatic installs or unreviewed helper processes. stdlib only.
    resource.setrlimit(resource.RLIMIT_CPU,(30,30))
    resource.setrlimit(resource.RLIMIT_FSIZE,(65536,65536))
    print('FOUNDATION_STAGE resourceLimits',flush=True)
    deny_network();print('FOUNDATION_STAGE parentNetworkDenied',flush=True)
    child_denied();print('FOUNDATION_STAGE childNetworkDenied',flush=True)
    manifest,captured=pinned(root);print('FOUNDATION_STAGE sourcePins',flush=True)
    finder=Finder(root,captured);need(not set(finder.modules)&set(sys.modules));sys.meta_path.insert(0,finder)
    loaded={name:importlib.import_module(name) for name in TEST_MODULES}
    print('FOUNDATION_STAGE exactModulesLoaded',flush=True)
    suite=unittest.TestSuite()
    for name in manifest['tests']:
        module,cls,method=name.rsplit('.',2)
        need(module in loaded and method.startswith('test_'))
        klass=getattr(loaded[module],cls);need(issubclass(klass,unittest.TestCase) and method in klass.__dict__)
        suite.addTest(klass(method))
    need(tuple(t.id() for t in suite)==tuple(manifest['tests']) and suite.countTestCases()==16)
    print('FOUNDATION_STAGE exactMethodIds',flush=True)
    output=io.StringIO()
    result=unittest.TextTestRunner(stream=output,verbosity=0).run(suite)
    print('FOUNDATION_STAGE suiteReturned',flush=True)
    need(not any(x in sys.modules for x in ('server','edit_split_copy')))
    print('FOUNDATION_STAGE forbiddenModulesAbsent',flush=True)
    need(pinned(root)==(manifest,captured));print('FOUNDATION_STAGE postSourcePins',flush=True)
    deny_network();print('FOUNDATION_STAGE postNetworkDenied',flush=True)
    ok=result.wasSuccessful() and result.testsRun==16 and not result.skipped and not result.expectedFailures and not result.unexpectedSuccesses
    print(json.dumps({'product':BASE,'tests':result.testsRun,'expected':16,'failures':len(result.failures),
        'errors':len(result.errors),'skipped':len(result.skipped),'passed':ok,'networkParentAndChildDenied':True,
        'exactSourcePinned':True,'actualNativeMedia':False,'browser':False,'mcpSdk':False,'fullRegression':False},sort_keys=True))
    return 0 if ok else 1

if __name__=='__main__':
    try:raise SystemExit(main())
    except (ValueError, OSError, ImportError, subprocess.SubprocessError, TypeError, AttributeError):
        raise SystemExit('RELEASE_PURE_FOUNDATION_REFUSED') from None

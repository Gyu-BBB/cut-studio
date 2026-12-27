"""Stdlib-only exact source bootstrap, before any repo import or bytecode lookup."""
import hashlib,importlib.abc,importlib.util,json,os,re,stat,subprocess,sys
from pathlib import Path
ROOT=Path('/private/tmp/cut-combined-group-vignette-smoke-268')
MANIFEST='af51a1df6d92c7e3b9530b9e15d5a2e397f350758bd32a7c11ebbeb307e145b0'
INVENTORY='3cc36c646692f25a3240352c4d652bfc4d51ee014cb555f1b90d87ea5e95b49d'
PIN_COUNT=2399
RUNTIME={
 '/opt/homebrew/bin/node':('/opt/homebrew/Cellar/node/23.11.0/bin/node','01ca46d5dbf4e6fd39e2cca6154b24e867fae029512b125b1b108ecfbcc1b462'),
 '/opt/homebrew/bin/python3':('/opt/homebrew/Cellar/python@3.13/3.13.3/Frameworks/Python.framework/Versions/3.13/bin/python3.13','34af8eed630f46919dcb77457077ae3564f7cd25f5d83c56530e64d00de78804'),
 '/opt/homebrew/bin/ffmpeg':('/opt/homebrew/Cellar/ffmpeg/7.1.1_2/bin/ffmpeg','48cc76fa936aec61e6459da4366ad8d99da34e4a7f98be66ff5a9130d8ab366f'),
 '/opt/homebrew/bin/ffprobe':('/opt/homebrew/Cellar/ffmpeg/7.1.1_2/bin/ffprobe','28c9fe73413260e2ea4eba2e7ab58f80dcc2e81c5f6f85477bc74c17904b9865'),
 '/usr/bin/nice':('/usr/bin/nice','76ae04ad36346d339fd77a9d290d0777ececdfa642e0d2f4c1cc9781873efe15'),
 '/System/Library/Fonts/Supplemental/Arial.ttf':('/System/Library/Fonts/Supplemental/Arial.ttf','525979822591a3447cfc49d943d6f7683508e25543407871c0ed8fed05fd2bd9'),
 '/usr/bin/sandbox-exec':('/usr/bin/sandbox-exec','5979d92a67df6cd1a8e3d3ffdcbc8d98107a049b52012ad96cc6aa1e8525d350'),
 '/System/Library/ColorSync/Profiles/sRGB Profile.icc':('/System/Library/ColorSync/Profiles/sRGB Profile.icc','2b3aa1645779a9e634744faf9b01e9102b0c9b88fd6deced7934df86b949af7e')}
BOOTSTRAP_CODE="import hashlib,os,stat,sys; p='/private/tmp/cut-combined-group-vignette-smoke-268/qa/combined_smoke_http_bootstrap.py'; f=os.open(p,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK); a=os.fstat(f); assert stat.S_ISREG(a.st_mode) and a.st_uid==os.geteuid() and not a.st_mode&0o022 and a.st_nlink==1 and 0<a.st_size<=4194304; h=os.fdopen(f,'rb',closefd=False); b=h.read(a.st_size+1); h.close(); z=os.fstat(f); os.close(f); k=lambda t:(t.st_dev,t.st_ino,t.st_uid,t.st_mode,t.st_nlink,t.st_size,t.st_mtime_ns,t.st_ctime_ns); assert len(b)==a.st_size and k(a)==k(z)==k(os.lstat(p)) and hashlib.sha256(b).hexdigest()==os.environ['CUT_COMBINED_SMOKE_BOOTSTRAP_PIN']; exec(compile(b,p,'exec'),{'__name__':'__main__','__file__':p})"

def need(ok):
    if not ok:raise ValueError('COMBINED_SMOKE_BOOTSTRAP_REFUSED')
def sha(b):return hashlib.sha256(b).hexdigest()
def unique(pairs):
    d=dict(pairs);need(len(d)==len(pairs));return d

def read(path):
    need(path.resolve(strict=True)==path)
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    try:
        a=os.fstat(fd);need(stat.S_ISREG(a.st_mode) and a.st_uid==os.geteuid() and not a.st_mode&0o022 and a.st_nlink==1 and 0<a.st_size<=4*1024*1024)
        stamp=lambda s:(s.st_dev,s.st_ino,s.st_uid,s.st_mode,s.st_nlink,s.st_size,s.st_mtime_ns,s.st_ctime_ns)
        with os.fdopen(fd,'rb',closefd=False) as f:b=f.read(a.st_size+1)
        need(len(b)==a.st_size and stamp(a)==stamp(os.fstat(fd))==stamp(path.lstat()));return b
    finally:os.close(fd)

def inventory_gate(root,names):
    # Exact ordinary file/dir namespace, no symlinks, caches or extra
    # ignored artifacts. .git is an ordinary worktree pointer, not walked.
    need(type(names)is list and names==sorted(set(names)) and all(type(n)is str and n and not n.startswith('/') and '..' not in Path(n).parts and n!='.git' for n in names))
    expected=set(names)|{'.git'}
    directories={str(parent) for n in names for parent in Path(n).parents if str(parent)!='.'}
    files=set();seen_dirs=set();flags=os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC
    identity=lambda st:(st.st_dev,st.st_ino,st.st_uid,st.st_mode,st.st_nlink,st.st_mtime_ns,st.st_ctime_ns)
    rootfd=os.open(root,flags)
    try:
        def visit(fd,prefix):
            before=os.fstat(fd)
            for name in os.listdir(fd):
                rel=prefix+'/'+name if prefix else name
                st=os.stat(name,dir_fd=fd,follow_symlinks=False)
                if stat.S_ISDIR(st.st_mode):
                    need(rel in directories and name!='__pycache__' and st.st_uid==os.geteuid() and not st.st_mode&0o022)
                    child=os.open(name,flags,dir_fd=fd)
                    try:
                        need(identity(os.fstat(child))==identity(st))
                        visit(child,rel)
                        need(identity(os.fstat(child))==identity(st)==identity(os.stat(name,dir_fd=fd,follow_symlinks=False)))
                    finally:os.close(child)
                    seen_dirs.add(rel)
                else:
                    need(rel in expected and stat.S_ISREG(st.st_mode) and st.st_uid==os.geteuid() and st.st_nlink==1 and not st.st_mode&0o022
                         and Path(name).suffix.lower() not in ('.pyc','.pyo','.so','.pyd','.dylib'))
                    files.add(rel)
            need(identity(before)==identity(os.fstat(fd)))
        rootstat=root.lstat();need(identity(rootstat)==identity(os.fstat(rootfd)))
        visit(rootfd,'');need(identity(root.lstat())==identity(os.fstat(rootfd))==identity(rootstat))
    finally:os.close(rootfd)
    need(files==expected and seen_dirs==directories)

def git_head():
    # The only Git operation: read HEAD using exact trusted binary. No
    # status/index refresh, diff, show, filters, hooks, or Git child.
    env={'PATH':'/usr/bin:/bin','HOME':'/var/empty','LC_ALL':'C','LANG':'C','GIT_CONFIG_NOSYSTEM':'1','GIT_CONFIG_GLOBAL':'/dev/null','GIT_OPTIONAL_LOCKS':'0'}
    return subprocess.check_output(['/usr/bin/git','-c','core.fsmonitor=false','-c','core.untrackedCache=false','-c','core.hooksPath=/dev/null','-C',str(ROOT),'rev-parse','HEAD'],env=env,stderr=subprocess.DEVNULL,timeout=10).decode().strip()

def bind(*,parent):
    need(ROOT.resolve(strict=True)==ROOT and ROOT.stat().st_uid==os.geteuid() and not ROOT.stat().st_mode&0o022)
    head=os.environ.get('CUT_COMBINED_SMOKE_EXACT_HEAD','');need(re.fullmatch('[0-9a-f]{40}',head))
    if parent:need(git_head()==head)
    own='qa/combined_smoke_http_bootstrap.py';manifest_name='qa/combined_smoke_http_source_pins.json';inventory_name='qa/combined_smoke_http_tracked_inventory.json'
    names_raw=read(ROOT/inventory_name);need(sha(names_raw)==INVENTORY)
    names=json.loads(names_raw);inventory_gate(ROOT,names)
    raw=read(ROOT/manifest_name);need(sha(raw)==MANIFEST)
    d=json.loads(raw,object_pairs_hook=unique)
    # Demo media is metadata-presence only; never open or hash it here.
    demo={'examples/demo/01-orbit.mp4','examples/demo/02-lanes.mp4','examples/demo/03-export.mp4','examples/demo/04-title.png','examples/demo/05-score.wav'}
    need(demo<=set(names) and {n for n in names if Path(n).suffix.lower() in ('.wav','.mp4','.png')}==demo)
    nonmedia=set(names)-demo
    need(type(d)is dict and set(d)==nonmedia-{own,manifest_name,inventory_name} and len(d)==PIN_COUNT)
    captured={}
    for name,pin in d.items():
        need(re.fullmatch('[0-9a-f]{64}',pin))
        b=read(ROOT/name);need(sha(b)==pin);captured[name]=b
    own_bytes=read(ROOT/own);need(sha(own_bytes)==os.environ.get('CUT_COMBINED_SMOKE_BOOTSTRAP_PIN'))
    for name,(target,pin) in RUNTIME.items():
        path=Path(name);need(path.resolve(strict=True)==Path(target) and sha(path.read_bytes())==pin)
    inventory_gate(ROOT,names)
    return captured

class Loader(importlib.abc.InspectLoader):
    def __init__(self,name,rel,raw):self.name=name;self.rel=rel;self.raw=raw
    def get_source(self,fullname):need(fullname==self.name);return importlib.util.decode_source(self.raw)
    def get_filename(self,fullname):need(fullname==self.name);return str(ROOT/self.rel)
    def get_code(self,fullname):need(fullname==self.name);return compile(self.raw,self.get_filename(fullname),'exec',dont_inherit=True)
    def is_package(self,fullname):return False

class RepoFinder(importlib.abc.MetaPathFinder):
    def __init__(self,captured):
        self.modules={}
        for name,raw in captured.items():
            path=Path(name)
            if path.suffix!='.py':continue
            bits=path.with_suffix('').parts
            if all(x.isidentifier() for x in bits):self.modules['.'.join(bits)]=(name,raw)
        self.modules['seatbelt_loopback_child']=self.modules['qa.seatbelt_loopback_child']
    def find_spec(self,fullname,path=None,target=None):
        if fullname=='qa':
            spec=importlib.util.spec_from_loader('qa',loader=None,is_package=True);spec.submodule_search_locations=[];return spec
        if fullname in self.modules:
            rel,raw=self.modules[fullname];loader=Loader(fullname,rel,raw)
            return importlib.util.spec_from_file_location(fullname,str(ROOT/rel),loader=loader)
        if fullname.startswith('qa.'):raise ModuleNotFoundError('unapproved repository module')
        return None

def main():
    need(sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode and not sys.flags.optimize and sys.version_info[:3]==(3,13,3) and Path(sys.executable).resolve()==Path(RUNTIME['/opt/homebrew/bin/python3'][0]))
    need(sys.platform=='darwin' and os.uname().machine=='arm64')
    need(os.environ.get('CUT_STUDIO_QA_GUARDED_COMBINED_SMOKE_HTTP')=='1')
    mode=sys.argv[1:];need(mode in (['parent'],['control']) or len(mode)==2 and mode[0] in ('fixture','serve'))
    need(not any(str(ROOT) in x for x in sys.path));parent=mode==['parent'];captured=bind(parent=parent);finder=RepoFinder(captured)
    need(not set(finder.modules)&set(sys.modules));sys.meta_path.insert(0,finder)
    sys._cut_vignette_native_source=lambda name:captured[name]
    sys._cut_combined_smoke_binding=lambda:need(bind(parent=parent)==captured)
    sys._cut_combined_smoke_bootstrap_code=BOOTSTRAP_CODE
    import runpy
    wrapper='qa.guarded_combined_smoke_http'
    fixture='qa.combined_smoke_http_fixture'
    if mode==['parent']:sys.argv=sys.argv[:1];runpy.run_module(wrapper,run_name='__main__',alter_sys=True)
    elif mode==['control']:sys.argv=[sys.argv[0],'--child'];runpy.run_module('qa.seatbelt_loopback_child',run_name='__main__',alter_sys=True)
    else:sys.argv=[sys.argv[0],'--'+mode[0],mode[1]];runpy.run_module(fixture,run_name='__main__',alter_sys=True)
if __name__=='__main__':
    try:main()
    except (ValueError,OSError,subprocess.SubprocessError,ImportError):raise SystemExit('COMBINED_SMOKE_BOOTSTRAP_REFUSED') from None

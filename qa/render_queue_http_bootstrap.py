"""Stdlib-only exact source bootstrap, before any repo import or bytecode lookup."""
import hashlib,importlib.abc,importlib.util,json,os,re,stat,subprocess,sys
from pathlib import Path
ROOT=Path('/private/tmp/cut-render-queue-http-225')
MANIFEST='6260bf74aba4c9bf9e7d83faf5adf84749fa3e678ab95c718b3442953a7a439b'
RUNTIME={
 '/opt/homebrew/bin/python3':('/opt/homebrew/Cellar/python@3.13/3.13.3/Frameworks/Python.framework/Versions/3.13/bin/python3.13','34af8eed630f46919dcb77457077ae3564f7cd25f5d83c56530e64d00de78804'),
 '/opt/homebrew/bin/node':('/opt/homebrew/Cellar/node/23.11.0/bin/node','01ca46d5dbf4e6fd39e2cca6154b24e867fae029512b125b1b108ecfbcc1b462'),
 '/opt/homebrew/bin/ffmpeg':('/opt/homebrew/Cellar/ffmpeg/7.1.1_2/bin/ffmpeg','48cc76fa936aec61e6459da4366ad8d99da34e4a7f98be66ff5a9130d8ab366f'),
 '/opt/homebrew/bin/ffprobe':('/opt/homebrew/Cellar/ffmpeg/7.1.1_2/bin/ffprobe','28c9fe73413260e2ea4eba2e7ab58f80dcc2e81c5f6f85477bc74c17904b9865'),
 '/usr/bin/nice':('/usr/bin/nice','76ae04ad36346d339fd77a9d290d0777ececdfa642e0d2f4c1cc9781873efe15'),
 '/System/Library/Fonts/Supplemental/Arial.ttf':('/System/Library/Fonts/Supplemental/Arial.ttf','525979822591a3447cfc49d943d6f7683508e25543407871c0ed8fed05fd2bd9'),
 '/usr/bin/sandbox-exec':('/usr/bin/sandbox-exec','5979d92a67df6cd1a8e3d3ffdcbc8d98107a049b52012ad96cc6aa1e8525d350'),
 '/System/Library/ColorSync/Profiles/sRGB Profile.icc':('/System/Library/ColorSync/Profiles/sRGB Profile.icc','2b3aa1645779a9e634744faf9b01e9102b0c9b88fd6deced7934df86b949af7e')}
BOOTSTRAP_CODE="import hashlib,os,stat,sys; p='/private/tmp/cut-render-queue-http-225/qa/render_queue_http_bootstrap.py'; f=os.open(p,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK); a=os.fstat(f); assert stat.S_ISREG(a.st_mode) and a.st_uid==os.geteuid() and not a.st_mode&0o022 and a.st_nlink==1 and 0<a.st_size<=4194304; h=os.fdopen(f,'rb',closefd=False); b=h.read(a.st_size+1); h.close(); z=os.fstat(f); os.close(f); k=lambda t:(t.st_dev,t.st_ino,t.st_uid,t.st_mode,t.st_nlink,t.st_size,t.st_mtime_ns,t.st_ctime_ns); assert len(b)==a.st_size and k(a)==k(z)==k(os.lstat(p)) and hashlib.sha256(b).hexdigest()==os.environ['CUT_RENDER_QUEUE_BOOTSTRAP_PIN']; exec(compile(b,p,'exec'),{'__name__':'__main__','__file__':p})"

def need(ok):
    if not ok:raise ValueError('RENDER_QUEUE_BOOTSTRAP_REFUSED')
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

def reject_caches(root,allowed):
    # Fail closed on any repo executable/import shadow, including ignored
    # artifacts. Do not remove anything. All approved source imports come
    # through captured bytes below, not PathFinder / stale bytecode.
    for base,dirs,files in os.walk(root,followlinks=False):
        d=Path(base)
        for name in dirs:
            q=d/name;need(name!='__pycache__' and not q.is_symlink())
        for name in files:
            q=d/name;need(not q.is_symlink())
            suffix=q.suffix.lower();need(suffix not in ('.pyc','.pyo','.so','.pyd','.dylib'))
            if suffix=='.py':need(str(q.relative_to(root)) in allowed)

def git(*args):
    env={'PATH':'/usr/bin:/bin','HOME':'/var/empty','LC_ALL':'C','LANG':'C','GIT_CONFIG_NOSYSTEM':'1','GIT_CONFIG_GLOBAL':'/dev/null','GIT_OPTIONAL_LOCKS':'0'}
    return subprocess.check_output(['/usr/bin/git','-c','core.fsmonitor=false','-c','core.untrackedCache=false','-c','core.hooksPath=/dev/null','-C',str(ROOT),*args],env=env,stderr=subprocess.DEVNULL,timeout=10)
def bind(parent):
    need(ROOT.resolve(strict=True)==ROOT and ROOT.stat().st_uid==os.geteuid() and not ROOT.stat().st_mode&0o022)
    need(not (ROOT/'data').exists() and not (ROOT/'data').is_symlink())
    head=os.environ.get('CUT_RENDER_QUEUE_EXACT_HEAD','');need(re.fullmatch('[0-9a-f]{40}',head))
    if parent:
        need(git('rev-parse','HEAD').decode().strip()==head)
        need(git('status','--porcelain=v1','--untracked-files=all')==b'')
    raw=read(ROOT/'qa/render_queue_http_source_pins.json');need(sha(raw)==MANIFEST)
    d=json.loads(raw,object_pairs_hook=unique);need(type(d) is dict and len(d)==1226)
    captured={}
    for name,pin in d.items():
        need(type(name) is str and not name.startswith('/') and '..' not in Path(name).parts and re.fullmatch('[0-9a-f]{64}',pin))
        b=read(ROOT/name);need(sha(b)==pin);captured[name]=b
    own='qa/render_queue_http_bootstrap.py';own_bytes=read(ROOT/own)
    need(sha(own_bytes)==os.environ.get('CUT_RENDER_QUEUE_BOOTSTRAP_PIN'))
    if parent:need(git('show',head+':'+own)==own_bytes)
    allowed=set(d)|{own}
    # Non-imported test sources excluded from capture still must be tracked.
    if parent:
        tracked=set(git('ls-files','-z').decode().split('\0'));need(allowed<=tracked)
    reject_caches(ROOT,allowed)
    for name,(target,pin) in RUNTIME.items():
        path=Path(name);need(path.resolve(strict=True)==Path(target) and sha(path.read_bytes())==pin)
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
    need(os.environ.get('CUT_STUDIO_QA_GUARDED_RENDER_QUEUE_HTTP')=='1')
    mode=sys.argv[1:];need(mode in (['parent'],['control']) or len(mode)==2 and mode[0] in ('fixture','serve'))
    need(not any(str(ROOT) in x for x in sys.path));parent=mode==['parent'];captured=bind(parent);finder=RepoFinder(captured)
    need(not set(finder.modules)&set(sys.modules));sys.meta_path.insert(0,finder)
    sys._cut_render_queue_source=lambda name:captured[name]
    sys._cut_render_queue_binding=lambda:need(bind(parent)==captured)
    sys._cut_render_queue_bootstrap_code=BOOTSTRAP_CODE
    import runpy
    wrapper='qa.guarded_render_queue_http'
    fixture='qa.render_queue_http_fixture'
    if mode==['parent']:sys.argv=sys.argv[:1];runpy.run_module(wrapper,run_name='__main__',alter_sys=True)
    elif mode==['control']:sys.argv=[sys.argv[0],'--child'];runpy.run_module('qa.seatbelt_loopback_child',run_name='__main__',alter_sys=True)
    else:sys.argv=[sys.argv[0],'--'+mode[0],mode[1]];runpy.run_module(fixture,run_name='__main__',alter_sys=True)
if __name__=='__main__':
    try:main()
    except (ValueError,OSError,subprocess.SubprocessError,ImportError):raise SystemExit('RENDER_QUEUE_BOOTSTRAP_REFUSED') from None

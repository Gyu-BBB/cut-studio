"""Held disposable compile-free AU proof. No native library load outside isolated worker."""
import hashlib
import importlib.util
import json
import math
import os
from pathlib import Path
import platform
import plistlib
import selectors
import signal
import stat
import struct
import subprocess
import sys
import tempfile
import time

ROOT=Path(__file__).resolve().parents[1]
WORKER=ROOT/'qa/aud10_ctypes_worker.py'
WORKER_SHA='e9e121c837fa4bc1ad2a6b6ef746bb4f826ea69e5eb013eccfe40fb747d88244'
SANDBOX=Path('/usr/bin/sandbox-exec'); MANIFEST=Path('/System/Library/Components/CoreAudio.component/Contents/Info.plist')
RUNTIME=Path('/Users/runner/hostedtoolcache/Python/3.13.17/arm64')
BRANCH='feature/aud10-ctypes-proof-199'; N=24000; RATE=48000
OWN_FILE=ROOT/'qa/aud10_ctypes_ownership.py'
if hashlib.sha256(OWN_FILE.read_bytes()).hexdigest()!='7e5c2603334c254edfdba8062da943f8efd82582fc5f3d53228c97d94596b00b':raise RuntimeError('ownership source pin mismatch')
spec=importlib.util.spec_from_file_location('aud10_owned_child',OWN_FILE);own=importlib.util.module_from_spec(spec);spec.loader.exec_module(own)

def need(ok):
    if not ok: raise RuntimeError('fixed highpass proof refused')

def sha(x): return hashlib.sha256(x).hexdigest()

def exact(p,cap,owners):
    f=os.open(p,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(f,'rb') as stream:
        a=os.fstat(stream.fileno()); need(stat.S_ISREG(a.st_mode) and a.st_uid in owners and a.st_nlink==1 and not a.st_mode&0o022 and 0<a.st_size<=cap)
        b=stream.read(a.st_size+1); c=os.fstat(stream.fileno()); need(len(b)==a.st_size and a.st_ino==c.st_ino and a.st_mtime_ns==c.st_mtime_ns and a.st_ctime_ns==c.st_ctime_ns)
        return b

# Closed diagnostic only. The expected cache/prefix/canonical-root gates are
# identical. An official framework-layout possibility is classified, not
# allowed; do not turn observed paths into sandbox permissions.
FRAMEWORK=Path('/Library/Frameworks/Python.framework/Versions/3.13')
def path_status(value,expected):
    try: p=Path(value).resolve(strict=True)
    except (OSError,RuntimeError,ValueError,TypeError):return 'unresolved'
    if p==expected:return 'exact'
    if p==FRAMEWORK:return 'officialFrameworkShape'
    if p.is_relative_to(RUNTIME):return 'withinCacheVersionOther'
    return 'other'

def runtime_path_status(cache,prefix):
    return {'toolCache':path_status(cache,RUNTIME.parents[2]),'pythonPrefix':path_status(prefix,RUNTIME),'runtimeCanonical':path_status(RUNTIME,RUNTIME)}

def hosted():
    need(os.environ.get('GITHUB_ACTIONS')=='true' and os.environ.get('RUNNER_ENVIRONMENT')=='github-hosted' and os.environ.get('GITHUB_REPOSITORY')=='Gyu-BBB/cut-studio' and os.environ.get('GITHUB_REF')=='refs/heads/'+BRANCH and os.environ.get('GITHUB_EVENT_NAME')=='push')
    need(platform.system()=='Darwin' and platform.machine()=='arm64' and sys.version_info[:3]==(3,13,17) and sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode and not sys.flags.optimize and SANDBOX.is_file())
    statuses=runtime_path_status(os.environ.get('RUNNER_TOOL_CACHE'),sys.prefix)
    if any(v!='exact' for v in statuses.values()):
        print(json.dumps({'schema':'cut-studio.aud10-ctypes-runtime-layout-refusal.v1',**statuses},sort_keys=True),flush=True)
        need(False)
    exe=Path(sys.executable).resolve(strict=True); need(exe.parent==RUNTIME/'bin' and exe.name in ('python3','python3.13'))
    return exe,Path(os.environ['RUNNER_TEMP']).resolve(strict=True)

def manifest(raw):
    d=plistlib.loads(raw); need(d.get('CFBundleIdentifier')=='com.apple.audio.units.Components' and type(d.get('AudioComponents')) is list and len(d['AudioComponents'])<=256)
    rows=[x for x in d['AudioComponents'] if type(x) is dict and tuple(x.get(k) for k in ('type','subtype','manufacturer'))==('aufx','hpas','appl')]
    need(len(rows)==1 and rows[0].get('name')=='Apple: AUHipass'); v=rows[0].get('version'); need(type(v) is int and 0<v<=0xffffffff); return v

def rt_pins(exe):
    # Only literal runtime roots and expected binary/native extension names.
    # Digests are from this disposable VM, not an independent pre-certified image.
    owners=(0,os.getuid()); std=(RUNTIME/'lib/python3.13'); need(std.resolve(strict=True)==std and std.is_dir())
    lib=(RUNTIME/'lib/libpython3.13.dylib').resolve(strict=True); need(lib.parent==RUNTIME/'lib')
    props=[exe,lib]+[std/'lib-dynload'/(n+'.cpython-313-darwin.so') for n in ('_ctypes','_struct','math','_json')]
    for p in (RUNTIME,RUNTIME/'bin',RUNTIME/'lib',std,std/'lib-dynload'):
        s=p.lstat(); need(stat.S_ISDIR(s.st_mode) and s.st_uid in owners and not s.st_mode&0o022)
    pins={}
    for p in props:
        need(p.resolve(strict=True)==p); pins[str(p)]=sha(exact(p,128*1024**2,owners))
        # Read-only exact MachO load declarations. Refuse unpinned external dylibs;
        # @rpath libpython and Apple shared-cache dependencies are expected.
        x=subprocess.run(['/usr/bin/otool','-L',str(p)],env={'PATH':'/usr/bin:/bin','LC_ALL':'C'},stdin=subprocess.DEVNULL,capture_output=True,timeout=10,check=True)
        need(not x.stderr and 0<len(x.stdout)<=16384)
        lines=x.stdout.decode('utf-8','strict').splitlines(); need(lines[0]==str(p)+':')
        for line in lines[1:]:
            dep=line.strip().split(' (compatibility version ',1)[0]
            need(dep.startswith('/usr/lib/') or dep.startswith('/System/Library/') or dep==str(lib) or dep=='@rpath/libpython3.13.dylib' or dep=='@loader_path/../lib/libpython3.13.dylib')
    return pins,lib,std

def literal(x):return '(literal '+json.dumps(str(x))+')'
def subpath(x):return '(subpath '+json.dumps(str(x))+')'

def policy(exe,lib,std,stage,script):
    exacts=(Path('/'),Path('/dev/null'),exe,lib,stage,script)
    roots=(Path('/usr/lib'),Path('/System/Library'),std)
    meta={p for x in (*exacts,*roots) for p in x.parents}
    reads=' '.join([*(literal(x) for x in exacts),*(subpath(x) for x in roots)])
    return '\n'.join(['(version 1)','(deny default)','(deny network*)','(allow process-exec '+literal(exe)+')','(allow sysctl-read)',
        '(allow mach-lookup (global-name "com.apple.audio.AudioComponentRegistrar") (global-name "com.apple.audio.audiohald"))',
        '(allow file-read-metadata '+reads+' '+' '.join(literal(x) for x in sorted(meta))+')','(allow file-read-data '+reads+')'])

def run(exe,lib,std,stage,script,version,cutoff,mode,raw):
    need(sha(exact(script,65536,(os.getuid(),)))==WORKER_SHA)
    q=policy(exe,lib,std,stage,script)
    child=subprocess.Popen([str(SANDBOX),'-p',q,str(exe),'-I','-S','-B',str(script),mode,str(version),str(cutoff)],env={'PATH':'/usr/bin:/bin','HOME':str(stage),'TMPDIR':str(stage),'LC_ALL':'C','LANG':'C'},cwd=stage,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,start_new_session=True,close_fds=True,umask=0o077)
    # Stream fixed caps while retaining the owned child unreaped with WNOWAIT.
    # No status is accepted until exact session/group ownership and cleanup pass.
    owner=own.Owned(child);out=bytearray();err=bytearray();offset=0;deadline=time.monotonic()+15
    try:
        m,e=owner.confirm();need(not m and not e);owner.normal()
        with selectors.DefaultSelector() as sel:
            for stream in (child.stdin,child.stdout,child.stderr): os.set_blocking(stream.fileno(),False)
            if raw: sel.register(child.stdin,selectors.EVENT_WRITE,'in')
            else: child.stdin.close()
            sel.register(child.stdout,selectors.EVENT_READ,'out');sel.register(child.stderr,selectors.EVENT_READ,'err')
            next_check=time.monotonic()+.2
            while sel.get_map():
                need(time.monotonic()<deadline)
                if time.monotonic()>=next_check:owner.normal();next_check=time.monotonic()+.2
                for event,_ in sel.select(.1):
                    f=event.fileobj
                    if event.data=='in':
                        try: offset+=os.write(f.fileno(),raw[offset:offset+8192])
                        except BrokenPipeError: offset=len(raw)
                        if offset==len(raw):sel.unregister(f);f.close()
                    else:
                        target,cap=(out,N*8) if event.data=='out' else (err,65536)
                        chunk=os.read(f.fileno(),min(8192,cap-len(target)+1))
                        if chunk:target.extend(chunk);need(len(target)<=cap)
                        else:sel.unregister(f);f.close()
            while own.peek(child) is None:
                need(time.monotonic()<deadline);owner.normal();time.sleep(.05)
        status=own.peek(child);need(type(status) is int);owner.normal()
        return status,bytes(out),bytes(err)
    finally:
        try:need(owner.cleanup())
        finally:
            for stream in (child.stdin,child.stdout,child.stderr):stream.close()

def fixture():
    return b''.join(struct.pack('<ff',.1*math.sin(2*math.pi*50*i/RATE)+.1*math.sin(2*math.pi*2000*i/RATE),.08*math.sin(2*math.pi*50*i/RATE)+.06*math.sin(2*math.pi*2000*i/RATE)) for i in range(N))

def amplitude(raw,hz,ch):
    vals=[struct.unpack_from('<f',raw,8*i+4*ch)[0] for i in range(4800,N)];need(all(math.isfinite(v) and abs(v)<=1 for v in vals))
    return 2*math.hypot(sum(x*math.sin(2*math.pi*hz*i/RATE) for i,x in enumerate(vals,4800)),sum(x*math.cos(2*math.pi*hz*i/RATE) for i,x in enumerate(vals,4800)))/len(vals)

def verify(pcm,out):
    need(len(pcm)==len(out)==N*8 and out!=pcm)
    for c in (0,1):
        need(amplitude(out,50,c)<.5*amplitude(pcm,50,c) and .8<amplitude(out,2000,c)/amplitude(pcm,2000,c)<1.2)

def main():
    exe,temp=hosted(); raw=exact(WORKER,65536,(os.getuid(),));need(sha(raw)==WORKER_SHA)
    manifest_raw=exact(MANIFEST,1024**2,(0,));version=manifest(manifest_raw);pins,lib,std=rt_pins(exe)
    with tempfile.TemporaryDirectory(prefix='cut-aud10-ctypes-',dir=temp) as d:
        stage=Path(d).resolve(strict=True);script=stage/'worker.py';script.write_bytes(raw);script.chmod(0o400)
        pcm=fixture();recipe=json.dumps({'cutoffHz':120,'resonance':0,'type':'aufx','subtype':'hpas','manufacturer':'appl','version':version},sort_keys=True,separators=(',',':')).encode(); saved=json.loads(recipe)
        call=lambda mode,cutoff,data:run(exe,lib,std,stage,script,version,cutoff,mode,data)
        code,scan,err=call('scan',120,b'');need(code==0 and not err and json.loads(scan)=={'type':'aufx','subtype':'hpas','manufacturer':'appl','manifestVersion':version,'sandboxSafe':True,'exactRegistryMatch':True})
        first=call('render',120,pcm);need(first[0]==0 and not first[2]);verify(pcm,first[1])
        # Fresh process restores only the fixed own recipe, no opaque state loading.
        replay=call('render',saved['cutoffHz'],pcm);need(replay==first)
        rejected=call('reject',120,pcm);need(rejected==(70,first[1],b''))
        need(call('render',121,pcm)==(64,b'',b''))
        need(exact(MANIFEST,1024**2,(0,))==manifest_raw and rt_pins(exe)[0]==pins and sha(exact(script,65536,(os.getuid(),)))==WORKER_SHA and set(stage.iterdir())=={script})
        print(json.dumps({'schema':'cut-studio.aud10-fixed-au-ctypes.v1','runtimeObservedSha256':sha(json.dumps(pins,sort_keys=True).encode()),'manifestSha256':sha(manifest_raw),'workerSha256':WORKER_SHA,'recipeSha256':sha(recipe),'inputSha256':sha(pcm),'outputSha256':sha(first[1]),'fixedRegistryMatched':True,'recipeReplayExact':True,'rejectedAfterOutput':True,'invalidContractRejected':True,'independentResponseMeasured':True,'genericStateVerified':False,'editorHostVerified':False,'registrationCreated':False},sort_keys=True))

if __name__=='__main__':main()

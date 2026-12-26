"""Held exact official SDK wire proof on the disposable ARM64 macOS runner."""
import errno,hashlib,importlib.metadata,json,os
from pathlib import Path
import platform,re,socket,stat,struct,subprocess,sys,unittest

ROOT=Path(__file__).resolve().parents[1]
NODE=Path('/opt/homebrew/bin/node') # exact existing product path only
LOCK='d46dd07ad9d0490b0078b962909e4377955929d0aee788b6c49a00660c3c4c72'
CASES=(
 'test_mcp_readonly.ProtocolTest.test_sdk_initialize_discovery_read_and_rejections',
 'test_mcp_brush_pressure.BrushPressure.test_sdk',
 'test_mcp_brush_custom_geometry_sdk.CustomWire.test_custom_wire_exact_schema_geometry_scope_and_stale',
 'test_mcp_brush_custom_geometry_sdk.CustomWire.test_unchanged_firm_wire_has_no_optional_curve_points',
 'test_mcp_brush_custom_geometry_sdk.CustomWire.test_invalid_and_unsupported_documents_refused_without_media',
)
NODE_PROBE="""const net=require('node:net');const server=net.createServer();
server.once('error',e=>{if(!['EPERM','EACCES'].includes(e.code))process.exit(94);
 process.stdout.write(JSON.stringify({arch:process.arch,platform:process.platform,version:process.version,path:process.execPath,networkDenied:true}));});
server.once('listening',()=>{server.close();process.exitCode=95;});
server.listen(0,'127.0.0.1');"""

def need(v):
    if not v:raise RuntimeError('held geometry SDK prerequisite refused')
def denied():
    with socket.socket() as s:
        try:s.bind(('127.0.0.1',0))
        except OSError as exc:need(exc.errno in (errno.EPERM,errno.EACCES));return
        raise RuntimeError('network isolation not demonstrated')
def stamp(s):return (s.st_dev,s.st_ino,s.st_uid,s.st_gid,s.st_mode,s.st_nlink,s.st_size,s.st_mtime_ns,s.st_ctime_ns)
def private_owner(s):return s.st_uid in (0,os.geteuid()) and not s.st_mode&0o022
def node_bytes():
    # Official runner's existing Homebrew runtime only. No lookup via PATH,
    # installation, alternate executable or following a replaceable file.
    link=NODE.lstat();need(stat.S_ISLNK(link.st_mode) and link.st_uid in (0,os.geteuid()))
    real=NODE.resolve(strict=True)
    need(re.fullmatch(r'/opt/homebrew/Cellar/node(?:@[0-9]+)?/[0-9]+\.[0-9]+\.[0-9]+(?:_[0-9]+)?/bin/node',str(real)))
    for d in set((*NODE.parents,*real.parents)):
        s=d.lstat();need(stat.S_ISDIR(s.st_mode) and private_owner(s))
    a=real.lstat();need(stat.S_ISREG(a.st_mode) and private_owner(a) and a.st_nlink==1 and a.st_mode&0o111 and 32<a.st_size<=256*1024**2)
    h=hashlib.sha256()
    with os.fdopen(os.open(real,os.O_RDONLY|os.O_NONBLOCK|os.O_NOFOLLOW|os.O_CLOEXEC),'rb') as f:
        b=os.fstat(f.fileno());need(stamp(a)==stamp(b))
        first=f.read(32);need(first[:4]==b'\xcf\xfa\xed\xfe' and struct.unpack_from('<I',first,4)[0]==0x0100000c)
        h.update(first);count=len(first)
        for block in iter(lambda:f.read(1024**2),b''):
            count+=len(block);need(count<=a.st_size);h.update(block)
        need(count==a.st_size and stamp(os.fstat(f.fileno()))==stamp(a)==stamp(real.lstat()))
    need(stamp(NODE.lstat())==stamp(link) and NODE.resolve(strict=True)==real)
    return real,(stamp(link),stamp(a),h.hexdigest(),hashlib.sha256(str(real).encode()).hexdigest())
def node_observation():
    real,identity=node_bytes()
    env={'HOME':os.environ['HOME'],'PATH':'/usr/bin:/bin','LANG':'en_US.UTF-8','TMPDIR':os.environ['TMPDIR']}
    proc=subprocess.run([str(NODE),'-e',NODE_PROBE],env=env,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=5,check=True)
    need(0<len(proc.stdout)<=4096)
    result=json.loads(proc.stdout);need(set(result)=={'arch','platform','version','path','networkDenied'})
    need(result['arch']=='arm64' and result['platform']=='darwin' and re.fullmatch(r'v[0-9]+\.[0-9]+\.[0-9]+',result['version']) and result['networkDenied'] is True)
    need(Path(result['path']).resolve(strict=True)==real and node_bytes()==(real,identity))
    return identity,{'version':result['version'],'binarySha256':identity[2],'resolvedPathSha256':identity[3],'arm64':True,'networkDenied':True}
def main():
    need(os.environ.get('CUT_MCP_BRUSH_CI')=='1' and os.environ.get('CUT_MCP_HOSTED_MACOS26')=='1' and platform.system()=='Darwin' and platform.machine()=='arm64'
         and sys.version_info[:3]==(3,13,17) and sys.flags.isolated and sys.dont_write_bytecode and sys.prefix!=sys.base_prefix)
    denied();need(importlib.metadata.version('mcp')=='2.4.0')
    need(hashlib.sha256((ROOT/'qa/mcp-sdk-arm64-ci-lock.txt').read_bytes()).hexdigest()==LOCK)
    ident,node=node_observation()
    sys.path.insert(0,str(ROOT/'qa'))
    suite=unittest.defaultTestLoader.loadTestsFromNames(CASES)
    def ids(group):
        for item in group:
            if isinstance(item,unittest.TestSuite):yield from ids(item)
            else:yield item.id()
    need(tuple(ids(suite))==CASES)
    old_umask=os.umask(0o077)
    try:result=unittest.TextTestRunner(verbosity=2).run(suite)
    finally:os.umask(old_umask)
    ident2,node2=node_observation();need(ident==ident2 and node==node2)
    passed=result.wasSuccessful() and result.testsRun==len(CASES) and not result.skipped
    print(json.dumps({'schema':'cut-studio.mcp-custom-brush-geometry-ci-proof.v1','sdk':'2.4.0','tests':result.testsRun,'passed':passed,'skipped':len(result.skipped),
      'transport':'stdio','nodeObserved':node,'nodeIdentityStable':True,'nodePreknownPin':False,'nodeInstalledByProof':False,
      'customGeometryWireExact':passed,'legacyGeometryWireExact':passed,'optionalSchemaExact':passed,'staleInvalidRefused':passed,
      'sourceMediaTested':False,'browserTested':False,'physicalTabletVerified':False,'nativeRenderingTested':False,'externalHostTested':False,'allFeatureCoverage':False},sort_keys=True))
    return 0 if passed else 1
if __name__=='__main__':raise SystemExit(main())

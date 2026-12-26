"""Separate hosted source+backend QA04 lane. Never acquire Chrome or Node."""
import hashlib, importlib.util, json, os, pathlib, platform, re, sys, tempfile, urllib.parse, urllib.request
P=pathlib.Path;ROOT=P(__file__).resolve().parents[1]
prior=ROOT/'qa/qa04_ci_hosted.py'
# Reuse exactly the previously reviewed ownership/command wrapper and
# pinned official Homebrew dependency metadata, not its browser entry point.
if hashlib.sha256(prior.read_bytes()).hexdigest()!='705e970d1d474693fa122135c34113bd1e4e478f09a45a9debca98b1cb45ed6e':raise RuntimeError('guard source pin')
spec=importlib.util.spec_from_file_location('qa04_ci_guard',prior);g=importlib.util.module_from_spec(spec);spec.loader.exec_module(g)
WORKER_SHA='7e507327cd1a8893799f90bb074a4d731ccf35224ff12d5b3aeac2a16afd66e0'

def hosted():
    e=os.environ
    g.need(e.get('GITHUB_ACTIONS')=='true' and e.get('RUNNER_ENVIRONMENT')=='github-hosted' and e.get('GITHUB_REPOSITORY')=='Gyu-BBB/cut-studio' and e.get('GITHUB_REF')=='refs/heads/feature/qa04-ci-backend-199' and e.get('GITHUB_EVENT_NAME')=='push' and platform.system()=='Darwin' and platform.machine()=='arm64' and platform.mac_ver()[0].split('.')[0]=='26' and sys.version_info[:3]==(3,13,17) and sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode and not sys.flags.optimize,'hosted backend environment')
    return P(e['RUNNER_TEMP']).resolve(strict=True)

def live_head(rows,info):
    # The formula API's tap_git_head is a global core commit, not each
    # formula's version or source checksum. Only one exact immutable head
    # for the entire exact closure is eligible for independent verification.
    values=info.get('formulae') if isinstance(info,dict) else None
    g.need(type(values) is list and len(values)==len(rows) and all(type(x) is dict and x.get('name') in rows for x in values) and len({x['name'] for x in values})==len(rows),'brew live inventory closure')
    heads=[x.get('tap_git_head') for x in values]
    g.need(all(type(x) is str and re.fullmatch(r'[0-9a-f]{40}',x) is not None for x in heads) and len(set(heads))==1,'brew live head differs')
    return heads[0]

def compare_live(rows,info,frozen):
    g.need(live_head(rows,info)==frozen,'brew live head changed during proof')
    # The prior comparator hardcodes its immutable original revision.
    # After independently checking the actual observed common head against
    # the frozen revision, project only that already-checked metadata field
    # to the original head for all unchanged prior comparator checks.
    projected={'formulae':[{**x,'tap_git_head':g.REV} for x in info['formulae']]}
    g.compare_info(rows,projected)
    found={x['name']:x for x in info['formulae']}
    for n,r in rows.items():
        g.need(all(found[n].get(k)==r[k] for k in ('license','requirements','uses_from_macos','uses_from_macos_bounds','ruby_source_path')),'brew locked source/license fields changed')
    return found

def verify_live_formula(r,head,size):
    g.need(type(head) is str and re.fullmatch(r'[0-9a-f]{40}',head) is not None and type(size) is int and 0<size<=262144,'brew immutable live source scope')
    path=r['ruby_source_path']
    g.need(re.fullmatch(r'Formula/[A-Za-z0-9@+_.\-/]+\.rb',path) is not None and '..' not in path.split('/'),'formula path')
    url='https://raw.githubusercontent.com/Homebrew/homebrew-core/'+head+'/'+urllib.parse.quote(path,safe='/')
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),g.NoRedirect())
    with opener.open(url,timeout=15) as reply:
        g.need(reply.status==200 and reply.geturl()==url,'brew live source origin')
        b=reply.read(size+1)
    g.need(len(b)==size and g.sha(b)==r['ruby_source_sha256'] and r['bottle']['sha256'].encode() in b,'brew immutable live source mismatch')

def bind_live(rows,info):
    head=live_head(rows,info)
    # Fail before any live source fetch if a package field has changed.
    compare_live(rows,info,head)
    receipt=json.loads(g.exact(g.DEPS/'formula-source-receipt.json',g.PINS['formula-source-receipt.json']))
    sources=receipt['sources'];sizes={r['name']:r['size'] for r in sources}
    g.need(receipt['revision']==g.REV and len(sources)==len(rows)==len(sizes) and set(sizes)==set(rows) and all(r['sha256']==rows[r['name']]['ruby_source_sha256'] for r in sources),'brew source receipt closure')
    # Original immutable source was checked separately; prove all live
    # immutable bytes equal the original exact pins before head is bound.
    for n,r in sorted(rows.items()):verify_live_formula(r,head,sizes[n])
    return head

def main():
    rt=hosted();rows=g.locked();stage=P(tempfile.mkdtemp(prefix='cut-qa04-backend-',dir=rt));stage.chmod(0o700)
    home=stage/'home';home.mkdir(mode=0o700);cache=stage/'brewcache';cache.mkdir(mode=0o700)
    g.need(g.BREW.is_file(),'runner tools')
    env={'PATH':':'.join([str(P(sys.executable).parent),'/opt/homebrew/bin','/usr/bin','/bin','/usr/sbin','/sbin']),'HOME':str(home),'TMPDIR':str(stage),'LC_ALL':'C','LANG':'C','HOMEBREW_NO_AUTO_UPDATE':'1','HOMEBREW_NO_ANALYTICS':'1','HOMEBREW_NO_INSTALL_CLEANUP':'1','HOMEBREW_NO_INSTALLED_DEPENDENTS_CHECK':'1','HOMEBREW_CACHE':str(cache),'HOMEBREW_NO_ASK':'1','HOMEBREW_NO_ENV_HINTS':'1'}
    for r in rows.values():g.verify_formula(r)
    def raw_info():return json.loads(g.command('brewMetadataOnline',[g.BREW,'info','--json=v2','--formula',*sorted(rows)],env,stage,90,8000000))
    initial=raw_info();frozen=bind_live(rows,initial)
    def info():return compare_live(rows,raw_info(),frozen)
    g.check_installed(rows,compare_live(rows,initial,frozen),True)
    g.check_installed(rows,info(),True)
    deps=g.command('brewGraph',[g.BREW,'deps','--formula','ffmpeg'],env,stage).decode().splitlines();g.need(set(deps)==set(rows)-{'ffmpeg'},'brew runtime graph changed')
    for n,r in sorted(rows.items()):
        g.check_installed(rows,info(),True)
        g.command('brewFetch',[g.BREW,'fetch','--force-bottle','--formula',n],env,stage,90,2097152)
        cached=P(g.command('brewCache',[g.BREW,'--cache','--force-bottle',n],env,stage).decode().strip()).resolve(strict=True);g.need(cached.is_relative_to(cache.resolve()) and cached.is_file(),'bottle cache location')
        with cached.open('rb') as f:digest=hashlib.file_digest(f,'sha256').hexdigest()
        g.need(digest==r['bottle']['sha256'],'cached bottle SHA mismatch')
    g.check_installed(rows,info(),True)
    # The only online setup is the exact official formula/bottle preparation.
    # The identical previously reviewed process-local network policy applies
    # to runtime install, archive build/check/install, and all proof children.
    offline=lambda phase,args,cwd=stage,seconds=90,cap=2097152:g.command(phase,[g.SANDBOX,'-p',g.POLICY,*args],env,cwd,seconds,cap)
    offline('offlineNetworkGuard',[sys.executable,'-I','-S','-B',__file__,'--netprobe'])
    def offline_info():return compare_live(rows,json.loads(offline('brewMetadataOffline',[g.BREW,'info','--json=v2','--formula',*sorted(rows)],cap=8000000)),frozen)
    g.check_installed(rows,offline_info(),True)
    offline('brewInstallOffline',[g.BREW,'install','--force-bottle','--formula','ffmpeg'],seconds=180)
    g.check_installed(rows,offline_info(),False)
    offline('brewLinkage',[g.BREW,'linkage','--test','ffmpeg'])
    media=P('/opt/homebrew/Cellar/ffmpeg')/g.version(rows['ffmpeg'])/'bin'
    g.need(all((media/n).is_file() and not (media/n).is_symlink() for n in ('ffmpeg','ffprobe')),'media pair')
    enc=offline('mediaEncoders',[media/'ffmpeg','-hide_banner','-encoders']);g.need(b'libx264' in enc and b' aac ' in enc,'required encoders')
    bundle=stage/'source.zip';app=stage/'Cut Studio Offline';src=ROOT/'offline_source_package.py'
    for args in (['build',bundle],['check',bundle],['install',bundle,app]):
        r=json.loads(offline({'build':'archiveBuild','check':'archiveCheck','install':'archiveInstall'}[args[0]],[sys.executable,'-B',src,*args],ROOT));g.need(r['bundledRuntime'] is False and r['revision']==os.environ['GITHUB_SHA'],'archive revision')
    g.need(not (app/'data').exists(),'installed app not empty')
    worker=stage/'qa04_backend_worker.py';worker.write_bytes(g.exact(ROOT/'qa/qa04_backend_worker.py',WORKER_SHA));worker.chmod(0o600)
    env['QA04_BACKEND_WORKER']='1'
    for kind,phase in (('edit','witnessEdit'),('psd','witnessPSD'),('exchange','witnessExchange')):
        body=offline(phase,[sys.executable,'-I','-S','-B',worker,kind,app,stage,media],app,160)
        g.need(body==('QA04_BACKEND_PASS '+kind+'\n').encode() and g.marker_absent(stage),'backend witness cleanup')
        print('QA04_BACKEND_PASS '+kind,flush=True)
    g.need(not (app/'data').exists(),'ordinary data created')
    print(json.dumps({'schema':'cut-studio.qa04-hosted-backend-proof.v1','sourceArchiveSha256':hashlib.sha256(bundle.read_bytes()).hexdigest(),'originalFormulaHead':g.REV,'verifiedLiveFormulaHead':frozen,'exactFormulaSources':len(rows),'threeBackendWorkflows':True,'browserVerified':False,'guiVerified':False,'clientConstructedCuts':True,'clientSuppliedPsdRgba':True,'runtimeBundled':False,'redistributionVerified':False,'qa04Completed':False},sort_keys=True))
if __name__=='__main__':
    try:
        if sys.argv[1:]==['--netprobe']:g.netprobe()
        elif len(sys.argv)==1:main()
        else:raise g.Refuse('backend arguments')
    except (g.Refuse,OSError,ValueError,KeyError,g.subprocess.SubprocessError,TimeoutError,g.own.OwnershipError) as e:
        print('QA04 backend proof refused: '+(str(e) if isinstance(e,g.Refuse) else type(e).__name__),file=sys.stderr);sys.exit(1)

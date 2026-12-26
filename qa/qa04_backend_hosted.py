"""Separate hosted source+backend QA04 lane. Never acquire Chrome or Node."""
import hashlib, importlib.util, json, os, pathlib, platform, re, sys, tempfile, urllib.parse, urllib.request
P=pathlib.Path;ROOT=P(__file__).resolve().parents[1]
prior=ROOT/'qa/qa04_ci_hosted.py'
# Reuse exactly the previously reviewed ownership/command wrapper and
# pinned official Homebrew dependency metadata, not its browser entry point.
if hashlib.sha256(prior.read_bytes()).hexdigest()!='20921cdcdabd39f45d6c44621e9ff4ab80deb53f74892b54abce87e197793cd5':raise RuntimeError('guard source pin')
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

def unique_json(pairs):
    d=dict(pairs);g.need(len(d)==len(pairs),'duplicate metadata field');return d

def get_metadata(url,limit,headers=None):
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),g.NoRedirect())
    with opener.open(urllib.request.Request(url,headers=headers or {}),timeout=15) as reply:
        g.need(reply.status==200 and reply.geturl()==url,'metadata origin')
        body=reply.read(limit+1);g.need(0<len(body)<=limit,'metadata size')
        return body,reply.headers

def public_formula_info(rows):
    result=[]
    for n in sorted(rows):
        url='https://formulae.brew.sh/api/formula/'+urllib.parse.quote(n,safe='@')+'.json'
        raw,_=get_metadata(url,262144)
        result.append(json.loads(raw,object_pairs_hook=unique_json))
    return {'formulae':result}

def index_repository(r):
    m=re.fullmatch(r'https://ghcr\.io/v2/(homebrew/core/[a-z0-9+._/-]+)/blobs/sha256:([0-9a-f]{64})',r['bottle']['url'])
    g.need(m is not None and m.group(2)==r['bottle']['sha256'] and all(x and x not in ('.','..') for x in m.group(1).split('/')),'locked OCI repository')
    return m.group(1)

def verify_index_bytes(r,body,headers):
    digest=r['manifest_sha256']
    g.need(type(body) is bytes and 0<len(body)<=4*1024**2 and g.sha(body)==digest and headers.get('Docker-Content-Digest')=='sha256:'+digest and headers.get('Content-Type')=='application/vnd.oci.image.index.v1+json','OCI index byte pin')
    idx=json.loads(body,object_pairs_hook=unique_json)
    g.need(type(idx) is dict and idx.get('schemaVersion')==2 and type(idx.get('manifests')) is list and 1<=len(idx['manifests'])<=256,'OCI index shape')
    tag=g.version(r)+'.'+r['bottle_tag']+('.'+str(r['rebuild']) if r['rebuild'] else '')
    selected=[m for m in idx['manifests'] if type(m) is dict and type(m.get('annotations')) is dict and m['annotations'].get('org.opencontainers.image.ref.name')==tag]
    g.need(len(selected)==1 and selected[0]['annotations'].get('sh.brew.bottle.digest')==r['bottle']['sha256'] and selected[0].get('mediaType')=='application/vnd.oci.image.manifest.v1+json' and re.fullmatch(r'sha256:[0-9a-f]{64}',selected[0].get('digest','')) is not None,'OCI selected bottle pin')
    return digest

def verify_registry_index(r):
    repo=index_repository(r)
    token_url='https://ghcr.io/token?'+urllib.parse.urlencode({'service':'ghcr.io','scope':'repository:'+repo+':pull'})
    raw,_=get_metadata(token_url,65536);token=json.loads(raw,object_pairs_hook=unique_json)['token']
    g.need(type(token) is str and re.fullmatch(r'[A-Za-z0-9._~+/=-]{1,16384}',token) is not None,'anonymous registry token')
    # Only content-addressed OCI INDEX metadata; never request a blob or
    # binary bottle payload. Anonymous read token is not persisted/logged.
    url='https://ghcr.io/v2/'+repo+'/manifests/sha256:'+r['manifest_sha256']
    body,headers=get_metadata(url,4*1024**2,{'Authorization':'Bearer '+token,'Accept':'application/vnd.oci.image.index.v1+json'})
    return verify_index_bytes(r,body,headers)

def compare_cli(rows,info,frozen,evidence,brew_version):
    # Homebrew 7.0.21's documented API loader omits top-level index manifest
    # in its local CLI serializer. Do NOT invent a CLI field or treat other
    # absent fields as defaults. Independent public API + byte-exact OCI
    # evidence must bind every locked manifest before the CLI is accepted.
    g.need(live_head(rows,info)==frozen,'brew live head changed during proof')
    g.need(brew_version==b'Homebrew 7.0.21' and evidence=={n:r['manifest_sha256'] for n,r in rows.items()},'brew CLI manifest evidence unavailable')
    found={x['name']:x for x in info['formulae']}
    for n,r in rows.items():
        x=found[n];b=x['bottle']['stable'];item=b['files'][r['bottle_tag']]
        g.need(x['versions']['stable']==r['stable'] and x['revision']==r['revision'] and x['version_scheme']==r['version_scheme'] and x['ruby_source_checksum']['sha256']==r['ruby_source_sha256'] and sorted(set(x['dependencies']+x['recommended_dependencies']))==r['dependencies'] and item==r['bottle'] and b['rebuild']==r['rebuild'],'brew CLI metadata changed')
        # The only omission allowed is this exact documented index digest.
        if 'manifest_sha256' in b:g.need(b['manifest_sha256']==evidence[n],'brew CLI manifest differs')
        g.need(all(x[k]==r[k] for k in ('license','requirements','uses_from_macos','uses_from_macos_bounds','ruby_source_path')),'brew locked CLI source/license fields changed')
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
    g.need(len(b)==size and g.sha(b)==r['ruby_source_sha256'] and r['bottle']['sha256'].encode() in b and re.search(rb'^\s*manifest_sha256 "'+r['manifest_sha256'].encode()+rb'"\s*$',b,re.M) is not None,'brew immutable live source mismatch')

def bind_live(rows,info,brew_version):
    head=live_head(rows,info)
    # Complete external formula metadata is independently checked under
    # the exact observed CLI revision, before any OCI proof or install.
    public=public_formula_info(rows)
    compare_live(rows,public,head)
    receipt=json.loads(g.exact(g.DEPS/'formula-source-receipt.json',g.PINS['formula-source-receipt.json']))
    sources=receipt['sources'];sizes={r['name']:r['size'] for r in sources}
    g.need(receipt['revision']==g.REV and len(sources)==len(rows)==len(sizes) and set(sizes)==set(rows) and all(r['sha256']==rows[r['name']]['ruby_source_sha256'] for r in sources),'brew source receipt closure')
    # The original immutable source was checked separately. Verify live
    # exact same bytes and explicit manifest digest, then official registry
    # index bytes for all fifteen formulas before accepting any CLI omission.
    evidence={}
    for n,r in sorted(rows.items()):
        verify_live_formula(r,head,sizes[n])
        evidence[n]=verify_registry_index(r)
    compare_cli(rows,info,head,evidence,brew_version)
    return head,evidence

BREW_DIAGNOSTIC_PATTERNS={
    'nestedSandbox':(b'sandbox-exec: sandbox_apply:',b'refusing to skip the sandbox',b'the sandbox is not available',b'inherited sandbox permits writes',b'sandbox temporary directory is unexpectedly unset'),
    'manifest':(b"couldn't find tab from manifest",b"missing 'manifests' section",b"missing 'annotations' section",b"couldn't find manifest matching bottle checksum",b'downloaded github packages manifest was corrupted or modified'),
    'attestation':(b'attestation verification failed',b'attestation not found:',b'no attestation bundle',b'no attestation matches subject:'),
    'checksum':(b'sha256 mismatch',b'checksum mismatch',b'does not match its formula checksum',b'removing corrupt cached download:'),
    'networkOrCache':(b'failed to download resource',b'download failed',b'could not resolve host',b"couldn't connect to server",b'failed to connect to',b'could not resolve proxy',b"couldn't resolve host"),
    'bottleUnavailable':(b'has no bottle!',b'no bottle available',b'no compatible bottle'),
    'dependency':(b'requires the latest version of pinned dependencies',b'unsatisfied dependency',b'missing dependencies'),
    'relocationOrExtract':(b'unexpected bottle contents:',b'bottle destination escapes the cellar:',b'bottle destination already exists:',b'error: failed to fix install names',b'error: failed to extract'),
    'permission':(b'operation not permitted',b'permission denied',b'not writable',b'read-only file system')
}
BREW_DIAGNOSTIC_CATEGORIES=frozenset((*BREW_DIAGNOSTIC_PATTERNS,'unknown'))

def classify_brew_install(stdout,stderr):
    # Closed low-cardinality categories only. Never return any excerpt,
    # actual paths, argv, credentials, arbitrary error message or count.
    g.need(type(stdout) is bytes and type(stderr) is bytes and len(stdout)+len(stderr)<=2097152,'brew diagnostic output boundary')
    data=stdout.lower()+b'\n'+stderr.lower()
    labels=tuple(sorted(k for k,patterns in BREW_DIAGNOSTIC_PATTERNS.items() if any(x in data for x in patterns)))
    return labels or ('unknown',)

def diagnostic_install(env,stage):
    # Exactly the previous install invocation, policy and cap/timeout.
    # Only a matching nonzero leader-exit refusal may expose fixed labels.
    categories=()
    def capture(out,err):
        nonlocal categories
        categories=classify_brew_install(out,err)
    try:
        return g.command('brewInstallOffline',[g.SANDBOX,'-p',g.POLICY,g.BREW,'install','--force-bottle','--formula','ffmpeg'],env,stage,180,2097152,failure_probe=capture)
    except g.CommandRefusal as exc:
        if str(exc)=='phase=brewInstallOffline reason=nonzeroExit' and categories and all(x in BREW_DIAGNOSTIC_CATEGORIES for x in categories):
            raise g.CommandRefusal('phase=brewInstallOffline reason=nonzeroExit categories='+','.join(categories)) from None
        raise

def main():
    rt=hosted();rows=g.locked();stage=P(tempfile.mkdtemp(prefix='cut-qa04-backend-',dir=rt));stage.chmod(0o700)
    home=stage/'home';home.mkdir(mode=0o700);cache=stage/'brewcache';cache.mkdir(mode=0o700)
    g.need(g.BREW.is_file(),'runner tools')
    env={'PATH':':'.join([str(P(sys.executable).parent),'/opt/homebrew/bin','/usr/bin','/bin','/usr/sbin','/sbin']),'HOME':str(home),'TMPDIR':str(stage),'LC_ALL':'C','LANG':'C','HOMEBREW_NO_AUTO_UPDATE':'1','HOMEBREW_NO_ANALYTICS':'1','HOMEBREW_NO_INSTALL_CLEANUP':'1','HOMEBREW_NO_INSTALLED_DEPENDENTS_CHECK':'1','HOMEBREW_CACHE':str(cache),'HOMEBREW_NO_ASK':'1','HOMEBREW_NO_ENV_HINTS':'1'}
    brew_version=g.command('brewMetadataOnline',[g.BREW,'--version'],env,stage,15,1024).strip()
    g.need(brew_version==b'Homebrew 7.0.21','brew CLI version')
    for r in rows.values():g.verify_formula(r)
    def raw_info():return json.loads(g.command('brewMetadataOnline',[g.BREW,'info','--json=v2','--formula',*sorted(rows)],env,stage,90,8000000))
    initial=raw_info();frozen,evidence=bind_live(rows,initial,brew_version)
    def info():return compare_cli(rows,raw_info(),frozen,evidence,brew_version)
    g.check_installed(rows,compare_cli(rows,initial,frozen,evidence,brew_version),True)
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
    def offline_info():return compare_cli(rows,json.loads(offline('brewMetadataOffline',[g.BREW,'info','--json=v2','--formula',*sorted(rows)],cap=8000000)),frozen,evidence,brew_version)
    g.check_installed(rows,offline_info(),True)
    diagnostic_install(env,stage)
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
    print(json.dumps({'schema':'cut-studio.qa04-hosted-backend-proof.v1','sourceArchiveSha256':hashlib.sha256(bundle.read_bytes()).hexdigest(),'originalFormulaHead':g.REV,'verifiedLiveFormulaHead':frozen,'exactFormulaSources':len(rows),'exactRegistryIndexes':len(evidence),'threeBackendWorkflows':True,'browserVerified':False,'guiVerified':False,'clientConstructedCuts':True,'clientSuppliedPsdRgba':True,'runtimeBundled':False,'redistributionVerified':False,'qa04Completed':False},sort_keys=True))
if __name__=='__main__':
    try:
        if sys.argv[1:]==['--netprobe']:g.netprobe()
        elif len(sys.argv)==1:main()
        else:raise g.Refuse('backend arguments')
    except (g.Refuse,OSError,ValueError,KeyError,g.subprocess.SubprocessError,TimeoutError,g.own.OwnershipError) as e:
        print('QA04 backend proof refused: '+(str(e) if isinstance(e,g.Refuse) else type(e).__name__),file=sys.stderr);sys.exit(1)

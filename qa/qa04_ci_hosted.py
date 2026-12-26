"""Disposable GitHub-hosted QA04 only; no installation or execution on a user Mac."""
import hashlib, json, os, pathlib, platform, plistlib, re, selectors, signal, socket, stat, subprocess, sys, tempfile, time, urllib.parse, urllib.request
# Isolated startup ignores script path; import only the exact sibling source.
import importlib.util
own_path=pathlib.Path(__file__).resolve().with_name('qa04_ci_ownership.py')
if hashlib.sha256(own_path.read_bytes()).hexdigest()!="46a26621b9577a4ef2a6cc8aaa2bc1643edaca77fd0fb1c9525e46ca681166c5":raise RuntimeError('ownership source pin')
own_spec=importlib.util.spec_from_file_location('qa04_ci_ownership',own_path);own=importlib.util.module_from_spec(own_spec);own_spec.loader.exec_module(own)
P=pathlib.Path
ROOT=P(__file__).resolve().parents[1]
DEPS=ROOT/'qa/qa04-ci-deps'
PINS={'package.json':'3030dbfbc89651d28304bebbf99d88291f6d66e824f2b5627c40d4d2c43b8fc8','package-lock.json':'054ada86ab5ac6bfa7e7125bc28ddb4b42a45b9c97cf43c0cb3c378d8bb51ee2','homebrew-bottle-lock.json':'ad7e552522f427dd0ae720720086e8e0e46475357eccefd3b2eaa72397b9ff5b','formula-source-receipt.json':'a36041b6117f62703a5ac0297efe7f207aa61c8441d273fc210b4e928658f690'}
WITNESSES={'benchmark_edit_workflow.cjs':'b70d92abd5996869ba808355961c02b8b7bc866f2895d8b7e5bff84b4b9e3c0e','test_offline_transparent_psd_browser.cjs':'3938b5490332ea4d9bf4d04826164166e240d1f00213008d54263186a15455c2','test_project_package_browser.cjs':'82ad2183fd80f2852f872adc194377172ddf9681b433ea1063b0bee6bdab8774'}
TERMINALS={'benchmark_edit_workflow.cjs': b'})().catch(e=>{console.error(e);process.exitCode=1;});\n', 'test_offline_transparent_psd_browser.cjs': b'})().catch(e=>{console.error(e);process.exitCode=1;});\n', 'test_project_package_browser.cjs': b'})().catch(e=>{console.error(e);process.exitCode=1});\n'}
FINISH=b"})().then(()=>require('./test_audio_meter_browser.cjs').finish(true),()=>require('./test_audio_meter_browser.cjs').finish(false));\n"
DERIVED_PINS={'benchmark_edit_workflow.cjs': '8fdcf41e8ff2e0a3fbaea47ada715e28a750caa54b75f1fd60c6a606e76085c9', 'test_offline_transparent_psd_browser.cjs': 'dd9602a944e333d40d2042ca3f30b52d654a5174ce90cb4b27a8b40563003007', 'test_project_package_browser.cjs': 'c8ca5a6911142fad5d0d9b0a03e245df2d4266d796294319069cfd0e26be9a8f'}
POLICY='''(version 1)
(allow default)
(deny network*)
(allow network-bind network-inbound (local ip "localhost:*"))
(allow network-outbound (remote ip "localhost:*"))
'''
BREW=P('/opt/homebrew/bin/brew'); SANDBOX='/usr/bin/sandbox-exec'
REV='4af646e22d734b60d93e5442e8086077b38d924b'
CHROME_VERSION='159.0.8154.59'
CHROME_URL='https://dl.google.com/release2/chrome/acsnmcfjbwohrn4nfhkyvfjnlwza_159.0.8154.59/GoogleChrome-159.0.8154.59.dmg'
CHROME_SIZE=290811689
CHROME_SHA256='083b0fd33525dcbc5a695da315cbe83586798da6e80779547dc7a2a601da864a'
CHROME_NAME='Google Chrome.app'
CHROME_EXEC='Google Chrome'
CHROME_REQUIREMENT='identifier "com.google.Chrome" and anchor apple generic and certificate 1[field.1.2.840.113635.100.6.2.6] exists and certificate leaf[field.1.2.840.113635.100.6.1.13] exists and certificate leaf[subject.OU] = "EQHXZ8M8AV"'
HDI='/usr/bin/hdiutil'
CHROME_KERNEL_FORMATS=frozenset((b'UDRW',b'UDRO',b'UDZO',b'ULFO',b'UDSP'))

class Refuse(RuntimeError):pass
PHASES=frozenset(('nodeVersion','chromeVersion','chromeSignature','chromeNestedSignature','chromeArchitecture','chromeImageFormat','chromeImageInfo','chromeImageAttach','chromeImageDetach','chromeCopy','brewMetadataOnline','brewGraph','brewFetch','brewCache','npmCI','offlineNetworkGuard','brewInstallOffline','brewMetadataOffline','brewLinkage','mediaEncoders','archiveBuild','archiveCheck','archiveInstall','witnessEdit','witnessPSD','witnessExchange'))
COMMAND_ERRORS={'command timeout':'timeout','command output cap':'outputCap','owned group unconfirmed':'ownership','owned descendants remained after exit':'descendantRemained','nonzero exit':'nonzeroExit','signal exit':'signalExit','owned cleanup unverified':'cleanupUnverified','owned cleanup unverified; VM disposal only':'cleanupUnverified'}
class CommandRefusal(Refuse):pass


def need(ok,msg):
    if not ok:raise Refuse(msg)
def sha(b):return hashlib.sha256(b).hexdigest()
def exact(p,digest):
    need(p.is_file() and not p.is_symlink() and p.stat().st_size<=262144,'source file boundary');b=p.read_bytes();need(sha(b)==digest,'source pin');return b
def hosted():
    e=os.environ
    need(e.get('GITHUB_ACTIONS')=='true' and e.get('RUNNER_ENVIRONMENT')=='github-hosted' and e.get('GITHUB_REPOSITORY')=='Gyu-BBB/cut-studio' and e.get('GITHUB_REF')=='refs/heads/feature/qa04-ci-offline-199' and e.get('GITHUB_EVENT_NAME')=='push' and platform.system()=='Darwin' and platform.machine()=='arm64' and platform.mac_ver()[0].split('.')[0]=='26' and sys.version_info[:3]==(3,13,17) and sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode and not sys.flags.optimize,'hosted environment');return P(e['RUNNER_TEMP']).resolve(strict=True)
def derived(name,source):
    need(name in WITNESSES and sha(source)==WITNESSES[name],'witness source pin')
    t=TERMINALS[name];need(source.endswith(t) and source.count(t)==1,'witness terminal pin')
    result=source[:-len(t)]+FINISH
    need(sha(result)==DERIVED_PINS[name],'executable witness pin')
    return result

def run(args,env,cwd,seconds=60,cap=1048576,*,failure_probe=None):
    """Bound output and confirm observed descendants; CI teardown isn't a cleanup receipt."""
    p=subprocess.Popen([str(x) for x in args],env=env,cwd=cwd,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,start_new_session=True)
    owner=own.Ownership(p.pid,os.geteuid());total=0;out=bytearray();err=bytearray();deadline=time.monotonic()+seconds;clean=False;cleanup_attempted=False
    try:
        need(os.getpgid(p.pid)==p.pid and os.getsid(p.pid)==p.pid,'owned group unconfirmed');owner.confirm(own.process_rows());next_sample=0
        with selectors.DefaultSelector() as sel:
            for f in (p.stdout,p.stderr):sel.register(f,selectors.EVENT_READ)
            while sel.get_map() or own.peek(p) is None:
                now=time.monotonic();need(now<deadline,'command timeout')
                if now>=next_sample:owner.observe(own.process_rows());next_sample=now+.2
                for key,_ in sel.select(.1):
                    data=os.read(key.fd,8192)
                    if not data:sel.unregister(key.fileobj);continue
                    total+=len(data);need(total<=cap,'command output cap')
                    if key.fileobj is p.stdout:out.extend(data)
                    elif failure_probe is not None:err.extend(data)
        rc=own.peek(p);need(not owner.remaining(own.process_rows()),'owned descendants remained after exit')
        # Optional diagnostic receives only already aggregate-capped private
        # output after confirmed leader nonzero exit and descendant check.
        # It must not print raw content; cleanup/return code are unchanged.
        if failure_probe is not None and type(rc) is int and rc>0:
            failure_probe(bytes(out),bytes(err))
        need(rc==0,'signal exit' if type(rc) is int and rc<0 else 'nonzero exit')
        cleanup_attempted=True;clean=own.cleanup_owned(p,owner);need(clean,'owned cleanup unverified')
        return bytes(out)
    finally:
        try:
            if not clean and not cleanup_attempted:
                cleanup_attempted=True
                need(own.cleanup_owned(p,owner),'owned cleanup unverified; VM disposal only')
        finally:p.stdout.close();p.stderr.close()

def command(phase,args,env,cwd,seconds=60,cap=1048576,*,failure_probe=None):
    # Only fixed phase/reason enums leave this boundary. Never emit argv,
    # paths, exception values, child stdout/stderr or the runner environment.
    need(phase in PHASES,'unknown command phase')
    need(failure_probe is None or phase=='brewInstallOffline','diagnostic phase scope')
    try:
        if failure_probe is None:return run(args,env,cwd,seconds,cap)
        return run(args,env,cwd,seconds,cap,failure_probe=failure_probe)
    except Refuse as e:kind=COMMAND_ERRORS.get(str(e),'refused')
    except own.OwnershipError:kind='ownership'
    except subprocess.TimeoutExpired:kind='timeout'
    except OSError:kind='osError'
    except (subprocess.SubprocessError,ValueError,KeyError,TimeoutError):kind='commandError'
    raise CommandRefusal('phase='+phase+' reason='+kind) from None

def marker_absent(stage):
    # Final orphan check of the freshly allocated stage only. Never print
    # arguments or signal a process by a path match.
    row=subprocess.run(['/bin/ps','-axww','-o','pid=,args='],capture_output=True,check=True,timeout=3,env={'PATH':'/usr/bin:/bin','LC_ALL':'C'})
    need(len(row.stdout)<=2097152,'owned marker sample cap')
    return not any(str(stage).encode() in line.split(None,1)[-1] for line in row.stdout.splitlines())

def locked():
    for name,h in PINS.items():exact(DEPS/name,h)
    lock=json.loads((DEPS/'homebrew-bottle-lock.json').read_bytes());rows={r['name']:r for r in lock['formulas']}
    need(len(rows)==15 and lock['root']=='ffmpeg' and lock['os']=='macOS26-arm64','locked formulas');need(all(r['tap_git_head']==REV and set(r['dependencies'])<=set(rows) and r['bottle_tag'] in ('all','arm64_tahoe') for r in rows.values()),'formula closure')
    npm=json.loads((DEPS/'package-lock.json').read_bytes());pkgs=[r for n,r in npm['packages'].items() if n]
    need(len(pkgs)==25 and npm['packages']['node_modules/puppeteer-core']['version']=='26.1.0' and all(r['resolved'].startswith('https://registry.npmjs.org/') and r['integrity'].startswith('sha512-') and not r.get('hasInstallScript') for r in pkgs),'npm lock')
    return rows
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*a,**kw):raise Refuse('unexpected source redirect')
def download_chrome(dmg):
    # Official immutable updater payload. Never follow redirects, trust a
    # mutable latest-version URL, or execute a downloaded updater script.
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
    deadline=time.monotonic()+110;total=0;digest=hashlib.sha256()
    with opener.open(CHROME_URL,timeout=20) as reply:
        need(reply.status==200 and reply.geturl()==CHROME_URL and reply.headers.get('Content-Length')==str(CHROME_SIZE),'Chrome download metadata')
        with dmg.open('xb') as out:
            while True:
                need(time.monotonic()<deadline,'Chrome download deadline')
                block=reply.read(min(1048576,CHROME_SIZE-total+1))
                if not block:break
                total+=len(block);need(total<=CHROME_SIZE,'Chrome image byte cap')
                digest.update(block);out.write(block)
    need(total==CHROME_SIZE and digest.hexdigest()==CHROME_SHA256,'Chrome image byte pin')

def chrome_mount_state(dmg,mount,env,stage):
    # hdiutil info is global read-only inventory. Select only the exact
    # newly downloaded image and private mountpoint; never detach by a
    # guessed /dev/disk, basename, or unrelated volume.
    try:
        images=plistlib.loads(command('chromeImageInfo',[HDI,'info','-plist'],env,stage,15))['images']
        need(isinstance(images,list),'Chrome image inventory format')
        mine=[];occupants=[]
        for image in images:
            for entity in image.get('system-entities',[]):
                where=entity.get('mount-point')
                if image.get('image-path')==str(dmg):mine.append(where)
                if where==str(mount):occupants.append(image.get('image-path'))
        mounted=[p for p in mine if p is not None]
        if not mine and not occupants:
            need(not os.path.ismount(mount),'Chrome mount ownership unknown');return False
        need(mounted==[str(mount)] and occupants==[str(dmg)] and os.path.ismount(mount),'Chrome mount ownership unknown')
        return True
    except (plistlib.InvalidFileException,TypeError,AttributeError,KeyError,ValueError):
        raise Refuse('Chrome image inventory format') from None

def verified_chrome(app,env,stage):
    # Validate normal sealed app, not install/update scripts, before it
    # can ever be passed to subprocess or Puppeteer.
    contents=app/'Contents';macos=contents/'MacOS';info=contents/'Info.plist';exe=macos/CHROME_EXEC
    need(all(p.is_dir() and not p.is_symlink() for p in (app,contents,macos)) and info.is_file() and not info.is_symlink() and info.stat().st_size<=1048576 and exe.is_file() and not exe.is_symlink() and os.access(exe,os.X_OK),'Chrome app structure')
    try:meta=plistlib.loads(info.read_bytes())
    except (plistlib.InvalidFileException,ValueError,TypeError):raise Refuse('Chrome plist format') from None
    need(isinstance(meta,dict) and meta.get('CFBundleIdentifier')=='com.google.Chrome' and meta.get('CFBundleShortVersionString')==CHROME_VERSION and meta.get('CFBundleVersion')==CHROME_VERSION and meta.get('CFBundleExecutable')==CHROME_EXEC,'Chrome app identity/version')
    command('chromeSignature',['/usr/bin/codesign','--verify','--strict','--all-architectures','-R',CHROME_REQUIREMENT,app],env,stage,90)
    command('chromeNestedSignature',['/usr/bin/codesign','--verify','--strict','--deep','--all-architectures',app],env,stage,90)
    arches=command('chromeArchitecture',['/usr/bin/lipo','-archs',exe],env,stage,15).split()
    need(arches in ([b'arm64'],[b'x86_64',b'arm64'],[b'arm64',b'x86_64']),'Chrome executable architecture')
    return exe

def require_kernel_image_format(dmg,env,stage):
    # Apple hdiutil(1): -kernel uses no image helper (fails unsupported).
    # -format reports only the image format: accept precisely a supported
    # four-byte code, optionally followed by one LF. Unknown/multi-line
    # output, aliases and unsupported encodings are never guessed.
    raw=command('chromeImageFormat',[HDI,'imageinfo','-format',dmg],env,stage,15,128)
    code=raw[:-1] if raw.endswith(b'\n') else raw
    need(code in CHROME_KERNEL_FORMATS,'Chrome image kernel format unsupported or unknown')
def prepare_chrome(stage,env):
    dmg=stage/'chrome-pinned.dmg';mount=stage/'chrome-volume';dest=stage/CHROME_NAME
    mount.mkdir(mode=0o700)
    need(not dest.exists() and not dest.is_symlink() and not chrome_mount_state(dmg,mount,env,stage),'Chrome initial stage')
    download_chrome(dmg)
    require_kernel_image_format(dmg,env,stage)
    try:
        command('chromeImageAttach',[HDI,'attach','-kernel','-readonly','-nobrowse','-noautoopen','-mountpoint',mount,'-plist',dmg],env,stage,45)
        need(chrome_mount_state(dmg,mount,env,stage),'Chrome mount missing')
        need(bool(os.statvfs(mount).f_flag & os.ST_RDONLY),'Chrome image not read-only')
        source=mount/CHROME_NAME
        verified_chrome(source,env,stage)
        command('chromeCopy',['/usr/bin/ditto',source,dest],env,stage,90)
    finally:
        # Includes attach failure/partial attach. Only a positively matched
        # owned mount may be detached. Any unknown cleanup is a hard failure;
        # runner disposal is not represented as confirmed cleanup.
        if chrome_mount_state(dmg,mount,env,stage):
            command('chromeImageDetach',[HDI,'detach',mount],env,stage,30)
        need(not chrome_mount_state(dmg,mount,env,stage),'Chrome image cleanup unverified')
    return verified_chrome(dest,env,stage)

def verify_formula(r):
    path=r['ruby_source_path'];need(re.fullmatch(r'Formula/[A-Za-z0-9@+_.\-/]+\.rb',path) and '..' not in path.split('/'),'formula path')
    url='https://raw.githubusercontent.com/Homebrew/homebrew-core/'+REV+'/'+urllib.parse.quote(path,safe='/'); opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
    with opener.open(url,timeout=15) as reply:b=reply.read(262145)
    need(len(b)<=262144 and sha(b)==r['ruby_source_sha256'] and r['bottle']['sha256'].encode() in b,'formula immutable byte pin')
def compare_info(rows,info):
    found={r['name']:r for r in info['formulae']};need(set(found)==set(rows),'brew inventory closure')
    for n,r in rows.items():
        x=found[n]; bottle=x['bottle']['stable'];item=bottle['files'][r['bottle_tag']]
        need(x['versions']['stable']==r['stable'] and x['revision']==r['revision'] and x['version_scheme']==r['version_scheme'] and x['ruby_source_checksum']['sha256']==r['ruby_source_sha256'] and x['tap_git_head']==REV and sorted(set(x['dependencies']+x['recommended_dependencies']))==r['dependencies'] and item==r['bottle'] and bottle['manifest_sha256']==r['manifest_sha256'] and bottle['rebuild']==r['rebuild'],'brew metadata changed')
    return found

def preinstalled(f):
    return f['installed']
def version(r):return r['stable']+('_'+str(r['revision']) if r['revision'] else '')
def check_installed(rows,found,allow_missing):
    for n,x in found.items():
        inst=preinstalled(x)
        if not inst and allow_missing:continue
        need(len(inst)==1 and inst[0]['version']==version(rows[n]) and inst[0]['poured_from_bottle'] is True,'runner installed version differs')

def netprobe():
    import errno
    with socket.socket() as s:
        s.settimeout(.4); need(s.connect_ex(('192.0.2.1',80)) in (errno.EPERM,errno.EACCES),'nonloopback not denied')
    with socket.socket() as s:
        s.bind(('127.0.0.1',0)); s.listen();s.settimeout(2)
        with socket.create_connection(s.getsockname(),timeout=2) as c:
            rx,_=s.accept();rx.close()

def main():
    rt=hosted();rows=locked();stage=P(tempfile.mkdtemp(prefix='cut-qa04-ci-',dir=rt));stage.chmod(0o700)
    home=stage/'home';home.mkdir(mode=0o700);cache=stage/'brewcache';cache.mkdir(mode=0o700);np=stage/'npm';np.mkdir(mode=0o700)
    node=P('/usr/local/bin/node');candidate=P(os.environ['RUNNER_TOOL_CACHE'])/'node/24.24.0/arm64/bin/node';node=candidate.resolve(strict=True);npm=node.parent/'npm'
    need(BREW.is_file() and npm.is_file(),'runner tools')
    path=':'.join([str(node.parent),str(P(sys.executable).parent),'/opt/homebrew/bin','/usr/bin','/bin','/usr/sbin','/sbin'])
    env={'PATH':path,'HOME':str(home),'TMPDIR':str(stage),'LC_ALL':'C','LANG':'C','HOMEBREW_NO_AUTO_UPDATE':'1','HOMEBREW_NO_ANALYTICS':'1','HOMEBREW_NO_INSTALL_CLEANUP':'1','HOMEBREW_NO_INSTALLED_DEPENDENTS_CHECK':'1','HOMEBREW_CACHE':str(cache),'HOMEBREW_NO_ASK':'1','HOMEBREW_NO_ENV_HINTS':'1','NPM_CONFIG_USERCONFIG':str(np/'user.npmrc'),'NPM_CONFIG_GLOBALCONFIG':str(np/'global.npmrc'),'NPM_CONFIG_CACHE':str(np/'cache'),'NPM_CONFIG_REGISTRY':'https://registry.npmjs.org','NPM_CONFIG_UPDATE_NOTIFIER':'false'}
    for n in ('user.npmrc','global.npmrc'):(np/n).write_bytes(b'')
    for n in ('package.json','package-lock.json'):(np/n).write_bytes(exact(DEPS/n,PINS[n]))
    need(command('nodeVersion',[node,'--version'],env,stage).strip()==b'v24.24.0','node version');chrome=prepare_chrome(stage,env)
    for r in rows.values():verify_formula(r)
    def info():return compare_info(rows,json.loads(command('brewMetadataOnline',[BREW,'info','--json=v2','--formula',*sorted(rows)],env,stage,90,8000000)))
    check_installed(rows,info(),True)
    actual_deps=command('brewGraph',[BREW,'deps','--formula','ffmpeg'],env,stage).decode().splitlines();need(set(actual_deps)==set(rows)-{'ffmpeg'},'brew runtime graph changed')
    for n,r in sorted(rows.items()):
        command('brewFetch',[BREW,'fetch','--force-bottle','--formula',n],env,stage,90,2097152)
        cached=P(command('brewCache',[BREW,'--cache','--force-bottle',n],env,stage).decode().strip()).resolve(strict=True);need(cached.is_relative_to(cache.resolve()) and cached.is_file(),'bottle cache location')
        with cached.open('rb') as f:digest=hashlib.file_digest(f,'sha256').hexdigest()
        need(digest==r['bottle']['sha256'],'cached bottle SHA mismatch')
    check_installed(rows,info(),True)
    command('npmCI',[npm,'ci','--ignore-scripts','--no-audit','--no-fund','--fetch-retries=0','--fetch-timeout=15000'],env,np,120,2097152);need(sha((np/'package-lock.json').read_bytes())==PINS['package-lock.json'],'npm lock changed')
    # Online setup ends. All subsequent dependency install/application/fixture children
    # inherit the same OS network denial. Failure is never given an unrestricted retry.
    offline=lambda phase,args,cwd=stage,seconds=90,cap=2097152: command(phase,[SANDBOX,'-p',POLICY,*args],env,cwd,seconds,cap)
    offline('offlineNetworkGuard',[sys.executable,'-I','-S','-B',__file__,'--netprobe'])
    need(offline('chromeVersion',[chrome,'--version']).strip()==('Google Chrome '+CHROME_VERSION).encode(),'Chrome version')
    offline('brewInstallOffline',[BREW,'install','--force-bottle','--formula','ffmpeg'],seconds=180)
    # Offline metadata query must not refresh its verified cache.
    check_installed(rows,compare_info(rows,json.loads(offline('brewMetadataOffline',[BREW,'info','--json=v2','--formula',*sorted(rows)],cap=8000000))),False)
    offline('brewLinkage',[BREW,'linkage','--test','ffmpeg'])
    media=P('/opt/homebrew/Cellar/ffmpeg')/version(rows['ffmpeg'])/'bin';need(all((media/n).is_file() and not (media/n).is_symlink() for n in ('ffmpeg','ffprobe')),'media pair')
    enc=offline('mediaEncoders',[media/'ffmpeg','-hide_banner','-encoders']);need(b'libx264' in enc and b' aac ' in enc,'required encoders')
    bundle=stage/'source.zip';app=stage/'Cut Studio Offline';src=ROOT/'offline_source_package.py'
    for args in (['build',bundle],['check',bundle],['install',bundle,app]):
        r=json.loads(offline({'build':'archiveBuild','check':'archiveCheck','install':'archiveInstall'}[args[0]],[sys.executable,'-B',src,*args],ROOT));need(r['bundledRuntime'] is False and r['revision']==os.environ['GITHUB_SHA'],'archive revision')
    need(not (app/'data').exists(),'installed app not empty')
    tests=stage/'tests';tests.mkdir(mode=0o700);originals=tests/'original';originals.mkdir(mode=0o700)
    for n,h in WITNESSES.items():
        source=exact(ROOT/'qa'/n,h);(originals/n).write_bytes(source);(tests/n).write_bytes(derived(n,source))
    (tests/'test_audio_meter_browser.cjs').write_bytes((ROOT/'qa/qa04_ci_launch.cjs').read_bytes())
    (tests/'qa04_ci_sessions.cjs').write_bytes((ROOT/'qa/qa04_ci_sessions.cjs').read_bytes())
    env.update({'QA04_FIXED_STAGE':str(stage),'QA04_FIXED_APP':str(app),'CUT_STUDIO_PUPPETEER':str(np/'node_modules/puppeteer-core'),'PYTHON':sys.executable,'CHROME_PATH':str(chrome),'FFMPEG':str(media/'ffmpeg'),'FFPROBE':str(media/'ffprobe'),'CUT_STUDIO_QA_LOOPBACK_ONLY':'1','CUT_BENCH_REPEATS':'1'})
    for name in WITNESSES:
        # The inherited exchange assertion hardcodes /opt/homebrew/bin/ffmpeg.
        # Verify it is exactly the same selected executable, never silently substitute.
        need(P('/opt/homebrew/bin/ffmpeg').resolve(strict=True)==media/'ffmpeg','fixture media mismatch')
        body=offline({'benchmark_edit_workflow.cjs':'witnessEdit','test_offline_transparent_psd_browser.cjs':'witnessPSD','test_project_package_browser.cjs':'witnessExchange'}[name],[node,tests/name],app,120);need(body.splitlines().count(b'QA04_OWNED_SESSIONS_DRAINED')==1 and marker_absent(stage),'witness cleanup receipt');print('QA04_WORKFLOW_PASS '+name,flush=True)
    need(not (app/'data').exists(),'unexpected ordinary data')
    print(json.dumps({'schema':'cut-studio.qa04-hosted-source-proof.v1','sourceArchiveSha256':hashlib.sha256(bundle.read_bytes()).hexdigest(),'threeWorkflows':True,'runtimeBundled':False,'redistributionVerified':False,'qa04Completed':False},sort_keys=True))
if __name__=='__main__':
    try:
        if sys.argv[1:]==['--netprobe']:netprobe()
        else:main()
    except (Refuse,OSError,ValueError,KeyError,subprocess.SubprocessError,TimeoutError,own.OwnershipError) as e:
        print('QA04 proof refused: '+(str(e) if isinstance(e,Refuse) else type(e).__name__),file=sys.stderr);sys.exit(1)

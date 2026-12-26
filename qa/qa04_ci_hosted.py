"""Disposable GitHub-hosted QA04 only; no installation or execution on a user Mac."""
import hashlib, json, os, pathlib, platform, re, selectors, signal, socket, stat, subprocess, sys, tempfile, time, urllib.parse, urllib.request
P=pathlib.Path
ROOT=P(__file__).resolve().parents[1]
DEPS=ROOT/'qa/qa04-ci-deps'
PINS={'package.json':'3030dbfbc89651d28304bebbf99d88291f6d66e824f2b5627c40d4d2c43b8fc8','package-lock.json':'054ada86ab5ac6bfa7e7125bc28ddb4b42a45b9c97cf43c0cb3c378d8bb51ee2','homebrew-bottle-lock.json':'ad7e552522f427dd0ae720720086e8e0e46475357eccefd3b2eaa72397b9ff5b','formula-source-receipt.json':'a36041b6117f62703a5ac0297efe7f207aa61c8441d273fc210b4e928658f690'}
WITNESSES={'benchmark_edit_workflow.cjs':'b70d92abd5996869ba808355961c02b8b7bc866f2895d8b7e5bff84b4b9e3c0e','test_offline_transparent_psd_browser.cjs':'3938b5490332ea4d9bf4d04826164166e240d1f00213008d54263186a15455c2','test_project_package_browser.cjs':'82ad2183fd80f2852f872adc194377172ddf9681b433ea1063b0bee6bdab8774'}
POLICY='''(version 1)
(allow default)
(deny network*)
(allow network-bind network-inbound (local ip "localhost:*"))
(allow network-outbound (remote ip "localhost:*"))
'''
BREW=P('/opt/homebrew/bin/brew'); CHROME=P('/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'); SANDBOX='/usr/bin/sandbox-exec'
REV='4af646e22d734b60d93e5442e8086077b38d924b'
class Refuse(RuntimeError):pass

def need(ok,msg):
    if not ok:raise Refuse(msg)
def sha(b):return hashlib.sha256(b).hexdigest()
def exact(p,digest):
    need(p.is_file() and not p.is_symlink() and p.stat().st_size<=262144,'source file boundary');b=p.read_bytes();need(sha(b)==digest,'source pin');return b
def hosted():
    e=os.environ
    need(e.get('GITHUB_ACTIONS')=='true' and e.get('RUNNER_ENVIRONMENT')=='github-hosted' and e.get('GITHUB_REPOSITORY')=='Gyu-BBB/cut-studio' and e.get('GITHUB_REF')=='refs/heads/feature/qa04-ci-offline-199' and e.get('GITHUB_EVENT_NAME')=='push' and platform.system()=='Darwin' and platform.machine()=='arm64' and platform.mac_ver()[0].split('.')[0]=='26' and sys.version_info[:3]==(3,13,17),'hosted environment');return P(e['RUNNER_TEMP']).resolve(strict=True)
def run(args,env,cwd,seconds=60,cap=1048576):
    """Bound output before printing; only kill own session if still leader."""
    p=subprocess.Popen([str(x) for x in args],env=env,cwd=cwd,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,start_new_session=True)
    total=0; out=bytearray(); deadline=time.monotonic()+seconds
    try:
        with selectors.DefaultSelector() as sel:
            for f in (p.stdout,p.stderr):sel.register(f,selectors.EVENT_READ)
            while sel.get_map():
                need(time.monotonic()<deadline,'command timeout')
                for key,_ in sel.select(.2):
                    b=os.read(key.fd,8192)
                    if not b:sel.unregister(key.fileobj);continue
                    total+=len(b);need(total<=cap,'command output cap')
                    if key.fileobj is p.stdout:out.extend(b)
        need(p.wait(timeout=max(.1,deadline-time.monotonic()))==0,'command failed')
        return bytes(out)
    finally:
        if p.poll() is None:
            need(os.getpgid(p.pid)==p.pid and os.getsid(p.pid)==p.pid,'owned session lost');os.killpg(p.pid,signal.SIGKILL);p.wait(timeout=3)
        p.stdout.close();p.stderr.close()

def locked():
    for name,h in PINS.items():exact(DEPS/name,h)
    lock=json.loads((DEPS/'homebrew-bottle-lock.json').read_bytes());rows={r['name']:r for r in lock['formulas']}
    need(len(rows)==15 and lock['root']=='ffmpeg' and lock['os']=='macOS26-arm64','locked formulas');need(all(r['tap_git_head']==REV and set(r['dependencies'])<=set(rows) and r['bottle_tag'] in ('all','arm64_tahoe') for r in rows.values()),'formula closure')
    npm=json.loads((DEPS/'package-lock.json').read_bytes());pkgs=[r for n,r in npm['packages'].items() if n]
    need(len(pkgs)==25 and npm['packages']['node_modules/puppeteer-core']['version']=='26.1.0' and all(r['resolved'].startswith('https://registry.npmjs.org/') and r['integrity'].startswith('sha512-') and not r.get('hasInstallScript') for r in pkgs),'npm lock')
    return rows
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*a,**kw):raise Refuse('unexpected source redirect')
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
    need(CHROME.is_file() and os.access(CHROME,os.X_OK) and BREW.is_file() and npm.is_file(),'runner tools')
    path=':'.join([str(node.parent),str(P(sys.executable).parent),'/opt/homebrew/bin','/usr/bin','/bin','/usr/sbin','/sbin'])
    env={'PATH':path,'HOME':str(home),'TMPDIR':str(stage),'LC_ALL':'C','LANG':'C','HOMEBREW_NO_AUTO_UPDATE':'1','HOMEBREW_NO_ANALYTICS':'1','HOMEBREW_NO_INSTALL_CLEANUP':'1','HOMEBREW_NO_INSTALLED_DEPENDENTS_CHECK':'1','HOMEBREW_CACHE':str(cache),'HOMEBREW_NO_ASK':'1','HOMEBREW_NO_ENV_HINTS':'1','NPM_CONFIG_USERCONFIG':str(np/'user.npmrc'),'NPM_CONFIG_GLOBALCONFIG':str(np/'global.npmrc'),'NPM_CONFIG_CACHE':str(np/'cache'),'NPM_CONFIG_REGISTRY':'https://registry.npmjs.org','NPM_CONFIG_UPDATE_NOTIFIER':'false'}
    for n in ('user.npmrc','global.npmrc'):(np/n).write_bytes(b'')
    for n in ('package.json','package-lock.json'):(np/n).write_bytes(exact(DEPS/n,PINS[n]))
    need(run([node,'--version'],env,stage).strip()==b'v24.24.0','node version');need(run([CHROME,'--version'],env,stage).strip().endswith(b'159.0.8154.59'),'Chrome version');run(['/usr/bin/codesign','--verify','--strict',str(CHROME.parents[2])],env,stage)
    for r in rows.values():verify_formula(r)
    def info():return compare_info(rows,json.loads(run([BREW,'info','--json=v2','--formula',*sorted(rows)],env,stage,90,8000000)))
    check_installed(rows,info(),True)
    actual_deps=run([BREW,'deps','--formula','ffmpeg'],env,stage).decode().splitlines();need(set(actual_deps)==set(rows)-{'ffmpeg'},'brew runtime graph changed')
    for n,r in sorted(rows.items()):
        run([BREW,'fetch','--force-bottle','--formula',n],env,stage,90,2097152)
        cached=P(run([BREW,'--cache','--force-bottle',n],env,stage).decode().strip()).resolve(strict=True);need(cached.is_relative_to(cache.resolve()) and cached.is_file(),'bottle cache location')
        with cached.open('rb') as f:digest=hashlib.file_digest(f,'sha256').hexdigest()
        need(digest==r['bottle']['sha256'],'cached bottle SHA mismatch')
    check_installed(rows,info(),True)
    run([npm,'ci','--ignore-scripts','--no-audit','--no-fund','--fetch-retries=0','--fetch-timeout=15000'],env,np,120,2097152);need(sha((np/'package-lock.json').read_bytes())==PINS['package-lock.json'],'npm lock changed')
    # Online setup ends. All subsequent dependency install/application/fixture children
    # inherit the same OS network denial. Failure is never given an unrestricted retry.
    offline=lambda args,cwd=stage,seconds=90,cap=2097152: run([SANDBOX,'-p',POLICY,*args],env,cwd,seconds,cap)
    offline([sys.executable,'-I','-S','-B',__file__,'--netprobe'])
    offline([BREW,'install','--force-bottle','--formula','ffmpeg'],seconds=180)
    # Offline metadata query must not refresh its verified cache.
    check_installed(rows,compare_info(rows,json.loads(offline([BREW,'info','--json=v2','--formula',*sorted(rows)],cap=8000000))),False)
    offline([BREW,'linkage','--test','ffmpeg'])
    media=P('/opt/homebrew/Cellar/ffmpeg')/version(rows['ffmpeg'])/'bin';need(all((media/n).is_file() and not (media/n).is_symlink() for n in ('ffmpeg','ffprobe')),'media pair')
    enc=offline([media/'ffmpeg','-hide_banner','-encoders']);need(b'libx264' in enc and b' aac ' in enc,'required encoders')
    bundle=stage/'source.zip';app=stage/'Cut Studio Offline';src=ROOT/'offline_source_package.py'
    for args in (['build',bundle],['check',bundle],['install',bundle,app]):
        r=json.loads(offline([sys.executable,'-B',src,*args],ROOT));need(r['bundledRuntime'] is False and r['revision']==os.environ['GITHUB_SHA'],'archive revision')
    need(not (app/'data').exists(),'installed app not empty')
    tests=stage/'tests';tests.mkdir(mode=0o700)
    for n,h in WITNESSES.items():(tests/n).write_bytes(exact(ROOT/'qa'/n,h))
    (tests/'test_audio_meter_browser.cjs').write_bytes((ROOT/'qa/qa04_ci_launch.cjs').read_bytes())
    env.update({'QA04_FIXED_STAGE':str(stage),'QA04_FIXED_APP':str(app),'CUT_STUDIO_PUPPETEER':str(np/'node_modules/puppeteer-core'),'PYTHON':sys.executable,'CHROME_PATH':str(CHROME),'FFMPEG':str(media/'ffmpeg'),'FFPROBE':str(media/'ffprobe'),'CUT_STUDIO_QA_LOOPBACK_ONLY':'1','CUT_BENCH_REPEATS':'1'})
    for name in WITNESSES:
        # The inherited exchange assertion hardcodes /opt/homebrew/bin/ffmpeg.
        # Verify it is exactly the same selected executable, never silently substitute.
        need(P('/opt/homebrew/bin/ffmpeg').resolve(strict=True)==media/'ffmpeg','fixture media mismatch')
        offline([node,tests/name],app,120);print('QA04_WORKFLOW_PASS '+name,flush=True)
    need(not (app/'data').exists(),'unexpected ordinary data')
    print(json.dumps({'schema':'cut-studio.qa04-hosted-source-proof.v1','sourceArchiveSha256':hashlib.sha256(bundle.read_bytes()).hexdigest(),'threeWorkflows':True,'runtimeBundled':False,'redistributionVerified':False,'qa04Completed':False},sort_keys=True))
if __name__=='__main__':
    try:
        if sys.argv[1:]==['--netprobe']:netprobe()
        else:main()
    except (Refuse,OSError,ValueError,KeyError,subprocess.SubprocessError,TimeoutError) as e:
        print('QA04 proof refused: '+(str(e) if isinstance(e,Refuse) else type(e).__name__),file=sys.stderr);sys.exit(1)

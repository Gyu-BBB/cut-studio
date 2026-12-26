"""One public GitHub-hosted disposable ARM64 runner; never run on a user Mac."""
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import re
import signal
import stat
import struct
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SANDBOX = Path('/usr/bin/sandbox-exec')
BASE = 'feature/aud10-ci-proof-198'
PINS = {
    'qa/vst3-fixed-proof/gain.c': '54e66ce0c5262dd7cbbd73052cf09dfede1b4995ae867033ce43c7de3ef9e30a',
    'qa/vst3-fixed-proof/host.c': '88058937398567f6f8bcbe816b5880ab7b34525f10e4bd277e67b635d490e7fe',
    'qa/vst3-fixed-proof/Info.plist': '8f23dd53f4ca37f790e375cdd0e244ed2d55dcefe178f1dfa0e33c91699110ce',
    'qa/vst3-fixed-proof/proof.py': '6c6ef5aac80565f161438e1667116d864fd5765e6513cbd5a5f5c4c9da5faefe',
    'qa/vst3-fixed-proof/SDK-NOTICE.txt': 'facf3001018f7b873c04f24e41d903a3cd85154ed53206d74ef044d612bbfe54',
    'native/apple_offline_highpass_worker.swift': '47c2ed2819927fab50eaac70297052254a1baf0a8a16b1a503fcc0e8cd977651',
}
HEADER = '9f2069dea71abdd49b4b3233e90c7c485f682d1130f8bfa4c51d9fbe26797b6b'
NOTICE = PINS['qa/vst3-fixed-proof/SDK-NOTICE.txt']
ARTIFACTS = ('HostProof', 'GainProof.vst3/Contents/MacOS/GainProof',
             'GainProof.vst3/Contents/Info.plist',
             'GainProof.vst3/Contents/_CodeSignature/CodeResources')


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def exact(path, pin=None, cap=1024**2):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, 'rb') as f:
        before = os.fstat(f.fileno())
        require(stat.S_ISREG(before.st_mode) and before.st_uid == os.getuid()
                and before.st_nlink == 1 and 0 < before.st_size <= cap, 'unexpected staged file')
        data = f.read(before.st_size + 1)
        after = os.fstat(f.fileno())
    require(len(data) == before.st_size and
            (before.st_ino, before.st_mtime_ns, before.st_ctime_ns) ==
            (after.st_ino, after.st_mtime_ns, after.st_ctime_ns), 'file changed')
    require(pin is None or sha(data) == pin, 'source pin mismatch')
    return data


def hosted():
    require(os.environ.get('GITHUB_ACTIONS') == 'true'
            and os.environ.get('RUNNER_ENVIRONMENT') == 'github-hosted'
            and os.environ.get('GITHUB_REPOSITORY') == 'Gyu-BBB/cut-studio'
            and os.environ.get('GITHUB_REF') == f'refs/heads/{BASE}'
            and os.environ.get('GITHUB_EVENT_NAME') == 'push'
            and platform.system() == 'Darwin' and platform.machine() == 'arm64'
            and sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode
            and not sys.flags.optimize and SANDBOX.is_file(), 'not fixed hosted proof')
    return Path(os.environ['RUNNER_TEMP']).resolve(strict=True)


def literal(p):
    return '(literal ' + json.dumps(str(p)) + ')'


def subpath(p):
    return '(subpath ' + json.dumps(str(p)) + ')'


def compiler_profile(stage, toolchain, sdk, executables):
    # No profile fallback, no inherited user/home/checkout paths. Toolchain and
    # SDK are separately selected and validated in the fresh hosted image.
    roots = [toolchain, sdk, Path('/usr/lib'), Path('/System/Library')]
    read = ' '.join([subpath(stage), *(subpath(p) for p in roots), literal('/dev/null'), *(literal(p) for p in executables)])
    meta = {Path('/'), Path('/dev/null'), *roots, stage, *executables}
    meta.update(p for f in tuple(meta) for p in f.parents)
    return '\n'.join([
        '(version 1)', '(deny default)', '(deny network*)',
        '(allow process-fork)',
        '(allow process-exec ' + ' '.join(literal(p) for p in executables) + ')',
        '(allow file-read-metadata ' + read + ' ' + ' '.join(literal(p) for p in sorted(meta)) + ')',
        '(allow file-read-data ' + read + ')',
        '(allow file-write* ' + subpath(stage) + ')',
        '(allow sysctl-read)',
    ])


def query(args):
    r = subprocess.run(args, env={'PATH': '/usr/bin:/bin', 'LC_ALL': 'C'},
                       stdin=subprocess.DEVNULL, capture_output=True, timeout=15, check=True)
    require(not r.stderr and 0 < len(r.stdout) <= 4096, 'tool selection failed')
    return Path(r.stdout.decode('utf-8', 'strict').strip()).resolve(strict=True)


def tools():
    developer = query(['/usr/bin/xcode-select', '-p'])
    require(re.fullmatch(r'/Applications/Xcode[^/]*\.app/Contents/Developer', str(developer)),
            'unsupported SDK installation')
    toolchain = (developer / 'Toolchains/XcodeDefault.xctoolchain').resolve(strict=True)
    sdk = query(['/usr/bin/xcrun', '--sdk', 'macosx', '--show-sdk-path'])
    require(toolchain.is_relative_to(developer) and
            sdk.is_relative_to(developer / 'Platforms/MacOSX.platform/Developer/SDKs'),
            'unexpected compiler SDK roots')
    names = ('clang', 'swiftc', 'swift-frontend', 'ld', 'ld-classic', 'dsymutil')
    paths = {}
    for name in names:
        p = toolchain / 'usr/bin' / name
        if p.is_file():
            resolved = p.resolve(strict=True)
            require(resolved.is_relative_to(toolchain) and resolved.is_file(), 'unexpected executable')
            paths[name] = p
    require(all(n in paths for n in ('clang', 'swiftc', 'swift-frontend', 'ld')),
            'missing compiler')
    return toolchain, sdk, paths


def run(args, stage, *, policy, data=b'', timeout=75):
    env = {'PATH': '/usr/bin:/bin', 'HOME': str(stage), 'TMPDIR': str(stage),
           'LC_ALL': 'C', 'LANG': 'C'}
    cmd = [str(x) for x in args]
    require(type(policy) is str and policy.startswith('(version 1)\n(deny default)\n(deny network*)'), 'missing strict policy')
    cmd = [str(SANDBOX), '-p', policy, *cmd]
    p = subprocess.Popen(cmd, cwd=stage, env=env, stdin=subprocess.PIPE,
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                         start_new_session=True, close_fds=True, umask=0o077)
    try:
        out, err = p.communicate(data, timeout=timeout)
    except subprocess.TimeoutExpired:
        os.killpg(p.pid, signal.SIGKILL)
        p.communicate(timeout=5)
        raise RuntimeError('guarded process timeout') from None
    require(len(out) <= 1024**2 and len(err) <= 65536, 'unexpected output size')
    return p.returncode, out, err


def checked(args, stage, policy):
    rc, out, err = run(args, stage, policy=policy)
    require(rc == 0, f'isolated compile/sign failed (rc={rc}, stderr_bytes={len(err)})')
    require(not out, 'unexpected compiler stdout')


def load_proof():
    # Exact checked source, no arbitrary import path.
    raw = exact(ROOT/'qa/vst3-fixed-proof/proof.py', PINS['qa/vst3-fixed-proof/proof.py'])
    ns = {'__name__': '_fixed_vst3_proof'}
    exec(compile(raw, 'fixed_vst3_proof', 'exec'), ns)
    return ns['prove']


def vst(stage, toolchain, sdk, path, fetched):
    bundle = stage/'GainProof.vst3/Contents'
    (bundle/'MacOS').mkdir(parents=True, mode=0o700)
    files = {'gain.c': exact(ROOT/'qa/vst3-fixed-proof/gain.c', PINS['qa/vst3-fixed-proof/gain.c']),
             'host.c': exact(ROOT/'qa/vst3-fixed-proof/host.c', PINS['qa/vst3-fixed-proof/host.c']),
             'vst3_c_api.h': exact(fetched/'vst3_c_api.h', HEADER),
             'SDK-NOTICE.txt': exact(fetched/'LICENSE.txt', NOTICE),
             'GainProof.vst3/Contents/Info.plist': exact(ROOT/'qa/vst3-fixed-proof/Info.plist', PINS['qa/vst3-fixed-proof/Info.plist'])}
    require(len(files['vst3_c_api.h']) == 244123 and len(files['SDK-NOTICE.txt']) == 1856
            and files['SDK-NOTICE.txt'] == exact(ROOT/'qa/vst3-fixed-proof/SDK-NOTICE.txt', NOTICE),
            'SDK input mismatch')
    for n, raw in files.items():
        f = stage/n
        f.write_bytes(raw)
        f.chmod(0o400)
    executables = sorted(set(path.values()) | {p.resolve(strict=True) for p in path.values()} | {Path('/usr/bin/codesign')})
    policy = compiler_profile(stage, toolchain, sdk, executables)
    common = [path['clang'], '-std=c11', '-arch', 'arm64', '-O2', '-isysroot', sdk, '-I.']
    checked([*common, '-fvisibility=hidden', '-bundle', 'gain.c', '-o',
             'GainProof.vst3/Contents/MacOS/GainProof'], stage, policy)
    checked([*common, 'host.c', '-framework', 'CoreFoundation', '-o', 'HostProof'], stage, policy)
    checked(['/usr/bin/codesign', '--force', '--sign', '-', '--timestamp=none', 'GainProof.vst3'], stage, policy)
    checked(['/usr/bin/codesign', '--verify', '--strict', 'GainProof.vst3'], stage, policy)
    checked(['/usr/bin/codesign', '--verify', '--strict', 'HostProof'], stage, policy)
    for n, raw in files.items():
        require(exact(stage/n, sha(raw)) == raw, 'compiler modified input')
    pins = {f: sha(exact(stage/f)) for f in ARTIFACTS}
    result = load_proof()(stage, pins)
    return {'artifactSha256': pins, 'proof': result, 'compilerProfileSha256': sha(policy.encode())}


def au(stage, toolchain, sdk, path):
    name = 'apple_offline_highpass_worker.swift'
    raw = exact(ROOT/'native'/name, PINS['native/'+name])
    src = stage/name
    src.write_bytes(raw)
    src.chmod(0o400)
    policy = compiler_profile(stage, toolchain, sdk, sorted(set(path.values()) | {p.resolve(strict=True) for p in path.values()}))
    # Fixed reviewed QA build, no patched source. Separate native worker strict
    # policy with no build directory read/write and only concrete Apple AU IPC.
    checked([path['swiftc'], '-sdk', sdk, '-module-cache-path', stage/'cache',
             '-D', 'QA_FAILURE', '-O', src, '-o', stage/'worker'], stage, policy)
    require(exact(src, sha(raw)) == raw, 'compiler modified input')
    binary = exact(stage/'worker')
    with tempfile.TemporaryDirectory(prefix='cut-apple-eq-worker-', dir=stage.parent) as d:
        w = Path(d).resolve()
        worker = w/'worker'
        worker.write_bytes(binary)
        worker.chmod(0o500)
        read = (Path('/'), Path('/dev/null'), w, worker)
        meta = {p for f in read for p in f.parents}
        system = ' (subpath "/usr/lib") (subpath "/System/Library")'
        strict = '\n'.join(['(version 1)', '(deny default)', '(deny network*)',
            '(allow process-exec '+literal(worker)+')', '(allow sysctl-read)',
            '(allow mach-lookup (global-name "com.apple.audio.AudioComponentRegistrar") (global-name "com.apple.audio.audiohald"))',
            '(allow file-read-metadata '+' '.join(literal(p) for p in sorted(set(read)|meta))+system+')',
            '(allow file-read-data '+' '.join(literal(p) for p in read)+system+')'])
        frames = 24000
        pcm = b''.join(struct.pack('<ff', .1*math.sin(2*math.pi*50*i/48000)+.1*math.sin(2*math.pi*2000*i/48000),
                                   .1*math.sin(2*math.pi*50*i/48000)+.1*math.sin(2*math.pi*2000*i/48000)) for i in range(frames))
        def render(mode, cutoff=120):
            require(exact(worker, sha(binary)) == binary, 'worker changed')
            return run([worker, '--frames', str(frames), '--cutoff-hz', str(cutoff), mode],
                       w, policy=strict, data=pcm, timeout=12)
        a = render('--render')
        b = render('--render')
        rejected = render('--qa-reject-result')
        invalid = render('--render', 121)
        require(a[0] == b[0] == 0 and not a[2] and a == b and len(a[1]) == len(pcm)
                and rejected == (70, a[1], b'') and invalid == (64,b'',b''),
                'AU replay or explicit output rejection failed')
        def amplitude(buf, hz):
            v = [struct.unpack_from('<f', buf, 8*i)[0] for i in range(4800,frames)]
            require(all(math.isfinite(x) for x in v), 'nonfinite AU PCM')
            return 2*math.hypot(sum(x*math.sin(2*math.pi*hz*i/48000) for i,x in enumerate(v,4800)),
                                sum(x*math.cos(2*math.pi*hz*i/48000) for i,x in enumerate(v,4800)))/len(v)
        require(amplitude(a[1],50) < .5*amplitude(pcm,50)
                and .8 < amplitude(a[1],2000)/amplitude(pcm,2000) < 1.2,
                'AU independent response check failed')
        return {'workerSha256': sha(binary), 'inputSha256': sha(pcm), 'outputSha256': sha(a[1]),
                'fixedReplayExact': True, 'rejectAfterOutput': True, 'invalidContractRejected': True,
                'responseMeasured': True, 'strictProfileSha256': sha(strict.encode())}


def main():
    temp = hosted()
    fetched = temp/'aud10-sdk-198'
    for n, pin in PINS.items():
        exact(ROOT/n,pin)
    tools_ = tools()
    with tempfile.TemporaryDirectory(prefix='cut-aud10-ci-', dir=temp) as d:
        base = Path(d).resolve()
        v = base/'vst'
        a = base/'au'
        v.mkdir(mode=0o700)
        a.mkdir(mode=0o700)
        result = {'schema':'cut-studio.aud10-ci-fixed-proof.v1', 'vst':vst(v,*tools_,fetched),
                  'auHighPass':au(a,*tools_), 'registrationCreated':False, 'hostCompatibilityClaim':False}
        print(json.dumps(result, sort_keys=True))

if __name__ == '__main__':
    main()

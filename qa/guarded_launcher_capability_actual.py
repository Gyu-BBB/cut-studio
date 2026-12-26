"""Explicit fixed installed-tool capability witness. No app, user media or network."""
import errno
import hashlib
import json
import os
from pathlib import Path
import shutil
import socket
import stat
import subprocess
import sys
import tempfile
import time

ROOT=Path('/private/tmp/cut-qa04-toolchain-capability-199')
MODE='CUT_STUDIO_QA_CAPABILITY_ACTUAL'
APPROVE='--approve-fixed-capability-actual'
MAC='/usr/bin/sandbox-exec'
PY=Path('/opt/homebrew/Cellar/python@3.13/3.13.3/Frameworks/Python.framework/Versions/3.13/bin/python3.13')
FFMPEG=Path('/opt/homebrew/Cellar/ffmpeg/7.1.1_2/bin/ffmpeg')
FFPROBE=FFMPEG.with_name('ffprobe')
MEDIA_PINS={PY:'34af8eed630f46919dcb77457077ae3564f7cd25f5d83c56530e64d00de78804',
            FFMPEG:'48cc76fa936aec61e6459da4366ad8d99da34e4a7f98be66ff5a9130d8ab366f',
            FFPROBE:'28c9fe73413260e2ea4eba2e7ab58f80dcc2e81c5f6f85477bc74c17904b9865'}
SOURCE_PINS={'launcher_preflight.py':'8c921adcf6a6b304dfb584a0230b7a3a014c456b08876885aaa358c3fb4f2a3f',
             'media_toolchain.py':'a77d91282065de8e42ff9d08dd704f2b52d26999d1179472c22d63729c62b291',
             'offline_media_routes.py':'8fed42a479daf29ed618294256b71a91757180a00fcf0425006e659cbf9db46b'}
# More restrictive than the existing loopback-only control: no loopback
# exception is needed here. No child file writes and no user-home reads.
PROFILE='''(version 1)
(allow default)
(deny network*)
(deny file-write*)
(deny file-read* (subpath "/Users"))
(deny process-exec)
(allow process-exec (literal "/opt/homebrew/Cellar/python@3.13/3.13.3/Frameworks/Python.framework/Versions/3.13/bin/python3.13") (literal "/opt/homebrew/Cellar/ffmpeg/7.1.1_2/bin/ffmpeg") (literal "/opt/homebrew/Cellar/ffmpeg/7.1.1_2/bin/ffprobe"))
'''
OPTIONS=('-encoders','-filters','-decoders','-demuxers','-muxers','-devices','-protocols')
EXPECTED_LABELS=('기본 실행: H.264/AAC','기본 32×32 MP4 검사','기본 H.264/AAC MP4 내보내기',
                 'H.264 하드웨어 MP4 (제한된 SDR)','일반 MP4 프록시','짧은 MP4 하드웨어 프록시',
                 'ProRes/PCM MOV 미리보기','HEVC 하드웨어 MP4','ProRes MOV (422 / 투명 4444)',
                 'WAV (24비트 PCM)','오디오 스템 (32비트 float / 24비트 마스터)','PNG 시퀀스',
                 'TIFF 시퀀스','HEVC 소프트웨어 MP4','제목·자막 합성 (글꼴 별도)','PQ/HLG → SDR 변환')
CAP=512*1024
WALL=60


def need(ok):
    if not ok:raise ValueError('CAPABILITY_ACTUAL_REFUSED')


def checked_pin(path,pin):
    need(path.is_absolute() and path.resolve(strict=True)==path)
    stamp=lambda s:(s.st_dev,s.st_ino,s.st_size,s.st_mode,s.st_uid,s.st_nlink,s.st_mtime_ns,s.st_ctime_ns)
    with os.fdopen(os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK),'rb') as f:
        before=os.fstat(f.fileno())
        need(stat.S_ISREG(before.st_mode) and not before.st_mode&0o022
             and 0<before.st_size<=16*1024**2 and stamp(before)==stamp(path.lstat()))
        h=hashlib.sha256()
        for chunk in iter(lambda:f.read(64*1024),b''):h.update(chunk)
        need(h.hexdigest()==pin and stamp(before)==stamp(os.fstat(f.fileno()))==stamp(path.lstat()))


def pins():
    for path,pin in MEDIA_PINS.items():checked_pin(path,pin)
    for name,pin in SOURCE_PINS.items():checked_pin(ROOT/name,pin)


def sequences():
    f,p=map(str,(FFMPEG,FFPROBE))
    encode=[f,'-v','error','-nostdin','-xerror','-f','lavfi','-i','color=red:s=32x32:r=24',
            '-f','lavfi','-i','sine=frequency=440:sample_rate=48000','-t','0.167',
            '-c:v','libx264','-pix_fmt','yuv420p','-threads','1','-c:a','aac','-movflags',
            'frag_keyframe+empty_moov','-f','mp4','pipe:1']
    probe=[p,'-v','error','-protocol_whitelist','pipe','-f','mov','-show_entries','stream=codec_name','-of','csv=p=0','pipe:0']
    return [[f,'-version'],[p,'-version'],[f,'-hide_banner','-encoders'],[f,'-hide_banner','-filters'],
            encode,probe,*[[f,'-hide_banner',option] for option in OPTIONS[2:]]]


class Trace:
    def __init__(self,run):
        self.run=run;self.count=0;self.media=None;self.checked=False

    def __call__(self,args,data=None):
        expected=sequences();i=self.count
        need(i<len(expected) and args==expected[i])
        need(data is None if i!=5 else type(data) is bytes and data==self.media)
        result=self.run(args,data)
        need(result is not None and result.returncode==0 and type(result.stdout) is bytes
             and type(result.stderr) is bytes and len(result.stdout)<=CAP and len(result.stderr)<=CAP)
        if i==4:
            need(128<len(result.stdout)<128*1024 and result.stdout[4:8]==b'ftyp')
            self.media=result.stdout
        if i==5:
            need(result.stdout.splitlines()==[b'h264',b'aac'])
            self.checked=True
        self.count+=1
        return result


def report_proof(notes,trace):
    header=[i for i,n in enumerate(notes) if n.startswith('[오프라인 기능 목록]')]
    need(len(header)==1 and trace.count==len(sequences()) and trace.checked)
    rows=notes[header[0]+1:header[0]+1+len(EXPECTED_LABELS)]
    need(len(rows)==16)
    listed=missing=unknown=0
    for i,(row,label) in enumerate(zip(rows,EXPECTED_LABELS)):
        scope='기본 요구' if i<3 else '선택 기능'
        states=('목록 확인','목록 누락','목록 확인 불가')
        prefixes=[f'[{scope} · {state}] {label} (' for state in states]
        found=[k for k,prefix in enumerate(prefixes) if row.startswith(prefix)]
        need(len(found)==1 and row.endswith(')'))
        if found[0]==0:listed+=1
        elif found[0]==1:missing+=1
        else:unknown+=1
        need(('기본 32×32 H.264/AAC 출력 검사 통과' in row and '실행 미검증' not in row)
             if i==1 else ('실행 미검증' in row and '출력 검사 통과' not in row))
    # All 16 declarations are expected for this exact installed pair. If a
    # listing is malformed/missing, keep the exact bounded aggregate only.
    return {'rows':16,'listed':listed,'missing':missing,'unknown':unknown,'commands':trace.count,
            'basicSmokePassed':True,'optionalExecutionVerified':False,'installedPairOnly':True,
            'cleanInstallVerified':False,'redistributionRightsVerified':False,'editorStarted':False,
            'networkDenied':True,'loopbackUsed':False}


def environment(owned):
    return {'PATH':'/usr/bin:/bin','HOME':str(owned/'home'),'TMPDIR':str(owned),
            'TMP':str(owned),'TEMP':str(owned),'LANG':'en_US.UTF-8','LC_ALL':'en_US.UTF-8',
            MODE:'1','CUT_STUDIO_MEDIA_BIN':str(FFMPEG.parent)}


def child(owned):
    flags=sys.flags
    actual=dict(os.environ)
    # Darwin inserts this per-user hint on some process launches.
    hint=actual.pop('__CF_USER_TEXT_ENCODING',None)
    if hint is not None:
        import re
        m=re.fullmatch(r'0x([A-Fa-f0-9]{1,8}):0x[A-Fa-f0-9]{1,8}:0x[A-Fa-f0-9]{1,8}',hint)
        need(m is not None and int(m[1],16)==os.geteuid())
    need(actual==environment(owned) and Path.cwd()==ROOT and sys.platform=='darwin'
         and os.uname().machine=='arm64' and flags.isolated and flags.no_site and flags.dont_write_bytecode
         and Path(sys.executable).resolve(strict=True)==PY and sys.version_info[:3]==(3,13,3))
    # Fixed reserved address, accept only immediate kernel policy denial.
    with socket.socket() as connection:
        connection.settimeout(.5)
        need(connection.connect_ex(('192.0.2.1',80)) in (errno.EPERM,errno.EACCES))
    pins()
    sys.path.insert(0,str(ROOT))
    import launcher_preflight as product
    import media_toolchain
    import offline_media_routes
    for module,name in ((product,'launcher_preflight.py'),(media_toolchain,'media_toolchain.py'),
                        (offline_media_routes,'offline_media_routes.py')):
        need(Path(module.__file__)==ROOT/name)
    trace=Trace(product._run);product._run=trace;notes=[]
    need(product.evaluate(notes.append,detail=True,capabilities=True) is True)
    proof=report_proof(notes,trace)
    pins()
    print(json.dumps(proof,sort_keys=True))


def command(owned):
    return ['/usr/bin/nice','-n','15',MAC,'-p',PROFILE,str(PY),'-I','-S','-B',str(ROOT/'qa/guarded_launcher_capability_actual.py'),'--child',str(owned)]


def valid_proof(raw):
    def unique(pairs):
        d={}
        for k,v in pairs:
            need(k not in d);d[k]=v
        return d
    need(0<len(raw)<=4096)
    value=json.loads(raw,object_pairs_hook=unique)
    expected={'rows':16,'listed':16,'missing':0,'unknown':0,'commands':11,
              'basicSmokePassed':True,'optionalExecutionVerified':False,'installedPairOnly':True,
              'cleanInstallVerified':False,'redistributionRightsVerified':False,'editorStarted':False,
              'networkDenied':True,'loopbackUsed':False}
    need(type(value) is dict and set(value)==set(expected))
    for k,v in expected.items():
        need(type(value[k]) is type(v))
        if k not in ('listed','missing','unknown'):need(value[k]==v)
    need(all(0<=value[k]<=16 for k in ('listed','missing','unknown')) and
         sum(value[k] for k in ('listed','missing','unknown'))==16)
    return value


def parent():
    need(sys.argv[1:]==[APPROVE] and os.environ.get(MODE)=='1' and Path.cwd()==ROOT
         and ROOT.resolve(strict=True)==ROOT and ROOT.stat().st_uid==os.geteuid()
         and not ROOT.stat().st_mode&0o022 and os.uname().machine=='arm64'
         and sys.flags.isolated and sys.flags.no_site and sys.flags.dont_write_bytecode
         and Path(sys.executable).resolve(strict=True)==PY and sys.version_info[:3]==(3,13,3))
    pins()
    sys.path.insert(0,str(ROOT))
    from qa import guarded_hidden_psd_browser as owner
    from qa import offline_editor_execution as resource
    status={'status':'notStarted','proof':None,'ownedGroupGone':True,'ownedTempMarkerAbsent':True}
    old=os.umask(0o077)
    try:
        with tempfile.TemporaryDirectory(prefix='cut-capability-guard-',dir='/private/tmp') as scratch:
            owned=Path(tempfile.mkdtemp(prefix='cut-capability-owned-',dir='/private/tmp')).resolve()
            (owned/'home').mkdir(mode=0o700)
            try:
                resource.fresh_idle();owner.checkpoint(Path(scratch),'before-start')
                with tempfile.TemporaryFile(dir=scratch) as out,tempfile.TemporaryFile(dir=scratch) as err:
                    proc=subprocess.Popen(command(owned),cwd=ROOT,env=environment(owned),stdin=subprocess.DEVNULL,
                                          stdout=out,stderr=err,start_new_session=True)
                    group=owner.OwnedGroup(proc.pid,os.geteuid(),os.getpid(),os.getpgrp())
                    status['ownedGroupGone']=False;status['ownedTempMarkerAbsent']=False
                    try:
                        need(os.getpgid(proc.pid)==proc.pid and os.getsid(proc.pid)==proc.pid)
                        group.session_proved=True;group.confirm(owner.processes())
                        start=time.monotonic()
                        while owner.peek_exit(proc) is None:
                            _,escaped=group.observe(owner.processes());need(not escaped)
                            need(time.monotonic()-start<WALL and max(os.fstat(out.fileno()).st_size,os.fstat(err.fileno()).st_size)<=CAP)
                            owner.checkpoint(Path(scratch),'child-active',proc.pid)
                            time.sleep(.15)
                        need(owner.peek_exit(proc)==0 and os.fstat(out.fileno()).st_size<=4096 and os.fstat(err.fileno()).st_size<=CAP)
                        out.seek(0);status['proof']=valid_proof(out.read(4097))
                        owner.checkpoint(Path(scratch),'after-exit')
                        status['status']='passed' if status['proof']['listed']==16 else 'inventoryIncomplete'
                    finally:
                        try:
                            status['ownedGroupGone']=owner.cleanup(proc,group)
                            status['ownedTempMarkerAbsent']=owner.marker_absent(owned)
                        except (ValueError,RuntimeError,OSError,subprocess.SubprocessError):
                            try:owner._last_resort(proc,group)
                            except (ValueError,RuntimeError,OSError,subprocess.SubprocessError):pass
                            status.update(ownedGroupGone=False,ownedTempMarkerAbsent=False)
            except owner.Blocked as exc:status.update(status='guardBlocked',guardEvidence=exc.evidence,proof=None)
            except (ValueError,RuntimeError,OSError,subprocess.SubprocessError):status.update(status='proofRefused',proof=None)
            finally:
                if status['ownedGroupGone'] and status['ownedTempMarkerAbsent']:
                    shutil.rmtree(owned);status['ownedTempRemoved']=True
                else:status.update(status='cleanupUnverified',ownedTempRemoved=False,proof=None)
            print(json.dumps(status,sort_keys=True))
            return 0 if status['status']=='passed' else 75 if status['status']=='guardBlocked' else 1
    finally:os.umask(old)


if __name__=='__main__':
    if len(sys.argv)==3 and sys.argv[1]=='--child':
        try:child(Path(sys.argv[2]))
        except (ValueError,RuntimeError,OSError,subprocess.SubprocessError):raise SystemExit('CAPABILITY_ACTUAL_CHILD_REFUSED') from None
    else:sys.exit(parent())

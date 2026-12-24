"""Explicit owned ordinary-render proof using already-pinned copied runtimes.

No HTTP, browser, sockets, host application, user media, installed tools,
network, automatic retry, or distribution certification. Source-only QA tool.
"""
from __future__ import annotations

import argparse
from fractions import Fraction
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import struct
import subprocess
import sys
import tempfile
import time
import zipfile
import zlib

import offline_editor_smoke_plan as plan
import chunk_export_resource_guard as guard
from offline_runtime_manifest import need, unique_fields
from qa import guarded_hidden_psd_browser as ownership

FORMAT='cut-studio.private-editor-render-proof-v1'
MODE='CUT_STUDIO_QA_PRIVATE_EDITOR_RENDER'
W,H,FPS=1280,720,30
FRAMES=6
SAMPLES=9600
VIDEO_BYTES=W*H*3*FRAMES
CAP=guard.MAX_STAGE_FILE_BYTES
REPORT_CAP=256*1024
ERR_CAP=64*1024
MAX_ENTRIES=1200
MAX_DEPTH=8
WALLS={'ordinary-render':75,'output-clock':15,'output-packets':15,'video-decode':30,'audio-decode':15}
PROFILE_CAP=2*1024**2
OUTPUT_NAME=re.compile(r'offline-proof · [0-9]{8}-[0-9]{6}-abcdef\.mp4\Z')
VERIFIER_OUTPUT_NAME='verified-output.mp4'
CUT_PROOF='two-cuts'
COMPOSITE_PROOF='mirror-composite'
MOTION_PROOF='linear-motion'
PROOF_KINDS=(CUT_PROOF,COMPOSITE_PROOF,MOTION_PROOF)
# All non-seam pixels keep the old full-color tolerance.  The four-column
# margin on each side of this 4:2:0 chroma boundary has its own color bound.
SEAM_MARGIN=4


def fixed_proof(kind):
    need(type(kind) is str and kind in PROOF_KINDS,'unknown fixed project proof')
    return kind


def digest(value):
    return hashlib.sha256(value).hexdigest()


def encode_json(value):
    return json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode('utf-8')


def same_report(expected,actual):
    need(type(expected) is dict and expected==actual and expected.get('status')=='bound_metadata_preflight_only'
         and expected.get('exactRuntimeBytesChecked') is True and
         all(expected.get(k) is False for k in (*plan.FLAGS,'runtimeExecuted','editorExecuted','executionReady',
                                                'sourceExtractionPerformed','staticSignatureRechecked')),
         'combined proof-plan binding differs')


def png_rows(row):
    def chunk(t,data):
        return struct.pack('>I',len(data))+t+data+struct.pack('>I',zlib.crc32(t+data)&0xffffffff)
    need(type(row) is bytes and len(row)==W*4,'fixed RGBA fixture row required')
    row=b'\0'+row
    return (b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',W,H,8,6,0,0,0))
            +chunk(b'IDAT',zlib.compress(row*H,9))+chunk(b'IEND',b''))


def png(rgb):
    need(type(rgb) is tuple and len(rgb)==3 and all(type(c)is int and c in (0,255) for c in rgb),'fixed opaque fixture color required')
    return png_rows(bytes((*rgb,255))*W)


def composite_fixture():
    # Blue opaque left half and green clear right half.  The green bytes are
    # intentionally nonzero: a broken alpha path is independently detectable.
    foreground=png_rows(bytes((0,0,255,255))*(W//2)+bytes((0,255,0,0))*(W//2))
    files={'data/media/red.png':png((255,0,0)),'data/media/overlay.png':foreground}
    ids=('red','overlay')
    for ident in ids:
        files[f'data/media/{ident}.json']=encode_json({'id':ident,'name':ident+'.png','type':'image',
            'filename':ident+'.png','duration':5.0,'width':W,'height':H,'hasAudio':False,
            'url':'/media/'+ident,'size':len(files[f'data/media/{ident}.png'])})
    project={'id':'offline-proof','version':1,'name':'offline-proof','width':W,'height':H,'fps':FPS,
             'tracks':[{'id':'visual','type':'visual','name':'Visual','muted':False},
                       {'id':'over','type':'visual','name':'Overlay','muted':False}],
             'assets':[{'id':i} for i in ids],
             'clips':[{'id':'red','assetId':'red','trackId':'visual','kind':'image','start':0,'duration':.2},
                      {'id':'overlay','assetId':'overlay','trackId':'over','kind':'image','start':.1,'duration':.1,
                       'effects':[{'type':'mirrorHorizontal','enabled':True}]}]}
    files['data/projects/offline-proof.cutstudio.json']=encode_json(project)
    return files


def motion_fixture():
    # One opaque white still, ordinary half scale and two position endpoints.
    # Black outside the moving image is the native ordinary canvas, not an
    # additional layer that could conceal a broken placement.
    white=png((255,255,255))
    files={'data/media/white.png':white,
           'data/media/white.json':encode_json({'id':'white','name':'white.png','type':'image',
               'filename':'white.png','duration':5.0,'width':W,'height':H,'hasAudio':False,
               'url':'/media/white','size':len(white)})}
    project={'id':'offline-proof','version':1,'name':'offline-proof','width':W,'height':H,'fps':FPS,
             'tracks':[{'id':'visual','type':'visual','name':'Visual','muted':False}],
             'assets':[{'id':'white'}],
             'clips':[{'id':'white','assetId':'white','trackId':'visual','kind':'image','start':0,
                       'duration':.2,'scale':.5,'x':.25,'y':.5,
                       'motionKeys':[{'t':0,'x':.25,'y':.5,'ease':'linear'},
                                     {'t':1,'x':.625,'y':.5,'ease':'linear'}]}]}
    files['data/projects/offline-proof.cutstudio.json']=encode_json(project)
    return files


def fixture(proof_kind=CUT_PROOF):
    if fixed_proof(proof_kind)==COMPOSITE_PROOF:return composite_fixture()
    if proof_kind==MOTION_PROOF:return motion_fixture()
    files={}
    ids=('red','blue')
    for ident,rgb in zip(ids,((255,0,0),(0,0,255))):
        files[f'data/media/{ident}.png']=png(rgb)
        files[f'data/media/{ident}.json']=encode_json({'id':ident,'name':ident+'.png','type':'image',
            'filename':ident+'.png','duration':5.0,'width':W,'height':H,'hasAudio':False,
            'url':'/media/'+ident,'size':len(files[f'data/media/{ident}.png'])})
    project={'id':'offline-proof','version':1,'name':'offline-proof','width':W,'height':H,'fps':FPS,
             'tracks':[{'id':'visual','type':'visual','name':'Visual','muted':False}],
             'assets':[{'id':i} for i in ids],
             'clips':[{'id':i,'assetId':i,'trackId':'visual','kind':'image',
                       'start':n/10,'duration':.1} for n,i in enumerate(ids)]}
    files['data/projects/offline-proof.cutstudio.json']=encode_json(project)
    return files


def new_file(root,name,body):
    path=root/name
    need(root.is_absolute() and path.is_relative_to(root) and '..' not in Path(name).parts
         and not Path(name).is_absolute(),'invalid private destination')
    path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,'wb') as out:
        out.write(body)
    path.chmod(0o600)


def safe_tree(root):
    """Recursive bounded stage inventory. Reject links, devices and raced reads.

    Includes source extraction, scratch and parent-owned named output logs.
    """
    n=0
    result={}
    flags=os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW
    rootfd=os.open(root,flags)
    try:
        base=os.fstat(rootfd)
        def valid(st):
            nonlocal n
            need(st.st_dev==base.st_dev and st.st_uid==os.geteuid()
                 and not stat.S_IMODE(st.st_mode)&0o077,'nonprivate stage entry')
            n+=1
            need(n<=MAX_ENTRIES,'private stage entry cap exceeded')
        valid(base)
        def visit(fd,parts,depth):
            need(depth<=MAX_DEPTH,'private stage depth exceeded')
            for name in os.listdir(fd):
                st=os.stat(name,dir_fd=fd,follow_symlinks=False)
                valid(st)
                if stat.S_ISDIR(st.st_mode):
                    child=os.open(name,flags,dir_fd=fd)
                    try:
                        observed=os.fstat(child)
                        need((st.st_dev,st.st_ino,st.st_mode,st.st_uid)==
                             (observed.st_dev,observed.st_ino,observed.st_mode,observed.st_uid),
                             'private stage directory changed')
                        visit(child,parts+(name,),depth+1)
                    finally:os.close(child)
                else:
                    need(stat.S_ISREG(st.st_mode) and st.st_nlink==1,'private stage nonregular entry')
                    result['/'.join(parts+(name,))]=st.st_size
        visit(rootfd,(),0)
        return result
    finally:os.close(rootfd)


def fresh_idle():
    # Never treat an absent/ambiguous HID report as quiet.
    raw=subprocess.check_output(['/usr/sbin/ioreg','-r','-d','1','-c','IOHIDSystem'],timeout=3)
    matches=re.findall(rb'"HIDIdleTime"\s*=\s*([0-9]+)',raw)
    need(len(raw)<=256*1024 and len(matches)==1 and len(matches[0])<=20
         and int(matches[0])>=90_000_000_000,'Mac user idle unavailable')


def checkpoint(owned,flat,phase,child=None):
    """Reuse existing process/free/disk sampling and guard; count ALL nested bytes.

    flat must stay empty forever. It is not an alternate stage byte source.
    Exact private tree inventory is mandatory on every checkpoint.
    """
    try:
        if phase=='before-start':fresh_idle()
        plan.media.owned_dir(flat)
        need(flat.parent==owned and not any(flat.iterdir()),'flat process sample gate must stay empty')
        sample=guard.sample(flat,child)
        need(sample['stageBytes']==sample['maxStageFileBytes']==0,'flat process sample gate changed')
        sizes=safe_tree(owned)
        sample['stageBytes']=sum(sizes.values())
        sample['maxStageFileBytes']=max(sizes.values(),default=0)
    except (ValueError,OSError,subprocess.SubprocessError):
        raise ownership.Blocked(phase,'sampleUnavailable') from None
    try:guard.enforce(sample,phase=='before-start')
    except ValueError:raise ownership.Blocked(phase,guard.violated_field(sample,phase=='before-start'),sample) from None


def paths_for(root,names):
    files={root/name for name in names}
    dirs={root}|{d for p in files for d in p.parents if d.is_relative_to(root)}
    return files,dirs


def sandbox_profile(app,app_files,pr,py_receipt,fr,ff_receipt,scratch,fixture_files,denied,*,verifier_output=None):
    literal=lambda p:'(literal '+json.dumps(str(p))+')'
    subpath=lambda p:'(subpath '+json.dumps(str(p))+')'
    ff,fd=paths_for(fr,ff_receipt['files'])
    if verifier_output is None:
        af,ad=paths_for(app,app_files)
        pf,pd=paths_for(pr,py_receipt['files'])
        need(pd<=({pr}|{pr/n for n in py_receipt['directories']}),'missing private Python directory')
        pd|={pr/n for n in py_receipt['directories']}
        sf,sd=paths_for(scratch,fixture_files)
        mutable=(scratch/'tmp',scratch/'data'/'exports')
        sd.update((*mutable,scratch/'home'))
        reads={Path('/'),Path('/dev/null'),*af,*ad,*pf,*pd,*ff,*fd,*sf,*sd}
        metadata=reads|{pr/plan.python.ZIP}|{p for item in reads for p in item.parents}
    else:
        need(verifier_output==scratch/'data'/'exports'/VERIFIER_OUTPUT_NAME and str(verifier_output).isascii(),
             'invalid private verifier output')
        mutable=()
        reads={Path('/'),Path('/dev/null'),*ff,*fd,verifier_output,scratch/'tmp',scratch/'home'}
        metadata=reads|{p for item in reads for p in item.parents}
    system=' (subpath "/usr/lib") (subpath "/System/Library")'
    exact_exec=[fr/p for p in plan.media.ROLE_PATHS.values()]
    # Execute the previously independently verified embedded interpreter
    # directly. The framework stub calls posix_spawn for that binary, which
    # is deliberately not separately permitted. Do not allow both.
    if verifier_output is None:exact_exec.insert(0,pr/plan.python.framework.APP)
    lines=['(version 1)','(deny default)','(deny network*)','(deny file-write*)',
           *(['(allow process-fork)'] if verifier_output is None else []),
           '(allow process-exec '+' '.join(map(literal,exact_exec))+')',

           '(allow sysctl-read)',
           '(allow file-read-metadata '+' '.join(map(literal,sorted(metadata)))+system+' '+ ' '.join(map(subpath,mutable))+')',
           '(allow file-read-data '+' '.join(map(literal,sorted(reads)))+system+' '+ ' '.join(map(subpath,mutable))+')',
           *(['(allow file-write* '+' '.join(map(subpath,mutable))+')'] if mutable else [])]
    for root in denied:
        lines.append('(deny file-read* process-exec '+subpath(root)+')')
    # Source/media/project data and all runtime files are never writable.
    # Declared writable roots are only two newly created owned scratch dirs.
    return '\n'.join(lines)


WORKER_STAGES=('worker-entered','stdlib-import','runtime-path-check','source-import',
               'app-path-check','copied-media-check','ordinary-project-load','ordinary-validate',
               'validated-clip-check','ordinary-render','output-state-check','proof-complete')
WORKER_CODES=frozenset(('PERMISSION','NOT_FOUND','IMPORT','OS_ERROR','VALUE','ASSERTION',
                        'RUNTIME','SUBPROCESS','SYNTAX','KEY','TYPE','OTHER',
                        'FFMPEG_FAILED','RENDER_PERMISSION','RENDER_NOT_FOUND','RENDER_FAILED'))
MARK=b'CUT_STUDIO_PROOF_STAGE:'
FAIL=b'CUT_STUDIO_PROOF_FAILURE:'


WORKER=r"""
import sys
def enter(name):
    global stage
    stage=name
    print('CUT_STUDIO_PROOF_STAGE:'+name,flush=True)
def refuse(code):
    print('CUT_STUDIO_PROOF_FAILURE:'+stage+':'+code,flush=True)
    raise SystemExit(1)
enter('worker-entered')
try:
    enter('stdlib-import')
    from pathlib import Path
    import json,os
    enter('runtime-path-check')
    app,scratch,pr,fr=map(Path,sys.argv[1:5])
    embedded=pr/'Resources/Python.app/Contents/MacOS/Python'
    assert sys.implementation.name=='cpython'
    assert sys.flags.isolated and sys.flags.no_site and sys.flags.dont_write_bytecode and sys.flags.ignore_environment
    assert 'site' not in sys.modules and Path(sys.executable)==embedded and Path(sys._base_executable)==embedded
    assert all(Path(p)==pr for p in (sys.prefix,sys.base_prefix,sys.exec_prefix,sys.base_exec_prefix))
    assert len(sys.path)==3 and {Path(p) for p in sys.path}=={pr/'lib/python313.zip',pr/'lib/python3.13',pr/'lib/python3.13/lib-dynload'}
    enter('source-import')
    sys.path.insert(0,str(app))
    import server
    enter('app-path-check')
    assert Path(server.__file__)==app/'server.py' and server.ROOT==app
    assert server.DATA==scratch/'data' and server.EXPORTS==scratch/'data'/'exports'
    enter('copied-media-check')
    assert server.FFMPEG==str(fr/'bin/ffmpeg') and server.FFPROBE==str(fr/'bin/ffprobe')
    enter('ordinary-project-load')
    raw=server.load(server.PROJECTS/'offline-proof.cutstudio.json')
    enter('ordinary-validate')
    project=server.validate(raw)
    enter('validated-clip-check')
    assert [(c['assetId'],round(c['start']*30),round(c['duration']*30)) for c in project['clips']]==[('red',0,3),('blue',3,3)]
    token='abcdef0123456789abcdef0123456789'
    server.TASKS[token]={'state':'queued','percent':0,'renderFormat':'mp4'}
    enter('ordinary-render')
    server.render(project,token)
    result=server.TASKS[token]
    if result.get('state')=='failed':
        # server.render catches errors internally; classify only fixed,
        # existing message prefixes. Do not print even a substring.
        error=result.get('error')
        if type(error) is str and len(error)<=1900:
            if error.startswith('FFmpeg 내보내기 실패:'):refuse('FFMPEG_FAILED')
            if error.startswith(('[Errno 13] Permission denied','[Errno 1] Operation not permitted')):refuse('RENDER_PERMISSION')
            if error.startswith('[Errno 2] No such file or directory'):refuse('RENDER_NOT_FOUND')
        refuse('RENDER_FAILED')
    enter('output-state-check')
    assert result['state']=='complete' and result['percent']==100
    assert result['encoderCodec']=='libx264' and result['encoderPath']=='software'
    assert not server.ACTIVE_RENDER
    enter('proof-complete')
    print(json.dumps({'ordinaryRenderComplete':True,'validatedClips':2,'copiedMediaConfigured':True,
                      'softwareH264':True,'privatePrefixes':True,'httpStarted':False}),flush=True)
except SystemExit:
    raise
except BaseException as exc:
    names={'PermissionError':'PERMISSION','FileNotFoundError':'NOT_FOUND','ModuleNotFoundError':'IMPORT',
           'ImportError':'IMPORT','OSError':'OS_ERROR','ValueError':'VALUE','AssertionError':'ASSERTION',
           'RuntimeError':'RUNTIME','SubprocessError':'SUBPROCESS','CalledProcessError':'SUBPROCESS',
           'TimeoutExpired':'SUBPROCESS','SyntaxError':'SYNTAX','KeyError':'KEY','TypeError':'TYPE'}
    refuse(names.get(type(exc).__name__,'OTHER'))
"""


EXPECTED_RENDER={'ordinaryRenderComplete':True,'validatedClips':2,'copiedMediaConfigured':True,
                 'softwareH264':True,'privatePrefixes':True,'httpStarted':False}


def worker_source(proof_kind=CUT_PROOF):
    if fixed_proof(proof_kind)==CUT_PROOF:return WORKER
    old="assert [(c['assetId'],round(c['start']*30),round(c['duration']*30)) for c in project['clips']]==[('red',0,3),('blue',3,3)]"
    new="""assert [(c['assetId'],c['trackId'],round(c['start']*30),round(c['duration']*30)) for c in project['clips']]==[('red','visual',0,6),('overlay','over',3,3)]
    assert (project['width'],project['height'],project['fps'])==(1280,720,30)
    assert [t['id'] for t in project['tracks']]==['visual','over']
    assert all(t['type']=='visual' and not t['muted'] for t in project['tracks'])
    assert project['clips'][1]['effects']==[{'type':'mirrorHorizontal','enabled':True}]
    assert not project['clips'][0].get('effects')
    assert all(c['kind']=='image' and c['opacity']==1 and c['scale']==1 and c['x']==.5 and c['y']==.5 for c in project['clips'])"""
    old_report="'softwareH264':True,'privatePrefixes':True,'httpStarted':False}"
    new_report="'softwareH264':True,'privatePrefixes':True,'httpStarted':False,'projectProof':'mirror-composite'}"
    source=WORKER
    if proof_kind==MOTION_PROOF:
        new="""assert [(c['assetId'],c['trackId'],round(c['start']*30),round(c['duration']*30)) for c in project['clips']]==[('white','visual',0,6)]
    assert (project['width'],project['height'],project['fps'])==(1280,720,30)
    assert [t['id'] for t in project['tracks']]==['visual']
    assert project['tracks'][0]['type']=='visual' and not project['tracks'][0]['muted']
    clip=project['clips'][0]
    assert clip['kind']=='image' and clip['opacity']==1 and clip['scale']==.5 and clip['x']==.25 and clip['y']==.5
    assert clip['motionKeys']==[{'t':0,'x':.25,'y':.5,'ease':'linear'},{'t':1,'x':.625,'y':.5,'ease':'linear'}]
    assert not clip.get('effects') and not clip.get('transformKeys')"""
        new_report="'softwareH264':True,'privatePrefixes':True,'httpStarted':False,'projectProof':'linear-motion'}"
        need(source.count("'validatedClips':2")==1,'fixed worker report template mismatch')
        source=source.replace("'validatedClips':2","'validatedClips':1")
    need(source.count(old)==1 and source.count(old_report)==1,'fixed worker template mismatch')
    return source.replace(old,new).replace(old_report,new_report)


def expected_render(proof_kind=CUT_PROOF):
    if fixed_proof(proof_kind)==CUT_PROOF:return EXPECTED_RENDER
    if proof_kind==MOTION_PROOF:return EXPECTED_RENDER|{'validatedClips':1,'projectProof':MOTION_PROOF}
    return EXPECTED_RENDER|{'projectProof':COMPOSITE_PROOF}


def report_object(raw):
    need(type(raw) is bytes and 0<len(raw)<=REPORT_CAP,'private report cap exceeded')
    obj=json.loads(raw,object_pairs_hook=unique_fields)
    need(type(obj) is dict,'private report not an object')
    return obj


def worker_sequence(raw):
    """Parse fixed markers; never propagate a child-provided label or text."""
    labels=[]
    failure=None
    payload=[]
    valid=type(raw) is bytes and len(raw)<=REPORT_CAP
    if not valid:return labels,failure,payload,False
    for line in raw.splitlines():
        if line.startswith(MARK):
            if failure or payload or len(labels)>=len(WORKER_STAGES):valid=False;break
            expected=WORKER_STAGES[len(labels)]
            if line!=MARK+expected.encode('ascii'):valid=False;break
            labels.append(expected)
        elif line.startswith(FAIL):
            if not labels or failure or payload:valid=False;break
            possible={FAIL+labels[-1].encode('ascii')+b':'+code.encode('ascii'):code for code in WORKER_CODES}
            failure=possible.get(line)
            if failure is None:valid=False;break
        else:
            if failure or labels!=list(WORKER_STAGES) or payload:valid=False;break
            payload.append(line)
    return labels,failure,payload,valid


def stderr_indicators(raw):
    # Only predeclared indicators, not text, paths, status numbers or cause
    # inference. More than one category is possible.
    if type(raw) is not bytes or len(raw)>ERR_CAP:return ['UNAVAILABLE']
    if not raw:return []
    low=raw.lower()
    tests=(
        ('SEATBELT_APPLY_REPORTED',b'sandbox-exec:' in low and
         any(x in low for x in (b'sandbox_apply',b'sandbox_init',b'profile'))),
        ('PERMISSION_REPORTED',b'permission denied' in low or b'operation not permitted' in low),
        ('LAUNCHER_SPAWN_REPORTED',b'posix_spawn:' in low),
        ('DYLD_REPORTED',b'dyld' in low and any(x in low for x in (b'library not loaded',b'symbol not found',b'code signature'))),
        ('PYTHON_FATAL_REPORTED',b'fatal python error' in low or b'python path configuration' in low),
        ('IMPORT_REPORTED',b'modulenotfounderror' in low or b'importerror' in low),
        ('FILE_NOT_FOUND_REPORTED',b'no such file or directory' in low),
        ('FFMPEG_REPORTED',b'ffmpeg' in low and any(x in low for x in (b'error',b'failed'))),
    )
    return [label for label,found in tests if found] or ['UNCLASSIFIED_STDERR']


def diagnostic(stage,raw,err):
    applicable=stage=='ordinary-render'
    labels,failure,payload,valid=worker_sequence(raw) if applicable else ([],None,[],None)
    return {'workerLastEnteredStage':labels[-1] if labels else None,
            'workerSequenceValid':valid,'workerAllStagesEntered':labels==list(WORKER_STAGES) if applicable else None,
            'workerFailureCode':failure if valid else None,
            'workerPayloadPresent':bool(payload) if applicable else None,'stderrIndicators':stderr_indicators(err),
            'stdoutBounded':type(raw)is bytes if applicable else None,'stderrBounded':type(err)is bytes}


def bounded_log(path,cap):
    try:
        plan.media.owned_file(path,0o600)
        if path.stat().st_size>cap:return None
        with path.open('rb') as f:data=f.read(cap+1)
        return data if len(data)<=cap else None
    except (ValueError,OSError):return None


def stage_diagnostic(stage,owned):
    # Raw video/audio stdout is never read by diagnostics.
    raw=bounded_log(owned/(stage+'.stdout'),REPORT_CAP) if stage=='ordinary-render' else None
    return diagnostic(stage,raw,bounded_log(owned/(stage+'.stderr'),ERR_CAP))


def check_render(raw,proof_kind=CUT_PROOF):
    labels,failure,payload,valid=worker_sequence(raw)
    need(valid and labels==list(WORKER_STAGES) and failure is None and len(payload)==1,
         'ordinary render stage protocol mismatch')
    result=report_object(payload[0])
    expected=expected_render(proof_kind)
    need(result==expected and type(result['validatedClips']) is int
         and all(result[k] is v for k,v in expected.items() if type(v)is bool),
         'ordinary render report mismatch')


def exact_int(value):
    need(type(value) is int or type(value) is str and re.fullmatch(r'-?[0-9]{1,18}',value),
         'integer media timestamp required')
    return int(value)


def clock_proof(raw):
    obj=report_object(raw)
    streams=obj['streams'];frames=obj['frames']
    need(type(streams) is list and len(streams)==2 and type(frames) is list and 6<len(frames)<=30,
         'unexpected stream/frame inventory')
    v,a=streams
    need(v['codec_type']=='video' and a['codec_type']=='audio' and v['codec_name']=='h264'
         and v['pix_fmt']=='yuv420p' and a['codec_name']=='aac' and exact_int(a['sample_rate'])==48000
         and exact_int(a['channels'])==2 and exact_int(v['width'])==W and exact_int(v['height'])==H
         and Fraction(v['avg_frame_rate'])==Fraction(FPS),'output stream shape differs')
    vt=Fraction(v['time_base']);at=Fraction(a['time_base'])
    need(vt>0 and at==Fraction(1,48000) and exact_int(v['start_pts'])==exact_int(a['start_pts'])==0
         and exact_int(v['duration_ts'])*vt==Fraction(FRAMES,FPS)
         and exact_int(a['duration_ts'])==SAMPLES,'output declared duration differs')
    visual=[f for f in frames if f['media_type']=='video']
    audio=[f for f in frames if f['media_type']=='audio']
    need(len(visual)==FRAMES and len(audio)+len(visual)==len(frames),'unexpected decoded frame count')
    for i,f in enumerate(visual):
        need(exact_int(f['stream_index'])==exact_int(v['index'])
             and exact_int(f['best_effort_timestamp'])*vt==Fraction(i,FPS),
             'output frame timestamps differ')
    cursor=0
    for f in audio:
        count=exact_int(f['nb_samples'])
        need(exact_int(f['stream_index'])==exact_int(a['index'])
             and exact_int(f['best_effort_timestamp'])==cursor and 1<=count<=1024,
             'output audio frame clock differs')
        cursor+=count
    # AAC codec padding beyond the declared presentation duration is permitted
    # only within one access unit; the entire decoded padding must be silent.
    need(SAMPLES<=cursor<SAMPLES+1024,'output decoded audio sample clock differs')
    return cursor


def packet_audio_proof(raw):
    """Independent AAC edit timeline: one priming packet, contiguous visible
    packet clock, and an exact declared partial final packet. Do not infer
    presentation duration from padded decoded frames alone.
    """
    obj=report_object(raw)
    packets=obj['packets']
    need(type(packets) is list and len(packets)<=30,'unexpected packet inventory')
    audio=[a for a in packets if a['codec_type']=='audio']
    need(len(audio)>=2 and all(a['codec_type'] in ('audio','video') for a in packets)
         and len(packets)-len(audio)==FRAMES,'unexpected audio/video packet inventory')
    first=audio[0]
    need(exact_int(first['pts'])==exact_int(first['dts'])==-1024 and exact_int(first['duration'])==1024,
         'AAC priming packet clock differs')
    side=first['side_data_list']
    need(type(side) is list and len(side)==1 and side[0]['side_data_type']=='Skip Samples'
         and exact_int(side[0]['skip_samples'])==1024 and exact_int(side[0]['discard_padding'])==0,
         'AAC skip-sample evidence differs')
    cursor=0
    for i,a in enumerate(audio[1:]):
        count=exact_int(a['duration'])
        need(exact_int(a['pts'])==exact_int(a['dts'])==cursor
             and count==min(1024,SAMPLES-cursor)
             and count>0 and not a.get('side_data_list'),'AAC presentation packet clock differs')
        cursor+=count
    need(cursor==SAMPLES,'AAC presentation packet duration differs')



def color_span(rgb,hot):
    for j in range(3):
        plane=rgb[j::3]
        need(min(plane)>=240 if j==hot else max(plane)<=16,'output pixel color differs')


def composite_pixel_proof(raw):
    need(type(raw) is bytes and len(raw)==VIDEO_BYTES,'output video decode length differs')
    n=W*H*3
    # Frames 0-2: red base only.  Frames 3-5: transparent half of the
    # mirrored upper layer reveals red; its opaque half is on the RIGHT.
    for i in range(FRAMES):
        frame=raw[i*n:(i+1)*n]
        if i<3:
            color_span(frame,0)
            continue
        left=(W//2-SEAM_MARGIN)*3
        right=(W//2+SEAM_MARGIN)*3
        for y in range(H):
            row=frame[y*W*3:(y+1)*W*3]
            color_span(row[:left],0)
            color_span(row[right:],2)
            # No unbounded ignored pixels: the chroma/codec transition's
            # width, brightness and absence of leaked clear-green are checked.
            seam=row[left:right]
            need(max(seam[1::3])<=32 and all(180<=r+b<=300 for r,b in zip(seam[0::3],seam[2::3])),
                 'composite seam color differs')


def grayscale_span(rgb,white):
    if not rgb:return
    need(min(rgb)>=240 if white else max(rgb)<=16,'moving grayscale interior differs')


def grayscale_seam(rgb):
    # Compression at a known moving edge may blend black and white, not
    # introduce a hue. Every pixel remains checked, even at that edge.
    need(all(max(r,g,b)-min(r,g,b)<=16 for r,g,b in zip(rgb[0::3],rgb[1::3],rgb[2::3])),
         'moving grayscale seam differs')


def motion_rect(frame):
    # Independent integer expected geometry: 640x360 scaled still of fixed
    # 1280x720 source, motion over 6 half-open frames. 480px across six
    # intervals = 80px/frame; native final key lies at the exclusive end.
    need(type(frame) is int and 0<=frame<FRAMES,'fixed motion frame required')
    left=frame*80
    return left,180,left+640,540


def motion_pixel_proof(raw):
    need(type(raw) is bytes and len(raw)==VIDEO_BYTES,'output video decode length differs')
    n=W*H*3
    for i in range(FRAMES):
        frame=raw[i*n:(i+1)*n]
        x0,y0,x1,y1=motion_rect(i)
        a=max(0,x0-SEAM_MARGIN)*3
        b=(0 if x0==0 else x0+SEAM_MARGIN)*3
        c=(x1-SEAM_MARGIN)*3
        d=min(W,x1+SEAM_MARGIN)*3
        for y in range(H):
            row=frame[y*W*3:(y+1)*W*3]
            if y<y0-SEAM_MARGIN or y>=y1+SEAM_MARGIN:
                grayscale_span(row,False)
                continue
            grayscale_span(row[:a],False)
            grayscale_span(row[d:],False)
            if y0+SEAM_MARGIN<=y<y1-SEAM_MARGIN:
                grayscale_seam(row[a:b])
                grayscale_span(row[b:c],True)
                grayscale_seam(row[c:d])
            else:
                grayscale_seam(row[a:d])


def pixel_proof(raw,proof_kind=CUT_PROOF):
    if fixed_proof(proof_kind)==COMPOSITE_PROOF:
        return composite_pixel_proof(raw)
    if proof_kind==MOTION_PROOF:return motion_pixel_proof(raw)
    need(len(raw)==VIDEO_BYTES,'output video decode length differs')
    n=W*H*3
    for i in range(FRAMES):
        frame=raw[i*n:(i+1)*n]
        hot=0 if i<3 else 2
        for j in range(3):
            plane=frame[j::3]
            need(min(plane)>=240 if j==hot else max(plane)<=16,'output pixel color differs')


def audio_proof(raw,decoded):
    need(type(decoded) is int and SAMPLES<=decoded<SAMPLES+1024
         and len(raw)==decoded*2*2 and not any(raw),'output silence decode differs')


def output_identity(st):
    # Ignore atime/ctime: verification reads and a same-directory rename may
    # change those. File identity, ownership, mode, size and content must not.
    return (st.st_dev,st.st_ino,st.st_uid,st.st_gid,st.st_mode,st.st_nlink,st.st_size)


def pinned_output(path):
    plan.media.owned_file(path,0o600)
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW)
    with os.fdopen(fd,'rb') as stream:
        before=os.fstat(stream.fileno())
        ident=output_identity(before)
        need(stat.S_ISREG(before.st_mode) and stat.S_IMODE(before.st_mode)==0o600
             and before.st_uid==os.geteuid() and before.st_nlink==1
             and ident==output_identity(path.lstat()) and 0<before.st_size<=CAP,
             'private output file identity or size differs')
        payload=stream.read(CAP+1)
        need(len(payload)==before.st_size and ident==output_identity(os.fstat(stream.fileno()))
             and ident==output_identity(path.lstat()),'private output changed during pin')
    return ident,digest(payload)


def prepare_verifier_output(scratch):
    """After owned renderer drainage, rename only its exact private output.

    The ordinary name contains a non-ASCII middle dot. The tighter verifier
    permits exactly one file literal, not the export directory. Use a fixed
    ASCII name so literal encoding does not depend on Seatbelt Unicode escape
    interpretation. The same inode and bytes remain under the private root.
    """
    directory=scratch/'data'/'exports'
    target=directory/VERIFIER_OUTPUT_NAME
    need(str(target).isascii(),'ASCII verifier path required')
    plan.media.owned_dir(directory)
    fd=os.open(directory,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try:
        before=os.fstat(fd)
        need(output_identity(before)==output_identity(directory.lstat()),'private export directory changed')
        names=os.listdir(fd)
        need(len(names)==1 and OUTPUT_NAME.fullmatch(names[0]),'unexpected ordinary output inventory')
        source=directory/names[0]
        pin=pinned_output(source)
        # The renderer's owned group is already drained. No verifier child
        # has been started. The owner-private directory has one known entry;
        # require it still does, and never accept a pre-existing destination.
        need(os.listdir(fd)==names and pin[0]==output_identity(os.stat(names[0],dir_fd=fd,follow_symlinks=False))
             and output_identity(before)==output_identity(directory.lstat()),'private export changed before rename')
        os.rename(names[0],VERIFIER_OUTPUT_NAME,src_dir_fd=fd,dst_dir_fd=fd)
        need(os.listdir(fd)==[VERIFIER_OUTPUT_NAME] and not source.exists()
             and pinned_output(target)==pin and
             output_identity(os.fstat(fd))==output_identity(directory.lstat()),'private output changed by rename')
        return target,pin
    finally:os.close(fd)


def commands(app,scratch,pr,fr,p=None,*,proof_kind=CUT_PROOF):
    fixed_proof(proof_kind)
    if p is None:
        return { 'ordinary-render':[str(pr/plan.python.framework.APP),'-I','-S','-B','-c',worker_source(proof_kind),
                                     str(app),str(scratch),str(pr),str(fr)]}
    need(p==scratch/'data'/'exports'/VERIFIER_OUTPUT_NAME and str(p).isascii(),'private output path differs')
    probe=str(fr/plan.media.ROLE_PATHS['ffprobe'])
    ff=str(fr/plan.media.ROLE_PATHS['ffmpeg'])
    return {
        'output-clock':[probe,'-v','error','-protocol_whitelist','file,pipe','-show_streams','-show_frames',
                        '-show_entries','stream=index,codec_type,codec_name,pix_fmt,width,height,avg_frame_rate,time_base,start_pts,duration_ts,sample_rate,channels:frame=media_type,stream_index,best_effort_timestamp,nb_samples',
                        '-of','json',str(p)],
        'output-packets':[probe,'-v','error','-protocol_whitelist','file,pipe','-show_packets',
                          '-show_entries','packet=codec_type,pts,dts,duration:packet_side_data=side_data_type,skip_samples,discard_padding',
                          '-of','json',str(p)],
        'video-decode':[ff,'-v','error','-nostdin','-protocol_whitelist','file,pipe','-i',str(p),'-map','0:v:0',
                        '-an','-c:v','rawvideo','-threads','1','-pix_fmt','rgb24','-f','rawvideo','pipe:1'],
        'audio-decode':[ff,'-v','error','-nostdin','-protocol_whitelist','file,pipe','-i',str(p),'-map','0:a:0',
                        '-vn','-c:a','pcm_s16le','-f','s16le','pipe:1']
    }


class ExecutionFailure(RuntimeError):
    def __init__(self,stage,reason,cleanup=True,guard_evidence=None,stage_evidence=None):
        super().__init__(reason);self.stage=stage;self.cleanup=cleanup;self.guard_evidence=guard_evidence
        self.stage_evidence=stage_evidence


OUTER_ERRORS=(ValueError,OSError,TypeError,KeyError,RuntimeError,zipfile.BadZipFile,
              subprocess.SubprocessError,RecursionError,ArithmeticError)
OUTER_STAGES=frozenset(('prerequisites','bound-eligibility','initial-combined-pin','initial-plan-recompute',
    'initial-combined-equality','scratch-create','scratch-initialize','initial-resource-guard',
    'initial-runtime-static','scratch-containment','source-archive','source-staging','fixture-staging',
    'renderer-policy','ordinary-render','output-file','verifier-policy','output-clock','output-packets',
    'video-decode','audio-decode','final-inventory','final-immutable','final-rebind','final-combined-pin',
    'final-plan-recompute','final-combined-equality','final-runtime-static','final-resource-guard','owned-cleanup'))


def outer_failure(stage,exc):
    """Closed diagnostic vocabulary only; never serialize exception text."""
    need(stage in OUTER_STAGES,'invalid fixed outer stage')
    if isinstance(exc,ownership.Blocked):
        return ExecutionFailure(stage,'guardBlocked',True,exc.evidence)
    classes=((PermissionError,'PERMISSION'),(FileNotFoundError,'NOT_FOUND'),(OSError,'OS_ERROR'),
             (zipfile.BadZipFile,'ZIP'),(subprocess.SubprocessError,'SUBPROCESS'),
             (RecursionError,'RECURSION'),(ArithmeticError,'ARITHMETIC'),(KeyError,'KEY'),(TypeError,'TYPE'),
             (ValueError,'VALIDATION'),(RuntimeError,'RUNTIME'))
    code=next((label for kind,label in classes if isinstance(exc,kind)),'OTHER')
    return ExecutionFailure(stage,'outerRefused',True,None,{'outerFailureClass':code})


def guarded_run(stage,cmd,profile,owned,flat,scratch,cap):
    need(stage in WALLS and type(cap)is int and 0<cap<=CAP,'invalid fixed proof stage')
    try:checkpoint(owned,flat,'before-start')
    except ownership.Blocked as exc:raise ExecutionFailure(stage,'guardBlocked',True,exc.evidence) from None
    env={'PATH':'/usr/bin:/bin','HOME':str(scratch/'home'),'TMPDIR':str(scratch/'tmp'),
         'LANG':'C','LC_ALL':'C','CUT_STUDIO_DATA':str(scratch/'data')}
    # exact configured media path comes from fixed command role, not caller env
    if stage=='ordinary-render':
        env['CUT_STUDIO_MEDIA_BIN']=str(Path(cmd[-1])/'bin')
    outpath=owned/(stage+'.stdout');errpath=owned/(stage+'.stderr')
    with outpath.open('xb') as out,errpath.open('xb') as err:
        outpath.chmod(0o600);errpath.chmod(0o600)
        proc=subprocess.Popen(['/usr/bin/nice','-n',str(guard.NICE),'/usr/bin/sandbox-exec','-f',str(profile),*cmd],
                              cwd=scratch,env=env,stdin=subprocess.DEVNULL,stdout=out,stderr=err,
                              start_new_session=True,umask=0o077)
        try:group=ownership.OwnedGroup(proc.pid,os.geteuid(),os.getpid(),os.getpgrp())
        except BaseException:
            # Exact direct child only; group ownership was not established.
            # Even if the child is reaped, descendants remain unverified.
            try:
                if proc.poll() is None:proc.kill()
                proc.wait(timeout=2)
            except BaseException:pass
            raise ExecutionFailure(stage,'ownedCleanupUnverified',False) from None
        failed=None;clean=False
        try:
            need(os.getpgid(proc.pid)==os.getsid(proc.pid)==proc.pid,'owned process group unavailable')
            group.session_proved=True;group.confirm(ownership.processes())
            start=time.monotonic()
            while ownership.peek_exit(proc) is None:
                _,escaped=group.observe(ownership.processes())
                need(not escaped,'owned child escaped process group')
                need(time.monotonic()-start<=WALLS[stage],'private proof timeout')
                need(os.fstat(out.fileno()).st_size<=cap and os.fstat(err.fileno()).st_size<=ERR_CAP,'private proof output cap exceeded')
                checkpoint(owned,flat,'child-active',proc.pid)
                time.sleep(.25)
            need(ownership.peek_exit(proc)==0,'private proof child failed')
            need(group.empty(ownership.processes()),'owned child remained after exit')
        except BaseException as exc:
            failed=exc
        finally:
            try:clean=ownership.cleanup(proc,group) and ownership.marker_absent(owned)
            except BaseException:clean=False
        if not clean:
            raise ExecutionFailure(stage,'ownedCleanupUnverified',False)
        if failed is not None:
            raise ExecutionFailure(stage,'guardBlocked' if isinstance(failed,ownership.Blocked) else 'childBlocked',
                                   True,getattr(failed,'evidence',None),stage_diagnostic(stage,owned)) from None
    try:
        checkpoint(owned,flat,'after-exit')
        need(errpath.stat().st_size==0 and 0<outpath.stat().st_size<=cap,'private proof output differs')
        return outpath.read_bytes()
    except (ValueError,OSError,RuntimeError) as exc:
        raise ExecutionFailure(stage,'guardBlocked' if isinstance(exc,ownership.Blocked) else 'childBlocked',
                               True,getattr(exc,'evidence',None),stage_diagnostic(stage,owned)) from None


def checked_oracle(stage,verifier,*args):
    need(stage in ('output-clock','output-packets','video-decode','audio-decode'),'invalid fixed output oracle stage')
    try:return verifier(*args)
    except (ValueError,TypeError,KeyError,ArithmeticError,UnicodeError,RecursionError,IndexError):
        raise ExecutionFailure(stage,'oracleRefused',True,None,{'outputOracleAccepted':False}) from None


def recheck_static(values,metadata):
    pr=plan.reloc.canonical(values['python_root']);fr=plan.reloc.canonical(values['ffmpeg_root'])
    pp,py=plan.python.verify_static(pr,plan.reloc.canonical(values['python_plan']),values['python_plan_pin'],values['python_receipt_pin'])
    fp,ff=plan.media.verify_static(fr,plan.reloc.canonical(values['ffmpeg_plan']),values['ffmpeg_plan_pin'],values['ffmpeg_receipt_pin'])
    pd=plan.python.legacy_roots(pp,pr,values['deny_original_roots'])
    fd=plan.media.deny_roots(fp,values['deny_original_roots'],fr)
    need(pd==fd,'legacy deny policy differs between runtimes')
    pb=plan.media.evidence_binding(values['python_plan_pin'],values['python_receipt_pin'],pd,pr)
    fb=plan.media.evidence_binding(values['ffmpeg_plan_pin'],values['ffmpeg_receipt_pin'],fd,fr)
    need(pb['legacyDenyRootsSha256']==fb['legacyDenyRootsSha256']==metadata['legacyDenyRootsSha256'],
         'legacy root evidence differs')
    return pr,fr,py,ff,pd


def immutable_files(root,files):
    for name,body in files.items():
        p=root/name
        plan.media.owned_file(p,0o600)
        need(p.read_bytes()==body,'immutable proof input changed')


def eligible(values,combined_report,combined_pin,*,final=False):
    prefix='final' if final else 'initial'
    stage=prefix+'-combined-pin'
    try:
        prior=report_object(plan.pinned(combined_report,combined_pin,plan.REPORT_LIMIT))
        stage=prefix+'-plan-recompute'
        current=plan.plan(**values,approve=True)
        stage=prefix+'-combined-equality'
        same_report(prior,current)
        return current
    except OUTER_ERRORS as exc:
        raise outer_failure(stage,exc) from None


def execute(values,combined_report,combined_pin,*,approve=False,proof_kind=CUT_PROOF):
    fixed_proof(proof_kind)
    need(approve is True and sys.platform=='darwin' and os.uname().machine=='arm64'
         and os.environ.get(MODE)=='1','explicit private ARM64 ordinary proof required')
    need(Path('/usr/bin/sandbox-exec').is_file(),'Seatbelt unavailable')
    owned=None;cleanup=True
    stage='bound-eligibility'
    try:
        metadata=eligible(values,combined_report,combined_pin)
        stage='scratch-create'
        owned=Path(tempfile.mkdtemp(prefix='cut-private-editor-proof-'))
        owned=owned.resolve()
        stage='scratch-initialize'
        plan.media.owned_dir(owned)
        flat=owned/'sample-empty';flat.mkdir(mode=0o700)
        stage='initial-resource-guard'
        checkpoint(owned,flat,'before-start')
        stage='initial-runtime-static'
        pr,fr,py,ff,denied=recheck_static(values,metadata)
        stage='scratch-containment'
        need(not any(owned.is_relative_to(d) or d.is_relative_to(owned) for d in denied)
             and not any(owned.is_relative_to(d) or d.is_relative_to(owned) for d in (pr,fr)),
             'proof scratch overlaps pinned or denied root')
        stage='source-archive'
        body=plan.pinned(values['source_zip'],values['source_pin'],plan.SOURCE_LIMIT)
        current=plan.source_identity(body,values['revision'])
        need(current==metadata['sourceArchive'],'source archive changed')
        _,files=plan.source.checked_bytes(body)
        stage='source-staging'
        app=owned/'app';app.mkdir(mode=0o700)
        scratch=owned/'scratch';scratch.mkdir(mode=0o700)
        for name,payload in sorted(files.items()):new_file(app,name,payload)
        stage='fixture-staging'
        fixture_files=fixture(proof_kind)
        for name,payload in fixture_files.items():new_file(scratch,name,payload)
        for name in ('tmp','home','data/exports'): (scratch/name).mkdir(mode=0o700,parents=True,exist_ok=True)
        stage='renderer-policy'
        profile=owned/'policy.sb'
        policy=sandbox_profile(app,files,pr,py,fr,ff,scratch,fixture_files,denied).encode()
        need(0<len(policy)<=PROFILE_CAP,'private sandbox profile cap exceeded')
        new_file(owned,profile.name,policy)
        stage='ordinary-render'
        raw=guarded_run('ordinary-render',commands(app,scratch,pr,fr,proof_kind=proof_kind)['ordinary-render'],profile,
                        owned,flat,scratch,REPORT_CAP)
        try:check_render(raw,proof_kind)
        except (ValueError,OSError,KeyError,TypeError):
            raise ExecutionFailure('ordinary-render','workerReportRefused',True,None,stage_diagnostic('ordinary-render',owned)) from None
        stage='output-file'
        try:
            output,output_pin=prepare_verifier_output(scratch)
        except (ValueError,OSError):
            raise ExecutionFailure('output-file','outputInventoryRefused',True,None,{'outputInventoryAccepted':False}) from None
        stage='verifier-policy'
        verifier=commands(app,scratch,pr,fr,output,proof_kind=proof_kind)
        def read_output(stage,cap):
            # The output becomes read-only in the separate verifier policy.
            need(pinned_output(output)==output_pin,'private ordinary output changed')
            return guarded_run(stage,verifier[stage],verify_policy,owned,flat,scratch,cap)
        # No renderer or scratch writes by the separate verifier children.
        verify_policy=owned/'verify.sb'
        vp=sandbox_profile(app,files,pr,py,fr,ff,scratch,fixture_files,denied,
                           verifier_output=output).encode()
        need(0<len(vp)<=PROFILE_CAP,'private verifier sandbox profile cap exceeded')
        new_file(owned,verify_policy.name,vp)
        stage='output-clock'
        decoded=checked_oracle('output-clock',clock_proof,read_output('output-clock',REPORT_CAP))
        stage='output-packets'
        checked_oracle('output-packets',packet_audio_proof,read_output('output-packets',REPORT_CAP))
        stage='video-decode'
        checked_oracle('video-decode',pixel_proof,read_output('video-decode',VIDEO_BYTES),proof_kind)
        stage='audio-decode'
        checked_oracle('audio-decode',audio_proof,read_output('audio-decode',64*1024),decoded)
        stage='final-inventory'
        needs_files={str(Path('app')/name) for name in files}|{str(Path('scratch')/name) for name in fixture_files}
        needs_files|={str(output.relative_to(owned)),'policy.sb','verify.sb'}
        needs_files|={stage+suffix for stage in WALLS for suffix in ('.stdout','.stderr')}
        need(set(safe_tree(owned))==needs_files and pinned_output(output)==output_pin
             and not list((scratch/'tmp').iterdir()),'private final stage inventory or output changed')
        stage='final-immutable'
        immutable_files(app,files);immutable_files(scratch,fixture_files)
        stage='final-rebind'
        need(eligible(values,combined_report,combined_pin,final=True)==metadata,'pinned proof plan changed')
        stage='final-runtime-static'
        recheck_static(values,metadata)
        stage='final-resource-guard'
        checkpoint(owned,flat,'after-exit')
        return {'format':FORMAT,'status':'private_copied_ordinary_render_verified','sourceRevision':metadata['sourceArchive']['revision'],
                'sourceArchiveSha256':values['source_pin'],'combinedPlanSha256':combined_pin,
                'pythonReportSha256':values['python_report_pin'],'ffmpegReportSha256':values['ffmpeg_report_pin'],
                'staticSignaturesRechecked':True,'sourcePinsUnchanged':True,'runtimePinsUnchanged':True,
                'ordinaryRendererVerified':True,'ordinaryPythonEntry':'embedded','frames':FRAMES,'width':W,'height':H,'fps':FPS,
                **({'projectProof':COMPOSITE_PROOF,'transparentMirrorCompositeVerified':True,
                    'boundedChromaSeamWidthPixels':2*SEAM_MARGIN} if proof_kind==COMPOSITE_PROOF else {}),
                **({'projectProof':MOTION_PROOF,'linearMotionAndHalfScaleVerified':True,
                    'motionStartXPixels':0,'motionStepPixels':80,'motionRectWidthPixels':640,
                    'motionRectHeightPixels':360,'boundedMotionSeamWidthPixels':2*SEAM_MARGIN}
                    if proof_kind==MOTION_PROOF else {}),
                'declaredAudioSamplesPerChannel':SAMPLES,'decodedAudioSamplesPerChannel':decoded,
                'aacPrimingAndPresentationPacketClockVerified':True,'silenceIncludingPaddingVerified':True,'allPixelsWithinDeclaredColorBounds':True,
                'privateOutputRemovedOnSuccess':True,'ownedCleanupVerified':True,'httpStarted':False,
                'networkAllowedByPolicy':False,'networkAttempted':False,'privateFixtureOnly':True,
                'independentEditorRuntimeVerified':False,'cleanMacVerified':False,
                'redistributionRightsVerified':False,'publishingPermitted':False}
    except ExecutionFailure as exc:
        cleanup=exc.cleanup
        raise
    except OUTER_ERRORS as exc:
        raise outer_failure(stage,exc) from None
    finally:
        # If ownership cleanup was not verified, retain only this owned scratch.
        # No path is exposed in public output and no broad process/files cleanup.
        if owned is not None and cleanup:
            try:
                shutil.rmtree(owned)
                need(not owned.exists(),'owned proof scratch removal failed')
            except (ValueError,OSError,RuntimeError):
                raise ExecutionFailure('owned-cleanup','ownedCleanupUnverified',False) from None


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('source_zip','source_pin','revision','python_root','python_plan','python_plan_pin','python_receipt_pin',
                'python_report','python_report_pin','ffmpeg_root','ffmpeg_plan','ffmpeg_plan_pin','ffmpeg_receipt_pin',
                'ffmpeg_report','ffmpeg_report_pin','combined_report','combined_pin'):p.add_argument(key)
    p.add_argument('--deny-original-root',action='append',required=True)
    p.add_argument('--approve-private-editor-render',action='store_true')
    p.add_argument('--project-proof',choices=PROOF_KINDS,default=CUT_PROOF)
    args=vars(p.parse_args(argv))
    approve=args.pop('approve_private_editor_render');combined=args.pop('combined_report');pin=args.pop('combined_pin')
    proof_kind=args.pop('project_proof')
    proof_scope={'projectProof':proof_kind} if proof_kind!=CUT_PROOF else {}
    args['deny_original_roots']=args.pop('deny_original_root')
    try:
        report=execute(args,combined,pin,approve=approve,proof_kind=proof_kind)
    except ExecutionFailure as exc:
        report={'format':FORMAT,'status':'blocked','stage':exc.stage,'reason':str(exc),
                'ownedCleanupVerified':exc.cleanup,'guardEvidence':exc.guard_evidence,'stageEvidence':exc.stage_evidence,
                **proof_scope,**{k:False for k in (*plan.FLAGS,'ordinaryRendererVerified')}}
        print(json.dumps(report));return 1
    except OUTER_ERRORS as err:
        # Only the pre-execution platform/approval gate remains outside the
        # stage-aware executor. It launches no child or creates no scratch.
        exc=outer_failure('prerequisites',err)
        print(json.dumps({'format':FORMAT,'status':'blocked','stage':exc.stage,'reason':str(exc),
                          'ownedCleanupVerified':exc.cleanup,'guardEvidence':exc.guard_evidence,'stageEvidence':exc.stage_evidence,
                          **proof_scope,**{k:False for k in (*plan.FLAGS,'ordinaryRendererVerified')}}));return 1
    print(json.dumps(report));return 0


if __name__=='__main__':sys.exit(main())

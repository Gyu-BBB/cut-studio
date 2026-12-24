"""Fixed private one-window QA03 harness. No default app route. Explicit actions.

Only one actual synthetic registered source; the other 49 entries are labelled
absent planning placeholders. They are not source certificates or media.
The harness refuses another encode after a prepare attempt marker exists.
"""
import argparse
import contextlib
import fcntl
import json
import os
from pathlib import Path
import sys
import tempfile

APP=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(APP))
from mask_extent_store import _read,decode
from rec709_export import NEUTRAL
from qa import long_chunk_plan as q
from qa import long_chunk_store as storage
from qa import long_chunk_worker as worker
import chunk_export_resource_guard as guard

ROOT=Path('/private/tmp')/f'cut-studio-qa-long-one-window-v1-{os.geteuid()}'
RECIPE='qa03-one-real-12s-moving-silent-aac-49-absent-v1'
PROJECT='qa03-limited-one-window'
SOURCE='actual-synthetic-00'
OWNER='owner.json'
FIXTURE='fixture.json'
ATTEMPT='prepare-attempt.json'
PREPARED_BODY='prepared-part.mp4'
PREPARED_LEDGER='prepared-next.json'
PREPARED_PIN='prepared-pin.json'
RECEIPT='receipt.json'
CONTROL_CAP=32*1024
ABSENT=tuple(f'absent-planning-{i:02d}' for i in range(1,q.SOURCE_COUNT))


def need(ok,code='QA03_ONE_WINDOW_REFUSED'):
    if not ok:raise ValueError(code)


def marker():
    return {'recipe':RECIPE,'profile':q.PROFILE,'harnessSha256':q.digest(Path(__file__).read_bytes()),
            'scope':'one-actual-synthetic-source-and-49-deliberately-absent-planning-rows'}


def _names(fd):
    with os.scandir(fd) as scan:return {e.name for e in scan}


def _write(fd,name,body,cap=CONTROL_CAP):
    need(type(body) is bytes and 0<len(body)<=cap and Path(name).name==name)
    raw=os.open(name,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600,dir_fd=fd)
    with os.fdopen(raw,'wb') as f:
        f.write(body);f.flush();os.fsync(f.fileno())
    os.fsync(fd)
    need(_read(fd,name,cap,True)==body)


def _json_write(fd,name,data,cap=CONTROL_CAP):
    _write(fd,name,q.canonical(data),cap)


def _json_read(fd,name,cap=CONTROL_CAP):
    raw=_read(fd,name,cap,True);data=decode(raw)
    need(q.canonical(data)==raw)
    return data


@contextlib.contextmanager
def locked_root(create=False):
    if create:ROOT.mkdir(mode=0o700)
    fd=storage._open_dir(ROOT)
    try:
        try:fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:raise ValueError('QA03_ONE_WINDOW_BUSY') from None
        if create:
            parent=os.open(ROOT.parent,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
            try:os.fsync(parent)
            finally:os.close(parent)
            _json_write(fd,OWNER,marker())
        else:need(_json_read(fd,OWNER)==marker())
        yield fd
    finally:os.close(fd)


def actual_metadata(probe):
    """Private registration fixture derived from independently probed source
    properties. This is not a claim of native application import."""
    worker._verify_source(probe)
    v,a=probe['streams']
    frames=sum(f.get('stream_index')==v['index'] for f in probe['frames'])
    need(frames==360 and a['duration_ts']==576000)
    return {'id':SOURCE,'name':'Actual synthetic motion / silent AAC','type':'video',
            'duration':12,'width':v['width'],'height':v['height'],'hasAudio':True,
            'nativeAacSamples':a['duration_ts'],'reverseSource':{'fps':30,'frames':frames},
            'filename':SOURCE+'.mp4','url':'/media/'+SOURCE}


def planned_project(meta):
    need(type(meta) is dict and meta.get('id')==SOURCE and meta.get('filename')==SOURCE+'.mp4')
    assets=[meta]
    for ident in ABSENT:
        assets.append({'id':ident,'name':'ABSENT — planning topology only: '+ident,
            'type':'video','duration':12,'width':320,'height':180,'hasAudio':True,
            'nativeAacSamples':576000,'reverseSource':{'fps':30,'frames':360},
            'filename':ident+'.mp4','url':'/media/'+ident})
    return {'id':PROJECT,'version':1,'name':'QA03 ONE actual source; 49 missing planning rows',
            'width':3840,'height':2160,'fps':30,'tracks':[{'id':'v1','type':'visual','muted':False}],
            'assets':assets,'clips':[dict(NEUTRAL,id=f'clip{i:02d}',trackId='v1',assetId=a['id'],
                    kind='video',start=i*12,duration=12,sourceIn=0) for i,a in enumerate(assets)]}


def planned_records(meta_raw,body):
    """The placeholder digests are deterministic sentinel labels, not hashes
    of nonexistent media. No executor may use their entries."""
    records=[{'assetId':SOURCE,'metadataSha256':q.digest(meta_raw),
              'sourceSha256':q.digest(body),'size':len(body)}]
    for ident in ABSENT:
        records.append({'assetId':ident,'metadataSha256':q.digest(('ABSENT-META:'+ident).encode()),
                        'sourceSha256':q.digest(('ABSENT-MEDIA:'+ident).encode()),'size':1})
    return records


def generate_one(stage):
    # Silent AAC track is only a declared sample clock fixture. No song,
    # voice, external media or existing user project is read.
    command=[worker.FF,'-xerror','-v','error','-nostdin','-filter_threads','1',
             '-f','lavfi','-i','testsrc2=s=320x180:r=30',
             '-f','lavfi','-i','anullsrc=r=48000:cl=mono',
             '-t','12','-c:v','libx264','-preset','ultrafast','-threads','1',
             '-pix_fmt','yuv420p','-vf','setsar=1','-c:a','aac','-movflags','+faststart',
             '-fs',str(q.MAX_SOURCE_BYTES),'-n',str(stage/'source.mp4')]
    worker._run(command,stage,30,worker.VERSION_CAP)
    fd=storage._open_dir(stage)
    try:body=_read(fd,'source.mp4',q.MAX_SOURCE_BYTES)
    finally:os.close(fd)
    meta=actual_metadata(worker._probe(stage,'source.mp4',source=True))
    fd=storage._open_dir(stage)
    try:need(_read(fd,'source.mp4',q.MAX_SOURCE_BYTES)==body,'QA03_SOURCE_CHANGED')
    finally:os.close(fd)
    return meta,body


def _fixture_info(p):
    return marker()|{'projectId':PROJECT,'actualSourceId':SOURCE,'actualSourceCount':1,
                     'absentPlanningCount':49,'revision':p.revision,'binding':p.binding,
                     'configSha256':p.config_sha256,'initialSha256':q.digest(q.encode(p,q.initial(p)))}


def create(fd):
    need(_names(fd)=={OWNER})
    with tempfile.TemporaryDirectory(prefix='one-source-',dir=ROOT) as temp:
        stage=Path(temp)
        guard.enforce(guard.sample(stage),True)
        meta,body=generate_one(stage)
    raw_meta=q.canonical(meta);raw_project=q.canonical(planned_project(meta))
    config=worker.configuration(ROOT)
    p=q.plan(raw_project,planned_records(raw_meta,body),config)
    for name in ('media','projects'):os.mkdir(name,0o700,dir_fd=fd)
    os.fsync(fd)
    media=storage._open_dir('media',fd);projects=None
    try:
        projects=storage._open_dir('projects',fd)
        _write(media,SOURCE+'.mp4',body,q.MAX_SOURCE_BYTES)
        _write(media,SOURCE+'.json',raw_meta,worker.SOURCE_METADATA_CAP)
        _write(projects,PROJECT+'.cutstudio.json',raw_project,q.MAX_PROJECT_BYTES)
    finally:
        os.close(media)
        if projects is not None:os.close(projects)
    info=_fixture_info(p)
    with storage.Store(ROOT,p,info['initialSha256'],create=True) as store:
        need(store.snapshot()==(q.initial(p),frozenset()))
    _json_write(fd,FIXTURE,info)
    return status(fd)


def fixture(fd):
    """Exact actual bytes, strict absent inventory and canonical topology.
    No source probe or rendering: the worker independently reprobes actual
    source and toolchain when preparing/committing."""
    info=_json_read(fd,FIXTURE)
    q.exact(info,(*marker().keys(),'projectId','actualSourceId','actualSourceCount','absentPlanningCount',
                  'revision','binding','configSha256','initialSha256'))
    need(all(info[k]==v for k,v in marker().items()) and info['projectId']==PROJECT
         and info['actualSourceId']==SOURCE and type(info['actualSourceCount']) is int
         and info['actualSourceCount']==1 and type(info['absentPlanningCount']) is int
         and info['absentPlanningCount']==49)
    media=storage._open_dir('media',fd);projects=None
    try:
        projects=storage._open_dir('projects',fd)
        need(_names(media)=={SOURCE+'.mp4',SOURCE+'.json'} and
             _names(projects)=={PROJECT+'.cutstudio.json'},'QA03_ABSENT_FIXTURE_CHANGED')
        body=_read(media,SOURCE+'.mp4',q.MAX_SOURCE_BYTES,True)
        meta_raw=_read(media,SOURCE+'.json',worker.SOURCE_METADATA_CAP,True)
        doc_raw=_read(projects,PROJECT+'.cutstudio.json',q.MAX_PROJECT_BYTES,True)
    finally:
        os.close(media)
        if projects is not None:os.close(projects)
    meta=decode(meta_raw)
    need(q.canonical(meta)==meta_raw and q.canonical(planned_project(meta))==doc_raw)
    p=q.plan(doc_raw,planned_records(meta_raw,body),info['configSha256'])
    need(info==_fixture_info(p),'QA03_BINDING_CHANGED')
    return p,info


def _allowed(fd):
    names=_names(fd)
    allowed={OWNER,FIXTURE,'media','projects',storage.ROOT,ATTEMPT,PREPARED_BODY,
             PREPARED_LEDGER,PREPARED_PIN,RECEIPT}
    need(names<=allowed,'QA03_ONE_WINDOW_UNKNOWN_ARTIFACT')
    return names


def _attempt(p,info):
    return marker()|{'binding':p.binding,'priorSha256':info['initialSha256'],'index':0}


def _prepared_pin(p,prepared):
    return marker()|{'binding':p.binding,'priorSha256':prepared.prior_sha256,
                     'nextSha256':prepared.next_sha256,'index':0,
                     'partSha256':prepared.record.file_sha256,'partSize':prepared.record.size}


def prepare(fd):
    p,info=fixture(fd);names=_allowed(fd)
    need(names=={OWNER,FIXTURE,'media','projects',storage.ROOT},
         'QA03_PREPARE_ALREADY_ATTEMPTED')
    # If already resource constrained, refuse before a durable attempt marker.
    # Any later unknown interruption is preserved; never silently re-encode.
    with tempfile.TemporaryDirectory(prefix='one-precheck-',dir=ROOT) as temp:
        guard.enforce(guard.sample(Path(temp)),True)
    _json_write(fd,ATTEMPT,_attempt(p,info))
    with storage.Store(ROOT,p,info['initialSha256']) as store:
        result=worker.prepare_one(store,0,info['initialSha256'])
        need(result.binding==p.binding and result.prior_sha256==info['initialSha256']
             and result.record.index==0 and store.snapshot()==(q.initial(p),frozenset()))
        next_raw=q.encode(p,q.append(p,q.initial(p),result.record))
        need(q.digest(next_raw)==result.next_sha256)
    # Independent retained pin in the enclosing private harness root, outside
    # the checkpoint's manifest. Pin comes last, only after bytes and ledger
    # are durable; no commit occurs here.
    _write(fd,PREPARED_BODY,result.body,q.MAX_SEGMENT_BYTES)
    _write(fd,PREPARED_LEDGER,next_raw,q.MAX_LEDGER_BYTES)
    _json_write(fd,PREPARED_PIN,_prepared_pin(p,result))
    return status(fd)


def prepared(fd,p,info):
    need(_json_read(fd,ATTEMPT)==_attempt(p,info))
    pin=_json_read(fd,PREPARED_PIN)
    q.exact(pin,(*marker().keys(),'binding','priorSha256','nextSha256','index','partSha256','partSize'))
    need(pin['binding']==p.binding and pin['priorSha256']==info['initialSha256']
         and type(pin['index']) is int and pin['index']==0
         and plan_fields(pin) and all(pin[k]==v for k,v in marker().items()))
    raw=_read(fd,PREPARED_LEDGER,q.MAX_LEDGER_BYTES,True)
    ledger=q.reopen(p,raw,pin['nextSha256'])
    need(len(ledger.records)==1)
    rec=ledger.records[0]
    body=_read(fd,PREPARED_BODY,q.MAX_SEGMENT_BYTES,True)
    q.verify_part_body(p,ledger,0,body)
    result=worker.Prepared(p.binding,pin['priorSha256'],pin['nextSha256'],rec,body)
    need(pin==_prepared_pin(p,result))
    return result,ledger


def plan_fields(pin):
    return (q.matches(q.SHA,pin['priorSha256']) and q.matches(q.SHA,pin['nextSha256'])
            and q.matches(q.SHA,pin['partSha256']) and q.integer(pin['partSize'],1,q.MAX_SEGMENT_BYTES))


def current_anchor(fd,prior,next_sha=None):
    checkpoint=storage._open_dir(storage.ROOT,fd)
    try:raw=_read(checkpoint,storage.STATE,q.MAX_LEDGER_BYTES,True)
    finally:os.close(checkpoint)
    current=q.digest(raw)
    need(current==prior or next_sha is not None and current==next_sha,'QA03_STATE_CHANGED')
    return current


def _receipt(p,result):
    return marker()|{'binding':p.binding,'stateSha256':result.next_sha256,'partSha256':result.record.file_sha256,
                     'partSize':result.record.size,'sourceId':SOURCE,'committedSegments':1,
                     'actualSourceCount':1,'absentPlanningCount':49,'finalOutputVerified':False}


def commit(fd):
    p,info=fixture(fd);names=_allowed(fd)
    need({ATTEMPT,PREPARED_BODY,PREPARED_LEDGER,PREPARED_PIN}<=names,'QA03_PREPARE_NOT_PINNED')
    result,after=prepared(fd,p,info)
    anchor=current_anchor(fd,result.prior_sha256,result.next_sha256)
    if anchor==result.prior_sha256:
        need(RECEIPT not in names)
        with storage.Store(ROOT,p,anchor) as store:
            ledger,pending=store.snapshot()
            need(ledger==q.initial(p))
            need(worker.commit_prepared(store,result,result.next_sha256,recover=bool(pending))==result.next_sha256)
    # Separate reopen/verification. An interruption after manifest replace is
    # accepted only with the saved exact next pin, no new preparation.
    with storage.Store(ROOT,p,result.next_sha256) as reopened:
        need(reopened.snapshot()==(after,frozenset()))
        need(list(reopened.iter_committed())==[(0,result.body)])
    expected=_receipt(p,result)
    if RECEIPT not in names:_json_write(fd,RECEIPT,expected)
    else:need(_json_read(fd,RECEIPT)==expected)
    return status(fd)


def status(fd):
    names=_allowed(fd)
    if FIXTURE not in names:
        return {'scope':'one-window-limited','state':'initialization-incomplete','actualFramesClaimed':0}
    p,info=fixture(fd)
    payload={'scope':'one-window-limited','actualSourceCount':1,'absentPlanningCount':49,
             'plannedSegments':600,'finalOutputVerified':False}
    if PREPARED_PIN not in names:
        if ATTEMPT in names:need(_json_read(fd,ATTEMPT)==_attempt(p,info))
        else:need(not names.intersection({PREPARED_BODY,PREPARED_LEDGER}),'QA03_ONE_WINDOW_UNKNOWN_ARTIFACT')
        with storage.Store(ROOT,p,info['initialSha256']) as store:
            ledger,pending=store.snapshot()
            need(ledger==q.initial(p) and not pending)
        need(RECEIPT not in names)
        return payload|{'state':'prepare-incomplete-preserved' if ATTEMPT in names else 'source-ready',
                        'committedSegments':0,'actualFramesClaimed':0}
    result,after=prepared(fd,p,info)
    anchor=current_anchor(fd,result.prior_sha256,result.next_sha256)
    with storage.Store(ROOT,p,anchor) as store:
        ledger,pending=store.snapshot()
        need(ledger==(after if anchor==result.next_sha256 else q.initial(p)))
        if anchor==result.next_sha256:
            need(not pending and list(store.iter_committed())==[(0,result.body)])
    committed=anchor==result.next_sha256
    if RECEIPT in names:need(committed and _json_read(fd,RECEIPT)==_receipt(p,result))
    return payload|{'state':'committed-reopened' if RECEIPT in names else
                    'committed-receipt-pending' if committed else 'prepared-pinned',
                    'committedSegments':int(committed),'workerCertificateFrames':30,
                    'freshDecodeClaimed':False,'preparedBodyHashVerified':True,
                    'partBytes':len(result.body)}


def main():
    parser=argparse.ArgumentParser()
    modes=parser.add_mutually_exclusive_group(required=True)
    for mode in ('create','prepare','commit','status'):modes.add_argument('--'+mode,action='store_const',dest='mode',const=mode)
    args=parser.parse_args()
    worker._enabled()
    if args.mode=='status' and not ROOT.exists():
        print(json.dumps({'scope':'one-window-limited','state':'not-created'}),flush=True)
        return
    try:
        if args.mode=='create':
            # A resource denial before any root creation leaves the exact
            # one-time fixture uncreated. Once owner marker exists, preserve
            # incomplete initialization rather than rerun source generation.
            need(not ROOT.exists(),'QA03_ONE_WINDOW_ALREADY_CREATED')
            with tempfile.TemporaryDirectory(prefix='qa03-one-precreate-',dir=ROOT.parent) as temp:
                guard.enforce(guard.sample(Path(temp)),True)
        with locked_root(create=args.mode=='create') as fd:
            result=globals()[args.mode](fd)
        print(json.dumps(result),flush=True)
    except ValueError as exc:
        if str(exc)==guard.ERROR:
            print(json.dumps({'scope':'one-window-limited','deferred':True,'retryScheduled':False}),flush=True)
            raise SystemExit(75) from None
        raise


if __name__=='__main__':main()

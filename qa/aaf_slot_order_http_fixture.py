"""Guarded native metadata-only reordered ordinary AAF HTTP witness."""
import contextlib
import http.client
import json
import os
from pathlib import Path
import re
import selectors
import signal
import subprocess
import sys
import time

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
OPT='CUT_STUDIO_QA_GUARDED_AAF_SLOT_ORDER_HTTP'
VIDEO='1'*32
AUDIO='2'*32
PRIOR='3'*32
VIDEO2='4'*32
AUDIO2='5'*32
MAP={'video-1':VIDEO,'video-2':VIDEO2,'audio-1':AUDIO,'audio-2':AUDIO2}
CAP=2*1024*1024

def serve(directory):
    assert os.environ.get(OPT)=='1'
    sys.path[:0]=[str(ROOT),str(HERE)]
    from qa import aaf_http_fixture as base
    base.owned('--serve',directory)
    from seatbelt_loopback_child import reserved_denied
    reserved_denied()
    import server
    assert server.ROOT==ROOT and server.DATA==directory/'data'
    # No seed(), media registration, content decode or production project.
    for p in (server.MEDIA,server.PROJECTS,server.EXPORTS):p.mkdir(mode=0o700)
    from qa.aaf_multi_reference_http_fixture import stage_extra_metadata
    base.stage_metadata(server.MEDIA);stage_extra_metadata(server.MEDIA)
    with server.LocalServer(('127.0.0.1',0),server.Handler) as app:
        assert 1024<app.server_port<=65535 and app.server_port!=8768
        print('AAF slot order HTTP ready: '+str(app.server_port),flush=True)
        try:app.serve_forever()
        except KeyboardInterrupt:pass


class MultiApi:
    def __init__(self,port):
        from qa.aaf_http_fixture import Api
        self.api=Api(port);self.port=port

    def get(self,route):return self.api.get(route)
    def post(self,route,body,status=200,**kwargs):return self.api.post(route,body,status,**kwargs)

    def plan(self,raw,variant='valid'):
        # Fixed explicit four-source map, stale and malformed denial variants.
        # No arbitrary URL, user-selected media, or unapproved source map.
        from qa.aaf_http_fixture import digest
        assert type(raw) is bytes and 512<=len(raw)<=CAP
        assert variant in ('valid','alias','malformed','stale')
        mapping=dict(MAP)
        if variant=='alias':mapping['video-2']=VIDEO

        expected=200 if variant=='valid' else 422
        headers={'X-Cut-Studio':'local','Content-Type':'application/octet-stream','X-AAF-Approve':'1',
                 'X-AAF-Revision':'0'*64 if variant=='stale' else digest(raw),'X-AAF-Size':'1280x720',
                 'X-AAF-Sources':json.dumps(mapping,separators=(',',':'))}
        with contextlib.closing(http.client.HTTPConnection('127.0.0.1',self.port,timeout=12)) as conn:
            conn.request('POST','/api/exchange/aaf/relink-plan',body=raw,headers=headers)
            with conn.getresponse() as response:
                data=response.read(CAP+1);assert len(data)<=CAP
                if response.status!=expected:
                    print('AAF HTTP mismatch: '+json.dumps({'route':'plan','expected':expected,'actual':response.status}),flush=True)
                    raise AssertionError('HTTP mismatch')
                assert response.getheader('Content-Type','').startswith('application/json')
                return json.loads(data)


@contextlib.contextmanager
def endpoint(directory):
    env=dict(os.environ,CUT_STUDIO_DATA=str(directory/'data'))
    with subprocess.Popen([sys.executable,'-I','-B',str(__file__),'--serve',str(directory)],
            cwd=ROOT,env=env,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=sys.stderr) as proc:
        try:
            os.set_blocking(proc.stdout.fileno(),False)
            line=b'';deadline=time.monotonic()+12
            with selectors.DefaultSelector() as sel:
                sel.register(proc.stdout,selectors.EVENT_READ)
                while not line.endswith(b'\n'):
                    assert len(line)<128 and time.monotonic()<deadline
                    assert sel.select(max(0,deadline-time.monotonic()))
                    block=os.read(proc.stdout.fileno(),128-len(line));assert block
                    line+=block
            m=re.fullmatch(rb'AAF slot order HTTP ready: ([0-9]{1,5})\n',line);assert m
            yield MultiApi(int(m.group(1)))
        finally:
            if proc.poll() is None:
                proc.send_signal(signal.SIGINT)
                try:proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    proc.kill();proc.wait(timeout=2)
                    raise RuntimeError('AAF slot order server cleanup timeout') from None
            assert proc.returncode==0


ORDER=('timecode','audio','video')
MARKER=['timecode','sound','picture']
CASES=('duplicateKind','duplicateSlot','origin','rate','drop','metadata')


def author_code():
    from qa.test_aaf_slot_order import AUTHOR_ORDER
    # Independent extra authored metadata not preserved by canonical writer.
    return AUTHOR_ORDER+"\n    if variant=='metadata':\n        comp['DefaultFadeLength'].value=1920\n        comp['DefFadeType'].value='FadeLinearAmp'\n        comp['DefFadeEditUnit'].value='48000/1'\n"


def author(directory,variant='valid'):
    from qa.guarded_aaf_http import configured_worker
    from qa.aaf_direct_http_fixture import checked_input
    from qa.test_aaf_multi_reference_binding import REFS,ROWS,ORIGIN,LENGTH
    assert variant in ('valid',*CASES)
    path=directory/f'slot-order-independent-{variant}.aaf';assert not path.exists()
    subprocess.run([configured_worker(),'-I','-B','-c',author_code(),str(path),
                    json.dumps(REFS),json.dumps(ROWS),str(ORIGIN),str(LENGTH),json.dumps(ORDER),variant],cwd=directory,
                   env={'PATH':'/usr/bin:/bin','LC_ALL':'C'},check=True,timeout=5,
                   stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    return path,checked_input(path)


def exact_report(report,raw,*,noncanonical):
    from qa import aaf_multi_reference_http_fixture as multi
    assert type(noncanonical) is bool
    if noncanonical:assert report.get('compositionSlotOrder')==MARKER
    else:assert 'compositionSlotOrder' not in report
    old={k:v for k,v in report.items() if k!='compositionSlotOrder'}
    assert set(old)=={'mode','revision','fps','length','compositionStartFrame','tracks'}
    multi.exact_report(old,raw,reordered=False)


def verify_canonical(directory,raw):
    from qa.guarded_aaf_http import configured_worker
    from qa.aaf_direct_http_fixture import checked_input
    from qa.test_aaf_multi_reference_binding import VERIFY,REFS,ROWS,ORIGIN,LENGTH
    path=directory/'slot-order-canonical.aaf';assert not path.exists()
    path.write_bytes(raw);assert checked_input(path)==raw
    expected={k:[dict(frames=row,ref=REFS[k][i%2]) for i,row in enumerate(rows)] for k,rows in ROWS.items()}
    # VERIFY's ordered tuple destructure and per-lane media kinds establish
    # actual canonical Picture/Sound/Timecode in addition to exact references.
    job=subprocess.run([configured_worker(),'-I','-B','-c',VERIFY,str(path),json.dumps(expected),str(ORIGIN),str(LENGTH)],
        cwd=directory,env={'PATH':'/usr/bin:/bin','LC_ALL':'C'},check=True,timeout=5,
        stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
    assert job.stdout==b'canonical-ok\n' and checked_input(path)==raw


def fixture(directory):
    assert os.environ.get(OPT)=='1'
    sys.path[:0]=[str(ROOT),str(HERE)]
    from qa import aaf_http_fixture as base
    from qa import aaf_multi_reference_http_fixture as multi
    from qa.aaf_direct_http_fixture import checked_input
    from seatbelt_loopback_child import loopback_ok,reserved_denied
    base.owned('--fixture',directory)
    base.stage('policy');loopback_ok();reserved_denied()
    subprocess.run([sys.executable,'-I','-B',str(HERE/'seatbelt_loopback_child.py'),'--child'],
                   check=True,timeout=4,stdin=subprocess.DEVNULL)
    data=directory/'data';data.mkdir(mode=0o700)
    base.stage('server')
    with endpoint(directory) as api:
        assert api.get('/api/health')['ok'] is True
        base.stage('metadata')
        inventory=base.inventory(data)
        assert set(inventory)=={'media','projects','exports'}|{
            'media/'+aid+suffix for aid,ext in ((VIDEO,'.mp4'),(VIDEO2,'.mp4'),(AUDIO,'.wav'),(AUDIO2,'.wav'))
            for suffix in (ext,'.json')}
        prior=api.post('/api/save',base.prior_project())['project']
        baseline=base.inventory(data)
        assert set(baseline)==set(inventory)|{'projects/'+PRIOR+'.cutstudio.json'}
        assert all(baseline[k]==v for k,v in inventory.items())
        assert base.exact_graph(prior)==base.exact_graph(api.get('/api/project/'+PRIOR)['project'])
        assert base.inventory(data)==baseline
        base.stage('native')
        path,raw=author(directory)
        exact_report(api.post(base.RELINK+'relink-check',raw),raw,noncanonical=True)
        assert checked_input(path)==raw and base.inventory(data)==baseline
        preview=api.plan(raw)['project'];multi.exact_graph(preview)
        assert 'compositionSlotOrder' not in preview and base.inventory(data)==baseline
        pid=preview['id'];assert base.ID.fullmatch(pid) and pid not in {*MAP.values(),PRIOR}
        api.post('/api/save',preview)
        saved=base.inventory(data)
        assert set(saved)==set(baseline)|{'projects/'+pid+'.cutstudio.json'}
        assert all(saved[k]==v for k,v in baseline.items())
        reopened=api.get('/api/project/'+pid)['project']
        assert multi.exact_graph(reopened)==multi.exact_graph(preview) and base.inventory(data)==saved
        exported=api.post(base.RELINK+'export-offline',{'project':reopened,'acknowledgeOffline':True,
                           'preserveReferences':True},binary=True)
        exact_report(api.post(base.RELINK+'relink-check',exported),exported,noncanonical=False)
        verify_canonical(directory,exported)
        assert base.inventory(data)==saved and checked_input(path)==raw
        base.stage('refusals')
        for variant,reason in (('alias','selection'),('stale','revision')):
            assert api.plan(raw,variant)=={'reason':reason}
            assert base.inventory(data)==saved and checked_input(path)==raw
        for variant in CASES:
            badpath,bad=author(directory,variant)
            check=api.post(base.RELINK+'relink-check',bad,422)
            assert set(check)=={'reason'} and check['reason'] in ('offline','structure')
            assert base.inventory(data)==saved and checked_input(badpath)==bad
            assert api.plan(bad,'malformed')==check
            assert base.inventory(data)==saved and checked_input(badpath)==bad
        assert base.inventory(data)==saved and checked_input(path)==raw
    base.stage('cleanup');base.stage('accepted')
    print('AAF HTTP proof: '+json.dumps({'fixtureSourceMetadataOnly':True,
        'mediaRegistrationVerified':False,'mediaDecodeVerified':False,'nativePreviewReadOnly':True,
        'nativeSaveReopen':True,'nativeReexportExact':True,'pictureCuts':4,'audioCuts':4,'exactClips':8,
        'referenceSourcesPerLane':2,'ndfOriginFrame':500,'referenceSlotsExact':True,'declaredSlotOrderExact':True,
        'canonicalSlotOrderExact':True,'canonicalSequenceVerified':True,'lossCasesRefusedOnBothRoutes':6,
        'staleRevisionRefused':True,'aliasMapRefused':True,'refusalsUnchanged':True,'sourceAndPriorProjectUnchanged':True,
        'inputAafUnchanged':True,'kernelLoopbackVerified':True,'ownedServerCleanup':True,
        'renderVerified':False,'adobeHostVerified':False,'mcpVerified':False,'browserVerified':False},sort_keys=True),flush=True)


if __name__=='__main__':
    assert len(sys.argv)==3
    mode,directory=sys.argv[1],Path(sys.argv[2])
    if mode=='--fixture':fixture(directory)
    elif mode=='--serve':serve(directory)
    else:raise SystemExit(1)

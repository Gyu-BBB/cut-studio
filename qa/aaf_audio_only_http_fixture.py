"""Fixed native HTTP audio-only metadata witness; one owned loopback service."""
import contextlib
import copy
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
OPT='CUT_STUDIO_QA_GUARDED_AAF_AUDIO_ONLY_HTTP'
AUDIO='2'*32
PRIOR='3'*32
EDIT='6'*32
ROWS=[(2,4,3),(8,10,4)]
EDITED=[ROWS[0],(7,11,3)]
ORIGIN=375
CAP=2*1024*1024


def stage_audio(media):
    assert not list(media.iterdir())
    filename=AUDIO+'.wav'
    metadata=dict(id=AUDIO,name='AAF audio-only metadata fixture',type='audio',duration=1,width=0,height=0,
                  hasAudio=True,url='/media/'+AUDIO,filename=filename,aafPcmSource={'samples':48000},aafMonoSource=True)
    (media/filename).write_bytes(b'AAF audio-only metadata witness, not playable\n')
    (media/(AUDIO+'.json')).write_text(json.dumps(metadata),encoding='utf-8')


def serve(directory):
    assert os.environ.get(OPT)=='1'
    sys.path[:0]=[str(ROOT),str(HERE)]
    from qa import aaf_http_fixture as base
    base.owned('--serve',directory)
    from seatbelt_loopback_child import reserved_denied
    reserved_denied()
    import server
    assert server.ROOT==ROOT and server.DATA==directory/'data'
    for p in (server.MEDIA,server.PROJECTS,server.EXPORTS):p.mkdir(mode=0o700)
    stage_audio(server.MEDIA)
    with server.LocalServer(('127.0.0.1',0),server.Handler) as app:
        assert 1024<app.server_port<=65535 and app.server_port!=8768
        print('AAF audio-only HTTP ready: '+str(app.server_port),flush=True)
        try:app.serve_forever()
        except KeyboardInterrupt:pass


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
            m=re.fullmatch(rb'AAF audio-only HTTP ready: ([0-9]{1,5})\n',line);assert m
            yield Api(int(m.group(1)))
        finally:
            if proc.poll() is None:
                proc.send_signal(signal.SIGINT)
                try:proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    proc.kill();proc.wait(timeout=2)
                    raise RuntimeError('AAF audio-only server cleanup timeout') from None
            assert proc.returncode==0


class Api:
    def __init__(self,port):
        from qa.aaf_http_fixture import Api as Base
        self.base=Base(port);self.port=port

    def get(self,route):return self.base.get(route)
    def post(self,route,body,status=200,**kwargs):return self.base.post(route,body,status,**kwargs)

    def request(self,route,body,headers,status):
        assert route in ('/api/exchange/aaf/relink-plan','/api/exchange/preflight')
        with contextlib.closing(http.client.HTTPConnection('127.0.0.1',self.port,timeout=12)) as c:
            c.request('POST',route,body=body,headers=headers)
            with c.getresponse() as r:
                data=r.read(CAP+1);assert len(data)<=CAP
                if r.status!=status:
                    print('AAF HTTP mismatch: '+json.dumps({'route':'plan' if route.endswith('plan') else 'other',
                          'expected':status,'actual':r.status}),flush=True)
                    raise AssertionError('HTTP mismatch')
                assert r.getheader('Content-Type','').startswith('application/json')
                return json.loads(data)

    def plan(self,data,variant='valid'):
        from qa.aaf_http_fixture import digest
        assert variant in ('valid','wrong-map','stale','loss')
        assert type(data) is bytes and 512<=len(data)<=CAP
        mapping={'audio-1':AUDIO}
        if variant=='wrong-map':mapping['video-1']=AUDIO
        headers={'X-Cut-Studio':'local','Content-Type':'application/octet-stream','X-AAF-Approve':'1',
                 'X-AAF-Revision':('0'*64 if variant=='stale' else digest(data)),
                 'X-AAF-Size':'1280x720','X-AAF-Sources':json.dumps(mapping,separators=(',',':'))}
        return self.request('/api/exchange/aaf/relink-plan',data,headers,200 if variant=='valid' else 422)

    def preflight(self,doc):
        return self.request('/api/exchange/preflight',json.dumps({'format':'aaf-audio-only','project':doc}).encode(),
            {'X-Cut-Studio':'local','Content-Type':'application/json'},200)


def prior_project():
    return dict(version=1,id=PRIOR,name='Audio-only prior',width=1280,height=720,fps=25,
                tracks=[dict(id='a',type='audio')],assets=[dict(id=AUDIO)],
                clips=[dict(id='prior',kind='audio',trackId='a',assetId=AUDIO,start=0,sourceIn=0,duration=2/25)])


def exact_graph(doc,rows=ROWS):
    assert (doc['width'],doc['height'],doc['fps'])==(1280,720,25)
    assert len(doc['tracks'])==1 and doc['tracks'][0]['type']=='audio'
    assert len(doc['assets'])==1 and doc['assets'][0]['id']==AUDIO
    assert doc['aafTimecode']=={'fps':25,'startFrame':ORIGIN}
    assert 'aafReferenceBinding' not in doc and len(doc['clips'])==2
    got=[]
    for c in doc['clips']:
        assert c['kind']=='audio' and c['trackId']==doc['tracks'][0]['id'] and c['assetId']==AUDIO
        fields=tuple(c[k] for k in ('start','sourceIn','duration'))
        frames=tuple(round(t*25) for t in fields)
        assert fields==tuple(n/25 for n in frames)
        assert c.get('volume',1)==1 and not any(c.get(k) for k in ('audioFadeIn','audioFadeOut','audioCrossfade','audioFromVideo'))
        got.append(frames)
    assert sorted(got)==sorted(rows)


def exact_report(report,raw,rows=ROWS):
    from qa.aaf_http_fixture import digest
    assert report['revision']==digest(raw) and report['mode']=='offline-cuts'
    assert (report['audioOnly'],report['fps'],report['length'],report['compositionStartFrame'])==(True,25,max(at+span for at,src,span in rows),ORIGIN)
    assert set(report['tracks'])=={'audio'}
    assert not any(k in report for k in ('referenceBindings','implicitTrailingFillers','directSourceClipLanes','sourceSequenceWrappers'))
    lane=report['tracks']['audio']
    assert set(lane)=={'editRate','unit','sourceTotal','sourceId','cuts'}
    assert (lane['editRate'],lane['unit'],lane['sourceTotal'])==([48000,1],1920,48000)
    assert lane['cuts']==[dict(offset=at*1920,sourceStart=src*1920,length=span*1920) for at,src,span in rows]


def author(directory,mode='valid'):
    from qa.guarded_aaf_http import configured_worker
    from qa.aaf_direct_http_fixture import checked_input
    from qa.test_aaf_audio_only import AUTHOR
    assert mode in ('valid','subframe','tail')
    path=directory/(mode+'.aaf');assert not path.exists()
    subprocess.run([configured_worker(),'-I','-B','-c',AUTHOR,str(path),mode],cwd=directory,
        env={'PATH':'/usr/bin:/bin','LC_ALL':'C'},check=True,timeout=5,
        stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    return path,checked_input(path)


def verify(directory,raw):
    from qa.guarded_aaf_http import configured_worker
    from qa.aaf_direct_http_fixture import checked_input
    from qa.test_aaf_audio_only import VERIFY
    path=directory/'edited.aaf';assert not path.exists()
    path.write_bytes(raw)
    job=subprocess.run([configured_worker(),'-I','-B','-c',VERIFY,str(path),json.dumps(EDITED)],cwd=directory,
        env={'PATH':'/usr/bin:/bin','LC_ALL':'C'},check=True,timeout=5,
        stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
    assert job.stdout==b'exact\n' and checked_input(path)==raw


def fixture(directory):
    assert os.environ.get(OPT)=='1'
    sys.path[:0]=[str(ROOT),str(HERE)]
    from qa import aaf_http_fixture as base
    from qa.aaf_direct_http_fixture import checked_input
    base.owned('--fixture',directory)
    from seatbelt_loopback_child import loopback_ok,reserved_denied
    base.stage('policy');loopback_ok();reserved_denied()
    subprocess.run([sys.executable,'-I','-B',str(HERE/'seatbelt_loopback_child.py'),'--child'],
                   check=True,timeout=4,stdin=subprocess.DEVNULL)
    data=directory/'data';data.mkdir(mode=0o700)
    base.stage('server')
    with endpoint(directory) as api:
        assert api.get('/api/health')['ok'] is True
        base.stage('metadata')
        inventory=base.inventory(data)
        assert set(inventory)=={'media','projects','exports','media/'+AUDIO+'.wav','media/'+AUDIO+'.json'}
        prior=api.post('/api/save',prior_project())['project']
        baseline=base.inventory(data)
        assert set(baseline)==set(inventory)|{'projects/'+PRIOR+'.cutstudio.json'}
        assert all(baseline[k]==v for k,v in inventory.items())
        assert api.get('/api/project/'+PRIOR)['project']==prior
        base.stage('native')
        path,raw=author(directory)
        exact_report(api.post(base.RELINK+'relink-check',raw),raw)
        preview=api.plan(raw)['project'];exact_graph(preview)
        assert base.inventory(data)==baseline and checked_input(path)==raw
        pid=preview['id'];assert base.ID.fullmatch(pid) and pid not in (AUDIO,PRIOR,EDIT)
        api.post('/api/save',preview)
        saved=base.inventory(data)
        assert set(saved)==set(baseline)|{'projects/'+pid+'.cutstudio.json'}
        assert all(saved[k]==v for k,v in baseline.items())
        reopened=api.get('/api/project/'+pid)['project'];exact_graph(reopened)
        changed=copy.deepcopy(reopened);changed['id']=EDIT
        changed['clips'][1].update(start=7/25,sourceIn=11/25,duration=3/25)
        api.post('/api/save',changed)
        edited=base.inventory(data)
        assert set(edited)==set(saved)|{'projects/'+EDIT+'.cutstudio.json'}
        assert all(edited[k]==v for k,v in saved.items())
        edited_doc=api.get('/api/project/'+EDIT)['project'];exact_graph(edited_doc,EDITED)
        assert api.preflight(edited_doc)=={'format':'aaf-audio-only','status':'review','worker':'configured-not-tested',
                                           'videoCuts':0,'audioCuts':2,'manualRelink':True}
        canonical=api.post(base.RELINK+'export-offline',{'project':edited_doc,'acknowledgeOffline':True,'audioOnly':True},binary=True)
        exact_report(api.post(base.RELINK+'relink-check',canonical),canonical,EDITED)
        verify(directory,canonical)
        assert base.inventory(data)==edited and checked_input(path)==raw
        base.stage('refusals')
        for mode in ('subframe','tail'):
            invalid_path,bad=author(directory,mode)
            assert api.post(base.RELINK+'relink-check',bad,422)=={'reason':'offline'}
            assert api.plan(bad,'loss')=={'reason':'offline'}
            assert checked_input(invalid_path)==bad and base.inventory(data)==edited
        assert api.plan(raw,'wrong-map')=={'reason':'selection'}
        assert api.plan(raw,'stale')=={'reason':'revision'}
        for extra in ({},{'audioOnly':True,'pairedStereo':True},{'audioOnly':True,'preserveReferences':True}):
            assert api.post(base.RELINK+'export-offline',{'project':edited_doc,'acknowledgeOffline':True,**extra},422)=={'reason':'scope'}
            assert base.inventory(data)==edited
        assert checked_input(path)==raw
    base.stage('cleanup');base.stage('accepted')
    print('AAF HTTP proof: '+json.dumps({'fixtureSourceMetadataOnly':True,'mediaRegistrationVerified':False,
      'mediaDecodeVerified':False,'nativePreviewReadOnly':True,'nativeSaveReopen':True,'nativeReexportExact':True,
      'pictureCuts':0,'audioCuts':2,'exactClips':2,'ndfOriginFrame':375,'canonicalSoundTimecodeOnly':True,
      'preflightVerified':True,'lossCasesRefusedOnBothRoutes':2,'mappingRefusal':True,'staleRevisionRefusal':True,
      'ordinaryExportRefusal':True,'mixedModesRefused':True,'refusalsUnchanged':True,'sourceAndPriorProjectUnchanged':True,
      'inputAafUnchanged':True,'kernelLoopbackVerified':True,'ownedServerCleanup':True,'renderVerified':False,
      'adobeHostVerified':False,'mcpVerified':False,'browserVerified':False},sort_keys=True),flush=True)


if __name__=='__main__':
    assert len(sys.argv)==3
    mode,directory=sys.argv[1],Path(sys.argv[2])
    if mode=='--fixture':fixture(directory)
    elif mode=='--serve':serve(directory)
    else:raise SystemExit(1)

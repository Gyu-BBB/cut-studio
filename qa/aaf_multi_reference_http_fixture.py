"""Guarded native metadata-only two-reference-per-lane AAF HTTP witness."""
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
OPT='CUT_STUDIO_QA_GUARDED_AAF_MULTI_REFERENCE_HTTP'
VIDEO='1'*32
AUDIO='2'*32
PRIOR='3'*32
VIDEO2='4'*32
AUDIO2='5'*32
EDIT_COPY='6'*32
MAP={'video-1':VIDEO,'video-2':VIDEO2,'audio-1':AUDIO,'audio-2':AUDIO2}
CAP=2*1024*1024

# Separate typed oracle for a normal unchecked export: it must not expose or
# retain any old original ID. Clock/source-key shape is checked independently.
FRESH = """
import json,sys,aaf2
assert aaf2.__version__=='1.7.1'
old=set(json.loads(sys.argv[2]))
with aaf2.open(sys.argv[1],'r') as f:
    comp,=list(f.content.compositionmobs());ids=set()
    assert len(f.content.mobs)==9 and not len(f.content.essencedata)
    for m in f.content.mobs:
        if m.mob_id==comp.mob_id:continue
        assert type(m) in (aaf2.mobs.MasterMob,aaf2.mobs.SourceMob)
        ids.add(str(m.mob_id))
        if type(m) is aaf2.mobs.SourceMob:
            assert type(m.descriptor) is aaf2.essence.ImportDescriptor
            loc=m.descriptor.get('Locator');assert loc is None or len(loc)==0
    assert len(ids)==8 and ids.isdisjoint(old)
print('fresh-ok')
"""


def stage_extra_metadata(media):
    # The original guarded server seeds the first two labeled non-playable
    # witnesses. Add exactly the second video and mono metadata entries.
    assert len(list(media.iterdir()))==4
    for aid,kind,suffix,witness,extra in (
            (VIDEO2,'video','.mp4',b'AAF metadata-only second video witness\n',
             {'rgbVideoSource':{'fps':25,'frames':40}}),
            (AUDIO2,'audio','.wav',b'AAF metadata-only second audio witness\n',
             {'aafPcmSource':{'samples':76800},'aafMonoSource':True})):
        filename=aid+suffix
        asset=dict(id=aid,name='AAF metadata fixture second '+kind,type=kind,duration=1.6,
                   width=160 if kind=='video' else 0,height=90 if kind=='video' else 0,
                   hasAudio=kind=='audio',url='/media/'+aid,filename=filename,**extra)
        target=media/filename;meta=media/(aid+'.json')
        assert not target.exists() and not meta.exists()
        target.write_bytes(witness);meta.write_text(json.dumps(asset),encoding='utf-8')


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
    base.stage_metadata(server.MEDIA);stage_extra_metadata(server.MEDIA)
    with server.LocalServer(('127.0.0.1',0),server.Handler) as app:
        assert 1024<app.server_port<=65535 and app.server_port!=8768
        print('AAF multi HTTP ready: '+str(app.server_port),flush=True)
        try:app.serve_forever()
        except KeyboardInterrupt:pass


class MultiApi:
    def __init__(self,port):
        from qa.aaf_http_fixture import Api
        self.api=Api(port);self.port=port

    def get(self,route):return self.api.get(route)
    def post(self,route,body,status=200,**kwargs):return self.api.post(route,body,status,**kwargs)

    def plan(self,raw,variant='valid'):
        # Fixed explicit four-source map, plus exactly two denial variants.
        # No arbitrary URL, user-selected media, or unapproved source map.
        from qa.aaf_http_fixture import digest
        assert type(raw) is bytes and 512<=len(raw)<=CAP
        assert variant in ('valid','alias','wrong-span')
        mapping=dict(MAP)
        if variant=='alias':mapping['video-2']=VIDEO
        if variant=='wrong-span':mapping['video-1'],mapping['video-2']=VIDEO2,VIDEO
        expected=200 if variant=='valid' else 422
        headers={'X-Cut-Studio':'local','Content-Type':'application/octet-stream','X-AAF-Approve':'1',
                 'X-AAF-Revision':digest(raw),'X-AAF-Size':'1280x720',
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
            m=re.fullmatch(rb'AAF multi HTTP ready: ([0-9]{1,5})\n',line);assert m
            yield MultiApi(int(m.group(1)))
        finally:
            if proc.poll() is None:
                proc.send_signal(signal.SIGINT)
                try:proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    proc.kill();proc.wait(timeout=2)
                    raise RuntimeError('AAF multi server cleanup timeout') from None
            assert proc.returncode==0


def authored_refs():
    # Reuse independently authored typed test program and expected metadata,
    # never Cut Studio's AAF exporter as the source witness generator.
    from qa.test_aaf_multi_reference_binding import REFS
    return copy.deepcopy(REFS)


def geometry(kind,*,reordered=False):
    from qa.test_aaf_multi_reference_binding import ROWS
    assert type(reordered) is bool
    result=[[at,src,span,i%2] for i,(at,src,span) in enumerate(ROWS[kind])]
    if reordered:result[0][0],result[1][0]=result[1][0],result[0][0]
    return sorted(result)


def binding_expected():
    return {k:[{**r,'assetId':MAP[k+'-'+str(i+1)]} for i,r in enumerate(entries)]
            for k,entries in authored_refs().items()}


def author(directory):
    from qa.guarded_aaf_http import configured_worker
    from qa.aaf_direct_http_fixture import checked_input
    from qa.test_aaf_multi_reference_binding import AUTHOR,ROWS,ORIGIN,LENGTH
    path=directory/'multi-independent.aaf';assert not path.exists()
    subprocess.run([configured_worker(),'-I','-B','-c',AUTHOR,str(path),
                    json.dumps(authored_refs()),json.dumps(ROWS),str(ORIGIN),str(LENGTH)],cwd=directory,
                   env={'PATH':'/usr/bin:/bin','LC_ALL':'C'},check=True,timeout=5,
                   stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    return path,checked_input(path)


def verify_canonical(directory,raw,*,fresh=False):
    from qa.guarded_aaf_http import configured_worker
    from qa.aaf_direct_http_fixture import checked_input
    from qa.test_aaf_multi_reference_binding import VERIFY,ORIGIN,LENGTH
    path=directory/('multi-fresh.aaf' if fresh else 'multi-canonical.aaf');assert not path.exists()
    path.write_bytes(raw);assert checked_input(path)==raw
    refs=authored_refs()
    if fresh:
        old=[ref[k] for lane in refs.values() for ref in lane for k in ('masterId','sourceId')]
        code=FRESH;args=[json.dumps(old)];expected=b'fresh-ok\n'
    else:
        expected_rows={kind:[dict(frames=[at,src,span],ref=refs[kind][index])
                       for at,src,span,index in geometry(kind,reordered=True)] for kind in ('video','audio')}
        code=VERIFY;args=[json.dumps(expected_rows),str(ORIGIN),str(LENGTH)];expected=b'canonical-ok\n'
    job=subprocess.run([configured_worker(),'-I','-B','-c',code,str(path),*args],cwd=directory,
                       env={'PATH':'/usr/bin:/bin','LC_ALL':'C'},check=True,timeout=5,
                       stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
    assert job.stdout==expected and checked_input(path)==raw


def exact_report(report,raw,*,reordered=False):
    from qa.aaf_http_fixture import digest
    from qa.test_aaf_multi_reference_binding import ORIGIN,LENGTH
    assert report['revision']==digest(raw) and report['mode']=='offline-cuts'
    assert report['fps']==25 and report['length']==LENGTH and report['compositionStartFrame']==ORIGIN
    assert set(report['tracks'])=={'video','audio'}
    assert not any(k in report for k in ('referenceBindings','implicitTrailingFillers','directSourceClipLanes'))
    refs=authored_refs()
    for kind in ('video','audio'):
        clock=25 if kind=='video' else 48000;unit=clock//25
        order=[1,0] if reordered else [0,1]
        assert report['tracks'][kind]==dict(editRate=[clock,1],unit=unit,
            sources=[dict(key=kind+'-'+str(i+1),sourceTotal=refs[kind][source]['span']) for i,source in enumerate(order)],
            cuts=[dict(offset=at*unit,length=span*unit,sourceStart=src*unit,sourceKey=kind+'-'+str(order.index(index)+1))
                  for at,src,span,index in geometry(kind,reordered=reordered)])


def exact_graph(project,*,reordered=False):
    from qa.test_aaf_multi_reference_binding import ORIGIN
    assert (project['width'],project['height'],project['fps'])==(1280,720,25)
    assert len(project['tracks'])==2 and len(project['clips'])==8 and len(project['assets'])==4
    assert {a['id'] for a in project['assets']}==set(MAP.values())
    assert project['aafTimecode']=={'fps':25,'startFrame':ORIGIN}
    assert project['aafReferenceBinding']==binding_expected()
    tracks={t['id']:t['type'] for t in project['tracks']}
    assert sorted(tracks.values())==['audio','visual']
    got={'video':[],'audio':[]}
    for c in project['clips']:
        kind=c['kind'];assert kind in got and tracks[c['trackId']]==('visual' if kind=='video' else 'audio')
        fields=tuple(c[k] for k in ('start','sourceIn','duration'))
        frames=tuple(round(t*25) for t in fields)
        assert fields==tuple(n/25 for n in frames)
        assert c.get('volume',1)==1
        assert not any(c.get(k) for k in ('fadeIn','fadeOut','audioFadeIn','audioFadeOut','audioCrossfade','audioFromVideo'))
        got[kind].append((*frames,c['assetId']))
    expected={kind:[(at,src,span,MAP[kind+'-'+str(index+1)]) for at,src,span,index in geometry(kind,reordered=reordered)]
              for kind in ('video','audio')}
    assert {k:sorted(v) for k,v in got.items()}==expected
    return expected


def reordered_copy(project):
    changed=copy.deepcopy(project);changed['id']=EDIT_COPY
    for kind in ('video','audio'):
        a,b,*_=sorted((c for c in changed['clips'] if c['kind']==kind),key=lambda c:c['start'])
        a['start'],b['start']=b['start'],a['start']
    return changed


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
        checked=api.post(base.RELINK+'relink-check',raw)
        exact_report(checked,raw);assert base.inventory(data)==baseline and checked_input(path)==raw
        preview=api.plan(raw)['project'];exact_graph(preview)
        assert base.inventory(data)==baseline and checked_input(path)==raw
        pid=preview['id'];assert base.ID.fullmatch(pid) and pid not in {*MAP.values(),PRIOR,EDIT_COPY}
        api.post('/api/save',preview)
        saved=base.inventory(data)
        assert set(saved)==set(baseline)|{'projects/'+pid+'.cutstudio.json'}
        assert all(saved[k]==v for k,v in baseline.items())
        reopened=api.get('/api/project/'+pid)['project']
        assert exact_graph(reopened)==exact_graph(preview) and base.inventory(data)==saved
        # Save a separate explicit edited copy. Original imported project,
        # prior project and four source metadata witnesses remain immutable.
        changed=reordered_copy(reopened);exact_graph(changed,reordered=True)
        api.post('/api/save',changed)
        edited=base.inventory(data)
        assert set(edited)==set(saved)|{'projects/'+EDIT_COPY+'.cutstudio.json'}
        assert all(edited[k]==v for k,v in saved.items())
        edited_doc=api.get('/api/project/'+EDIT_COPY)['project'];exact_graph(edited_doc,reordered=True)
        canonical=api.post(base.RELINK+'export-offline',{'project':edited_doc,'acknowledgeOffline':True,
                           'preserveReferences':True},binary=True)
        exact_report(api.post(base.RELINK+'relink-check',canonical),canonical,reordered=True)
        verify_canonical(directory,canonical)
        ordinary=api.post(base.RELINK+'export-offline',{'project':edited_doc,'acknowledgeOffline':True},binary=True)
        exact_report(api.post(base.RELINK+'relink-check',ordinary),ordinary,reordered=True)
        verify_canonical(directory,ordinary,fresh=True)
        assert base.inventory(data)==edited and checked_input(path)==raw
        base.stage('refusals')
        for variant,reason in (('alias','selection'),('wrong-span','video')):
            assert api.plan(raw,variant)=={'reason':reason}
            assert base.inventory(data)==edited and checked_input(path)==raw
        trimmed=copy.deepcopy(edited_doc);trimmed['clips']=[c for c in trimmed['clips'] if c['assetId']!=VIDEO2]
        duplicate=copy.deepcopy(edited_doc)
        duplicate['aafReferenceBinding']['video'][1]['masterId']=duplicate['aafReferenceBinding']['video'][0]['masterId']
        for bad,reason in ((trimmed,'referenceBinding'),(duplicate,'scope')):
            assert api.post(base.RELINK+'export-offline',{'project':bad,'acknowledgeOffline':True,
                            'preserveReferences':True},422)=={'reason':reason}
            assert base.inventory(data)==edited and checked_input(path)==raw
    base.stage('cleanup');base.stage('accepted')
    print('AAF HTTP proof: '+json.dumps({'fixtureSourceMetadataOnly':True,
        'mediaRegistrationVerified':False,'mediaDecodeVerified':False,'nativePreviewReadOnly':True,
        'nativeSaveReopen':True,'nativeReexportExact':True,'pictureCuts':4,'audioCuts':4,'exactClips':8,
        'referenceSourcesPerLane':2,'ndfOriginFrame':500,'referenceSlotsExact':True,
        'reorderedFirstUseExact':True,'canonicalSequenceVerified':True,'defaultFreshIdsVerified':True,
        'mappingRefusals':2,'preserveExportRefusals':2,'refusalsUnchanged':True,'sourceAndPriorProjectUnchanged':True,
        'inputAafUnchanged':True,'kernelLoopbackVerified':True,'ownedServerCleanup':True,
        'renderVerified':False,'adobeHostVerified':False,'mcpVerified':False,'browserVerified':False},sort_keys=True),flush=True)


if __name__=='__main__':
    assert len(sys.argv)==3
    mode,directory=sys.argv[1],Path(sys.argv[2])
    if mode=='--fixture':fixture(directory)
    elif mode=='--serve':serve(directory)
    else:raise SystemExit(1)

"""Independently authored, metadata-only wrapped-source AAF native HTTP acceptance."""
import json
import os
from pathlib import Path
import stat
import subprocess
import sys

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
WRAPPED_OPT='CUT_STUDIO_QA_GUARDED_AAF_WRAPPED_HTTP'
UMID_PREFIX='urn:smpte:umid:060a2b34.01010101.01010f00.13000000.060e2b34.7f7f2a80.4fa5c20f.'
ORIGIN=250
ROWS={'video':(0,3,12),'audio':(0,2,8)}
# Fixed independently authored synthetic reference IDs, source/master slots
# and full source spans. They never designate real external media.
REFERENCES={
    'video':dict(masterId=UMID_PREFIX+'00000001',masterSlot=7,
                 sourceId=UMID_PREFIX+'00000002',sourceSlot=11,span=25),
    'audio':dict(masterId=UMID_PREFIX+'00000003',masterSlot=9,
                 sourceId=UMID_PREFIX+'00000004',sourceSlot=13,span=48000),
}
CASES={'fade':'offline','channel':'offline','length':'offline','extra-child':'offline','origin':'offline'}

# Independent from the app exporter and its typed wrapper regression.
# Input metadata bytes are generated in the guarded fixture's owned directory.
AUTHOR = """
import json,sys,aaf2
from aaf2.mobid import MobID
assert aaf2.__version__=='1.7.1'
case=sys.argv[2]
refs=json.loads(sys.argv[3]);rows=json.loads(sys.argv[4]);origin=int(sys.argv[5])
def wrap(f,child,medium,kind,stage):
    seq=f.create.Sequence(media_kind=medium)
    if kind=='video' and stage=='master':
        if case=='extra-child':seq.components.append(f.create.Filler(medium,1))
        if case=='channel':child['ChannelIDs'].value=[2]
    if kind=='audio' and stage=='master' and case=='fade':
        child['FadeInLength'].value=1920
        child['FadeInType'].value='FadeLinearAmp'
    seq.components.append(child)
    seq.length=child.length+(1 if kind=='video' and stage=='master' and case in ('length','extra-child') else 0)
    return seq
with aaf2.open(sys.argv[1],'w') as f:
    composition=f.create.CompositionMob('Wrapped-source offline synthetic composition')
    f.content.mobs.append(composition)
    for kind,medium,clock,slot_id in (('video','Picture',25,21),('audio','Sound',48000,22)):
        ref=refs[kind];unit=clock//25;at,src,span=rows[kind]
        assert at==0
        source=f.create.SourceMob('Synthetic offline source '+kind)
        source.mob_id=MobID(ref['sourceId'])
        source.descriptor=f.create.ImportDescriptor()
        ss=source.create_timeline_slot(clock,ref['sourceSlot'])
        ss.segment=wrap(f,f.create.Filler(medium,ref['span']),medium,kind,'source')
        if case=='origin' and kind=='audio':ss.origin=1
        f.content.mobs.append(source)
        master=f.create.MasterMob('Synthetic offline master '+kind)
        master.mob_id=MobID(ref['masterId'])
        ms=master.create_timeline_slot(clock,ref['masterSlot'])
        ms.segment=wrap(f,source.create_source_clip(ref['sourceSlot'],start=0,length=ref['span']),medium,kind,'master')
        f.content.mobs.append(master)
        lane=composition.create_timeline_slot(clock,slot_id)
        direct=master.create_source_clip(ref['masterSlot'],start=src*unit,length=span*unit)
        seq=f.create.Sequence(media_kind=medium);seq.components.append(direct);seq.length=span*unit
        lane.segment=seq
    tc=composition.create_timeline_slot(25,23)
    tc.segment=f.create.Timecode(25,False,12)
    tc.segment.start=origin
"""

# Independently check the typed reference chain and canonical direct source slots
# plus ordinary composition Sequence on the actual HTTP export bytes, not merely app report fields.
VERIFY = """
import json,sys,aaf2
assert aaf2.__version__=='1.7.1'
refs=json.loads(sys.argv[2]);rows=json.loads(sys.argv[3]);origin=int(sys.argv[4])
with aaf2.open(sys.argv[1],'r') as f:
    comp,=list(f.content.compositionmobs())
    assert len(f.content.mobs)==5 and not len(f.content.essencedata)
    picture,sound,tc=comp.slots
    for kind,lane,clock,medium in (('video',picture,25,'Picture'),('audio',sound,48000,'Sound')):
        ref=refs[kind];unit=clock//25;at,src,span=rows[kind]
        seq=lane.segment
        assert at==0 and lane.origin==0 and lane.edit_rate==clock
        assert type(seq) is aaf2.components.Sequence and seq.length==span*unit and seq.media_kind==medium
        clip,=list(seq.components)
        assert type(clip) is aaf2.components.SourceClip and clip.media_kind==medium
        assert clip.start==src*unit and clip.length==span*unit and clip.slot_id==ref['masterSlot']
        master=clip.mob
        assert type(master) is aaf2.mobs.MasterMob and str(master.mob_id)==ref['masterId']
        ms,=master.slots
        assert ms.slot_id==ref['masterSlot'] and ms.origin==0 and ms.edit_rate==clock
        link=ms.segment
        assert type(link) is aaf2.components.SourceClip and link.start==0 and link.length==ref['span']
        assert link.slot_id==ref['sourceSlot']
        source=link.mob
        assert type(source) is aaf2.mobs.SourceMob and str(source.mob_id)==ref['sourceId']
        ss,=source.slots
        assert ss.slot_id==ref['sourceSlot'] and ss.origin==0 and ss.edit_rate==clock
        assert type(ss.segment) is aaf2.components.Filler and ss.segment.length==ref['span']
        assert ss.segment.media_kind==medium
        desc=source.descriptor
        assert type(desc) is aaf2.essence.ImportDescriptor
        loc=desc.get('Locator');assert loc is None or len(loc)==0
    assert tc.origin==0 and tc.edit_rate==25 and type(tc.segment) is aaf2.components.Timecode
    assert tc.segment.fps==25 and not tc.segment.drop and tc.segment.start==origin and tc.segment.length==12
print('canonical-ok')
"""


def checked_input(path):
    st=path.stat(follow_symlinks=False)
    assert stat.S_ISREG(st.st_mode) and st.st_uid==os.geteuid() and st.st_nlink==1 and not st.st_mode&0o022
    assert 512<=st.st_size<=2*1024*1024
    raw=path.read_bytes()
    assert raw.startswith(b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1')
    return raw


def author(directory,case):
    from qa.guarded_aaf_http import configured_worker
    assert case in ('valid',*CASES)
    path=directory/('wrapped-'+case+'.aaf')
    assert not path.exists()
    subprocess.run([configured_worker(),'-I','-B','-c',AUTHOR,str(path),case,
                    json.dumps(REFERENCES),json.dumps(ROWS),str(ORIGIN)],cwd=directory,
                   env={'PATH':'/usr/bin:/bin','LC_ALL':'C'},check=True,timeout=5,
                   stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    return path,checked_input(path)


def verify_canonical(directory,raw):
    from qa.guarded_aaf_http import configured_worker
    path=directory/'wrapped-canonical.aaf';assert not path.exists()
    path.write_bytes(raw);assert checked_input(path)==raw
    job=subprocess.run([configured_worker(),'-I','-B','-c',VERIFY,str(path),
                        json.dumps(REFERENCES),json.dumps(ROWS),str(ORIGIN)],cwd=directory,
                       env={'PATH':'/usr/bin:/bin','LC_ALL':'C'},check=True,timeout=5,
                       stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
    assert job.stdout==b'canonical-ok\n' and checked_input(path)==raw


def exact_report(report,raw,*,wrapped):
    # Fixed expected integer data from the independent author, not oracle data
    # supplied by the importer or your previous self-generated AAF output.
    from qa.aaf_http_fixture import digest
    assert type(wrapped) is bool
    assert report['revision']==digest(raw) and report['mode']=='offline-cuts'
    assert report['fps']==25 and report['length']==12 and report['compositionStartFrame']==ORIGIN
    assert set(report['tracks'])==set(ROWS) and 'implicitTrailingFillers' not in report
    assert 'directSourceClipLanes' not in report
    if wrapped:assert report['sourceSequenceWrappers']=={'video-1':['master','source'],'audio-1':['master','source']}
    else:assert 'sourceSequenceWrappers' not in report
    for kind,(at,src,span) in ROWS.items():
        clock=25 if kind=='video' else 48000;unit=clock//25;r=REFERENCES[kind]
        assert report['tracks'][kind]==dict(editRate=[clock,1],unit=unit,sourceTotal=r['span'],
                                          sourceId=r['masterId'],offset=at*unit,
                                          length=span*unit,sourceStart=src*unit)


def exact_graph(project):
    from qa.aaf_http_fixture import VIDEO,AUDIO
    assert (project['width'],project['height'],project['fps'])==(1280,720,25)
    assert len(project['tracks'])==2 and len(project['clips'])==2
    assert {a['id'] for a in project['assets']}=={VIDEO,AUDIO}
    assert project['aafTimecode']=={'fps':25,'startFrame':ORIGIN}
    expected={k:{**refs,'assetId':VIDEO if k=='video' else AUDIO} for k,refs in REFERENCES.items()}
    assert project['aafReferenceBinding']==expected
    tracks={t['id']:t['type'] for t in project['tracks']}
    assert sorted(tracks.values())==['audio','visual']
    got={}
    for c in project['clips']:
        kind=c['kind'];assert kind in ROWS and kind not in got
        assert c['assetId']==expected[kind]['assetId'] and tracks[c['trackId']]==('visual' if kind=='video' else 'audio')
        fields=tuple(c[k] for k in ('start','sourceIn','duration'))
        frames=tuple(round(t*25) for t in fields)
        assert fields==tuple(n/25 for n in frames)==tuple(n/25 for n in ROWS[kind])
        assert c.get('volume',1)==1
        assert not any(c.get(k) for k in ('fadeIn','fadeOut','audioFadeIn','audioFadeOut','audioCrossfade','audioFromVideo'))
        got[kind]=frames
    assert got==ROWS
    return got


def fixture(directory):
    assert os.environ.get(WRAPPED_OPT)=='1'
    # -I entrypoint only; same existing private owner/group and server checks.
    sys.path[:0]=[str(ROOT),str(HERE)]
    from qa import aaf_http_fixture as base
    base.owned('--fixture',directory)
    from seatbelt_loopback_child import loopback_ok,reserved_denied
    base.stage('policy');loopback_ok();reserved_denied()
    subprocess.run([sys.executable,'-I','-B',str(HERE/'seatbelt_loopback_child.py'),'--child'],
                   check=True,timeout=4,stdin=subprocess.DEVNULL)
    data=directory/'data';data.mkdir(mode=0o700)
    base.stage('server')
    with base.endpoint(directory) as api:
        assert api.get('/api/health')['ok'] is True
        base.stage('metadata')
        inventory=base.inventory(data)
        assert set(inventory)=={'media','projects','exports','media/'+base.VIDEO+'.mp4',
                                 'media/'+base.AUDIO+'.wav','media/'+base.VIDEO+'.json','media/'+base.AUDIO+'.json'}
        prior=api.post('/api/save',base.prior_project())['project']
        baseline=base.inventory(data)
        assert set(baseline)==set(inventory)|{'projects/'+base.PRIOR+'.cutstudio.json'}
        assert all(baseline[k]==v for k,v in inventory.items())
        assert base.exact_graph(prior)==base.exact_graph(api.get('/api/project/'+base.PRIOR)['project'])
        assert base.inventory(data)==baseline
        base.stage('native')
        path,raw=author(directory,'valid')
        checked=api.post(base.RELINK+'relink-check',raw)
        exact_report(checked,raw,wrapped=True);assert base.inventory(data)==baseline and checked_input(path)==raw
        preview=api.post(base.RELINK+'relink-plan',raw,selection=checked['revision'])['project']
        exact_graph(preview);assert base.inventory(data)==baseline and checked_input(path)==raw
        pid=preview['id'];assert base.ID.fullmatch(pid) and pid!=base.PRIOR
        api.post('/api/save',preview)
        saved=base.inventory(data)
        assert set(saved)==set(baseline)|{'projects/'+pid+'.cutstudio.json'}
        assert all(saved[k]==v for k,v in baseline.items())
        reopened=api.get('/api/project/'+pid)['project']
        assert exact_graph(reopened)==exact_graph(preview) and base.inventory(data)==saved
        canonical=api.post(base.RELINK+'export-offline',{'project':reopened,'acknowledgeOffline':True,
                           'preserveReferences':True},binary=True)
        exact_report(api.post(base.RELINK+'relink-check',canonical),canonical,wrapped=False)
        verify_canonical(directory,canonical)
        assert base.inventory(data)==saved and checked_input(path)==raw
        base.stage('refusals')
        for case,reason in CASES.items():
            badpath,bad=author(directory,case)
            assert api.post(base.RELINK+'relink-check',bad,422)=={'reason':reason}
            assert base.inventory(data)==saved and checked_input(badpath)==bad
            assert api.post(base.RELINK+'relink-plan',bad,422,selection=base.digest(bad))=={'reason':reason}
            assert base.inventory(data)==saved and checked_input(badpath)==bad
        assert base.inventory(data)==saved and checked_input(path)==raw
    base.stage('cleanup');base.stage('accepted')
    print('AAF HTTP proof: '+json.dumps({'fixtureSourceMetadataOnly':True,
        'mediaRegistrationVerified':False,'mediaDecodeVerified':False,'nativePreviewReadOnly':True,
        'nativeSaveReopen':True,'nativeReexportExact':True,'sourceSequenceWrappers':4,'exactClips':2,
        'ndfOriginFrame':250,'referenceSlotsExact':True,'canonicalSequenceVerified':True,
        'lossCasesRefusedOnBothRoutes':5,'refusalsUnchanged':True,'sourceAndPriorProjectUnchanged':True,
        'inputAafUnchanged':True,'kernelLoopbackVerified':True,'ownedServerCleanup':True,
        'renderVerified':False,'adobeHostVerified':False,'mcpVerified':False,'browserVerified':False},
        sort_keys=True),flush=True)


if __name__=='__main__':
    assert len(sys.argv)==3 and sys.argv[1]=='--fixture'
    fixture(Path(sys.argv[2]))

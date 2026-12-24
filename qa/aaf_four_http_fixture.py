"""Independently authored metadata-only, ordinary eight-cut native AAF acceptance."""
import json
import os
from pathlib import Path
import subprocess
import sys

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
FOUR_OPT='CUT_STUDIO_QA_GUARDED_AAF_FOUR_HTTP'
UMID_PREFIX='urn:smpte:umid:060a2b34.01010101.01010f00.13000000.060e2b34.7f7f2a80.4fa5c20f.'
ORIGIN=375
LENGTH=22
# Integer timeline frame, original frame, duration; audio scales by 1920.
ROWS={'video':((1,0,3),(6,6,2),(10,10,3),(17,15,4)),
      'audio':((0,1,3),(6,4,4),(12,8,3),(18,14,4))}
# One original per lane, because explicit reference-preserving export is
# intentionally limited to that profile. All identifiers are synthetic.
REFERENCES={
    'video':dict(masterId=UMID_PREFIX+'00001001',masterSlot=7,
                 sourceId=UMID_PREFIX+'00001002',sourceSlot=11,span=25),
    'audio':dict(masterId=UMID_PREFIX+'00001003',masterSlot=9,
                 sourceId=UMID_PREFIX+'00001004',sourceSlot=13,span=48000),
}
CASES={'fifth':'offline','third-source':'offline','fade':'offline','channel':'offline',
       'overrun':'offline','misaligned':'offline'}

# Independent author, no use of Cut Studio exporter or normalized output as
# input. Six malformed variants are authored as typed AAF objects as well.
AUTHOR = """
import json,sys,aaf2
from aaf2.mobid import MobID
assert aaf2.__version__=='1.7.1'
case=sys.argv[2]
refs=json.loads(sys.argv[3]);rows=json.loads(sys.argv[4]);origin=int(sys.argv[5]);length=int(sys.argv[6])
with aaf2.open(sys.argv[1],'w') as f:
    composition=f.create.CompositionMob('Bounded synthetic eight-cut composition')
    f.content.mobs.append(composition)
    def source_pair(kind,medium,clock,ref):
        source=f.create.SourceMob('Synthetic offline source '+kind)
        source.mob_id=MobID(ref['sourceId'])
        source.descriptor=f.create.ImportDescriptor()
        ss=source.create_timeline_slot(clock,ref['sourceSlot'])
        ss.segment=f.create.Filler(medium,ref['span'])
        f.content.mobs.append(source)
        master=f.create.MasterMob('Synthetic offline master '+kind)
        master.mob_id=MobID(ref['masterId'])
        ms=master.create_timeline_slot(clock,ref['masterSlot'])
        ms.segment=source.create_source_clip(ref['sourceSlot'],start=0,length=ref['span'])
        f.content.mobs.append(master)
        return master
    for kind,medium,clock,slot_id in (('video','Picture',25,21),('audio','Sound',48000,22)):
        ref=refs[kind];unit=clock//25
        masters=[source_pair(kind,medium,clock,ref)]
        if case=='third-source' and kind=='video':
            for n in (0x1015,0x1017):
                extra=dict(ref,masterId=ref['masterId'][:-8]+f'{n:08x}',sourceId=ref['sourceId'][:-8]+f'{n+1:08x}')
                masters.append(source_pair(kind,medium,clock,extra))
        lane=composition.create_timeline_slot(clock,slot_id)
        seq=f.create.Sequence(media_kind=medium);lane.segment=seq
        cuts=rows[kind]
        if case=='fifth' and kind=='video':cuts=cuts+[[21,20,1]]
        cursor=0
        for i,(at,src,span) in enumerate(cuts):
            assert cursor<=at
            if cursor<at:seq.components.append(f.create.Filler(medium,(at-cursor)*unit))
            master=masters[i] if case=='third-source' and kind=='video' and i<3 else masters[0]
            clip=master.create_source_clip(ref['masterSlot'],start=src*unit,length=span*unit)
            if case=='fade' and kind=='audio' and i==0:
                clip['FadeInLength'].value=unit
                clip['FadeInType'].value='FadeLinearAmp'
            elif case=='channel' and kind=='video' and i==1:clip['ChannelIDs'].value=[2]
            elif case=='overrun' and kind=='video' and i==3:clip.start=25
            elif case=='misaligned' and kind=='audio' and i==3:clip.length+=1
            seq.components.append(clip)
            cursor=at+span
        seq.length=cursor*unit
    tc=composition.create_timeline_slot(25,23)
    tc.segment=f.create.Timecode(25,False,length)
    tc.segment.start=origin
"""

# Typed independent oracle of the ACTUAL exported AAF bytes. It verifies
# canonical standard Sequence/Filler/SourceClip chains, references and exact
# integer clocks; it must not merely echo the app report or native project.
VERIFY = """
import json,sys,aaf2
assert aaf2.__version__=='1.7.1'
refs=json.loads(sys.argv[2]);rows=json.loads(sys.argv[3]);origin=int(sys.argv[4]);length=int(sys.argv[5])
with aaf2.open(sys.argv[1],'r') as f:
    comp,=list(f.content.compositionmobs())
    assert len(f.content.mobs)==5 and not len(f.content.essencedata)
    picture,sound,tc=comp.slots
    for kind,lane,clock,medium in (('video',picture,25,'Picture'),('audio',sound,48000,'Sound')):
        ref=refs[kind];unit=clock//25;seq=lane.segment
        assert lane.origin==0 and lane.edit_rate==clock
        assert type(seq) is aaf2.components.Sequence and seq.media_kind==medium
        expected=rows[kind];components=iter(seq.components);cursor=0
        assert len(expected)==4
        for at,src,span in expected:
            if at>cursor:
                gap=next(components)
                assert type(gap) is aaf2.components.Filler and gap.media_kind==medium
                assert gap.length==(at-cursor)*unit
            clip=next(components)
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
            cursor=at+span
        assert next(components,None) is None and seq.length==cursor*unit
    assert tc.origin==0 and tc.edit_rate==25 and type(tc.segment) is aaf2.components.Timecode
    assert tc.segment.fps==25 and not tc.segment.drop and tc.segment.start==origin and tc.segment.length==length
print('canonical-ok')
"""


def author(directory,case):
    from qa.guarded_aaf_http import configured_worker
    from qa.aaf_direct_http_fixture import checked_input
    assert case in ('valid',*CASES)
    path=directory/('four-'+case+'.aaf')
    assert not path.exists()
    subprocess.run([configured_worker(),'-I','-B','-c',AUTHOR,str(path),case,
                    json.dumps(REFERENCES),json.dumps(ROWS),str(ORIGIN),str(LENGTH)],cwd=directory,
                   env={'PATH':'/usr/bin:/bin','LC_ALL':'C'},check=True,timeout=5,
                   stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    return path,checked_input(path)


def verify_canonical(directory,raw):
    from qa.guarded_aaf_http import configured_worker
    from qa.aaf_direct_http_fixture import checked_input
    path=directory/'four-canonical.aaf';assert not path.exists()
    path.write_bytes(raw);assert checked_input(path)==raw
    job=subprocess.run([configured_worker(),'-I','-B','-c',VERIFY,str(path),
                        json.dumps(REFERENCES),json.dumps(ROWS),str(ORIGIN),str(LENGTH)],cwd=directory,
                       env={'PATH':'/usr/bin:/bin','LC_ALL':'C'},check=True,timeout=5,
                       stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
    assert job.stdout==b'canonical-ok\n' and checked_input(path)==raw


def exact_report(report,raw):
    from qa.aaf_http_fixture import digest
    assert report['revision']==digest(raw) and report['mode']=='offline-cuts'
    assert report['fps']==25 and report['length']==LENGTH and report['compositionStartFrame']==ORIGIN
    assert set(report['tracks'])==set(ROWS)
    assert 'implicitTrailingFillers' not in report and 'directSourceClipLanes' not in report
    for kind,items in ROWS.items():
        clock=25 if kind=='video' else 48000;unit=clock//25;r=REFERENCES[kind]
        assert report['tracks'][kind]==dict(editRate=[clock,1],unit=unit,sourceTotal=r['span'],sourceId=r['masterId'],
            cuts=[dict(offset=at*unit,length=span*unit,sourceStart=src*unit) for at,src,span in items])


def exact_graph(project):
    from qa.aaf_http_fixture import VIDEO,AUDIO
    assert (project['width'],project['height'],project['fps'])==(1280,720,25)
    assert len(project['tracks'])==2 and len(project['clips'])==8
    assert {a['id'] for a in project['assets']}=={VIDEO,AUDIO}
    assert project['aafTimecode']=={'fps':25,'startFrame':ORIGIN}
    expected={k:{**refs,'assetId':VIDEO if k=='video' else AUDIO} for k,refs in REFERENCES.items()}
    assert project['aafReferenceBinding']==expected
    tracks={t['id']:t['type'] for t in project['tracks']}
    assert sorted(tracks.values())==['audio','visual']
    got={'video':[],'audio':[]}
    for c in project['clips']:
        kind=c['kind'];assert kind in ROWS
        assert c['assetId']==expected[kind]['assetId'] and tracks[c['trackId']]==('visual' if kind=='video' else 'audio')
        fields=tuple(c[k] for k in ('start','sourceIn','duration'))
        frames=tuple(round(t*25) for t in fields)
        assert fields==tuple(n/25 for n in frames) and frames in ROWS[kind]
        assert c.get('volume',1)==1
        assert not any(c.get(k) for k in ('fadeIn','fadeOut','audioFadeIn','audioFadeOut','audioCrossfade','audioFromVideo'))
        got[kind].append(frames)
    assert {kind:tuple(sorted(items)) for kind,items in got.items()}==ROWS
    return {kind:tuple(sorted(items)) for kind,items in got.items()}


def fixture(directory):
    assert os.environ.get(FOUR_OPT)=='1'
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
        exact_report(checked,raw);assert base.inventory(data)==baseline and checked_input(path)==raw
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
        exact_report(api.post(base.RELINK+'relink-check',canonical),canonical)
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
        'nativeSaveReopen':True,'nativeReexportExact':True,'pictureCuts':4,'audioCuts':4,'exactClips':8,
        'ndfOriginFrame':375,'referenceSlotsExact':True,'canonicalSequenceVerified':True,
        'oneOriginalPerLane':True,'lossCasesRefusedOnBothRoutes':6,'refusalsUnchanged':True,
        'sourceAndPriorProjectUnchanged':True,'inputAafUnchanged':True,'kernelLoopbackVerified':True,
        'ownedServerCleanup':True,'renderVerified':False,'adobeHostVerified':False,'mcpVerified':False,
        'browserVerified':False},sort_keys=True),flush=True)


if __name__=='__main__':
    assert len(sys.argv)==3 and sys.argv[1]=='--fixture'
    fixture(Path(sys.argv[2]))

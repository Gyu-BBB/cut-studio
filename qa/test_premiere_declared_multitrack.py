"""Closed synthetic v2 multitrack graph, explicit stack and source mapping only."""
import gzip,json,unittest
import test_premiere_declared_clock_plan as old_plan
import test_premiere_declared_clock_draft as old_draft
import premiere_declared_clock_plan as p
import premiere_declared_clock_draft as d


def fixture(version=38):
    # Move the independently authored second cut into a new upper track.
    # V1 [0,4) and [10,14); V2 [2,5), which overlaps V1 but not itself.
    raw=old_plan.fixture(version);u=old_plan.U(3);step=old_plan.STEP
    original=b'<TrackItem Index="0" ObjectRef="10"/><TrackItem Index="1" ObjectRef="11"/><TrackItem Index="2" ObjectRef="12"/>'
    lower=b'<TrackItem Index="0" ObjectRef="10"/><TrackItem Index="1" ObjectRef="12"/>'
    assert raw.count(original)==1
    upper=f'<VideoClipTrack ObjectUID="{u}"><ClipTrack><Track><Index>1</Index></Track><ClipItems><TrackItems><TrackItem Index="0" ObjectRef="11"/></TrackItems></ClipItems></ClipTrack></VideoClipTrack>'.encode()
    raw=raw.replace(original,lower).replace(b'</Tracks>',f'<Track Index="1" ObjectURef="{u}"/></Tracks>'.encode(),1)
    raw=raw.replace(b'</VideoClipTrack>',b'</VideoClipTrack>'+upper,1)
    raw=raw.replace(f'<Start>{7*step}</Start><End>{10*step}</End>'.encode(),f'<Start>{2*step}</Start><End>{5*step}</End>'.encode(),1)
    return raw

def independent(count,version):
    # Independently author each track/item/reference from scratch, rather
    # than transforming the earlier single-track fixture. Each track is
    # populated and overlaps another; exact tick offsets remain declared.
    u=old_plan.U;step=old_plan.STEP;origins=(old_plan.O1,old_plan.O2)
    raw=['<?xml version="1.0" encoding="UTF-8"?>','<PremiereData Version="3">','<Project ObjectRef="1"/>',
         f'<Project ObjectID="1" ClassID="62ad66dd-0dcd-42da-a660-6d8fbde94876" Version="{version}"/>',
         f'<Sequence ObjectUID="{u(100)}"><TrackGroups><TrackGroup Index="0"><Second ObjectRef="2"/></TrackGroup></TrackGroups></Sequence>',
         f'<VideoTrackGroup ObjectID="2"><TrackGroup><FrameRate>{step}</FrameRate><Tracks>'+''.join(f'<Track Index="{i}" ObjectURef="{u(101+i)}"/>' for i in range(count))+'</Tracks></TrackGroup></VideoTrackGroup>']
    expected=[]
    for i in range(count):
        oid=i%2+1;si=3+i;start=i;end=i+4;origin=origins[oid-1]
        raw.extend([f'<VideoClipTrack ObjectUID="{u(101+i)}"><ClipTrack><Track><Index>{i}</Index></Track><ClipItems><TrackItems><TrackItem Index="0" ObjectRef="{10+i}"/></TrackItems></ClipItems></ClipTrack></VideoClipTrack>',
            f'<VideoClipTrackItem ObjectID="{10+i}"><ClipTrackItem Version="8"><TrackItem Version="{4 if version==45 else 3}">'+('' if version==45 and i==0 else f'<Start>{start*step}</Start>')+f'<End>{end*step}</End></TrackItem><SubClip ObjectRef="{20+i}"/></ClipTrackItem></VideoClipTrackItem>',
            f'<SubClip ObjectID="{20+i}"><Clip ObjectRef="{30+i}"/><MasterClip ObjectURef="{u(200+oid)}"/></SubClip>',
            f'<VideoClip ObjectID="{30+i}"><Clip Version="18"><Source ObjectRef="{40+oid}"/><InPoint>{origin+si*step}</InPoint><OutPoint>{origin+(si+4)*step}</OutPoint></Clip><AdjustmentLayer>false</AdjustmentLayer></VideoClip>'])
        expected.append(dict(trackOrdinal=i+1,mediaObjectOrdinal=oid,startFrame=start,endFrameExclusive=end,declaredSourceInFrame=si,declaredSourceOutFrameExclusive=si+4))
    for oid in (1,2):
        raw.extend([f'<MasterClip ObjectUID="{u(200+oid)}"><IsAdjustmentLayer>false</IsAdjustmentLayer></MasterClip>',
                    f'<VideoMediaSource ObjectID="{40+oid}"><MediaSource><Media ObjectURef="{u(300+oid)}"/></MediaSource></VideoMediaSource>',
                    f'<Media ObjectUID="{u(300+oid)}"><FilePath>{old_plan.SECRET}</FilePath></Media>'])
    return ''.join(raw+['</PremiereData>']).encode(),expected


class MultiPlan(unittest.TestCase):
    def test_distinct_profile_overlap_and_source_ordinals(self):
        for version in (38,45):
            for raw in (fixture(version),gzip.compress(fixture(version))):
                rows=old_plan.declarations();request=old_plan.payload(raw,rows);request['profile']=p.MULTI_PROFILE
                result=p.preview_request(d.canonical(request),multitrack=True)
                self.assertEqual(result['trackCount'],2)
                self.assertEqual([(c['trackOrdinal'],c['mediaObjectOrdinal'],c['startFrame'],c['endFrameExclusive']) for c in result['cuts']],[(1,1,0,4),(1,1,10,14),(2,2,2,5)])
                with self.assertRaises(ValueError):p.preview_request(d.canonical(request))
                with self.assertRaises(ValueError):p.plan(raw,rows)
                self.assertNotIn(old_plan.SECRET,json.dumps(result))
    def test_independent_three_four_tracks_both_revisions_and_five_refusal(self):
        for version in (38,45):
            for count in (3,4):
                authored,expected=independent(count,version)
                for raw in (authored,gzip.compress(authored)):
                    result=p.plan(raw,old_plan.declarations(),multitrack=True)
                    self.assertEqual((result['trackCount'],result['cutCount'],result['cuts']),(count,count,expected))
                    with self.assertRaises(ValueError):p.plan(raw,old_plan.declarations())
            with self.assertRaises(ValueError):p.plan(independent(5,version)[0],old_plan.declarations(),multitrack=True)
        raw,_=independent(3,38)
        for bad in (raw.replace(b'</PremiereData>',b'<Metadata/></PremiereData>'),
                    raw.replace(b'<Track><Index>0',b'<Track><Muted>true</Muted><Index>0',1),
                    raw.replace(b'<Clip Version="18">',b'<Clip Version="18"><Motion/>',1),
                    raw.replace(b'<VideoTrackGroup',b'<AudioTrackGroup',1).replace(b'</VideoTrackGroup>',b'</AudioTrackGroup>',1)):
            self.assertNotEqual(raw,bad)
            with self.assertRaises(ValueError):p.plan(bad,old_plan.declarations(),multitrack=True)

    def test_same_track_overlap_duplicate_or_wrong_order_refused(self):
        raw=fixture();step=old_plan.STEP;u=old_plan.U(3).encode()
        bad=[raw.replace(b'<Track Index="1"',b'<Track Index="0"',1),raw.replace(b'<Index>1</Index>',b'<Index>2</Index>',1),
             raw.replace(b'ObjectRef="11"/></TrackItems>',b'ObjectRef="10"/></TrackItems>',1),
             raw.replace(f'<Start>{10*step}</Start><End>{14*step}</End>'.encode(),f'<Start>{3*step}</Start><End>{7*step}</End>'.encode(),1),
             raw.replace(b'<TrackItem Index="0" ObjectRef="11"/>',b'',1),raw.replace(b'<PlaybackSpeed>1',b'<PlaybackSpeed>2',1)]
        for variant in bad:
            self.assertNotEqual(variant,raw)
            with self.assertRaises(ValueError):p.plan(variant,old_plan.declarations(),multitrack=True)


class MultiDraft(unittest.TestCase):
    def test_explicit_selected_source_preview_and_confirm_multitrack(self):
        # Existing independent fixed-source synthetic registry/probe doubles;
        # never real media, subprocess, external source, SDK or project save.
        h=old_draft.NativeDraft();h.setUp()
        try:
            declared=old_plan.payload(fixture());declared['profile']=p.MULTI_PROFILE
            plan=p.preview_request(d.canonical(declared),multitrack=True)
            req=h.req|{'profile':d.MULTI_PROFILE,'declaredPlan':declared,'planDigest':plan['planDigest'],'trackOrder':'bottom-first'}
            desc={k:v for k,v in declared.items() if k!='sourceClocks'};desc['profile']=d.MULTI_PROFILE
            self.assertEqual(d.describe(d.canonical(desc),multitrack=True)['trackCount'],2)
            before={v.name:v.read_bytes() for v in h.root.iterdir()}
            def call(r,confirmed=False,validator=h.validate):return d.draft(d.canonical(r),h.root,'not-executed',validator,probe=h.probe,confirmed=confirmed,multitrack=True)
            preview=call(req);self.assertNotIn('project',preview);self.assertEqual(preview['trackOrder'],'bottom-first')
            confirmed=req|{'confirmationDigest':preview['confirmationDigest']}
            result=call(confirmed,True);project=result['project']
            self.assertEqual([t['id'] for t in project['tracks']],['v1','v2'])
            self.assertEqual([(c['trackId'],c['assetId'],c['start'],c['duration']) for c in project['clips']],[('v1','a',0,4/25),('v1','a',10/25,4/25),('v2','b',2/25,3/25)])
            self.assertEqual(before,{v.name:v.read_bytes() for v in h.root.iterdir()})
            for bad in (confirmed|{'trackOrder':'top-first'},confirmed|{'confirmationDigest':'0'*64},
                        confirmed|{'projectId':'prior'},confirmed|{'mapping':[{'mediaObjectOrdinal':1,'assetId':'a'},{'mediaObjectOrdinal':2,'assetId':'a'}]},
                        confirmed|{'mapping':[{'mediaObjectOrdinal':1,'assetId':'b'},{'mediaObjectOrdinal':2,'assetId':'a'}]}):
                with self.assertRaises(ValueError):call(bad,True)
            (h.root/'a.mov').write_bytes(b'fake-b')
            with self.assertRaises(ValueError):call(confirmed,True)
            (h.root/'a.mov').write_bytes(b'fake-a')
            self.assertEqual(before,{v.name:v.read_bytes() for v in h.root.iterdir()})
            def reverse(project,**kw):
                normalized=h.validate(project,**kw);normalized['tracks'].reverse();return normalized
            with self.assertRaises(ValueError):call(confirmed,True,reverse)
        finally:h.doCleanups()

    def test_mcp_staged_v1_store_refuses_multitrack_profile(self):
        from qa import test_mcp_premiere_declared_plan as old_mcp
        from mcp_read_store import ReadFault
        h=old_mcp.Scope();h.setUp()
        try:
            payload=old_plan.payload(independent(3,38)[0]);payload['profile']=p.MULTI_PROFILE
            with self.assertRaisesRegex(ReadFault,'PREMIERE_DECLARED_PLAN_UNSUPPORTED'):
                h.store(d.canonical(payload)).get_approved_premiere_declared_plan(old_mcp.TOKEN)
            self.assertEqual(h.store(old_mcp.encode()).get_approved_premiere_declared_plan(old_mcp.TOKEN)['profile'],p.PROFILE)
        finally:h.doCleanups()

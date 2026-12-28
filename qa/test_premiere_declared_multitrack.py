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
            for bad in (confirmed|{'trackOrder':'top-first'},confirmed|{'confirmationDigest':'0'*64}):
                with self.assertRaises(ValueError):call(bad,True)
            def reverse(project,**kw):
                normalized=h.validate(project,**kw);normalized['tracks'].reverse();return normalized
            with self.assertRaises(ValueError):call(confirmed,True,reverse)
        finally:h.doCleanups()

"""Independent synthetic minimal documented graph, no host/media/SDK."""
import base64,gzip,hashlib,json,unittest
from pathlib import Path
from unittest.mock import patch
import premiere_declared_clock_plan as p
import premiere_native_preflight as envelope

FPS=25
STEP=254016000000//FPS
U=lambda n:f'00000000-0000-4000-8000-{n:012x}'
SECRET='/private/never-open/SYNTHETIC_PRIVATE.mov'
O1=9876543*STEP
O2=1234567*STEP+17


def fixture(version=38):
    # Two anonymous media objects, three ordinary same-rate picture cuts.
    # Independent procedural construction from the documented minimal field
    # shape, never a claimed host-authored project.
    movements=[(0,4,2,6,1),(7,10,11,14,2),(10,14,5,9,1)]
    r=['<?xml version="1.0" encoding="UTF-8"?>','<PremiereData Version="3">',
       '<Project ObjectRef="1"/>',f'<Project ObjectID="1" ClassID="62ad66dd-0dcd-42da-a660-6d8fbde94876" Version="{version}"/>',
       f'<Sequence ObjectUID="{U(1)}"><Name>SYNTHETIC PRIVATE</Name><TrackGroups><TrackGroup Index="0"><Second ObjectRef="2"/></TrackGroup></TrackGroups></Sequence>',
       f'<VideoTrackGroup ObjectID="2"><TrackGroup><FrameRate>{STEP}</FrameRate><Tracks><Track Index="0" ObjectURef="{U(2)}"/></Tracks></TrackGroup></VideoTrackGroup>',
       f'<VideoClipTrack ObjectUID="{U(2)}"><ClipTrack><Track><Index>0</Index></Track><ClipItems><TrackItems>'+''.join(f'<TrackItem Index="{i}" ObjectRef="{10+i}"/>' for i in range(3))+'</TrackItems></ClipItems></ClipTrack></VideoClipTrack>']
    for i,(begin,end,srcin,srcout,oid) in enumerate(movements):
        origin=O1 if oid==1 else O2;start='' if version==45 and begin==0 else f'<Start>{begin*STEP}</Start>'
        r.extend([f'<VideoClipTrackItem ObjectID="{10+i}"><ClipTrackItem Version="8"><TrackItem Version="{4 if version==45 else 3}">{start}<End>{end*STEP}</End></TrackItem><SubClip ObjectRef="{20+i}"/></ClipTrackItem></VideoClipTrackItem>',
                  f'<SubClip ObjectID="{20+i}"><Clip ObjectRef="{30+i}"/><MasterClip ObjectURef="{U(10+oid)}"/><Name>PRIVATE NAME</Name></SubClip>',
                  f'<VideoClip ObjectID="{30+i}"><Clip Version="18"><Source ObjectRef="{40+oid}"/><InPoint>{origin+srcin*STEP}</InPoint><OutPoint>{origin+srcout*STEP}</OutPoint><PlaybackSpeed>1</PlaybackSpeed></Clip><AdjustmentLayer>false</AdjustmentLayer></VideoClip>'])
    for oid in (1,2):
        r.extend([f'<MasterClip ObjectUID="{U(10+oid)}"><IsAdjustmentLayer>false</IsAdjustmentLayer></MasterClip>',
                  f'<VideoMediaSource ObjectID="{40+oid}"><MediaSource><Media ObjectURef="{U(20+oid)}"/></MediaSource></VideoMediaSource>',
                  f'<Media ObjectUID="{U(20+oid)}"><FilePath>{SECRET}</FilePath></Media>'])
    return ''.join(r+['</PremiereData>']).encode()


def declarations():return [{'mediaObjectOrdinal':i,'originTicks':str(origin),'frameCount':48,'rateNumerator':FPS,'rateDenominator':1} for i,origin in ((1,O1),(2,O2))]


def payload(raw,rows=None):return {'profile':p.PROFILE,'projectBase64':base64.b64encode(raw).decode(),'projectSha256':hashlib.sha256(raw).hexdigest(),'sourceClocks':declarations() if rows is None else rows}


class ClockPlan(unittest.TestCase):
    def test_exact_nonzero_origins_gap_reuse_and_anonymous_plan(self):
        for version in (38,45):
            for raw in (fixture(version),gzip.compress(fixture(version))):
                result=p.plan(raw,declarations())
                self.assertEqual((result['projectRevision'],result['fps'],result['mediaObjectCount'],result['cutCount']),(version,FPS,2,3))
                self.assertEqual(result['cuts'],[{'mediaObjectOrdinal':oid,'startFrame':begin,'endFrameExclusive':end,'declaredSourceInFrame':si,'declaredSourceOutFrameExclusive':so} for begin,end,si,so,oid in ((0,4,2,6,1),(7,10,11,14,2),(10,14,5,9,1))])
                self.assertTrue(result['originAndCapacityOperatorDeclared'] and result['sourceOffsetArithmeticOnly'] and result['sourcePathsIgnored'])
                for key in ('sourceIdentityVerified','mediaOpened','effectsOrHostVerified','nativeImportSupported','projectModified'):self.assertIs(result[key],False)
                self.assertEqual(result,p.preview_request(json.dumps(payload(raw)).encode()))
                self.assertEqual(result,p.plan(raw,list(reversed(declarations()))))
                for private in (SECRET,'PRIVATE NAME','SYNTHETIC PRIVATE',U(1),U(2),U(21)):self.assertNotIn(private,json.dumps(result))
    def test_unknown_topology_and_effects_refused(self):
        raw=fixture()
        variants=(raw.replace(b'<Clip Version="18">',b'<Clip Version="18" Unknown="yes">',1),
                  raw.replace(b'<InPoint>',b'<Motion ObjectRef="1"/><InPoint>',1),
                  raw.replace(b'<PlaybackSpeed>1',b'<PlaybackSpeed>2',1),
                  raw.replace(b'<AdjustmentLayer>false',b'<AdjustmentLayer>true',1),
                  raw.replace(b'<FilePath>',b'<ExternalReference ObjectRef="1"/><FilePath>',1),
                  raw.replace(b'</PremiereData>',b'<Metadata/></PremiereData>'),
                  raw.replace(b'</PremiereData>',f'<MasterClip ObjectUID="{U(999)}"><IsAdjustmentLayer>false</IsAdjustmentLayer></MasterClip></PremiereData>'.encode()),
                  raw.replace(b'Version="38"',b'Version="40"',1),
                  raw.replace(b'<Track Index="0"',b'<Track Index="1"',1),
                  raw.replace(b'<Start>0</Start>',b'<Start>1</Start>',1),
                  raw.replace(b'<VideoTrackGroup',b'<AudioTrackGroup',1).replace(b'</VideoTrackGroup>',b'</AudioTrackGroup>',1))
        for variant in variants:
            with self.subTest(variant=sha(variant)),self.assertRaises(ValueError):p.plan(variant,declarations())
    def test_inconsistent_shared_master_source_refused(self):
        raw=fixture();self.assertEqual(p.plan(raw,declarations())['cutCount'],3)
        # Keep every master/source/Media definition reachable, but make the
        # first cut use the second media's MasterClip. This must not pass
        # merely because the closed graph still has no orphan definitions.
        ambiguous=raw.replace(f'<MasterClip ObjectURef="{U(11)}"/>'.encode(),f'<MasterClip ObjectURef="{U(12)}"/>'.encode(),1)
        with self.assertRaises(ValueError):p.plan(ambiguous,declarations())
        # Even the same Media via two distinct source definitions is outside
        # this strict minimal graph's consistent master binding.
        alternate=raw.replace(b'<Source ObjectRef="41"/>',b'<Source ObjectRef="49"/>',1).replace(b'</PremiereData>',f'<VideoMediaSource ObjectID="49"><MediaSource><Media ObjectURef="{U(21)}"/></MediaSource></VideoMediaSource></PremiereData>'.encode())
        with self.assertRaises(ValueError):p.plan(alternate,declarations())
    def test_declaration_strictness_and_digest_rebinding(self):
        raw=fixture();rows=declarations();first=p.plan(raw,rows)
        altered=[dict(rows[0],originTicks=str(O1+STEP)),rows[1]];second=p.plan(raw,altered)
        self.assertEqual(second['cuts'][0]['declaredSourceInFrame'],1);self.assertNotEqual(first['planDigest'],second['planDigest'])
        for changed in ([rows[0]],[rows[0],rows[0]], [dict(rows[0],originTicks=str(O1+1)),rows[1]], [dict(rows[0],originTicks=str(O1+3*STEP)),rows[1]], [dict(rows[0],frameCount=5),rows[1]], [dict(rows[0],rateNumerator=30),rows[1]], [dict(rows[0],mediaObjectOrdinal=True),rows[1]], [dict(rows[0],path=SECRET),rows[1]], [dict(rows[0],originTicks=O1),rows[1]]):
            with self.subTest(changed=changed),self.assertRaises(ValueError):p.plan(raw,changed)
        for changed in (payload(raw)|{'projectSha256':'0'*64},payload(raw)|{'projectBase64':'!!!!'},payload(raw)|{'path':SECRET}):
            with self.assertRaises(ValueError):p.preview_request(json.dumps(changed).encode())
        with self.assertRaises(ValueError):p.preview_request(b'{"profile":"x","profile":"y"}')
    def test_bounded_gzip_and_no_direct_import_route(self):
        raw=fixture()
        for bad in (gzip.compress(raw)+gzip.compress(raw),gzip.compress(raw)+b'x',raw.replace(b'<PremiereData',b'<!DOCTYPE X><PremiereData')):
            with self.assertRaises(ValueError):p.plan(bad,declarations())
        with patch.object(envelope,'MAX_XML',128):
            with self.assertRaises(ValueError):p.plan(gzip.compress(raw),declarations())
        server=(Path(__file__).resolve().parents[1]/'server.py').read_text();self.assertIn("'/api/exchange/premiere-declared-clock/preview'",server)
        route=server.split("if self.path=='/api/exchange/premiere-declared-clock/preview':",1)[1].split('            if self.path',1)[0]
        self.assertIn('preview_request(self.data(',route);self.assertNotIn('read_asset',route);self.assertNotIn('validate(',route);self.assertNotIn('write_json',route)

def sha(raw):return hashlib.sha256(raw).hexdigest()
if __name__=='__main__':unittest.main()

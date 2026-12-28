"""Independent cut/clock/mapping synthetic fixtures; no actual FFprobe/host."""
import base64,gzip,io,json,unittest,zipfile
import test_premiere_declared_clock_draft as old
import premiere_declared_export as e
import premiere_declared_clock_plan as planner
import premiere_declared_clock_draft as d

class DeclaredExport(unittest.TestCase):
    def setUp(self):
        self.h=old.NativeDraft();self.h.setUp();self.addCleanup(self.h.doCleanups)
        self.project=dict(version=1,id='private-project',name='PRIVATE LABEL',width=1280,height=720,fps=25,markers=[],exportRange={},
            tracks=[dict(id='private-lower',name='PRIVATE LOWER',type='visual'),dict(id='private-upper',type='visual')],
            assets=[dict(id=aid,name='PRIVATE SOURCE '+aid,type='video',hasAudio=False,duration=1.92,width=1280,height=720,url='/media/'+aid) for aid in ('a','b')],
            clips=[dict(id='private-1',trackId='private-lower',kind='video',assetId='a',start=0,duration=4/25,sourceIn=2/25),
                   dict(id='private-2',trackId='private-upper',kind='video',assetId='b',start=2/25,duration=3/25,sourceIn=11/25),
                   dict(id='private-3',trackId='private-lower',kind='video',assetId='a',start=10/25,duration=4/25,sourceIn=5/25)])
        self.req=dict(profile=e.PROFILE,project=self.project,mapping=[dict(mediaObjectOrdinal=i,assetId=aid,originTicks='0',frameCount=48) for i,aid in enumerate(('a','b'),1)],acknowledged=True,trackOrder='bottom-first')
    def call(self,q=None,confirmed=False):
        return e.export(d.canonical(self.req if q is None else q),self.h.root,'not-run',self.h.validate,confirmed=confirmed,probe=self.h.probe)
    def test_bundle_exact_parser_roundtrip_opaque_mapping(self):
        before={p.name:p.read_bytes() for p in self.h.root.iterdir()}
        preview=self.call();self.assertNotIn('archiveBase64',preview)
        q=self.req|{k:preview[k] for k in ('confirmationDigest','sourceConfirmationDigest')}
        result=self.call(q,True);raw=base64.b64decode(result['archiveBase64'],validate=True);self.assertEqual(d.sha(raw),result['archiveSha256'])
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            self.assertEqual(z.namelist(),['declared-picture.prproj','declared-source-clocks.json']);self.assertIsNone(z.testzip())
            xml=z.read('declared-picture.prproj');clocks=json.loads(z.read('declared-source-clocks.json'))
        self.assertEqual(clocks['projectSha256'],d.sha(xml));self.assertEqual(clocks['planProfile'],planner.MULTI_PROFILE)
        for private in ('PRIVATE','private-project','private-lower','private-upper','/media/','assetId','FilePath'):
            self.assertNotIn(private,gzip.decompress(xml).decode());self.assertNotIn(private,json.dumps(clocks))
        plan=planner.plan(xml,clocks['sourceClocks'],multitrack=True)
        self.assertEqual([(c['trackOrdinal'],c['mediaObjectOrdinal'],c['startFrame'],c['endFrameExclusive'],c['declaredSourceInFrame']) for c in plan['cuts']],[(1,1,0,4,2),(1,1,10,14,5),(2,2,2,5,11)])
        self.assertEqual(before,{p.name:p.read_bytes() for p in self.h.root.iterdir()});self.assertFalse(result['adobeHostVerified']);self.assertFalse(result['projectModified'])
    def test_refusal_effects_gaps_and_unrepresented_metadata(self):
        import copy
        for key,value in (('brightness',5),('transition',{}),('volume',.5),('sourceIn',.03),('effects',[])):
            p=copy.deepcopy(self.project);p['clips'][0][key]=value
            with self.assertRaises(ValueError):self.call(self.req|{'project':p})
        for key,value in (('markers',[{}]),('exportRange',{'in':0}),('projectNotes',[{}]),('clipGroups',[])):
            p=copy.deepcopy(self.project);p[key]=value
            with self.assertRaises(ValueError):self.call(self.req|{'project':p})
        for q in (self.req|{'trackOrder':'top-first'},self.req|{'acknowledged':False},self.req|{'mapping':[self.req['mapping'][0],self.req['mapping'][0]]}):
            with self.assertRaises(ValueError):self.call(q)
        self.assertFalse(self.h.probes)
    def test_stale_digests_mapping_source_and_single_profile(self):
        import copy
        preview=self.call();q=self.req|{k:preview[k] for k in ('confirmationDigest','sourceConfirmationDigest')}
        with self.assertRaises(ValueError):self.call(q|{'confirmationDigest':'0'*64},True)
        (self.h.root/'a.mov').write_bytes(b'fake-b')
        with self.assertRaises(ValueError):self.call(q,True)
        (self.h.root/'a.mov').write_bytes(b'fake-a');single=copy.deepcopy(self.project);single['tracks']=single['tracks'][:1];single['clips'][1]['trackId']='private-lower';single['clips'][1]['start']=7/25
        out=self.call(self.req|{'project':single});self.assertEqual(out['trackCount'],1)
        q=self.req|{'project':single}|{k:out[k] for k in ('confirmationDigest','sourceConfirmationDigest')}
        result=self.call(q,True)
        with zipfile.ZipFile(io.BytesIO(base64.b64decode(result['archiveBase64']))) as z:
            side=json.loads(z.read('declared-source-clocks.json'));self.assertEqual(side['planProfile'],planner.PROFILE);self.assertEqual(len(planner.plan(z.read('declared-picture.prproj'),side['sourceClocks'])['cuts']),3)

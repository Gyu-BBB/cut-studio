"""Pure synthetic registry + probe doubles; no real media/FFprobe/HTTP."""
import copy,json,os,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from test_premiere_declared_clock_plan import fixture,payload,declarations
import premiere_declared_clock_plan as planner
import premiere_declared_clock_draft as d

class NativeDraft(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name).resolve()
        self.sources={'a':b'fake-a','b':b'fake-b'}
        for aid,raw in self.sources.items():
            (self.root/(aid+'.mov')).write_bytes(raw)
            (self.root/(aid+'.json')).write_text(json.dumps(dict(id=aid,name='Selected '+aid,type='video',hasAudio=False,
                width=1280,height=720,duration=1.92,filename=aid+'.mov',url='/media/'+aid)))
        declared=payload(fixture())
        plan=planner.preview_request(d.canonical(declared))
        self.req={'profile':d.PROFILE,'declaredPlan':declared,'planDigest':plan['planDigest'],'width':1280,'height':720,
                  'mapping':[{'mediaObjectOrdinal':1,'assetId':'a'},{'mediaObjectOrdinal':2,'assetId':'b'}],'acknowledged':True}
        self.probes=[];self.validations=[]
    def probe(self,fd,unused,deadline,packets):
        self.assertGreater(deadline,0);os.lseek(fd,0,os.SEEK_SET)
        data=os.read(fd,32);self.assertIn(data,self.sources.values());self.probes.append((data,packets))
        if packets:return b''.join(f'{i*512},512\n'.encode() for i in range(48))
        return d.canonical({'streams':[dict(codec_type='video',codec_name='h264',nb_frames='48',time_base='1/12800',
            start_pts=0,duration_ts=48*512,avg_frame_rate='25/1',r_frame_rate='25/1',width=1280,height=720,
            sample_aspect_ratio='1:1',field_order='progressive')]})
    def validate(self,project,*,isolated_assets):
        self.validations.append(copy.deepcopy(project));self.assertEqual(set(isolated_assets),{'a','b'})
        self.assertTrue(all('filename' not in a[0] for a in isolated_assets.values()))
        return dict(project,id='synthetic-new',assets=[v[0] for v in isolated_assets.values()])
    def call(self,req=None,confirmed=False,probe=None,validate=None):
        return d.draft(d.canonical(req if req is not None else self.req),self.root,'not-executed',validate or self.validate,
                       confirmed=confirmed,probe=probe or self.probe)
    def test_preview_confirm_exact_relative_frames_and_gap(self):
        before={p.name:p.read_bytes() for p in self.root.iterdir()}
        preview=self.call();self.assertNotIn('project',preview);self.assertFalse(self.validations)
        self.assertFalse(preview['originalAdobeSourceIdentityVerified']);self.assertFalse(preview['projectSaved'])
        self.assertEqual([b['sourceSha256'] for b in preview['sources']],[d.sha(v) for v in self.sources.values()])
        confirm=self.call(self.req|{'confirmationDigest':preview['confirmationDigest']},True)
        p=confirm['project']
        self.assertEqual([(c['assetId'],c['start'],c['sourceIn'],c['duration']) for c in p['clips']],
                         [('a',0,2/25,4/25),('b',7/25,11/25,3/25),('a',10/25,5/25,4/25)])
        self.assertEqual(p['id'],'synthetic-new');self.assertEqual(before,{p.name:p.read_bytes() for p in self.root.iterdir()})
        self.assertEqual(len(self.probes),8);self.assertEqual(len(self.validations),1)
        self.assertNotIn('/private/never-open',json.dumps(confirm));self.assertNotIn('PRIVATE NAME',json.dumps(confirm))
    def test_stale_content_metadata_and_mapping(self):
        preview=self.call();confirm=self.req|{'confirmationDigest':preview['confirmationDigest']}
        (self.root/'a.mov').write_bytes(b'fake-b')
        with self.assertRaises(ValueError):self.call(confirm,True)
        (self.root/'a.mov').write_bytes(b'fake-a')
        meta=self.root/'a.json';original=meta.read_bytes();meta.write_text(json.dumps(json.loads(original)|{'name':'Changed'}))
        with self.assertRaises(ValueError):self.call(confirm,True)
        meta.write_bytes(original)
        with self.assertRaises(ValueError):self.call(confirm|{'mapping':[{'mediaObjectOrdinal':1,'assetId':'b'},{'mediaObjectOrdinal':2,'assetId':'a'}]},True)
        self.assertFalse(self.validations)
    def test_refusal_before_probe(self):
        for change in ({'acknowledged':False},{'planDigest':'f'*64},{'width':True},
                       {'mapping':[{'mediaObjectOrdinal':1,'assetId':'../a'},{'mediaObjectOrdinal':2,'assetId':'b'}]},
                       {'mapping':[{'mediaObjectOrdinal':1,'assetId':'a'},{'mediaObjectOrdinal':2,'assetId':'a'}]},
                       {'projectId':'overwrite'}):
            with self.subTest(change=change),self.assertRaises(ValueError):self.call(self.req|change)
        self.assertFalse(self.probes);self.assertFalse(self.validations)
        unsupported=fixture().replace(b'<PlaybackSpeed>1',b'<PlaybackSpeed>2',1)
        with self.assertRaises(ValueError):self.call(self.req|{'declaredPlan':payload(unsupported)})
        self.assertFalse(self.probes)
    def test_refusal_symlink_hardlink_and_probe_metadata(self):
        a=self.root/'a.mov';a.unlink();a.symlink_to(self.root/'b.mov')
        with self.assertRaises(ValueError):self.call()
        a.unlink();os.link(self.root/'b.mov',a)
        with self.assertRaises(ValueError):self.call()
        a.unlink();a.write_bytes(b'fake-a')
        def wrong(fd,ffprobe,deadline,packets):
            raw=self.probe(fd,ffprobe,deadline,packets)
            if packets:return raw
            obj=json.loads(raw);obj['streams'][0]['field_order']='tt';return d.canonical(obj)
        with self.assertRaises(ValueError):self.call(probe=wrong)
        def capped(fd,ffprobe,deadline,packets):
            raw=self.probe(fd,ffprobe,deadline,packets)
            return raw.splitlines()[0]+b'\n' if packets else raw
        with self.assertRaises(ValueError):self.call(probe=capped)
        self.assertFalse(self.validations)
    def test_mid_probe_mutation_and_validator_clamp_refused(self):
        def mutate(fd,ffprobe,deadline,packets):
            raw=self.probe(fd,ffprobe,deadline,packets)
            if not packets:(self.root/'a.mov').write_bytes(b'fake-b')
            return raw
        with self.assertRaises(ValueError):self.call(probe=mutate)
        (self.root/'a.mov').write_bytes(b'fake-a');preview=self.call()
        def clamp(project,**kw):
            result=self.validate(project,**kw);result['clips'][0]['duration']=1/25;return result
        with self.assertRaises(ValueError):self.call(self.req|{'confirmationDigest':preview['confirmationDigest']},True,validate=clamp)
    def test_read_only_description(self):
        raw=fixture();request=payload(raw);request.pop('sourceClocks');request['profile']=d.PROFILE
        result=d.describe(d.canonical(request))
        self.assertEqual((result['mediaObjectCount'],result['cutCount'],result['fps']),(2,3,25))
        self.assertFalse(result['mediaOpened']);self.assertNotIn('PRIVATE',json.dumps(result))
        self.assertEqual([s['mediaObjectOrdinal'] for s in result['sources']],[1,2])
        for change in ({'projectSha256':'0'*64},{'path':'/unsafe'},{'projectBase64':'!!!!'}):
            with self.assertRaises(ValueError):d.describe(d.canonical(request|change))
        self.assertFalse(self.probes)
    def test_route_separation(self):
        source=(Path(__file__).resolve().parents[1]/'server.py').read_text()
        branch=source.split("if self.path in ('/api/exchange/premiere-declared-clock/native-draft-preview'",1)[1].split('            if self.path',1)[0]
        self.assertIn('native_draft.draft',branch);self.assertNotIn('write_json',branch)
        with patch.object(d,'MAX_BYTES',2):
            with self.assertRaises(ValueError):self.call()

if __name__=='__main__':unittest.main()

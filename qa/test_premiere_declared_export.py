"""Independent cut/clock/mapping synthetic fixtures; no actual FFprobe/host."""
import base64,gzip,io,json,os,unittest,zipfile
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
        # Independently authored real registration-shaped snapshots. MP4
        # reverse capability and MOV compatibility preview are read-only facts;
        # both mandatory sourceTechnical and sourceColor are present.
        self.h.root.joinpath('a.mov').rename(self.h.root/'a.mp4')
        for a in self.project['assets']:
            aid=a['id'];a['name']='Selected '+aid
            a['sourceTechnical']={'container':'mp4' if aid=='a' else 'mov','videoCodec':'h264','videoProfile':'baseline','declaredRate':'25/1','clockStatus':'timescale_reported','audioTrackCount':0,'audioCodecs':[]}
            a['sourceColor']={'color_primaries':'bt709','color_transfer':'bt709','color_space':'bt709','color_range':'tv','pix_fmt':'yuv420p'}
            if aid=='a':a['reverseSource']={'fps':25,'frames':48}
            else:a.update(sourceMetadata={'cameraMake':'Synthetic camera'},previewUrl='/preview/b')
            meta=a|{'filename':aid+('.mp4' if aid=='a' else '.mov')}
            if aid=='b':meta['previewFilename']='b-preview.mp4';(self.h.root/'b-preview.mp4').write_bytes(b'inert preview fixture')
            (self.h.root/(aid+'.json')).write_text(json.dumps(meta))
        self.req=dict(profile=e.PROFILE,project=self.project,mapping=[dict(mediaObjectOrdinal=i,assetId=aid,originTicks='0',frameCount=48) for i,aid in enumerate(('a','b'),1)],acknowledged=True,trackOrder='bottom-first')
    def probe(self,fd,unused,deadline,packets):
        raw=self.h.probe(fd,unused,deadline,packets)
        if packets:return raw
        os.lseek(fd,0,os.SEEK_SET);is_mp4=os.read(fd,32)==b'fake-a'
        result=json.loads(raw);result['streams'][0].update(profile='Constrained Baseline',pix_fmt='yuv420p',color_primaries='bt709',color_transfer='bt709',color_space='bt709',color_range='tv',duration='1.920000',start_time='0.000000')
        result['format']={'format_name':'mov,mp4,m4a,3gp,3g2,mj2','tags':{'major_brand':'isom' if is_mp4 else 'qt  ',**({} if is_mp4 else {'make':'Synthetic camera'})}}
        return d.canonical(result)
    def call(self,q=None,confirmed=False):
        return e.export(d.canonical(self.req if q is None else q),self.h.root,'not-run',self.h.validate,confirmed=confirmed,probe=self.probe)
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
        (self.h.root/'a.mp4').write_bytes(b'fake-b')
        with self.assertRaises(ValueError):self.call(q,True)
        (self.h.root/'a.mp4').write_bytes(b'fake-a');single=copy.deepcopy(self.project);single['tracks']=single['tracks'][:1];single['clips'][1]['trackId']='private-lower';single['clips'][1]['start']=7/25
        out=self.call(self.req|{'project':single});self.assertEqual(out['trackCount'],1)
        q=self.req|{'project':single}|{k:out[k] for k in ('confirmationDigest','sourceConfirmationDigest')}
        result=self.call(q,True)
        with zipfile.ZipFile(io.BytesIO(base64.b64decode(result['archiveBase64']))) as z:
            side=json.loads(z.read('declared-source-clocks.json'));self.assertEqual(side['planProfile'],planner.PROFILE);self.assertEqual(len(planner.plan(z.read('declared-picture.prproj'),side['sourceClocks'])['cuts']),3)

    def test_registration_projection_and_forged_or_unsupported_descriptors(self):
        import copy
        p=copy.deepcopy(self.project)
        # Native declared import returns a core asset projection; omission of
        # read-only browser display facts is safe only after held registry/probe checks.
        for a in p['assets']:
            for k in e.REGISTRATION_FACTS:a.pop(k,None)
            a.pop('previewUrl',None)
        self.assertEqual(self.call(self.req|{'project':p})['trackCount'],2)
        for key,value in (('sourceTechnical',self.project['assets'][0]['sourceTechnical']|{'videoProfile':'main'}),
                          ('reverseSource',{'fps':25,'frames':47}),('sourceColor',self.project['assets'][0]['sourceColor']|{'color_range':'pc'}),
                          ('sourceMetadata',{'cameraMake':'forged'}),('proxyUrl','/proxy/a'),('colorConversion',{})):
            bad=copy.deepcopy(self.project);bad['assets'][0][key]=value
            with self.assertRaises(ValueError):self.call(self.req|{'project':bad})
        meta=self.h.root/'a.json';original=meta.read_bytes();reg=json.loads(original)
        # Even if omitted from browser projection, registry unsupported fields
        # or tampered facts are not silently stripped.
        for key,value in (('colorConversion',{}),('sourceTechnical',reg['sourceTechnical']|{'videoProfile':'main'}),('sourceMetadata',{'timecode':'01:00:00:00'})):
            meta.write_text(json.dumps(reg|{key:value}))
            with self.assertRaises(ValueError):self.call(self.req|{'project':p})
        meta.write_bytes(original)

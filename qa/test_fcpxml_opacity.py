"""Pure independent FCPXML wire/roundtrip; no media tool or host."""
import copy,unittest
from pathlib import Path
import xml.etree.ElementTree as ET
import server,fcpxml_opacity as f,fcpxml_import as old_reader,fcpxml_export as old_writer

FPS=25;ORIGIN=91357;ROWS=((0,4,2,0),(7,10,11,.375),(10,14,5,1))
def authored():
    # Independent literal standard adjustment nodes and rational time fields.
    return '''<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE fcpxml>
<fcpxml version="1.14"><resources>
<format id="r1" frameDuration="1/25s" width="1280" height="720"/>
<asset id="r2" name="a.mp4" start="0s" duration="2s" hasVideo="1" hasAudio="0" format="r1"><media-rep kind="original-media" src="file:///not-opened/a.mp4"/></asset>
</resources><library><event name="Cut Studio"><project name="Opacity cuts"><sequence format="r1" duration="14/25s" tcStart="91357/25s" tcFormat="NDF"><spine name="V1">
<asset-clip ref="r2" name="a.mp4" offset="91357/25s" start="2/25s" duration="4/25s" srcEnable="video"><adjust-blend amount="0" mode="0"/></asset-clip>
<gap name="Gap" offset="91361/25s" start="0s" duration="3/25s"/>
<asset-clip ref="r2" name="a.mp4" offset="91364/25s" start="11/25s" duration="3/25s" srcEnable="video"><adjust-blend amount="0.375" mode="0 (Normal)"/></asset-clip>
<asset-clip ref="r2" name="a.mp4" offset="91367/25s" start="5/25s" duration="4/25s" srcEnable="video"/>
</spine></sequence></project></event></library></fcpxml>'''
class Opacity(unittest.TestCase):
    def setUp(self):
        self.asset={'id':'a','type':'video','name':'a.mp4','duration':2.,'width':1280,'height':720,'hasAudio':False,'url':'/media/a'}
        self.path=Path('/not-opened/a.mp4');self.calls=[]
    def read(self,aid):
        self.assertEqual(aid,'a');self.calls.append(('read',aid));return self.asset,self.path
    def validate(self,p):return server.validate(p,isolated_assets={'a':(self.asset,self.path)})
    def probe(self,path):
        self.assertEqual(path,self.path);self.calls.append(('probe',path))
        return {'streams':[{'codec_type':'video','width':1280,'height':720,'r_frame_rate':'25/1','avg_frame_rate':'25/1','sample_aspect_ratio':'1:1','field_order':'progressive','time_base':'1/25000','duration_ts':50000,'duration':'2','start_time':'0'}],'format':{'start_time':'0'}}
    def load(self,xml=None):return f.import_project({'profile':f.PROFILE,'xml':xml or authored(),'assetIds':['a']},self.read,self.validate)
    def out(self,p):return f.export({'profile':f.PROFILE,'project':p},self.read,self.probe,self.validate)
    def assert_rows(self,p):
        self.assertEqual(p['aafTimecode'],{'fps':FPS,'startFrame':ORIGIN})
        self.assertEqual(p['tracks'][0]['name'],'V1')
        self.assertEqual([(round(c['start']*FPS),round((c['start']+c['duration'])*FPS),round(c['sourceIn']*FPS),c['opacity']) for c in p['clips']],list(ROWS))
        self.assertTrue(all(c['volume']==1 for c in p['clips']))
    def test_independent_input_exact_roundtrip(self):
        p=self.load();self.assert_rows(p['project']);self.assertFalse(p['projectSaved']);self.assertEqual(p['opacityCuts'],2)
        result=self.out(p['project']);self.assertEqual(result['opacityCuts'],2);self.assertEqual(result['omittedEffects'],0)
        root=ET.fromstring(result['xml'].split('<!DOCTYPE fcpxml>')[1]);seq=root.find('./library/event/project/sequence')
        self.assertEqual(seq.get('tcStart'),'91357/25s')
        nodes=seq.findall('./spine/asset-clip')
        self.assertEqual([[(n.tag,n.attrib) for n in c] for c in nodes],[[('adjust-blend',{'amount':'0','mode':'0'})],[('adjust-blend',{'amount':'0.375','mode':'0'})],[]])
        q=self.load(result['xml']);self.assert_rows(q['project']);self.assertNotEqual(q['project']['id'],p['project']['id'])
    def test_unknown_effect_audio_animation_and_geometry_refused(self):
        raw=authored()
        variants=[raw.replace('mode="0"','mode="4"',1),raw.replace('mode="0"','',1),raw.replace('amount="0"','amount="0.0009"',1),
                  raw.replace('amount="0"','amount="-0.1"',1),raw.replace('amount="0"','amount="1.1"',1),
                  raw.replace('<adjust-blend amount="0" mode="0"/>','<adjust-blend amount="0" mode="0"><param name="amount"/></adjust-blend>',1),
                  raw.replace('<adjust-blend amount="0" mode="0"/>','<adjust-blend amount="0" mode="0"/><adjust-blend amount="0" mode="0"/>',1),
                  raw.replace('hasAudio="0"','hasAudio="1"'),raw.replace('srcEnable="video"','srcEnable="all"',1),
                  raw.replace('height="720"','height="1080"'),raw.replace('file:///not-opened/a.mp4','https://example.invalid/a.mp4'),
                  raw.replace('duration="2s"','duration="3s"',1),raw.replace('<gap name="Gap"','<gap name="Different"'),
                  raw.replace('<spine name="V1">','<spine name="V1"><marker/>'),raw.replace('offset="91364/25s"','offset="91365/25s"'),
                  raw.replace('</resources>','<asset id="r3" name="a.mp4" start="0s" duration="2s" hasVideo="1" hasAudio="0" format="r1"><media-rep kind="original-media" src="file:///not-opened/a.mp4"/></asset></resources>').replace('ref="r2"','ref="r3"',1)]
        for bad in variants:
            with self.subTest(xml=bad[:40]),self.assertRaises(ValueError):self.load(bad)
    def test_native_unknown_or_clamped_fields_refused_before_probe(self):
        p=self.load()['project']
        for change in ({'opacity':.0009},{'opacity':True},{'opacity':-0.0},{'opacity':1.1},{'x':.6},{'blendMode':'multiply'},
                       {'transformKeys':{'opacity':[{'t':0,'v':1,'ease':'linear'}]}},{'unknown':True},{'volume':0},{'duration':.100001}):
            q=copy.deepcopy(p);q['clips'][0].update(change);self.calls=[]
            with self.subTest(change=change),self.assertRaises(ValueError):self.out(q)
            self.assertFalse(any(c[0]=='probe' for c in self.calls))
        q=copy.deepcopy(p);q['markers']=[{'id':'m','time':0,'name':'not kept'}]
        with self.assertRaises(ValueError):self.out(q)
    def test_old_paths_unmodified_and_new_silent_source_guard(self):
        p=self.load()['project']
        # Old exporter still reports constant opacity as omitted; old parser refuses it.
        old=old_writer.export_fcpxml(p,self.read,self.probe,preserve_ndf_origin=True)
        self.assertEqual(old['omittedEffects'],2);self.assertNotIn('adjust-blend',old['xml'])
        with self.assertRaises(ValueError):old_reader.import_fcpxml({'xml':authored(),'assetIds':['a'],'preserveNdfOrigin':True},self.read,self.validate)
        self.asset['hasAudio']=True
        with self.assertRaises(ValueError):self.load()
        with self.assertRaises(ValueError):self.out(p)

if __name__=='__main__':unittest.main()

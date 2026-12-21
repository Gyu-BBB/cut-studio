import copy, pathlib, sys, unittest, xml.etree.ElementTree as ET
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
import fcpxml_export as ex, fcpxml_import as im

A_BASE={'id':'a','type':'video','name':'영상 & 소스.mp4','duration':4.0,'width':1280,'height':720,'hasAudio':True}
B_BASE={'id':'b','type':'video','name':'B & alternate.mp4','duration':4.0,'width':1280,'height':720,'hasAudio':False}
MEDIA={'a':(A_BASE,pathlib.Path('/media store/a #1.mp4')),'b':(B_BASE,pathlib.Path('/media store/b #2.mp4'))}
P_BASE={'format':{'start_time':'0.000000'},'streams':[
    {'codec_type':'video','width':1280,'height':720,'r_frame_rate':'25/1','avg_frame_rate':'25/1',
     'field_order':'progressive','sample_aspect_ratio':'1:1','start_time':'0.000000','time_base':'1/12800',
     'duration_ts':51200,'color_primaries':'bt709','color_transfer':'bt709'}]}

def project():
    c=[{'id':'a1','kind':'video','assetId':'a','trackId':'v1','start':.12,'sourceIn':.28,'duration':.76},
       {'id':'b1','kind':'video','assetId':'b','trackId':'v1','start':1.32,'sourceIn':2.12,'duration':.44},
       {'id':'a2','kind':'video','assetId':'a','trackId':'v1','start':1.76,'sourceIn':.4,'duration':.52},
       {'id':'t1','kind':'text','trackId':'v2','start':0.,'duration':2.,'sourceIn':0.}]
    return {'name':'QA " & <한글>','width':1280,'height':720,'fps':25,'tracks':[
        {'id':'v1','type':'visual','muted':False},{'id':'v2','type':'visual','muted':False}], 'clips':c}

def export(p=None,inspect=lambda _:copy.deepcopy(P_BASE),read=MEDIA.__getitem__):
    return ex.export_fcpxml(p or project(),read,inspect)

class ExportFCPXMLTest(unittest.TestCase):
    def test_exact_roundtrip_and_xml_encoding(self):
        before=project()
        called=[]
        def probe(path):
            called.append(path);return copy.deepcopy(P_BASE)
        output=export(before,probe)
        self.assertEqual(len(called),2)
        self.assertEqual(output['version'],'1.14')
        self.assertIn('<!DOCTYPE fcpxml>',output['xml'])
        self.assertIn('file:///media%20store/a%20%231.mp4',output['xml'])
        self.assertIn('영상 &amp; 소스.mp4',output['xml'])
        root=ET.fromstring(output['xml'])
        seq=root.find('./library/event/project/sequence')
        self.assertEqual(seq.get('duration'),'57/25s')
        self.assertEqual(seq.get('tcStart'),'0s')
        self.assertEqual(root.find('./resources/format').get('frameDuration'),'1/25s')
        video=seq.findall('./spine/asset-clip')
        self.assertEqual([(c.get('offset'),c.get('start'),c.get('duration')) for c in video],
                         [('3/25s','7/25s','19/25s'),('33/25s','53/25s','11/25s'),('44/25s','2/5s','13/25s')])
        self.assertEqual([(c.get('offset'),c.get('duration')) for c in seq.findall('./spine/gap')],
                         [('0s','3/25s'),('22/25s','11/25s')])
        self.assertEqual(len(root.findall('./resources/asset')),2)
        self.assertTrue(all(n.get('srcEnable')=='video' for n in video))
        imported=im.import_fcpxml({'xml':output['xml'],'assetIds':['a','b']},MEDIA.__getitem__,lambda p:p)['project']
        self.assertEqual(imported['name'],before['name'])
        self.assertEqual([(c['start'],c['duration'],c['sourceIn'],c['assetId']) for c in imported['clips']],
                         [(c['start'],c['duration'],c['sourceIn'],c['assetId']) for c in before['clips'][:3]])
        self.assertTrue(all(not c['volume'] for c in imported['clips']))
        self.assertEqual(before,project())

    def test_framerate_profile_and_omissions(self):
        p=project()
        p['markers']=[{'time':1}];p['exportRange']={'in':.3,'out':1.2};p['clips'][0]['effects']=[{'type':'sharpen'}]
        p['clips'][1]['transition']={'kind':'dissolve'};p['clips'][2]['audioCrossfade']=.4
        data=export(p)
        keys=('cuts','omittedClips','omittedEffects','omittedMarkers','omittedAudioCuts','ignoredRange','omittedAudioEdits')
        self.assertEqual(tuple(data[k] for k in keys),(3,1,2,1,2,True,1))
        self.assertNotIn('sharpen',data['xml'])
        self.assertNotIn('transition',data['xml'])
        p['fps']=29.97
        with self.assertRaisesRegex(ValueError,'24/25/30/50/60'):
            export(p)

    def test_reject_multilane_and_overlap(self):
        p=project();p['clips'][0]['trackId']='v2'
        with self.assertRaisesRegex(ValueError,'트랙 하나'):
            export(p)
        p['tracks'][1]['muted']=True
        self.assertEqual(export(p)['cuts'],2)
        p=project();p['clips'][1]['start']=.84
        with self.assertRaisesRegex(ValueError,'겹쳐'):
            export(p)
        p=project();p['clips'][0]['start']=.13
        with self.assertRaisesRegex(ValueError,'반올림'):
            export(p)

    def test_media_name_collision_and_uri_policy(self):
        p=project();badread=lambda aid:(MEDIA[aid][0],MEDIA['a'][1])
        with self.assertRaisesRegex(ValueError,'같은 파일'):
            export(p,read=badread)
        with self.assertRaisesRegex(ValueError,'확인된 로컬'):
            export(p,read=lambda aid:(MEDIA[aid][0],pathlib.Path('relative.mp4')))

    def test_source_probe_errors(self):
        checks=[({'avg_frame_rate':'30000/1001'},'정수 프레임'),({'start_time':'3600.000000'},'타임스탬프'),
          ({'tags':{'timecode':'01:00:00:00'}},'내장 타임코드'),({'field_order':'tt'},'인터레이스'),
          ({'sample_aspect_ratio':'8:9'},'정사각'),({'duration_ts':512},'비디오 스트림보다'),
          ({'color_transfer':'smpte2084'},'HDR'),({'side_data_list':[{'rotation':180}]},'회전 메타데이터')]
        for fields,msg in checks:
            with self.subTest(fields=fields):
                probe=copy.deepcopy(P_BASE);probe['streams'][0].update(fields)
                with self.assertRaisesRegex(ValueError,msg):
                    export(inspect=lambda _:probe)

if __name__=='__main__':unittest.main()

import copy
from pathlib import Path
import unittest
from xml.etree import ElementTree as ET

from fcpxml_export import export_fcpxml
from fcpxml_import import import_fcpxml
from qa.test_fcpxml_export import B_BASE, P_BASE

WAV={'id':'wav','type':'audio','name':'Stereo.wav','duration':1.,'hasAudio':True,
     'aafPcmSource':{'samples':48000},'sourceMetadata':{'audio':[{'channels':2}]}}
MEDIA={'b':(B_BASE,Path('/registered-source/b.mp4')),'wav':(WAV,Path('/registered-source/wav.wav'))}
WAV_PROBE={'streams':[dict(codec_type='audio',codec_name='pcm_s16le',time_base='1/48000',sample_rate='48000',
                           channels=2,start_pts=0,duration_ts=48000)]}
def read_asset(aid):
    return MEDIA[aid]
def probe(path):
    return copy.deepcopy(WAV_PROBE if path.suffix=='.wav' else P_BASE)

def project():
    return {'name':'Video plus WAV','width':1280,'height':720,'fps':25,
            'tracks':[{'id':'v','type':'visual'},{'id':'a','type':'audio'}],
            'clips':[{'id':'v1','kind':'video','assetId':'b','trackId':'v','start':.08,'sourceIn':.48,'duration':.52,'volume':0},
                     {'id':'a1','kind':'audio','assetId':'wav','trackId':'a','start':.2,'sourceIn':.32,'duration':.24,'volume':1}]}

class ExportWAVFCPXMLTest(unittest.TestCase):
    def test_exact_serialization_and_reimport(self):
        out=export_fcpxml(project(),read_asset,probe,include_wav=True)
        self.assertEqual((out['version'],out['audioCuts'],out['omittedClips']),('1.10',1,0))
        root=ET.fromstring(out['xml'])
        clip=root.find('./library/event/project/sequence/spine/asset-clip/asset-clip')
        self.assertEqual([clip.get(k) for k in ('lane','offset','start','duration','srcEnable')],['-1','3/5s','8/25s','6/25s','audio'])
        imported=import_fcpxml({'xml':out['xml'],'assetIds':['wav','b']},read_asset,lambda p:p)
        times=lambda p:[(c['kind'],c['assetId'],c['start'],c['duration'],c['sourceIn']) for c in p['clips']]
        self.assertEqual(times(imported['project']),times(project()))

    def test_two_plain_anchors_under_same_picture_and_overlap_refusal(self):
        p=project()
        p['clips'].insert(1,dict(p['clips'][-1],id='a2',start=.56,duration=.04,sourceIn=.12))
        out=export_fcpxml(p,read_asset,probe,include_wav=True)
        self.assertEqual((out['audioCuts'],out['omittedClips']),(2,0))
        doc=ET.fromstring(out['xml'])
        group=doc.find('./library/event/project/sequence/spine/asset-clip')
        first,second=group.findall('asset-clip')
        self.assertEqual([second.get(k) for k in ('lane','offset','start','duration')],
                         ['-1','24/25s','3/25s','1/25s'])
        group.remove(first);group.append(first)
        reread=import_fcpxml({'xml':ET.tostring(doc,encoding='unicode'),'assetIds':['wav','b']},read_asset,lambda p:p)
        self.assertEqual([(c['start'],c['sourceIn'],c['duration']) for c in reread['project']['clips']],
                         [(.08,.48,.52),(.2,.32,.24),(.56,.12,.04)])
        second.set('offset','16/25s')
        with self.assertRaisesRegex(ValueError,'겹쳐요'):
            import_fcpxml({'xml':ET.tostring(doc,encoding='unicode'),'assetIds':['wav','b']},read_asset,lambda p:p)
        p['clips'][1]['start']=.24
        with self.assertRaises(ValueError):
            export_fcpxml(p,read_asset,probe,include_wav=True)
        p=project()
        p['clips']+= [dict(p['clips'][1],id='a2',start=.08,duration=.04),
                      dict(p['clips'][1],id='a3',start=.56,duration=.04)]
        with self.assertRaises(ValueError):
            export_fcpxml(p,read_asset,probe,include_wav=True)

    def test_wav_is_optional_and_strict(self):
        out=export_fcpxml(project(),read_asset,probe)
        self.assertEqual((out['version'],out['audioCuts'],out['omittedClips']),('1.14',0,1))
        self.assertNotIn('wav.wav',out['xml'])
        for mod in (
            {'start':.04}, {'start':.21}, {'duration':.6}, {'sourceIn':.8},
            {'volume':.75}, {'audioFadeIn':.08}, {'audioFX':{'compressor':{'enabled':True}}},
            {'audioDetached':True}, {'ratePercent':50},
        ):
            p=project();p['clips'][1].update(mod)
            with self.subTest(mod=mod),self.assertRaises(ValueError):
                export_fcpxml(p,read_asset,probe,include_wav=True)
        for mod in ({'muted':True},{'audioSolo':True},{'audioGainDb':3}):
            p=project();p['tracks'][1].update(mod)
            with self.subTest(mod=mod),self.assertRaises(ValueError):
                export_fcpxml(p,read_asset,probe,include_wav=True)
        p=project(); p['clips'].append(dict(p['clips'][1],id='a2'))
        with self.assertRaises(ValueError):
            export_fcpxml(p,read_asset,probe,include_wav=True)
        with self.assertRaises(ValueError):
            export_fcpxml(project(),read_asset,lambda f:copy.deepcopy(P_BASE),include_wav=True)


    def test_unmuted_embedded_audio_is_not_silently_exported(self):
        def media(aid):
            asset,f=read_asset(aid)
            return (asset|{'hasAudio':True},f) if aid=='b' else (asset,f)
        def inspect(f):
            data=probe(f)
            if f.suffix=='.mp4':data['streams'].append({'codec_type':'audio'})
            return data
        p=project();p['clips'][0]['volume']=1
        with self.assertRaisesRegex(ValueError,'내장 오디오'):
            export_fcpxml(p,media,inspect,include_wav=True)
        p['clips'][0]['volume']=0
        self.assertEqual(export_fcpxml(p,media,inspect,include_wav=True)['audioCuts'],1)

"""Independent fixed metadata-only fixture; no real path/probe or runtime."""
import copy
import json
from pathlib import Path
import unittest
from unittest.mock import Mock, patch
from xml.etree import ElementTree as ET

import exchange_preflight as qc
from server import validate, run_exchange_export
from fcpxml_import import import_fcpxml

FIXTURE=Path(__file__).with_name('fixtures')/'fcpxml-ndf-origin-proof.fcpxml'
DOC=FIXTURE.read_text()
VIDEO=Path('/fixture/Origin Picture.mp4')
AUDIO=Path('/fixture/Origin Sound.wav')
ASSETS={
 'v':({'id':'v','type':'video','name':VIDEO.name,'width':1280,'height':720,
       'duration':4,'hasAudio':False},VIDEO),
 'a':({'id':'a','type':'audio','name':AUDIO.name,'duration':1,'hasAudio':True,
       'aafPcmSource':{'samples':48000},'sourceMetadata':{'audio':[{'channels':2}]}},AUDIO)
}
PROBES={
 VIDEO:{'format':{'start_time':'0.000000'},'streams':[dict(codec_type='video',codec_name='h264',
   width=1280,height=720,r_frame_rate='25/1',avg_frame_rate='25/1',
   field_order='progressive',sample_aspect_ratio='1:1',start_time='0.000000',
   time_base='1/12800',duration_ts=51200,color_primaries='bt709',color_transfer='bt709')]},
 AUDIO:{'streams':[dict(codec_type='audio',codec_name='pcm_s16le',time_base='1/48000',
   sample_rate='48000',start_pts=0,channels=2,duration_ts=48000)]}
}
def validated(p):
    return validate(p,isolated_assets=ASSETS)

def imported(xml=DOC,preserve=True):
    return import_fcpxml({'xml':xml,'assetIds':['v','a'],'preserveNdfOrigin':preserve},
                         ASSETS.__getitem__,validated)['project']

class PreflightOrigin(unittest.TestCase):
    def test_exact_serializer_scope_and_privacy(self):
        p=imported();prior=copy.deepcopy(p)
        inspect=Mock(side_effect=lambda path,_:copy.deepcopy(PROBES[path]))
        # Native validator uses the fixture-only reader; do not access media.
        with patch('server.validate',side_effect=validated),patch('server.read_asset',side_effect=ASSETS.__getitem__),patch('server.inspect_fcpxml_asset',inspect):
            # validated() closes over the original imported validate, not the mock.
            for form in ('fcpxml','fcpxml-with-wav','fcpxml-origin','fcpxml-origin-with-wav'):
                draft=p if 'origin' in form else imported(preserve=False)
                out=run_exchange_export(form,draft)
                reply=qc.check({'format':form,'project':draft},run_exchange_export)
                seq=ET.fromstring(out['xml']).find('.//sequence')
                self.assertEqual(seq.get('tcStart'),'3600s' if 'origin' in form else '0s')
                self.assertEqual(reply['cuts'],2)
                self.assertEqual(reply.get('audioCuts'),1 if 'wav' in form else None)
                self.assertEqual('other-clips' in [w['code'] for w in reply['warnings']], 'wav' not in form)
                self.assertNotIn('xml',reply);self.assertNotIn('file:',json.dumps(reply))
                self.assertNotIn('Origin Picture',json.dumps(reply))
        self.assertEqual(p,prior)
        self.assertTrue(inspect.called)

    def test_fixed_independent_relative_geometry_and_reopened_native(self):
        p=imported();reopened=validated(json.loads(json.dumps(p)))
        self.assertEqual(reopened['aafTimecode'],{'fps':25,'startFrame':90000})
        self.assertEqual([(c['kind'],round(c['start']*25),round(c['sourceIn']*25),round(c['duration']*25))
                          for c in reopened['clips']], [('video',3,7,19),('video',33,53,17),('audio',6,8,6)])
        with patch('server.validate',side_effect=validated),patch('server.read_asset',side_effect=ASSETS.__getitem__),patch('server.inspect_fcpxml_asset',side_effect=lambda path,_:copy.deepcopy(PROBES[path])):
            out=run_exchange_export('fcpxml-origin-with-wav',reopened)
        seq=ET.fromstring(out['xml']).find('.//sequence')
        self.assertEqual((seq.get('tcStart'),seq.get('duration')),('3600s','2s'))
        spine=seq.find('spine')
        self.assertEqual([(c.tag,c.get('offset'),c.get('start'),c.get('duration')) for c in spine],
                         [('gap','3600s','0s','3/25s'),('asset-clip','90003/25s','7/25s','19/25s'),
                          ('gap','90022/25s','0s','11/25s'),('asset-clip','90033/25s','53/25s','17/25s')])
        wav=spine.find('asset-clip/asset-clip')
        self.assertEqual((wav.get('offset'),wav.get('start'),wav.get('duration')),('2/5s','8/25s','6/25s'))
        reimported=imported(out['xml'])
        self.assertEqual(reimported['aafTimecode'],reopened['aafTimecode'])
        fields=('kind','assetId','start','sourceIn','duration','volume')
        self.assertEqual([tuple(c[k] for k in fields) for c in reimported['clips']],
                         [tuple(c[k] for k in fields) for c in reopened['clips']])

    def test_refusals_use_selected_profile_and_do_not_mutate(self):
        p=imported();p['aafTimecode']={'fps':25,'startFrame':86400*25-1}
        before=copy.deepcopy(p)
        inspect=Mock(side_effect=lambda path,_:copy.deepcopy(PROBES[path]))
        with patch('server.validate',side_effect=validated),patch('server.read_asset',side_effect=ASSETS.__getitem__),patch('server.inspect_fcpxml_asset',inspect):
            for form in ('fcpxml-origin','fcpxml-origin-with-wav'):
                self.assertEqual(qc.check({'format':form,'project':p},run_exchange_export)['status'],'blocked')
            inspect.assert_not_called()
            self.assertEqual(qc.check({'format':'fcpxml','project':p},run_exchange_export)['status'],'blocked')
            self.assertNotEqual(qc.check({'format':'fcpxml','project':imported(preserve=False)},run_exchange_export)['status'],'blocked')
        self.assertEqual(before,p)
        p=imported();p['clips'][-1]['audioFadeIn']=.04
        before=copy.deepcopy(p)
        with patch('server.validate',side_effect=validated),patch('server.read_asset',side_effect=ASSETS.__getitem__),patch('server.inspect_fcpxml_asset',inspect):
            self.assertEqual(qc.check({'format':'fcpxml-origin-with-wav','project':p},run_exchange_export)['status'],'blocked')
            self.assertNotEqual(qc.check({'format':'fcpxml-origin','project':p},run_exchange_export)['status'],'blocked')
        self.assertEqual(before,p)

    def test_bad_registered_probe_refuses_wav_variant_only(self):
        p=imported();before=copy.deepcopy(p)
        def wrong(path,_):
            result=copy.deepcopy(PROBES[path])
            if path==AUDIO:result['streams'][0]['codec_name']='pcm_s24le'
            return result
        with patch('server.validate',side_effect=validated),patch('server.read_asset',side_effect=ASSETS.__getitem__),patch('server.inspect_fcpxml_asset',side_effect=wrong):
            refused=qc.check({'format':'fcpxml-origin-with-wav','project':p},run_exchange_export)
            self.assertEqual(refused['status'],'blocked')
            self.assertNotIn('audioCuts',refused)
            self.assertNotIn('xml',refused)
            self.assertNotEqual(qc.check({'format':'fcpxml-origin','project':p},run_exchange_export)['status'],'blocked')
        self.assertEqual(before,p)

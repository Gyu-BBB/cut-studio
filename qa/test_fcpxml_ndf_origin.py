"""Exact NDF composition origin preservation using synthetic metadata only."""
import copy
import json
import unittest
from pathlib import Path

from unittest.mock import Mock
from xml.etree import ElementTree as ET

import fcpxml_export as ex
import fcpxml_import as im
from qa.test_fcpxml_export import project,MEDIA,P_BASE
from qa.test_fcpxml import SOURCE,FILES


class OriginFcp(unittest.TestCase):
    def test_explicit_import_preserves_nonzero_origin_default_unchanged(self):
        data={'xml':SOURCE,'assetIds':['main','other']}
        default=im.import_fcpxml(data,FILES.__getitem__,lambda p:p)
        kept=im.import_fcpxml(dict(data,preserveNdfOrigin=True),FILES.__getitem__,lambda p:p)
        self.assertNotIn('aafTimecode',default['project'])
        self.assertEqual(kept['project']['aafTimecode'],{'fps':25,'startFrame':90000})
        fields=('assetId','start','duration','sourceIn','volume')
        self.assertEqual([tuple(c[k] for k in fields) for c in kept['project']['clips']],
                         [tuple(c[k] for k in fields) for c in default['project']['clips']])
        def loses(p):return {k:v for k,v in p.items() if k!='aafTimecode'}
        with self.assertRaises(ValueError):im.import_fcpxml(dict(data,preserveNdfOrigin=True),FILES.__getitem__,loses)
        with self.assertRaises(ValueError):im.import_fcpxml(dict(data,preserveNdfOrigin=1),FILES.__getitem__,lambda p:p)

    def test_origin_roundtrip_native_saved_marker_and_offsets(self):
        from server import validate
        p=project();p['aafTimecode']={'fps':25,'startFrame':90000}
        created=ex.export_fcpxml(p,MEDIA.__getitem__,lambda _:copy.deepcopy(P_BASE),preserve_ndf_origin=True)
        seq=ET.fromstring(created['xml']).find('.//sequence')
        self.assertEqual((seq.get('tcStart'),seq.get('duration')),('3600s','57/25s'))
        self.assertEqual([n.get('offset') for n in seq.findall('./spine/asset-clip')],['90003/25s','90033/25s','90044/25s'])
        self.assertEqual([n.get('offset') for n in seq.findall('./spine/gap')],['3600s','90022/25s'])
        imported=im.import_fcpxml(dict(xml=created['xml'],assetIds=['a','b'],preserveNdfOrigin=True),MEDIA.__getitem__,
                                 lambda q:validate(q,isolated_assets=MEDIA))['project']
        reopened=validate(json.loads(json.dumps(imported)),isolated_assets=MEDIA)
        self.assertEqual(reopened['aafTimecode'],p['aafTimecode'])
        self.assertEqual([(c['start'],c['sourceIn'],c['duration']) for c in reopened['clips']],
                         [(c['start'],c['sourceIn'],c['duration']) for c in p['clips'][:3]])
        again=ex.export_fcpxml(reopened,MEDIA.__getitem__,lambda _:copy.deepcopy(P_BASE),preserve_ndf_origin=True)
        seq2=ET.fromstring(again['xml']).find('.//sequence')
        self.assertEqual(seq2.get('tcStart'),seq.get('tcStart'))
        self.assertEqual([n.attrib for n in seq2.findall('./spine/gap')],[n.attrib for n in seq.findall('./spine/gap')])
        legacy=ex.export_fcpxml(p,MEDIA.__getitem__,lambda _:copy.deepcopy(P_BASE))
        self.assertEqual(ET.fromstring(legacy['xml']).find('.//sequence').get('tcStart'),'0s')

    def test_origin_with_connected_wav_keeps_anchor_in_source_clock(self):
        from qa.test_fcpxml_connected_wav import FIXTURE,FILES as WAV
        assets={k:(dict(v,**({'width':1280,'height':720} if k=='v' else {})),Path('/authorized')/v['name'])
                for k,v in WAV.items()}
        req={'xml':FIXTURE,'assetIds':['v','a'],'preserveNdfOrigin':True}
        parsed=im.import_fcpxml(req,assets.__getitem__,lambda p:p)['project']
        def probe(path):
            if path.suffix=='.wav':
                return {'streams':[{'codec_type':'audio','codec_name':'pcm_s16le','time_base':'1/48000','sample_rate':'48000',
                                     'start_pts':0,'channels':2,'duration_ts':48000}]}
            return copy.deepcopy(P_BASE)
        exported=ex.export_fcpxml(parsed,assets.__getitem__,probe,include_wav=True,preserve_ndf_origin=True)
        seq=ET.fromstring(exported['xml']).find('.//sequence')
        primary=seq.find('./spine/asset-clip');anchor=primary.find('asset-clip')
        self.assertEqual(seq.get('tcStart'),'3600s')
        self.assertEqual(primary.get('offset'),'90002/25s')
        # Anchor offset is parent source origin + relative anchor, not
        # composition timecode. Sequence-origin addition here would corrupt WAV timing.
        self.assertEqual(anchor.get('offset'),'3/5s')
        again=im.import_fcpxml(dict(req,xml=exported['xml']),assets.__getitem__,lambda p:p)['project']
        self.assertEqual(again['aafTimecode'],parsed['aafTimecode'])
        self.assertEqual([(c['kind'],c['start'],c['sourceIn'],c['duration']) for c in again['clips']],
                         [(c['kind'],c['start'],c['sourceIn'],c['duration']) for c in parsed['clips']])

    def test_invalid_nonzero_origin_refused_before_source_probe(self):
        reader=Mock(side_effect=MEDIA.__getitem__);probe=Mock(return_value=copy.deepcopy(P_BASE))
        for value in ({'fps':30,'startFrame':1},{'fps':25,'startFrame':True},
                      {'fps':25,'startFrame':86400*25-2},{'fps':25,'startFrame':-1}):
            p=project();p['aafTimecode']=value
            with self.assertRaises(ValueError):ex.export_fcpxml(p,reader,probe,preserve_ndf_origin=True)
        reader.assert_not_called();probe.assert_not_called()
        reader=Mock(side_effect=FILES.__getitem__)
        for xml in (SOURCE.replace('tcStart="3600s"','tcStart="-1s"'),
                    SOURCE.replace('tcStart="3600s"','tcStart="86399s"'),
                    SOURCE.replace('frameDuration="1/25s"','frameDuration="1/50s"')):
            with self.assertRaises(ValueError):im.import_fcpxml({'xml':xml,'assetIds':['main'],'preserveNdfOrigin':True},reader,lambda p:p)
        reader.assert_not_called()


if __name__=='__main__':unittest.main()

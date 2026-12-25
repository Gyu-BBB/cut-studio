"""Pure fixed-source contract tests; exact fixture names are never opened."""
import copy
from pathlib import Path
import unittest
from unittest.mock import patch

from qa import otio_origin_retained_contract as q
from qa import kdenlive_native_migration
from qa.test_kdenlive_native_migration import ROOT, witness


def metadata():
    refs={aid:({'id':aid,'name':name,'type':'video','duration':12/q.FPS,
                'width':q.W,'height':q.H,'hasAudio':False},q.ROOT/name)
          for aid,name in q.NAMES.items()}
    probes={path:{'streams':[{'codec_type':'video','codec_name':'h264','width':q.W,
                             'height':q.H,'avg_frame_rate':'30/1','r_frame_rate':'30/1',
                             'nb_frames':'12','sample_aspect_ratio':'1:1',
                             'field_order':'progressive','start_time':'0.000000'}]}
            for _,path in refs.values()}
    return refs,probes


class Contract(unittest.TestCase):
    def test_exact_source_contract_with_real_validator_mocked_metadata(self):
        from server import validate
        refs,probes=metadata()
        with patch('subprocess.Popen',side_effect=AssertionError('no subprocess')):
            evidence=q.verify(q.ROOT,q.PINS,refs,probes,
                              lambda p:validate(p,isolated_assets=refs))
        self.assertEqual(evidence,q.EXPECTED)
        self.assertFalse(evidence['sourceBytesVerifiedHere'])
        self.assertFalse(evidence['actualProbeRun'])
        self.assertFalse(evidence['hostVerified'])

    def test_wrong_source_root_and_receipt_pins_refused(self):
        refs,probes=metadata()
        def never(*_):raise AssertionError('invalid receipt reached validator')
        for root,pins in ((Path('/tmp')/q.ROOT.name,q.PINS),
                          (q.ROOT/'other',q.PINS),
                          (q.ROOT,('0'*64,*q.PINS[1:])),
                          (q.ROOT,(*q.PINS[:3],'0'*64)),
                          (q.ROOT,tuple(reversed(q.PINS)))):
            with self.subTest(root=root,pins=pins),self.assertRaises(ValueError):
                q.verify(root,pins,refs,probes,never)

    def test_unbound_source_name_and_metadata_refused(self):
        original_refs,original_probes=metadata()
        def never(*_):raise AssertionError('invalid source reached validator')
        for flaw in ('path','audio','clock','frames'):
            refs,probes=copy.deepcopy((original_refs,original_probes))
            asset,path=refs['red']
            if flaw=='path':refs['red']=(asset,q.ROOT/'other.mp4')
            if flaw=='audio':asset['hasAudio']=True
            if flaw=='clock':probes[path]['streams'][0]['avg_frame_rate']='25/1'
            if flaw=='frames':probes[path]['streams'][0]['nb_frames']='13'
            with self.subTest(flaw=flaw),self.assertRaises(ValueError):
                q.verify(q.ROOT,q.PINS,refs,probes,never)

    def test_fixed_zero_clock_native_bridge_cannot_drop_new_origin(self):
        refs,probe,validate=witness()
        _,project=kdenlive_native_migration.export_and_preview(ROOT,refs.__getitem__,probe,validate)
        project['aafTimecode']={'fps':30,'startFrame':90}
        with self.assertRaisesRegex(ValueError,'zero sequence origin'):
            kdenlive_native_migration.build_native(b'',ROOT,project)


if __name__=='__main__':unittest.main()

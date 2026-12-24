"""Typed AAF metadata loss-refusal; no original media, renderer or host."""
import hashlib
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import Mock

import aaf_export
import aaf_inspect
import aaf_relink


MUTATE = """
import sys
import aaf2

case=sys.argv[2]
with aaf2.open(sys.argv[1], 'rw') as f:
    comp=next(f.content.compositionmobs())
    picture,sound,tc=comp.slots
    cut=sound.segment.components[0]
    link=cut.mob.slots[0].segment
    if case=='default-fade':
        comp['DefaultFadeLength'].value=1920
        comp['DefFadeType'].value='FadeLinearAmp'
        comp['DefFadeEditUnit'].value='48000/1'
    elif case=='clip-fade-in':
        cut['FadeInLength'].value=1920
        cut['FadeInType'].value='FadeLinearAmp'
    elif case=='clip-fade-out':
        cut['FadeOutLength'].value=1920
        cut['FadeOutType'].value='FadeLinearPower'
    elif case=='master-fade':
        link['FadeInLength'].value=1920
        link['FadeInType'].value='FadeLinearAmp'
    elif case=='clip-channel':
        cut['ChannelIDs'].value=[2]
    elif case=='master-channel':
        link['MonoSourceSlotIDs'].value=[2]
    elif case=='duplicate-slot':
        tc.slot_id=picture.slot_id
    else:
        raise AssertionError(case)
"""


@unittest.skipUnless(os.environ.get('CUT_STUDIO_AAF_PYTHON'), 'isolated pinned pyaaf2 needed')
class AafLossRefusal(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.clean = aaf_export.export({'fps':25,'tracks':{
            'video':{'sourceTotal':25,'cuts':[[0,2,10]]},
            'audio':{'sourceTotal':48000,'cuts':[[0,1920,19200]]},
        }})

    def changed(self, root, case):
        p=Path(root)/'mutated.aaf'
        p.write_bytes(self.clean)
        subprocess.run([os.environ['CUT_STUDIO_AAF_PYTHON'],'-I','-B','-c',MUTATE,str(p),case],
                       cwd=root,env={'PATH':'/usr/bin:/bin','LC_ALL':'C'},check=True,timeout=5,capture_output=True)
        return p

    def test_plain_native_cuts_still_check_and_relink(self):
        report=aaf_relink.check(self.clean)
        self.assertEqual((report['fps'],report['length']),(25,10))
        assets={'v':{'type':'video','hasAudio':False,'rgbVideoSource':{'fps':25,'frames':25}},
                'a':{'type':'audio','aafPcmSource':{'samples':48000},'aafMonoSource':True}}
        doc=aaf_relink.relink(self.clean,'v','a','1280x720',report['revision'],
                              lambda aid:(assets[aid],None),lambda d:d)
        self.assertEqual([(c['kind'],c['start'],c['sourceIn'],c['duration']) for c in doc['clips']],
                         [('video',0,2/25,10/25),('audio',0,1920/48000,19200/48000)])

    def test_refuses_fade_routing_and_duplicate_slot_before_relink_selection(self):
        for case in ('default-fade','clip-fade-in','clip-fade-out','master-fade','clip-channel','master-channel','duplicate-slot'):
            with self.subTest(case=case),tempfile.TemporaryDirectory(prefix='cut-aaf-loss-') as root:
                path=self.changed(root,case)
                data=path.read_bytes()
                read_asset,validate=Mock(),Mock()
                with self.assertRaisesRegex(aaf_inspect.InspectorError,'offline'):
                    aaf_relink.check(data)
                with self.assertRaisesRegex(aaf_inspect.InspectorError,'offline'):
                    aaf_relink.relink(data,'v','a','1280x720',hashlib.sha256(data).hexdigest(),read_asset,validate)
                read_asset.assert_not_called()
                validate.assert_not_called()
                self.assertEqual(path.read_bytes(),data)


if __name__=='__main__':
    unittest.main()

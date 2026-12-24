"""Data-only checks for explicit refusal of unrepresentable OTIO track state."""
import copy
from pathlib import Path
import unittest
from unittest.mock import Mock
import otio_export


class OtioTrackLoss(unittest.TestCase):
    def fixture(self):
        a=dict(id='video',type='video',hasAudio=False,name='fixture.mp4')
        p=dict(width=1280,height=720,fps=30,name='fixture',
               tracks=[dict(id='v',type='visual',locked=False,syncRipple=False)],
               clips=[dict(id='c',trackId='v',kind='video',assetId='video',start=0,duration=1,sourceIn=0)])
        read=Mock(return_value=(a,Path('/__cut_studio_fixture_only__/fixture.mp4')))
        probe=Mock(return_value={'streams':[{'codec_type':'video','codec_name':'h264','width':1280,
                     'height':720,'r_frame_rate':'30/1','avg_frame_rate':'30/1','nb_frames':'30'}]})
        return p,read,probe

    def test_supported_neutral_track_unchanged(self):
        p,read,probe=self.fixture()
        self.assertEqual(otio_export.export_otio(p,read,probe)['cuts'],1)
        read.assert_called_once();probe.assert_called_once()

    def test_unrepresentable_editing_state_rejected_before_media_access(self):
        original,read,probe=self.fixture()
        for key,value in [('locked',True),('syncRipple',True),('psdRaster',{})]:
            with self.subTest(key=key):
                p=copy.deepcopy(original);p['tracks'][0][key]=value
                before=copy.deepcopy(p)
                with self.assertRaisesRegex(ValueError,otio_export.FX):
                    otio_export.export_otio(p,read,probe)
                self.assertEqual(p,before)
        read.assert_not_called();probe.assert_not_called()

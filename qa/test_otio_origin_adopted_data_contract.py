"""Pure synthetic evidence tests; never open either actual fixture root."""
import copy
import json
import unittest
from unittest.mock import patch
from qa import fcpxml_origin_adopted_data_contract as adopted
from qa import otio_origin_adopted_data_contract as otio
from qa import test_fcpxml_origin_adopted_data_contract as sample


class AdoptedOtioContract(unittest.TestCase):
    def setUp(self):
        # Existing synthetic sentinel bytes and raw probe/PCM fixture, not
        # the actual source files or actual hashes; test only with mock pins.
        self.sample=sample.AdoptedContract();self.sample.setUp()

    def invoke(self):
        s=self.sample
        return otio.roundtrip(s.receipt,s.sources,s.probes,s.xml)

    def test_fixed_actual_pins_reject_synthetic_objects(self):
        with self.assertRaises(ValueError):self.invoke()

    def test_roundtrip_data_only(self):
        s=self.sample;before=copy.deepcopy((s.sources,s.probes))
        with patch.multiple(adopted,**s.pins):proof=self.invoke()
        self.assertEqual((proof['ndfStartFrame'],proof['pictureCuts'],proof['gaps'],proof['relativeFrames']),(91357,3,3,30))
        self.assertEqual(proof['zeroOriginProfilesExact'],3)
        self.assertEqual(proof['invalidInputClockRefusalsBeforeMediaOrValidation'],4)
        self.assertEqual(proof['unrepresentedBindingRefusalsBeforeMedia'],3)
        self.assertTrue(proof['nativeDataExportReimportExact'])
        for k in ('liveProbeVerified','actualRegistrationVerified','diskSaveReopenVerified','nativeHttpVerified',
                  'browserVerified','rendererVerified','sdkVerified','mcpVerified','externalHostVerified','osContainmentVerified'):
            self.assertIs(proof[k],False)
        self.assertNotIn(str(otio.ROOT),json.dumps(proof));self.assertEqual((s.sources,s.probes),before)

    def test_changed_probe_or_source_refused(self):
        s=self.sample
        with patch.multiple(adopted,**s.pins):
            with self.assertRaises(ValueError):otio.roundtrip(s.receipt,s.sources,s.probes|{'Origin Picture.mp4':b'{}'},s.xml)
            with self.assertRaises(ValueError):otio.roundtrip(s.receipt,s.sources|{'Origin Sound.wav':b'x'},s.probes,s.xml)

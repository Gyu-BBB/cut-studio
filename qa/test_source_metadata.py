import unittest

from source_metadata import from_probe


class SourceMetadataTest(unittest.TestCase):
    def test_priority_and_bounded_public_labels(self):
        primary = {'tags': {'timecode': '01:03:05;09', 'reel_name': 'r\u202e\n1'}}
        probe = {'format': {'tags': {'timecode': '08:10:12:19', 'make': 'x' * 200,
                                     'com.apple.quicktime.location.ISO6709': 'private'}},
                 'streams': [{'codec_type': 'audio', 'index': 4, 'channels': 1, 'codec_name': 'pcm_s16le'},
                             {'codec_type': 'audio', 'index': 5, 'channels': 2, 'channel_layout': 'stereo'},
                             {'codec_type': 'audio', 'index': 6, 'channels': '2'}]}
        self.assertEqual(from_probe(probe, primary, '.mov'), {
            'timecode': '01:03:05;09', 'reel': 'r1', 'cameraMake': 'x' * 120,
            'audio': [{'index': 4, 'channels': 1, 'layout': '', 'codec': 'pcm_s16le'},
                      {'index': 5, 'channels': 2, 'layout': 'stereo', 'codec': ''}]})

    def test_fallback_is_only_explicit_timecode_track(self):
        d = {'streams': [
            {'codec_type': 'data', 'tags': {'timecode': '10:00:00:01'}},
            {'codec_type': 'data', 'codec_tag_string': 'tmcd', 'tags': {'timecode': '20:00:00:02'}},
        ]}
        self.assertEqual(from_probe(d, {'tags': {'timecode': 'nonsense'}}, '.mov'), {'timecode': '20:00:00:02'})
        self.assertEqual(from_probe({'streams': d['streams'][:1]}, {}, '.mov'), {})
        self.assertEqual(from_probe({}, {}, '.mov'), {})

    def test_mxf_material_package_does_not_claim_reel(self):
        d = {'format': {'tags': {'material_package_name': 'PKG', 'company_name': 'FFmpeg'}}}
        self.assertEqual(from_probe(d, {}, '.mxf'), {'materialPackage': 'PKG'})
        self.assertEqual(from_probe(d, {}, '.mov'), {})


if __name__ == '__main__':
    unittest.main()

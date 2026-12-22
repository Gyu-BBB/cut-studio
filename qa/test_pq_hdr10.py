import unittest

import pq_hdr10 as hdr


class StaticHDR10(unittest.TestCase):
    def setUp(self):
        coords=hdr.RGBW['P3-D65']
        self.display={'side_data_type':hdr.MASTERING,**dict(zip(hdr.FIELDS[:8],[f'{n}/50000' for n in coords])),
                      'min_luminance':'50/10000','max_luminance':'10000000/10000'}
        self.light={'side_data_type':hdr.LIGHT,'max_content':1000,'max_average':400}
        self.stream={'codec_name':'hevc','codec_tag_string':'hvc1','profile':'Main 10'}
        self.frame={'interlaced_frame':0,'side_data_list':[self.display,self.light]}

    def test_known_and_plain(self):
        self.assertIsNone(hdr.verify(self.stream,[{}]))
        self.assertEqual(hdr.verify(self.stream,[self.frame]*2),{'primaries':'P3-D65','minimumNits':.005,
            'peakNits':1000,'maxContentNits':1000,'maxAverageNits':400})

    def test_conflict_and_extra_not_treated_as_static_reference(self):
        changes=[
            {},
            self.frame|{'side_data_list':[self.display]},
            self.frame|{'interlaced_frame':1},
            self.frame|{'side_data_list':[self.display,self.light,{'side_data_type':'HDR Dynamic Metadata SMPTE2094-40 (HDR10+)'}]},
            self.frame|{'side_data_list':[self.display,self.light,{'side_data_type':'Dolby Vision Metadata'}]},
            self.frame|{'side_data_list':[self.display,self.light|{'max_average':401}]},
            self.frame|{'side_data_list':[self.display,self.light|{'max_average':1001}]},
        ]
        for candidate in changes:
            with self.subTest(candidate=candidate),self.assertRaisesRegex(ValueError,'정적 HEVC'):
                hdr.verify(self.stream,[self.frame,candidate])
        with self.assertRaisesRegex(ValueError,'정적 HEVC'):
            hdr.verify(self.stream|{'side_data_list':[self.light|{'max_content':900}]},[self.frame])

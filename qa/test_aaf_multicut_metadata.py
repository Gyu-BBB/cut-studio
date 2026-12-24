"""Bounded AAF typed document regression, no asset files or rendering."""
import os
import unittest

import aaf_export
import aaf_inspect
import aaf_relink


@unittest.skipUnless(os.environ.get('CUT_STUDIO_AAF_PYTHON'), 'isolated pinned pyaaf2 needed')
class MulticutTiming(unittest.TestCase):
    def test_exact_three_integer_project_clocks(self):
        for fps in (24, 25, 30):
            with self.subTest(fps=fps):
                step=48000//fps
                plan={'fps':fps,'tracks':{
                    'video':{'sourceTotal':120,'cuts':[[1,12,3],[8,20,4]]},
                    'audio':{'sourceTotal':240000,'cuts':[[3*step,2*step,3*step],[6*step,12*step,8*step]]},
                }}
                data=aaf_export.export(plan)
                report=aaf_relink.check(data)
                self.assertEqual((report['fps'],report['length']),(fps,14))
                for kind,clock in [('video',fps),('audio',48000)]:
                    got=report['tracks'][kind]
                    self.assertEqual(got['editRate'],[clock,1])
                    self.assertEqual(got['sourceTotal'],plan['tracks'][kind]['sourceTotal'])
                    self.assertEqual([[c['offset'],c['sourceStart'],c['length']] for c in got['cuts']],
                                     plan['tracks'][kind]['cuts'])

    def test_standard_five_edit_track_not_silently_truncated(self):
        data=aaf_export.export({'fps':25,'tracks':{
            'video':{'sourceTotal':120,'cuts':[[0,0,1],[1,3,1],[2,7,1],[3,10,1],[4,12,1]]},
            'audio':{'sourceTotal':240000,'cuts':[[0,0,1920]]},
        }})
        with self.assertRaisesRegex(aaf_inspect.InspectorError,'offline'):
            aaf_relink.check(data)


if __name__=='__main__':
    unittest.main()

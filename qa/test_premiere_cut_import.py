import json
import unittest
from premiere_cut_import import EXCLUSIONS, FORMAT, SCHEMA, TICKS, parse


class PremierePictureCuts(unittest.TestCase):
    def doc(self):
        t = TICKS // 60
        return dict(schema=SCHEMA,ticksPerSecond=TICKS,ticksPerFrame=t,width=1280,height=720,
                    exclusions=EXCLUSIONS,sources=[dict(id='src1',name='예제.mov')],
                    cuts=[dict(sourceId='src1',start=3*t,end=4*t,sourceIn=0,sourceOut=t)])

    def test_exact_frames_at_sixty(self):
        self.assertEqual(parse(json.dumps(self.doc()))[-1],[('src1',3,4,0,1)])

    def test_duplicate_floating_bool_and_unknown_keys(self):
        doc = self.doc()
        raw = json.dumps(doc)
        bad = [raw.replace('"width": 1280','"width": 1280, "width": 1280'),
               raw.replace('"width": 1280','"width": 1280.0'),
               raw.replace('"sourceIn": 0','"sourceIn": false'),
               raw.replace('"sourceIn": 0','"sourceIn": 1'),
               json.dumps({**doc,'path':'not a file feature'}),
               raw.replace('\\uc608','\\ud800')]
        for item in bad:
            with self.subTest(item=item), self.assertRaisesRegex(ValueError,FORMAT[:12]):
                parse(item)


if __name__ == '__main__':
    unittest.main()

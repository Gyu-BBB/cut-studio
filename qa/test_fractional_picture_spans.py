import random
import unittest

from fractional_project import picture_spans


class FractionalPictureSpans(unittest.TestCase):
    def test_opaque_priority_expansion_matches_independent_per_frame_oracle(self):
        rng=random.Random(19101)
        for case in range(150):
            cuts=[{'assetId':rng.choice('AB'),'sourceInFrame':rng.randrange(8),
                   'lengthFrames':rng.randrange(1,8),'gapBeforeFrames':rng.randrange(4)} for _ in range(4)]
            tail=rng.randrange(4)
            expected=[]
            for row in cuts:
                expected.extend([None]*row['gapBeforeFrames'])
                expected.extend((row['assetId'],row['sourceInFrame']+n) for n in range(row['lengthFrames']))
            expected.extend([None]*tail)
            upper=[]
            slots=sorted(rng.sample(range(len(expected)+1),8))
            for a,b in zip(slots[::2],slots[1::2]):
                key=rng.choice('ABC')
                source=rng.randrange(8)
                upper.append({'assetId':key,'sourceInFrame':source,'timelineFrame':a,'lengthFrames':b-a})
                for i in range(a,b):expected[i]=(key,source+i-a)
            rng.shuffle(upper)
            rendered=[]
            for aid,start,length in picture_spans({'cuts':cuts,'tailGapFrames':tail,'upperCuts':upper}):
                rendered.extend((aid,start+i) if aid is not None else None for i in range(length))
            self.assertEqual(rendered,expected,case)

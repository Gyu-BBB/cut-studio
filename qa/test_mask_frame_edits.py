import unittest

from mask_frame_edits import expressions, normalize_frames


class FrameMaskEdits(unittest.TestCase):
    def test_validate_and_coalesce(self):
        raw=[{'frame':2,'x':.8,'y':.7},{'frame':1,'x':.8,'y':.7},{'frame':3,'x':float('nan'),'y':.7},
             {'frame':4,'x':.8,'y':.7},{'frame':True,'x':.1,'y':.2}]
        out=normalize_frames(raw,4)
        self.assertEqual([row['frame'] for row in out],[1,2])
        self.assertEqual(expressions([],0,24,'origx','origy'),('origx','origy'))
        x,y=expressions(out,.125,24,'origx','origy')
        self.assertEqual(x,'if(between(floor((T-0.125000)*24+0.0001),1,2),0.80000000,origx)')
        self.assertTrue(y.endswith(',0.70000000,origy)'))

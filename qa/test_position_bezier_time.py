import math
import unittest
from motion import TIME1, TIME2, _ease, normalize_motion


class PositionTimeHandles(unittest.TestCase):
    def test_legacy_shape_keeps_same_fields_and_time(self):
        source={'t':0,'x':.2,'y':.7,'ease':'bezier','bezier1':.2,'bezier2':.8}
        self.assertEqual(normalize_motion([source])[0],source)
        self.assertEqual(normalize_motion([{**source,'bezierTime1':TIME1,'bezierTime2':TIME2}])[0],source)

    def test_only_bounded_monotone_numbers_reach_the_renderer(self):
        source={'t':0,'x':.2,'y':.7,'ease':'bezier','bezier1':.2,'bezier2':.8}
        self.assertEqual(normalize_motion([{**source,'bezierTime1':True,'bezierTime2':"st(0,1)"}])[0],source)
        clamped=normalize_motion([{**source,'bezierTime1':2,'bezierTime2':-1}])[0]
        self.assertEqual((clamped['bezierTime1'],clamped['bezierTime2']),(1,1))
        self.assertNotIn('bezierTime1',normalize_motion([{**source,'ease':'linear','bezierTime1':.2}])[0])

    def test_time_curves_match_analytic_inverse(self):
        for t in [.001,.25,.5,.75,.999]:
            for left,right,u in [(0,0,math.cbrt(t)),(1,1,1-math.cbrt(1-t))]:
                value=3*.2*u*(1-u)**2+3*.8*u*u*(1-u)+u**3
                self.assertAlmostEqual(_ease('bezier',t,.2,.8,left,right),value,places=8)

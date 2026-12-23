"""Geometry-only upper bound for existing geometric real-camera QA annotations.

No tracker, media decode, labels inferred from images or user data. This checks
whether perfect localization alone could pass the fixed IoU criterion.
"""
import json
import math
from pathlib import Path
import unittest

FIXTURES=Path(__file__).parent/'fixtures'


def translation_bound(w,h,a,b):
    intersection=min(w,a)*min(h,b)
    return intersection/(w*h+a*b-intersection)


def similarity_aabb_upper_bound(w,h,a,b,min_scale=.65,max_scale=1.65):
    # A uniform rotation/scale rectangle AABB cannot have aspect ratio outside
    # the interval between w/h and h/w. If target is more elongated, best
    # aligned IoU at any zoom and center is obtained at equal areas.
    r=max(w/h,h/w);target=max(a/b,b/a)
    ratio_bound=1/(2*math.sqrt(max(1,target/r))-1)
    # AABB area never falls below the rotated rectangle's own area.
    area_min=w*h*min_scale**2
    # AABB area is maximized at 45°, conceding arbitrary allowable rotation.
    area_max=(w+h)**2/2*max_scale**2
    return min(1,ratio_bound,a*b/area_min,area_max/(a*b))


def examine(name):
    file='msk05-real-camera.json' if name=='duck' else f'msk05-camera-{name}.json'
    fixture=json.loads((FIXTURES/file).read_text())
    x,y,z,v=fixture.get('trackerSeed',fixture['annotations'][0][1:])
    w=max(.05*fixture['clip']['width'],z-x);h=max(.05*fixture['clip']['height'],v-y)
    rows=[]
    for frame,*box in fixture['annotations']:
        if box[0] is None:continue
        x,y,z,v=box;a,b=z-x,v-y
        rows.append((frame,translation_bound(w,h,a,b),similarity_aabb_upper_bound(w,h,a,b)))
    return rows


class MaskRepresentabilityQA(unittest.TestCase):
    def test_small_ball_is_impossible_even_with_perfect_center(self):
        rows=examine('ball')
        self.assertEqual([f for f,t,s in rows if t<.65],list(range(0,91,9)))
        self.assertEqual([f for f,t,s in rows if s<.65],list(range(27,91,9)))
        self.assertAlmostEqual(rows[0][1],.49)
        self.assertAlmostEqual(rows[8][2],49/169)

    def test_pendula_articulation_exceeds_similarity_shape_family(self):
        rows=examine('pendula')
        self.assertEqual([f for f,t,s in rows if s<.65],[24,36,48,72,84,108])
        self.assertLess(rows[7][2],.54)

    def test_frozen_all_ten_annotation_geometry_counts(self):
        expected={'duck':(10,0,0),'ball':(11,11,8),'dive':(6,1,0),'pivot':(11,0,0),
                  'caterpillar':(11,11,5),'snail':(9,1,0),'rabbit':(11,0,0),
                  'butterfly':(11,1,0),'pendula':(11,6,6),'squirrels':(11,1,0)}
        for name,counts in expected.items():
            rows=examine(name)
            actual=(len(rows),sum(t<.65 for _,t,s in rows),sum(s<.65 for _,t,s in rows))
            self.assertEqual(actual,counts,name)

    def test_pivot_is_not_proven_impossible(self):
        rows=examine('pivot')
        self.assertTrue(all(t>=.65 and s>=.65 for _,t,s in rows))

if __name__=='__main__':unittest.main()

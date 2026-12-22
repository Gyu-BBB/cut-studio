import random
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from mask_tracking import track,W,H

def fixture(case):
    centers=[24,30,42,60,80,94,106]
    rng=random.Random(61285)
    stamp=[[rng.randrange(25,230) for _ in range(17)] for _ in range(15)]
    frames=[]
    for i,x in enumerate(centers):
        pixels=bytearray(rng.randrange(23,37) for _ in range(W*H))
        seeds=[(x,48)]
        if i==3 and case=='occlusion':seeds=[]
        if i==3 and case=='ambiguous':seeds.append((x,59))
        if i==3 and case=='off-axis':seeds=[(x,61)]
        for sx,sy in seeds:
            for j,row in enumerate(stamp,-7):
                at=(sy+j)*W+sx-8
                pixels[at:at+len(row)]=bytes(row)
        frames.append(pixels)
    return frames,centers

class VelocityRescueTest(unittest.TestCase):
    def run_case(self,case):
        frames,centers=fixture(case)
        with patch('mask_tracking.subprocess.run',return_value=SimpleNamespace(stdout=b''.join(frames),returncode=0)):
            keys=track('ffmpeg','fixture',[],0,len(frames)/6,24/(W-1),48/(H-1),26/W,22/H)
        return [round(k['x']*(W-1)) for k in keys],centers

    def test_accelerating_target(self):
        self.assertEqual(*self.run_case('positive'))

    def test_rejects_disappearance_and_wrong_direction_and_duplicate(self):
        for case in ('occlusion','off-axis','ambiguous'):
            with self.subTest(case),self.assertRaisesRegex(ValueError,'추적 단서가 부족'):
                self.run_case(case)

"""Actual FFmpeg witness for all spatial transition directions."""
from __future__ import annotations

import os
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from transitions import wrap_spatial_transition  # noqa: E402

W,H,FPS=64,48,8
FF=os.environ.get("FFMPEG","/opt/homebrew/bin/ffmpeg")
QUADRANTS=((16,12),(48,12),(16,36),(48,36))
OLD=((0,255,0),(255,255,255),(255,165,0),(128,0,128))
NEW=((255,255,0),(0,255,255),(255,0,255),(255,255,255))


def source(background, markers, length):
    marks="".join(f",drawbox=x={x-4}:y={y-4}:w=8:h=8:color={name}:t=fill"
                  for (x,y),name in zip(QUADRANTS,markers))
    return f"color={background}:s={W}x{H}:r={FPS}:d={length}{marks}"


class PushSlide(unittest.TestCase):
    def test_all_directions_show_translated_content(self):
        # For each orientation: sample position for incoming, its untranslated source index,
        # and the same information for outgoing. Slide must retain outgoing source position.
        cases={'Left':(0,1,1,0),'Right':(1,0,0,1),
               'Up':(2,0,0,2),'Down':(0,2,2,0)}
        for mode in ('slide','push'):
            for direction,(enter,enter_origin,leave,leave_origin) in cases.items():
                with self.subTest(mode=mode,direction=direction):
                    transition={'duration':1,'kind':mode+direction,'fromId':'old'}
                    graph,name=wrap_spatial_transition('0:v',2,{'start':.5,'duration':1.5},transition,
                                                       '(main_w-overlay_w)/2','(main_h-overlay_h)/2')
                    graph=';'.join(['[1:v]setpts=PTS+.5/TB[clip2]',*graph,f'[{name}]format=rgb24'])
                    raw=subprocess.check_output([FF,'-v','error','-filter_complex_threads','1',
                        '-f','lavfi','-i',source('red',('lime','white','orange','purple'),2),
                        '-f','lavfi','-i',source('blue',('yellow','cyan','magenta','white'),1.5),
                        '-filter_complex',graph,'-f','rawvideo','-'])
                    def at(i):
                        x,y=QUADRANTS[i]
                        index=((FPS*H+y)*W+x)*3
                        return tuple(raw[index:index+3])
                    for got,expected in [(at(enter),NEW[enter_origin]),
                                         (at(leave),OLD[leave if mode=='slide' else leave_origin])]:
                        self.assertTrue(all(abs(a-b)<12 for a,b in zip(got,expected)),(got,expected))


if __name__=='__main__':
    unittest.main()

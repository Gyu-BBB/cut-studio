import shutil
import subprocess
import unittest
from fractions import Fraction as F

import clip_retime as cr


class CurveHoldTests(unittest.TestCase):
    def test_rejects_invalid_or_ambiguous_hold_fields(self):
        asset={'reverseSource':{'fps':30,'frames':120},'width':160,'height':90}
        def valid(b):
            return cr.validate_curve({'speedCurve':cr.LINEAR_CURVE,**b},asset,30,3,37,120,'video',300,61)
        length,patch=valid({'curveHold':{'frame':19,'frames':5}})
        self.assertEqual((length,patch),(61,{'speedCurve':cr.LINEAR_CURVE,'curveHold':{'frame':19,'frames':5}}))
        for hold in (None,[],{'frame':True,'frames':4},{'frame':0,'frames':4},{'frame':2,'frames':0},
                     {'frame':20.0,'frames':5},{'frame':19,'frames':13},{'frame':50,'frames':4},
                     {'frame':19,'frames':5,'mode':'unexpected'}):
            with self.subTest(hold=hold), self.assertRaises(ValueError):
                valid({'curveHold':hold})
        with self.assertRaisesRegex(ValueError,cr.HOLD_MASK):
            valid({'curveHold':{'frame':19,'frames':5},'maskShape':'ellipse',
                   'maskKeys':[{'t':0,'x':.2,'y':.5},{'t':1,'x':.8,'y':.5}]})
        with self.assertRaises(ValueError):
            valid({'curveHold':{'frame':19,'frames':5},'frameInterpolation':'motion'})

    def test_all_decoder_ids_with_integer_plateau_and_exact_endpoints(self):
        ff=shutil.which('ffmpeg')
        if not ff:self.skipTest('FFmpeg unavailable')
        for fps in (24,25,30,50,60):
            for N,p,h,offset in ((8,1,2,0),(17,4,4,3),(37,13,7,4),(61,19,5,7),(180,120,12,7)):
                if N>3*fps:continue
                for mode in cr.CURVES:
                    with self.subTest(fps=fps,N=N,p=p,h=h,offset=offset,mode=mode):
                        clip={'speedCurve':mode,'start':0,'duration':N/fps,'sourceIn':offset/fps,
                              'curveHold':{'frame':p,'frames':h}}
                        raw=b''.join(bytes([i])*16 for i in range(offset+N+2))
                        graph=','.join(cr.video_filters('[0:v]',clip,fps))+'[v]'
                        r=subprocess.run([ff,'-v','error','-nostdin','-f','rawvideo','-pix_fmt','gray','-video_size','4x4','-framerate',str(fps),
                            '-i','-','-filter_complex',graph,'-map','[v]','-fps_mode','passthrough','-f','rawvideo',
                            '-pix_fmt','gray','-threads','1','-'],input=raw,capture_output=True,check=True,timeout=10)
                        def expected(j):
                            u=F(j) if j<=p else p+F(max(0,j-p-h)*(N-p),N-p-h)
                            return offset+int(F(1,2)*u+u*u/(2*N) if mode==cr.ASCENDING_CURVE else F(3,2)*u-u*u/(2*N))
                        self.assertEqual(len(r.stdout),N*16)
                        actual=list(r.stdout[::16])
                        self.assertEqual(actual,[expected(j) for j in range(N)])
                        self.assertEqual(actual[p:p+h+1],[expected(p)]*(h+1))
                        self.assertEqual([actual[0],actual[-1]],[offset,expected(N-1)])

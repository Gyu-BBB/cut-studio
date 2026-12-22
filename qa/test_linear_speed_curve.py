import shutil
import subprocess
import unittest

import clip_retime as cr


class LinearSpeedCurve(unittest.TestCase):
    def test_decoder_frame_map_matches_rational_integral(self):
        ff = shutil.which('ffmpeg')
        if not ff:
            self.skipTest('FFmpeg unavailable')
        for fps in (24,25,30,50,60):
            for length, offset in ((8,0),(17,3),(37,7),(fps*3,fps-1)):
                for mode in cr.CURVES:
                    with self.subTest(fps=fps,length=length,offset=offset,mode=mode):
                        # Prefix padding exercises source trim; each input frame
                        # carries its source offset (one gray value per pixel).
                        data = b''.join(bytes([k])*16 for k in range(length+offset+2))
                        c={'speedCurve':mode,'start':0,'duration':length/fps,'sourceIn':offset/fps}
                        filters=','.join(cr.video_filters('[0:v]',c,fps))+'[v]'
                        r=subprocess.run([ff,'-v','error','-nostdin','-f','rawvideo','-pixel_format','gray','-video_size','4x4',
                            '-framerate',str(fps),'-i','-','-filter_complex',filters,'-map','[v]','-fps_mode','passthrough',
                            '-f','rawvideo','-pix_fmt','gray','-threads','1','-'],input=data,capture_output=True,check=True,timeout=10)
                        expected=[offset+((length*j+j*j) if mode==cr.ASCENDING_CURVE else (3*length*j-j*j))//(2*length) for j in range(length)]
                        self.assertEqual(len(r.stdout),length*16)
                        self.assertEqual(list(r.stdout[::16]),expected)

    def test_validate_disallows_unsupported_maps_and_media(self):
        asset={'reverseSource':{'fps':30,'frames':120},'width':160,'height':90}
        raw={'speedCurve':cr.LINEAR_CURVE}
        self.assertEqual(cr.validate_curve(raw,asset,30,3,37,120,'video',300,61),(61,raw))
        asc={'speedCurve':cr.ASCENDING_CURVE,'curveHold':{'frame':8,'frames':4}}
        self.assertEqual(cr.validate_curve(asc,asset,30,3,37,120,'video',300,61),(61,asc))
        for patch in ({'speedCurve':None},{'speedCurve':'custom'},{'stabilization':[0]},{'ratePercent':150},
            {'freezeAt':0},{'reverseVideo':True},{'effects':[{}]},{'endX':.5},{'maskShape':'ellipse'},{'avPeerId':'linked'}):
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                cr.validate_curve({**raw,**patch},asset,30,3,37,120,'video',300,61)
        for overrides in ({'kind':'image'},{'fps':25},{'length':91},{'source':70},{'asset':{**asset,'width':3840,'height':2160}}):
            with self.subTest(overrides=overrides), self.assertRaises(ValueError):
                cr.validate_curve(raw,**dict(dict(asset=asset,fps=30,start=3,source=37,limit=120,kind='video',max_frame=300,length=61),**overrides))

    def test_only_existing_linear_rectangle_ellipse_track_is_eligible(self):
        keys=[{'t':0,'x':.2,'y':.3,'ease':'linear'},{'t':1,'x':.7,'y':.5,'ease':'linear'}]
        for shape in ('rectangle','ellipse'):
            clip={'speedCurve':cr.LINEAR_CURVE,'maskShape':shape,'maskKeys':keys}
            self.assertTrue(cr.curve_mask(clip))
            self.assertFalse(cr.curve_conflict(clip))
            for patch in ({'maskInvert':True},{'maskFeather':1},{'maskShape':'polygon'},
                          {'cropTop':.1},{'maskFrameEdits':[{}]},{'maskSimilarity':[{}]},
                          {'maskKeys':keys[::-1]},
                          {'maskKeys':[dict(keys[0],ease='smooth'),keys[1]]}):
                with self.subTest(shape=shape,patch=patch):
                    self.assertTrue(cr.curve_conflict({**clip,**patch}))
        asset={'width':160,'height':90}
        self.assertEqual(cr.curve_mask_cost(asset,1280,720,.25,49),320*180*49)
        self.assertGreater(cr.curve_mask_cost(asset,3840,2160,4,49),cr.CURVE_MASK_PIXELS)

    def test_custom_curve_shape_and_strict_endpoints(self):
        asset={'reverseSource':{'fps':30,'frames':120},'width':160,'height':90}
        for value in ('linear-custom-24','linear-custom-100','linear-custom-176',
                      'linear-custom-025','linear-custom-62.5','linear-custom-85\n',[]):
            with self.subTest(value=value),self.assertRaises(ValueError):
                cr.validate_curve({'speedCurve':value},asset,30,3,37,120,'video',300,61)
        ff=shutil.which('ffmpeg')
        if not ff:self.skipTest('FFmpeg unavailable')
        for rate in (25,67,99,101,137,175):
            n=67
            raw=b''.join(bytes([i])*16 for i in range(n))
            clip={'speedCurve':f'linear-custom-{rate}','start':0,'duration':n/30,'sourceIn':0,
                  **({'curveHold':{'frame':19,'frames':6}} if rate in (25,101,175) else {})}
            self.assertEqual(cr.validate_curve(clip,asset,30,0,0,120,'video',300,n)[0],n)
            graph=','.join(cr.video_filters('[0:v]',clip,30))+'[v]'
            r=subprocess.run([ff,'-v','error','-nostdin','-f','rawvideo','-pix_fmt','gray','-s','4x4','-r','30','-i','-',
                '-filter_complex',graph,'-map','[v]','-fps_mode','passthrough','-f','rawvideo','-pix_fmt','gray','-threads','1','-'],
                input=raw,capture_output=True,check=True,timeout=10)
            def shot(j):
                from fractions import Fraction
                u=Fraction(j)
                if clip.get('curveHold') and j>19:u=19+Fraction(max(0,j-25)*48,42)
                return int(Fraction(rate,100)*u+Fraction(100-rate,100*n)*u*u)
            self.assertEqual(list(r.stdout[::16]),[shot(j) for j in range(n)])

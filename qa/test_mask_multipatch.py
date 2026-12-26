"""Pure independent synthetic pixel/pose tests; never invoke media decoding."""
import ast,math,random,subprocess,unittest
from types import SimpleNamespace
from pathlib import Path
from unittest.mock import patch
import mask_multipatch as m
from mask_tracking import TrackingFailure

W,H=128,96
CX,CY=63.5,47.5
MW,MH=.54,.60
D=1.0
def texture(seed=101):
    rng=random.Random(seed)
    noise=[rng.randrange(256) for _ in range(W*H)]
    # A fixed mixed-band synthetic surface with real local texture,
    # distinct features and no input from the tracker.
    out=[]
    for y in range(H):
        for x in range(W):
            vals=[noise[max(0,min(H-1,y+j))*W+max(0,min(W-1,x+i))] for i,j in ((0,0),(1,0),(-1,0),(0,1),(0,-1))]
            out.append(max(0,min(255,round(.5*vals[0]+.125*sum(vals[1:])))))
    return bytes(out)
def render(raw,dx,dy,angle=0,scale=1,occlusion=False):
    out=bytearray();c=math.cos(math.radians(angle));s=math.sin(math.radians(angle))
    for y in range(H):
        for x in range(W):
            # Independent inverse affine render, continuous bilinear source;
            # pose ground truth is specified before any tracker output.
            u=(x-CX-dx);v=(y-CY-dy)
            qx=CX+(c*u+s*v)/scale;qy=CY+(-s*u+c*v)/scale
            if not 0<=qx<W-1 or not 0<=qy<H-1:value=91
            else:
                a,b=int(qx),int(qy);f,g=qx-a,qy-b;k=b*W+a
                value=round((raw[k]*(1-f)+raw[k+1]*f)*(1-g)+(raw[k+W]*(1-f)+raw[k+W+1]*f)*g)
            # Moving opaque rectangle obscures the upper-right quadrant
            # only; independent synthetic geometry, not tracker anchors.
            if occlusion and u>=2 and v<=-3 and u<=24 and v>=-22:value=123
            out.append(value)
    return bytes(out)
class MultiPatch(unittest.TestCase):
    def test_translation_and_partial_occlusion(self):
        raw=texture()
        for obscured in (False,True):
            frames=[render(raw,2*i,i,occlusion=obscured and i>=2) for i in range(6)]
            keys,sim=m.analyze(frames,W,H,W/H,D,.5,.5,MW,MH)
            self.assertEqual(len(keys),6)
            for i,(key,row) in enumerate(zip(keys,sim)):
                self.assertAlmostEqual(key['x'],(CX+.5+2*i)/W,delta=1.5/W)
                self.assertAlmostEqual(key['y'],(CY+.5+i)/H,delta=1.5/H)
                self.assertAlmostEqual(row['angle'],0,delta=4)
                self.assertAlmostEqual(row['scale'],1,delta=.05)
    def test_small_rotation_and_scale(self):
        raw=texture(202)
        frames=[render(raw,i,i,1.5*i,1+.025*i) for i in range(6)]
        keys,sim=m.analyze(frames,W,H,W/H,D,.5,.5,MW,MH)
        for i,(key,row) in enumerate(zip(keys,sim)):
            self.assertAlmostEqual(key['x'],(CX+.5+i)/W,delta=1.7/W)
            self.assertAlmostEqual(key['y'],(CY+.5+i)/H,delta=1.7/H)
            self.assertAlmostEqual(row['angle'],1.5*i,delta=4)
            self.assertAlmostEqual(row['scale'],1+.025*i,delta=.08)
    def test_occlusion_weak_and_scene_cut_refuse_whole_result(self):
        raw=texture()
        for last in (bytes([127])*(W*H),texture(987)):
            frames=[raw,render(raw,1,1),last,last,last,last]
            with self.assertRaises(TrackingFailure) as exc:m.analyze(frames,W,H,W/H,D,.5,.5,MW,MH)
            self.assertEqual(exc.exception.sample,2)
            self.assertIn(exc.exception.reason,('weakMatch','ambiguous'))
    def test_flat_seed_and_unsupported_geometry_preflight(self):
        frames=[bytes([127])*(W*H)]*6
        with self.assertRaises(TrackingFailure) as exc:m.analyze(frames,W,H,W/H,D,.5,.5,MW,MH)
        self.assertEqual((exc.exception.sample,exc.exception.reason),(0,'weakSeed'))
        with patch('mask_multipatch.subprocess.run') as decode:
            for values in ((.01,.5,MW,MH),(.5,.5,.04,.04)):
                with self.assertRaises(TrackingFailure):m.track('ffmpeg','never-open',[],0,D,*values,4/3,source_size=(192,144))
            decode.assert_not_called()
    def test_exact_terminal_coverage_refuses_before_analysis(self):
        raw=texture()
        for duration,count in ((6,4),(6,35),(D,5)):
            with self.subTest(duration=duration,count=count),patch('mask_multipatch.sample_patch') as sample:
                with self.assertRaises(ValueError):
                    m.analyze([raw]*count,W,H,W/H,duration,.5,.5,MW,MH)
                sample.assert_not_called()
        # Decoder's byte count must also reject missing terminal samples,
        # before a candidate is analyzed. All bytes are synthetic mocks.
        area=192*144
        for count in (4,35):
            with patch('mask_multipatch.subprocess.run',return_value=SimpleNamespace(returncode=0,stdout=bytes(area*count))),patch('mask_multipatch.analyze') as analyze:
                with self.assertRaises(ValueError):m.track('ffmpeg','never-open',[],0,6,.5,.5,MW,MH,4/3,source_size=(192,144))
                analyze.assert_not_called()
            self.assertTrue(m.ANALYSIS_GATE.acquire(blocking=False))
            m.ANALYSIS_GATE.release()
    def test_budget_refuses_mid_analysis_and_gate_releases(self):
        raw=texture();frames=[render(raw,i,i) for i in range(6)]
        # Work limit reached inside a later-frame patch search; no result.
        with patch('mask_multipatch.MAX_PATCH_SAMPLES',3000):
            with self.assertRaises(TrackingFailure) as exc:m.analyze(frames,W,H,W/H,D,.5,.5,MW,MH)
            self.assertEqual(exc.exception.reason,'analysisBudget')
            self.assertGreaterEqual(exc.exception.sample,1)
        times=iter([0.]*20+[99.]*10)
        with patch('mask_multipatch.time.monotonic',side_effect=lambda:next(times,99.)):
            with self.assertRaises(TrackingFailure) as exc:m.analyze(frames,W,H,W/H,D,.5,.5,MW,MH)
            self.assertEqual(exc.exception.reason,'analysisBudget')
        # Product gate is nonblocking; no second decode may start.
        self.assertTrue(m.ANALYSIS_GATE.acquire(blocking=False))
        try:
            with patch('mask_multipatch.subprocess.run') as decode:
                with self.assertRaisesRegex(ValueError,m.BUSY):
                    m.track('ffmpeg','never-open',[],0,D,.5,.5,MW,MH,4/3,source_size=(192,144))
                decode.assert_not_called()
        finally:m.ANALYSIS_GATE.release()
        with patch('mask_multipatch.subprocess.run',side_effect=subprocess.TimeoutExpired('synthetic',25)):
            with self.assertRaises(TrackingFailure) as exc:m.track('ffmpeg','never-open',[],0,D,.5,.5,MW,MH,4/3,source_size=(192,144))
            self.assertEqual(exc.exception.reason,'analysisBudget')
        self.assertTrue(m.ANALYSIS_GATE.acquire(blocking=False))
        m.ANALYSIS_GATE.release()
        # Gate also releases when a fully decoded input reaches the pure
        # analyzer but is refused by its exact deadline/work policy.
        with patch('mask_multipatch.subprocess.run',return_value=SimpleNamespace(returncode=0,stdout=bytes(192*144*6))),patch('mask_multipatch.MAX_PATCH_SAMPLES',1):
            with self.assertRaises(TrackingFailure) as exc:m.track('ffmpeg','never-open',[],0,D,.5,.5,MW,MH,4/3,source_size=(192,144))
            self.assertEqual(exc.exception.reason,'analysisBudget')
        self.assertTrue(m.ANALYSIS_GATE.acquire(blocking=False))
        m.ANALYSIS_GATE.release()
    def test_explicit_opt_in_route_and_ui(self):
        root=Path(__file__).resolve().parents[1]
        server=(root/'server.py').read_text();ast.parse(server)
        self.assertEqual(server.count("if q.get('mode')=='multiPatchSimilarity':"),1)
        self.assertIn("if q.get('mode')=='similarity':",server)
        self.assertIn("mask_tracking.track(",server)
        self.assertIn("source_size=(a['width'],a['height'])",server)
        inspector=(root/'static/inspector.js').read_text()
        self.assertIn("actions.trackMask?.(clip.id,'multiPatchSimilarity')",inspector)
        self.assertIn("multiPatchTrack.hidden=similarityTrack.hidden",inspector)
        self.assertIn('"다중 영역 추적 (실험적)": "Track multiple regions (experimental)"',(root/'static/locale.js').read_text())
    def test_competing_and_collinear_consensus_is_not_a_pose(self):
        # Seven anchors, but only a line has matched. No 2-D support.
        anchors=[(i*4.,0.,None) for i in range(7)]
        matches={i:(CX+2+a[0],CY+1,.99) for i,a in enumerate(anchors)}
        self.assertIsNone(m.consensus(anchors,matches,(CX,CY,1.,0.),25,25,W,H,1)[0])
        # Repeating checkerboard gives many equally plausible local matches;
        # an ambiguous isolated patch contributes no correspondence.
        repeated=bytes(40 if (x+y)%4<2 else 220 for y in range(H) for x in range(W))
        offsets=[(i,j) for j in range(-3,4) for i in range(-3,4)]
        ref=m.normal_template(m.sample_patch(repeated,W,H,CX,CY,1,0,1,offsets))
        self.assertIsNotNone(ref)
        self.assertIsNone(m.match(repeated,W,H,(CX,CY,1.,0.),(0,0,ref),1,offsets))
if __name__=='__main__':unittest.main()

"""Pure fixed synthetic cycle consistency, no FFmpeg or external media."""
import ast,math,time,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import mask_multipatch as m
from mask_tracking import TrackingFailure
from qa.test_mask_multipatch import W,H,CX,CY,MW,MH,texture,render

D=.75
POSES=((0,0,0,1),(2,1,0,1),(3,3,1,1.02),(5,4,2,1.04),(6,5,3,1.06))

class Cycle(unittest.TestCase):
    def test_independent_clean_trajectory_and_default_unchanged(self):
        raw=texture(314);frames=[render(raw,*p) for p in POSES]
        old=m.analyze(frames,W,H,W/H,D,.5,.5,MW,MH)
        verified=m.analyze(frames,W,H,W/H,D,.5,.5,MW,MH,cycle_check=True)
        self.assertEqual(verified,old)
        keys,sim=verified;self.assertEqual(len(keys),5)
        for p,key,row in zip(POSES,keys,sim,strict=True):
            dx,dy,angle,scale=p
            self.assertAlmostEqual(key['x'],(CX+.5+dx)/W,delta=1.7/W)
            self.assertAlmostEqual(key['y'],(CY+.5+dy)/H,delta=1.7/H)
            self.assertAlmostEqual(row['angle'],angle,delta=4)
            self.assertAlmostEqual(row['scale'],scale,delta=.08)

    def test_partial_occlusion_and_cut_refusal(self):
        raw=texture(351)
        frames=[render(raw,i,i,occlusion=(i>=2)) for i in range(5)]
        keys,_=m.analyze(frames,W,H,W/H,D,.5,.5,MW,MH,cycle_check=True)
        self.assertEqual(len(keys),5)
        for i,key in enumerate(keys):
            self.assertAlmostEqual(key['x'],(CX+.5+i)/W,delta=1.7/W)
            self.assertAlmostEqual(key['y'],(CY+.5+i)/H,delta=1.7/H)
        for bad in (bytes((127,))*(W*H),texture(997)):
            with self.assertRaises(TrackingFailure) as exc:
                m.analyze(frames[:2]+[bad]*3,W,H,W/H,D,.5,.5,MW,MH,cycle_check=True)
            self.assertEqual(exc.exception.sample,2)
            self.assertIn(exc.exception.reason,('weakMatch','ambiguous','cycleInconsistent'))

    def test_backward_wrong_location_and_duplicate_are_refused(self):
        # Independently author a tiny exact current texture and position it
        # in a prior image at a wrong offset; the old seed anchor is not
        # considered observed by this reverse matcher. No forward mocks.
        rng=__import__('random').Random(123)
        pattern=bytes(rng.randrange(30,225) for _ in range(25))
        off=[(x,y) for y in range(-2,3) for x in range(-2,3)]
        def previous(centers):
            frame=bytearray((95,))*(W*H)
            for cx,cy in centers:
                for (x,y),v in zip(off,pattern,strict=True):frame[(cy+y)*W+cx+x]=v
            return bytes(frame)
        ref=m.normal_template(list(pattern));self.assertIsNotNone(ref)
        pose=(64.,48.,1.,0.);anchor=(0.,0.,None)
        def test_frame(centers):
            return m.reverse_match(previous(centers),W,H,pose,anchor,ref,1.,off,budget=m.Budget(time.monotonic()+1))
        self.assertEqual(test_frame([(64,48)])[:2],(64.,48.))
        self.assertIsNone(test_frame([(69,48)]))
        self.assertIsNone(test_frame([(64,48),(70,48)]))
        self.assertIsNone(test_frame([]))

    def test_forward_only_can_accept_weak_current_template_cycle_refuses(self):
        # Contrast collapses at one observed frame; independent pixel
        # transform leaves the seed correlation high but the reverse
        # current template no longer has sufficient independent texture.
        # No mocked tracker or random case selection.
        raw=texture(314);frames=[render(raw,i,i) for i in range(5)]
        frames[2]=bytes(round(128+(value-128)*.22) for value in frames[2])
        prior=m.analyze(frames,W,H,W/H,D,.5,.5,MW,MH)
        self.assertEqual(len(prior[0]),5)
        with self.assertRaises(TrackingFailure) as exc:m.analyze(frames,W,H,W/H,D,.5,.5,MW,MH,cycle_check=True)
        self.assertEqual((exc.exception.sample,exc.exception.reason),(2,'cycleInconsistent'))

    def test_whole_refusal_on_reverse_cycle_failure_no_partial_output(self):
        raw=texture(314);frames=[render(raw,*p) for p in POSES]
        # Distinct geometric cycle rejection path: simulate no reversible
        # matches only on third observed frame. Forward legacy must still
        # succeed on the unchanged independent frames.
        original=m.cycle_indices;calls=0
        def check(*args,**kwargs):
            nonlocal calls
            calls+=1
            return [] if calls==2 else original(*args,**kwargs)
        with patch.object(m,'cycle_indices',side_effect=check):
            with self.assertRaises(TrackingFailure) as exc:m.analyze(frames,W,H,W/H,D,.5,.5,MW,MH,cycle_check=True)
            self.assertEqual((exc.exception.sample,exc.exception.reason),(2,'cycleInconsistent'))
            self.assertEqual(exc.exception.payload()['trackingFailure']['sampleRate'],6)
            self.assertEqual(calls,2)
            self.assertEqual(len(m.analyze(frames,W,H,W/H,D,.5,.5,MW,MH)[0]),5)
            self.assertEqual(calls,2)
        # Only observed shared anchors may be evidence.
        with patch.object(m,'normal_template',return_value=(1.,)),patch.object(m,'sample_patch',return_value=[1]),patch.object(m,'reverse_match',return_value=(0,0,1)) as reverse:
            ids=m.cycle_indices(frames[0],frames[1],W,H,(0,0,1,0),(0,0,1,0),[(0,0,None)]*7,[0,1,2,3,4],{0,2,5},1,[(0,0)],budget=m.Budget(time.monotonic()+1))
            self.assertEqual(ids,[0,2]);self.assertEqual(reverse.call_count,2)

    def test_exact_cycle_route_span_refuses_clamping(self):
        for values in ((-1,1,3),(4,1,3),(3,.67,3),(1,4,3),(1,6,3),(1,3,3),
                       (1,2.000001,3),(None,1,3),(0,None,3),(False,1,3),(0,True,3),
                       ('0',1,3),(0,'1',3),(0,float('nan'),3),(float('inf'),1,3),
                       (10**1000,1,3),(0,1,float('inf')),(0,.669999,3)):
            with self.subTest(values=values),self.assertRaisesRegex(ValueError,m.CYCLE_INVALID):m.cycle_span(*values)
        for values in ((0,.67,.67),(1,2,3),(0,3,3),(.1,.7,.8),(1.0,2.0000000001,3.0)):
            self.assertEqual(m.cycle_span(*values),values[:2])
        # Route must dispatch raw exact values only for the opt-in mode,
        # with inherited duration clamp retained solely in the else branch.
        root=Path(__file__).resolve().parents[1];tree=ast.parse((root/'server.py').read_text())
        self.assertTrue(any(isinstance(n,ast.Assign) and ast.unparse(n)=="cycle_mode = q.get('mode') == 'multiPatchCycle'" for n in ast.walk(tree)))
        branch=next(n for n in ast.walk(tree) if isinstance(n,ast.If) and ast.unparse(n.test)=='cycle_mode')
        self.assertIn("src, d = mask_multipatch.cycle_span(q.get('sourceIn'), q.get('duration'), a['duration'])",ast.unparse(branch))
        self.assertIn("d = min(a['duration'] - src, number(q.get('duration'), 0, 0, 1800))",ast.unparse(branch.orelse[1]))
        route=next(n for n in ast.walk(tree) if isinstance(n,ast.If) and ast.unparse(n.test)=="q.get('mode') == 'multiPatchCycle'")
        call=next(n for n in ast.walk(route) if isinstance(n,ast.Call) and ast.unparse(n.func)=='mask_multipatch.track')
        self.assertEqual([ast.unparse(a) for a in call.args[3:5]],['src','d'])
        self.assertEqual(next(ast.unparse(k.value) for k in call.keywords if k.arg=='cycle_check'),'True')

    def test_bound_gate_and_route(self):
        with patch.object(m.subprocess,'run') as decode:
            for d in (3.01,6):
                with self.assertRaisesRegex(ValueError,m.CYCLE_INVALID):m.track('ffmpeg','never-open',[],0,d,.5,.5,MW,MH,W/H,source_size=(W,H),cycle_check=True)
            decode.assert_not_called()
        raw=texture(314);frames=[render(raw,*p) for p in POSES]
        with patch.object(m,'MAX_PATCH_SAMPLES',1):
            with self.assertRaises(TrackingFailure) as exc:m.analyze(frames,W,H,W/H,D,.5,.5,MW,MH,cycle_check=True)
            self.assertEqual(exc.exception.reason,'analysisBudget')
        args=SimpleNamespace(returncode=0,stdout=bytes(W*H*4))
        with patch.object(m.subprocess,'run',return_value=args),patch.object(m,'analyze') as analyze:
            with self.assertRaises(ValueError):m.track('ffmpeg','never-open',[],0,D,.5,.5,MW,MH,W/H,source_size=(W,H),cycle_check=True)
            analyze.assert_not_called()
        self.assertTrue(m.ANALYSIS_GATE.acquire(blocking=False));m.ANALYSIS_GATE.release()
        root=Path(__file__).resolve().parents[1];server=(root/'server.py').read_text();ast.parse(server)
        self.assertEqual(server.count("if q.get('mode')=='multiPatchSimilarity':"),1)
        self.assertEqual(server.count("if q.get('mode')=='multiPatchCycle':"),1);self.assertIn('cycle_check=True)',server)
        self.assertIn("actions.trackMask?.(clip.id,'multiPatchCycle')",(root/'static/inspector.js').read_text())
        self.assertIn("'cycleInconsistent'",(root/'static/editor.js').read_text())

if __name__=='__main__':unittest.main()

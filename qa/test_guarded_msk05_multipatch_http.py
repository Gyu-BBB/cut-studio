"""Pure fixture oracle and guard source tests; no app, FFmpeg or HTTP call."""
import json,unittest
from pathlib import Path
from qa import guarded_msk05_multipatch_http as g
from qa import msk05_multipatch_http_fixture as f
class GuardFixture(unittest.TestCase):
    def test_closed_evidence(self):
        stages='\n'.join(g.PREFIX+x for x in g.STAGES)
        log=lambda x:stages+'\n'+g.PROOF+json.dumps(x)
        self.assertEqual(g.diagnostic(log(g.EXPECTED))['proof'],g.EXPECTED)
        for bad in (dict(g.EXPECTED,realCameraVerified=True),dict(g.EXPECTED,completeOcclusionRefusedAtSample=4),dict(g.EXPECTED,legacyTranslationSamples=True),dict(g.EXPECTED,unknown=True)):
            self.assertIsNone(g.diagnostic(log(bad))['proof'])
        self.assertIsNone(g.diagnostic(log(g.EXPECTED)+'\n'+g.PROOF+json.dumps(g.EXPECTED))['proof'])
        self.assertIsNone(g.diagnostic(log(g.EXPECTED)+'\n'+g.MATCH+json.dumps({'route':'mask-track','expected':400,'actual':200}))['proof'])
        self.assertIsNone(g.diagnostic(g.PROOF+json.dumps(g.EXPECTED))['proof'])
    def test_exact_source_runtime_policy(self):
        g.verify_pins()
        stage=Path('/private/tmp/msk05-multipatch-http-owned-synthetic')
        cmd=g.command(stage);env=g.environment(stage)
        self.assertEqual(cmd[:3],[g.MAC,'-p',g.FILTER]);self.assertEqual(cmd[-2:],['--fixture',str(stage)])
        self.assertEqual(env['CUT_STUDIO_QA_OWNED_TEMP'],str(stage));self.assertNotIn('CUT_STUDIO_DATA',env)
        self.assertEqual(g.runner.WALL,75);self.assertEqual(g.runner.guard.NICE,15)
        with self.assertRaises(RuntimeError):f.Api(8768)
    def test_independent_synthetic_source_and_pose_oracle(self):
        for case in f.CASES:
            frames=f.author(case)
            self.assertEqual(len(frames),6)
            self.assertTrue(all(len(x)==f.AREA for x in frames))
            self.assertGreater(len(set(frames[0])),20)
            if case=='complete':self.assertTrue(all(x==bytes([119])*f.AREA for x in frames[3:]))
            if case=='partial':self.assertGreater(len(set(frames[4])),20)
        for case in ('translation','partial'):
            keys=[];sim=[]
            for i in range(6):
                dx,dy,a,s=f.pose(case,i);t=i/f.FPS
                keys.append({'t':t,'x':(f.CX+.5+dx)/f.W,'y':(f.CY+.5+dy)/f.H,'ease':'linear'})
                sim.append({'t':t,'angle':a,'scale':s})
            self.assertEqual(f.check_pose({'keys':keys,'similarity':sim},case),(keys,sim))
            altered=[dict(x) for x in keys];altered[-1]['x']+=.1
            with self.assertRaises(RuntimeError):f.check_pose({'keys':altered,'similarity':sim},case)
            with self.assertRaises(RuntimeError):f.check_pose({'keys':keys[:-1],'similarity':sim[:-1]},case)
if __name__=='__main__':unittest.main()

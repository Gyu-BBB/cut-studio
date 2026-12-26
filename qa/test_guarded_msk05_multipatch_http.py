"""Pure fixture oracle and guard source tests; no app, FFmpeg or HTTP call."""
import contextlib,io,json,unittest
from unittest.mock import patch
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
    def test_closed_tracking_failure_diagnostic(self):
        def details(value):
            return f.track_refusal(json.dumps(value).encode())
        good={'error':'arbitrary private body not copied','trackingFailure':{'sample':4,'reason':'weakMatch','sampleRate':6}}
        refusal=details(good);self.assertEqual(refusal,{'kind':'trackingFailure','reason':'weakMatch','sample':4,'noKeys':True})
        self.assertNotIn('private',json.dumps(refusal))
        preflight=details({'error':'private','trackingFailure':{'sample':None,'reason':'seedResolution','phase':'preflight'}})
        self.assertEqual(preflight,{'kind':'trackingFailure','reason':'seedResolution','sample':None,'noKeys':True})
        self.assertEqual(details({'error':'private'})['reason'],'otherError')
        self.assertEqual(details({'error':'추적할 영상 프레임을 읽지 못했어요.'})['reason'],'legacyDecode')
        unknown={'kind':'unclassified','reason':None,'sample':None,'noKeys':False}
        for bad in (dict(good,keys=[]),dict(good,trackingFailure={'sample':True,'reason':'weakMatch','sampleRate':6}),dict(good,trackingFailure={'sample':6,'reason':'weakMatch','sampleRate':6}),dict(good,trackingFailure={'sample':4,'reason':'raw private value','sampleRate':6}),dict(good,trackingFailure={'sample':4,'reason':'weakMatch','sampleRate':True}),dict(good,trackingFailure={'sample':None,'reason':'weakMatch','phase':'preflight'})):
            self.assertEqual(details(bad),unknown)
        for raw in (b'{',b'{"error":"a","error":"b"}',b'x'*4097):
            self.assertEqual(f.track_refusal(raw),unknown)
        def log(stage,evidence):
            stages=g.STAGES[:g.STAGES.index(stage)+1]
            return '\n'.join([*(g.PREFIX+x for x in stages),g.MATCH+json.dumps(evidence)])
        value={'route':'mask-track','expected':200,'actual':400,'refusal':refusal}
        for stage in ('trackLegacy','trackClean','trackPartial'):
            r=g.diagnostic(log(stage,value))
            self.assertEqual(r['lastEnteredStage'],stage);self.assertEqual(r['httpMismatch'],value);self.assertIsNone(r['proof'])
        for bad in (dict(value,route='assets'),dict(value,actual=500),dict(value,refusal=dict(refusal,reason='private')),dict(value,refusal=dict(refusal,sample=True)),dict(value,refusal=dict(refusal,noKeys=False)),dict(value,refusal=dict(refusal,keys=[]))):
            r=g.diagnostic(log('trackPartial',bad));self.assertFalse(r['stageSequenceValid']);self.assertIsNone(r['httpMismatch'])
        self.assertFalse(g.diagnostic(log('imports',value))['stageSequenceValid'])
    def test_comparison_independent_requests_and_closed_evidence(self):
        assets={k:{'id':k} for k in f.CASES}
        refusal=lambda sample:(400,True,json.dumps({'error':'private','trackingFailure':{'sample':sample,'reason':'weakMatch','sampleRate':6}}).encode())
        def poses(case):
            keys=[];sim=[]
            for i in range(6):
                dx,dy,a,s=f.pose(case,i);t=i/f.FPS
                keys.append({'t':t,'x':(f.CX+.5+dx)/f.W,'y':(f.CY+.5+dy)/f.H,'ease':'linear'})
                sim.append({'t':t,'angle':a,'scale':s})
            return 200,True,json.dumps({'keys':keys,'similarity':sim}).encode()
        class Mock:
            def __init__(self,partial):
                self.responses=iter([refusal(1),poses('translation'),partial,refusal(3)]);self.calls=[];self.saved=None
            def call(self,method,route,status,body,*,observe):
                self.calls.append((method,route,status,body,observe));return next(self.responses)
            def post(self,route,body):
                self.saved=body;return {'project':body}
            def get(self,route):return {'project':self.saved}
        prefix='\n'.join(g.PREFIX+x for x in g.COMPARE_STAGES[:4])+'\n'
        for partial in (refusal(2),poses('partial')):
            api=Mock(partial);out=io.StringIO()
            with patch.object(f,'inventory',return_value={}),contextlib.redirect_stdout(out):
                summary=f.compare(api,None,{},assets)
            self.assertEqual([x[2] for x in api.calls],[200,200,200,400])
            self.assertEqual([x[3].get('mode') for x in api.calls],[None,'multiPatchSimilarity','multiPatchSimilarity','multiPatchSimilarity'])
            self.assertEqual([x[3]['assetId'] for x in api.calls],['translation','translation','partial','complete'])
            self.assertEqual(api.saved is not None,partial[0]==200)
            log=prefix+out.getvalue()+g.PREFIX+'cleanup\n'+g.PREFIX+'compared\n'+g.SUMMARY+json.dumps(summary)
            result=g.comparison_diagnostic(log)
            self.assertEqual(result['comparison'],summary);self.assertIsNone(result['proof'])
            self.assertEqual(result['observations']['trackLegacy']['outcome'],'refused')
            self.assertEqual(result['observations']['trackClean']['outcome'],'poseAccepted')
            self.assertEqual(result['observations']['refusal']['outcome'],'expectedRefusal')
            self.assertNotIn('private',json.dumps(result))
            self.assertIsNone(g.diagnostic(log)['proof'])
            for bad in (log+'\n'+g.PROOF+json.dumps(g.EXPECTED),log.replace('poseAccepted','private'),log.replace('expectedRefusal','refused'),log.replace('trackPartial','trackClean'),log.replace('"fullAcceptanceProof": false','"fullAcceptanceProof": true')):
                self.assertIsNone(g.comparison_diagnostic(bad)['comparison'])
            save_failure=prefix+out.getvalue()+g.MATCH+json.dumps({'route':'save','expected':200,'actual':400})
            observed=g.comparison_diagnostic(save_failure)
            self.assertEqual(len(observed['observations']),4 if partial[0]==200 else 0);self.assertIsNone(observed['comparison'])
        api=Mock(refusal(2))
        with patch.object(f,'inventory',return_value={'changed':True}),contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaises(RuntimeError):f.compare(api,None,{},assets)
        self.assertEqual(len(api.calls),1)
    def test_exact_source_runtime_policy(self):
        g.verify_pins()
        stage=Path('/private/tmp/msk05-multipatch-http-owned-synthetic')
        cmd=g.command(stage);env=g.environment(stage)
        self.assertEqual(cmd[:3],[g.MAC,'-p',g.FILTER]);self.assertEqual(cmd[-2:],['--fixture',str(stage)]);self.assertEqual(g.command(stage,True)[-2:],['--compare',str(stage)])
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

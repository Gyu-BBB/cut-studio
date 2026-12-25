"""Pure profile/evidence checks; no HTTP, worker, renderer or browser."""
import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from qa import aaf_audio_only_http_fixture as f
from qa import guarded_aaf_http as g
from qa import aaf_http_fixture as base


class AudioOnlyGuard(unittest.TestCase):
    def test_fixed_profile_and_original_policy(self):
        owned=Path('/private/tmp/aaf-http-owned-mock')
        cmd=g.command(owned,audio_only=True)
        self.assertEqual(cmd[:6],[g.MAC,'-p',g.FILTER,g.PY,'-I','-B'])
        self.assertEqual(cmd[-3:],[str(g.ROOT/'qa/aaf_audio_only_http_fixture.py'),'--fixture',str(owned)])
        self.assertEqual(g.fixed_profile(False,audio_only=True),
                         ('aaf_audio_only_http_fixture.py',g.AUDIO_ONLY_OPT,g.AUDIO_ONLY_EXPECTED))
        for pair in ({'direct':True},{'four':True},{'multi':True},{'wrapped':True},{'slot_order':True}):
            with self.assertRaises(ValueError):g.command(owned,audio_only=True,**pair)
        with patch.object(g,'configured_worker',return_value='/private/tmp/cut-aaf-qa.mock/venv/bin/python'):
            env=g.environment(owned,audio_only=True)
        self.assertEqual(env[g.AUDIO_ONLY_OPT],'1')
        self.assertEqual(env[g.OPT],'1')
        self.assertEqual(env['CUT_STUDIO_QA_OWNED_TEMP'],str(owned))
        self.assertNotIn('CUT_STUDIO_DATA',env)
        self.assertNotIn('PYTHONPATH',env)

    def test_exact_proof_and_no_overclaim(self):
        prefix='\n'.join(g.PREFIX+s for s in g.STAGES)+'\n'
        wanted=g.AUDIO_ONLY_EXPECTED
        self.assertEqual(g.diagnostic(prefix+g.PROOF+json.dumps(wanted),audio_only=True)['proof'],wanted)
        self.assertIsNone(g.diagnostic(prefix+g.PROOF+json.dumps(wanted))['proof'])
        for key,value in (('pictureCuts',1),('audioCuts',True),('mediaDecodeVerified',True),
                           ('mcpVerified',True),('browserVerified',True),('adobeHostVerified',True)):
            bad=dict(wanted);bad[key]=value
            self.assertIsNone(g.diagnostic(prefix+g.PROOF+json.dumps(bad),audio_only=True)['proof'])

    def test_metadata_witness_and_exact_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            media=Path(tmp)/'media';media.mkdir(mode=0o700);f.stage_audio(media)
            self.assertEqual(set(p.name for p in media.iterdir()),{f.AUDIO+'.wav',f.AUDIO+'.json'})
            doc=json.loads((media/(f.AUDIO+'.json')).read_text())
            self.assertTrue(doc['aafMonoSource']);self.assertEqual(doc['aafPcmSource'],{'samples':48000})
            self.assertIn(b'not playable',(media/(f.AUDIO+'.wav')).read_bytes())
        raw=b'owned mock report'
        report={'revision':base.digest(raw),'mode':'offline-cuts','audioOnly':True,'fps':25,'length':12,
                'compositionStartFrame':375,'tracks':{'audio':{'editRate':[48000,1],'unit':1920,
                    'sourceTotal':48000,'sourceId':'test-only','cuts':[
                         dict(offset=at*1920,sourceStart=src*1920,length=span*1920) for at,src,span in f.ROWS]}}}
        f.exact_report(report,raw)
        bad=copy.deepcopy(report);bad['tracks']['video']={}
        with self.assertRaises(AssertionError):f.exact_report(bad,raw)
        bad=copy.deepcopy(report);bad['tracks']['audio']['cuts'][1]['sourceStart']+=1
        with self.assertRaises(AssertionError):f.exact_report(bad,raw)

    def test_fixed_invalid_routes_never_touch_http(self):
        with patch('http.client.HTTPConnection',side_effect=AssertionError('unexpected connection')) as launch:
            api=f.Api(19872)
            for route in ('/api/render','/api/export'):
                with self.assertRaises(AssertionError):api.request(route,b'',{},200)
            with self.assertRaises(AssertionError):api.plan(b'x'*512,'arbitrary')
            launch.assert_not_called()


if __name__=='__main__':unittest.main()

"""Pure direct AAF HTTP witness contract; no worker, HTTP or process launch."""
import copy
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from qa import aaf_http_fixture as base
from qa import aaf_direct_http_fixture as direct
from qa import guarded_aaf_http as guard


def proof_log(value):
    return '\n'.join([guard.PREFIX+s for s in guard.STAGES]+[guard.PROOF+json.dumps(value)])


def report(raw,*,direct_shape=True):
    return dict(mode='offline-cuts',revision=base.digest(raw),fps=25,length=12,
                compositionStartFrame=250,tracks={
                    'video':dict(editRate=[25,1],unit=1,sourceTotal=25,
                                 sourceId=direct.REFERENCES['video']['masterId'],offset=0,length=12,sourceStart=3),
                    'audio':dict(editRate=[48000,1],unit=1920,sourceTotal=48000,
                                 sourceId=direct.REFERENCES['audio']['masterId'],offset=0,length=15360,sourceStart=3840)},
                **({'directSourceClipLanes':['video','audio']} if direct_shape else {}))


def graph():
    d=base.prior_project()
    for c in d['clips']:
        c.update(start=0,sourceIn=(3 if c['kind']=='video' else 2)/25,
                 duration=(12 if c['kind']=='video' else 8)/25)
    d['aafTimecode']={'fps':25,'startFrame':250}
    d['aafReferenceBinding']={k:{**r,'assetId':base.VIDEO if k=='video' else base.AUDIO}
                             for k,r in direct.REFERENCES.items()}
    return d


class GuardedAafDirectHttp(unittest.TestCase):
    def test_fixed_optins_and_runner_profiles_are_separate(self):
        owned=Path('/private/tmp/aaf-http-owned-mock')
        old,new=guard.command(owned),guard.command(owned,direct=True)
        self.assertEqual(old[:6],new[:6])
        self.assertEqual(old[-2:],new[-2:])
        self.assertTrue(old[6].endswith('/qa/aaf_http_fixture.py'))
        self.assertTrue(new[6].endswith('/qa/aaf_direct_http_fixture.py'))
        with patch.object(guard,'configured_worker',return_value='/private/tmp/cut-aaf-qa.mock/venv/bin/python'):
            oldenv=guard.environment(owned);newenv=guard.environment(owned,direct=True)
        self.assertEqual(oldenv,{k:v for k,v in newenv.items() if k!=guard.DIRECT_OPT})
        self.assertEqual(newenv[guard.DIRECT_OPT],'1')
        self.assertNotIn(guard.DIRECT_OPT,oldenv)
        with self.assertRaises(ValueError):guard.command(owned,direct='arbitrary')
        # Only the matching explicit opt-in may launch its fixed profile.
        with patch('sys.argv',['qa']),patch.dict('os.environ',{guard.OPT:'1'},clear=True):
            with self.assertRaises(SystemExit):guard.main(direct=True)
        with patch('sys.argv',['qa']),patch.dict('os.environ',{guard.DIRECT_OPT:'1'},clear=True):
            with self.assertRaises(SystemExit):guard.main()

    def test_direct_and_trailing_proofs_cannot_substitute_or_claim_media(self):
        log=proof_log(guard.DIRECT_EXPECTED)
        self.assertEqual(guard.diagnostic(log,direct=True)['proof'],guard.DIRECT_EXPECTED)
        self.assertIsNone(guard.diagnostic(log)['proof'])
        old=proof_log(guard.EXPECTED)
        self.assertEqual(guard.diagnostic(old)['proof'],guard.EXPECTED)
        self.assertIsNone(guard.diagnostic(old,direct=True)['proof'])
        for k in ('mediaRegistrationVerified','mediaDecodeVerified','renderVerified','adobeHostVerified','mcpVerified','browserVerified'):
            self.assertIs(guard.DIRECT_EXPECTED[k],False)
            self.assertIsNone(guard.diagnostic(proof_log({**guard.DIRECT_EXPECTED,k:True}),direct=True)['proof'])
        for bad in (log.replace(guard.PREFIX+'native\n',''),log.replace('"directLanes": 2','"directLanes": 1',1),
                    log+'\n'+guard.MATCH+json.dumps({'route':'plan','expected':200,'actual':422}),
                    log+'\n'+guard.PROOF+json.dumps(guard.DIRECT_EXPECTED)):
            self.assertIsNone(guard.diagnostic(bad,direct=True)['proof'])

    def test_independent_report_checks_exact_reference_cut_clocks_and_origin(self):
        raw=b'synthetic report digest witness';good=report(raw)
        direct.exact_report(good,raw,direct=True)
        direct.exact_report(report(raw,direct_shape=False),raw,direct=False)
        for key,value in (('compositionStartFrame',0),('length',13),('directSourceClipLanes',['audio'])):
            with self.assertRaises(AssertionError):direct.exact_report({**good,key:value},raw,direct=True)
        for key,value in (('sourceId',direct.REFERENCES['video']['masterId']),('sourceStart',3841),('length',15361),('offset',1920)):
            bad=copy.deepcopy(good);bad['tracks']['audio'][key]=value
            with self.assertRaises(AssertionError):direct.exact_report(bad,raw,direct=True)
        with self.assertRaises(AssertionError):direct.exact_report(good,raw,direct=False)
        with self.assertRaises(AssertionError):direct.exact_report(good,raw+b'x',direct=True)

    def test_native_graph_refuses_lossy_clock_or_reference_changes(self):
        good=graph();self.assertEqual(direct.exact_graph(good),direct.ROWS)
        for field,value in (('sourceIn',1/25),('duration',11/25),('start',1/25),('assetId',base.AUDIO),('fadeIn',1/25)):
            bad=copy.deepcopy(good);bad['clips'][0][field]=value
            with self.assertRaises(AssertionError):direct.exact_graph(bad)
        for reference,value in (('masterSlot',1),('sourceSlot',1),('sourceId',direct.REFERENCES['audio']['sourceId'])):
            bad=copy.deepcopy(good);bad['aafReferenceBinding']['video'][reference]=value
            with self.assertRaises(AssertionError):direct.exact_graph(bad)
        bad=copy.deepcopy(good);bad['aafTimecode']['startFrame']=0
        with self.assertRaises(AssertionError):direct.exact_graph(bad)

    def test_typed_worker_programs_fixed_and_syntax_only(self):
        compile(direct.AUTHOR,'<synthetic direct AAF author>','exec')
        compile(direct.VERIFY,'<synthetic canonical AAF oracle>','exec')
        self.assertEqual(len(direct.CASES),guard.DIRECT_EXPECTED['lossCasesRefusedOnBothRoutes'])
        self.assertEqual(direct.CASES['zero'],'structure')
        self.assertEqual(len({r[k] for r in direct.REFERENCES.values() for k in ('masterId','sourceId')}),4)
        with patch('subprocess.run',side_effect=AssertionError('must not launch')):
            with self.assertRaises(AssertionError):direct.author(Path('/private/tmp'), 'arbitrary')


if __name__=='__main__':unittest.main()

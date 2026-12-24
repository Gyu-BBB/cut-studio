"""Pure wrapped-source AAF HTTP witness contract; no worker, HTTP or process launch."""
import copy
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from qa import aaf_http_fixture as base
from qa import aaf_wrapped_http_fixture as wrapped
from qa import guarded_aaf_http as guard


def proof_log(value):
    return '\n'.join([guard.PREFIX+s for s in guard.STAGES]+[guard.PROOF+json.dumps(value)])


def report(raw,*,wrapped_shape=True):
    return dict(mode='offline-cuts',revision=base.digest(raw),fps=25,length=12,
                compositionStartFrame=250,tracks={
                    'video':dict(editRate=[25,1],unit=1,sourceTotal=25,
                                 sourceId=wrapped.REFERENCES['video']['masterId'],offset=0,length=12,sourceStart=3),
                    'audio':dict(editRate=[48000,1],unit=1920,sourceTotal=48000,
                                 sourceId=wrapped.REFERENCES['audio']['masterId'],offset=0,length=15360,sourceStart=3840)},
                **({'sourceSequenceWrappers':{'video-1':['master','source'],'audio-1':['master','source']}} if wrapped_shape else {}))


def graph():
    d=base.prior_project()
    for c in d['clips']:
        c.update(start=0,sourceIn=(3 if c['kind']=='video' else 2)/25,
                 duration=(12 if c['kind']=='video' else 8)/25)
    d['aafTimecode']={'fps':25,'startFrame':250}
    d['aafReferenceBinding']={k:{**r,'assetId':base.VIDEO if k=='video' else base.AUDIO}
                             for k,r in wrapped.REFERENCES.items()}
    return d


class GuardedAafWrappedHttp(unittest.TestCase):
    def test_fixed_optins_and_runner_profiles_are_separate(self):
        owned=Path('/private/tmp/aaf-http-owned-mock')
        old,new=guard.command(owned),guard.command(owned,wrapped=True)
        self.assertEqual(old[:6],new[:6])
        self.assertEqual(old[-2:],new[-2:])
        self.assertTrue(old[6].endswith('/qa/aaf_http_fixture.py'))
        self.assertTrue(new[6].endswith('/qa/aaf_wrapped_http_fixture.py'))
        with patch.object(guard,'configured_worker',return_value='/private/tmp/cut-aaf-qa.mock/venv/bin/python'):
            oldenv=guard.environment(owned);newenv=guard.environment(owned,wrapped=True)
        self.assertEqual(oldenv,{k:v for k,v in newenv.items() if k!=guard.WRAPPED_OPT})
        self.assertEqual(newenv[guard.WRAPPED_OPT],'1')
        self.assertNotIn(guard.WRAPPED_OPT,oldenv)
        with self.assertRaises(ValueError):guard.command(owned,wrapped='arbitrary')
        for profile in ('direct','four','multi'):
            with self.assertRaises(ValueError):guard.command(owned,wrapped=True,**{profile:True})
        # Only the matching explicit opt-in may launch its fixed profile.
        with patch('sys.argv',['qa']),patch.dict('os.environ',{guard.OPT:'1'},clear=True):
            with self.assertRaises(SystemExit):guard.main(wrapped=True)
        with patch('sys.argv',['qa']),patch.dict('os.environ',{guard.WRAPPED_OPT:'1'},clear=True):
            with self.assertRaises(SystemExit):guard.main()

    def test_direct_and_trailing_proofs_cannot_substitute_or_claim_media(self):
        log=proof_log(guard.WRAPPED_EXPECTED)
        self.assertEqual(guard.diagnostic(log,wrapped=True)['proof'],guard.WRAPPED_EXPECTED)
        self.assertIsNone(guard.diagnostic(log)['proof'])
        old=proof_log(guard.EXPECTED)
        self.assertEqual(guard.diagnostic(old)['proof'],guard.EXPECTED)
        self.assertIsNone(guard.diagnostic(old,wrapped=True)['proof'])
        for k in ('mediaRegistrationVerified','mediaDecodeVerified','renderVerified','adobeHostVerified','mcpVerified','browserVerified'):
            self.assertIs(guard.WRAPPED_EXPECTED[k],False)
            self.assertIsNone(guard.diagnostic(proof_log({**guard.WRAPPED_EXPECTED,k:True}),wrapped=True)['proof'])
        for bad in (log.replace(guard.PREFIX+'native\n',''),log.replace('"sourceSequenceWrappers": 4','"sourceSequenceWrappers": 1',1),
                    log+'\n'+guard.MATCH+json.dumps({'route':'plan','expected':200,'actual':422}),
                    log+'\n'+guard.PROOF+json.dumps(guard.WRAPPED_EXPECTED)):
            self.assertIsNone(guard.diagnostic(bad,wrapped=True)['proof'])

    def test_independent_report_checks_exact_reference_cut_clocks_and_origin(self):
        raw=b'synthetic report digest witness';good=report(raw)
        wrapped.exact_report(good,raw,wrapped=True)
        wrapped.exact_report(report(raw,wrapped_shape=False),raw,wrapped=False)
        for key,value in (('compositionStartFrame',0),('length',13),('sourceSequenceWrappers',{'audio-1':['source']})):
            with self.assertRaises(AssertionError):wrapped.exact_report({**good,key:value},raw,wrapped=True)
        for key,value in (('sourceId',wrapped.REFERENCES['video']['masterId']),('sourceStart',3841),('length',15361),('offset',1920)):
            bad=copy.deepcopy(good);bad['tracks']['audio'][key]=value
            with self.assertRaises(AssertionError):wrapped.exact_report(bad,raw,wrapped=True)
        with self.assertRaises(AssertionError):wrapped.exact_report(good,raw,wrapped=False)
        with self.assertRaises(AssertionError):wrapped.exact_report(good,raw+b'x',wrapped=True)

    def test_native_graph_refuses_lossy_clock_or_reference_changes(self):
        good=graph();self.assertEqual(wrapped.exact_graph(good),wrapped.ROWS)
        for field,value in (('sourceIn',1/25),('duration',11/25),('start',1/25),('assetId',base.AUDIO),('fadeIn',1/25)):
            bad=copy.deepcopy(good);bad['clips'][0][field]=value
            with self.assertRaises(AssertionError):wrapped.exact_graph(bad)
        for reference,value in (('masterSlot',1),('sourceSlot',1),('sourceId',wrapped.REFERENCES['audio']['sourceId'])):
            bad=copy.deepcopy(good);bad['aafReferenceBinding']['video'][reference]=value
            with self.assertRaises(AssertionError):wrapped.exact_graph(bad)
        bad=copy.deepcopy(good);bad['aafTimecode']['startFrame']=0
        with self.assertRaises(AssertionError):wrapped.exact_graph(bad)

    def test_typed_worker_programs_fixed_and_syntax_only(self):
        compile(wrapped.AUTHOR,'<synthetic direct AAF author>','exec')
        compile(wrapped.VERIFY,'<synthetic canonical AAF oracle>','exec')
        self.assertEqual(len(wrapped.CASES),guard.WRAPPED_EXPECTED['lossCasesRefusedOnBothRoutes'])
        self.assertEqual(wrapped.CASES['extra-child'],'offline')
        self.assertEqual(len({r[k] for r in wrapped.REFERENCES.values() for k in ('masterId','sourceId')}),4)
        with patch('subprocess.run',side_effect=AssertionError('must not launch')):
            with self.assertRaises(AssertionError):wrapped.author(Path('/private/tmp'), 'arbitrary')


if __name__=='__main__':unittest.main()

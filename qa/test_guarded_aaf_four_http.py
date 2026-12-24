"""Pure fixed four-picture/four-mono HTTP witness tests; no launch."""
import copy
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from qa import aaf_http_fixture as base
from qa import aaf_four_http_fixture as four
from qa import guarded_aaf_http as guard


def proof_log(value):
    return '\n'.join([guard.PREFIX+s for s in guard.STAGES]+[guard.PROOF+json.dumps(value)])


def report(raw):
    return dict(mode='offline-cuts',revision=base.digest(raw),fps=25,length=22,compositionStartFrame=375,
                tracks={
                    'video':dict(editRate=[25,1],unit=1,sourceTotal=25,
                                 sourceId=four.REFERENCES['video']['masterId'],cuts=[
                                     dict(offset=1,length=3,sourceStart=0),dict(offset=6,length=2,sourceStart=6),
                                     dict(offset=10,length=3,sourceStart=10),dict(offset=17,length=4,sourceStart=15)]),
                    'audio':dict(editRate=[48000,1],unit=1920,sourceTotal=48000,
                                 sourceId=four.REFERENCES['audio']['masterId'],cuts=[
                                     dict(offset=0,length=5760,sourceStart=1920),dict(offset=11520,length=7680,sourceStart=7680),
                                     dict(offset=23040,length=5760,sourceStart=15360),dict(offset=34560,length=7680,sourceStart=26880)])})


def graph():
    d=base.prior_project()
    d['clips']=[dict(id=kind+str(i),kind=kind,trackId=kind[0],assetId=aid,
                     start=at/25,sourceIn=src/25,duration=span/25)
                for kind,aid in (('video',base.VIDEO),('audio',base.AUDIO))
                for i,(at,src,span) in enumerate(four.ROWS[kind])]
    d['aafTimecode']={'fps':25,'startFrame':375}
    d['aafReferenceBinding']={k:{**r,'assetId':base.VIDEO if k=='video' else base.AUDIO}
                             for k,r in four.REFERENCES.items()}
    return d


class GuardedAafFourHttp(unittest.TestCase):
    def test_three_fixed_optins_and_runner_profiles_are_separate(self):
        owned=Path('/private/tmp/aaf-http-owned-mock')
        old,new=guard.command(owned),guard.command(owned,four=True)
        self.assertEqual(old[:6],new[:6]);self.assertEqual(old[-2:],new[-2:])
        self.assertTrue(new[6].endswith('/qa/aaf_four_http_fixture.py'))
        with patch.object(guard,'configured_worker',return_value='/private/tmp/cut-aaf-qa.mock/venv/bin/python'):
            oldenv=guard.environment(owned);newenv=guard.environment(owned,four=True)
        self.assertEqual(oldenv,{k:v for k,v in newenv.items() if k!=guard.FOUR_OPT})
        self.assertEqual(newenv[guard.FOUR_OPT],'1')
        self.assertNotIn(guard.FOUR_OPT,oldenv);self.assertNotIn(guard.DIRECT_OPT,newenv)
        for kwargs in ({'direct':True,'four':True},{'four':'arbitrary'}):
            with self.assertRaises(ValueError):guard.command(owned,**kwargs)
        for oldopt in (guard.OPT,guard.DIRECT_OPT):
            with patch('sys.argv',['qa']),patch.dict('os.environ',{oldopt:'1'},clear=True):
                with self.assertRaises(SystemExit):guard.main(four=True)
        with patch('sys.argv',['qa']),patch.dict('os.environ',{guard.FOUR_OPT:'1'},clear=True):
            with self.assertRaises(SystemExit):guard.main()
            with self.assertRaises(SystemExit):guard.main(direct=True)

    def test_three_proofs_cannot_substitute_or_claim_media(self):
        log=proof_log(guard.FOUR_EXPECTED)
        self.assertEqual(guard.diagnostic(log,four=True)['proof'],guard.FOUR_EXPECTED)
        self.assertIsNone(guard.diagnostic(log)['proof'])
        self.assertIsNone(guard.diagnostic(log,direct=True)['proof'])
        self.assertIsNone(guard.diagnostic(proof_log(guard.EXPECTED),four=True)['proof'])
        self.assertIsNone(guard.diagnostic(proof_log(guard.DIRECT_EXPECTED),four=True)['proof'])
        for k in ('mediaRegistrationVerified','mediaDecodeVerified','renderVerified','adobeHostVerified','mcpVerified','browserVerified'):
            self.assertIs(guard.FOUR_EXPECTED[k],False)
            self.assertIsNone(guard.diagnostic(proof_log({**guard.FOUR_EXPECTED,k:True}),four=True)['proof'])
        for bad in (log.replace(guard.PREFIX+'native\n',''),log.replace('"pictureCuts": 4','"pictureCuts": 3',1),
                    log+'\n'+guard.MATCH+json.dumps({'route':'plan','expected':200,'actual':422}),
                    log+'\n'+guard.PROOF+json.dumps(guard.FOUR_EXPECTED)):
            self.assertIsNone(guard.diagnostic(bad,four=True)['proof'])

    def test_independent_report_refuses_discarded_cuts_reference_and_clock_loss(self):
        raw=b'synthetic report digest witness';good=report(raw)
        four.exact_report(good,raw)
        for key,value in (('compositionStartFrame',0),('length',23),('directSourceClipLanes',['video'])):
            with self.assertRaises(AssertionError):four.exact_report({**good,key:value},raw)
        for key,value in (('sourceId',four.REFERENCES['video']['masterId']),('cuts',good['tracks']['audio']['cuts'][:-1])):
            bad=copy.deepcopy(good);bad['tracks']['audio'][key]=value
            with self.assertRaises(AssertionError):four.exact_report(bad,raw)
        for key,value in (('sourceStart',26881),('length',7681),('offset',34561)):
            bad=copy.deepcopy(good);bad['tracks']['audio']['cuts'][-1][key]=value
            with self.assertRaises(AssertionError):four.exact_report(bad,raw)
        with self.assertRaises(AssertionError):four.exact_report(good,raw+b'x')

    def test_graph_refuses_missing_duplicate_and_lossy_clips_or_references(self):
        good=graph();self.assertEqual(four.exact_graph(good),four.ROWS)
        for field,value in (('sourceIn',1/25),('duration',1/25),('start',2/25),('assetId',base.AUDIO),('fadeIn',1/25)):
            bad=copy.deepcopy(good);bad['clips'][0][field]=value
            with self.assertRaises(AssertionError):four.exact_graph(bad)
        for changed in (good['clips'][:-1],good['clips'][:-1]+[good['clips'][-2]]):
            bad=copy.deepcopy(good);bad['clips']=changed
            with self.assertRaises(AssertionError):four.exact_graph(bad)
        for reference,value in (('masterSlot',1),('sourceSlot',1),('sourceId',four.REFERENCES['audio']['sourceId'])):
            bad=copy.deepcopy(good);bad['aafReferenceBinding']['video'][reference]=value
            with self.assertRaises(AssertionError):four.exact_graph(bad)
        bad=copy.deepcopy(good);bad['aafTimecode']['startFrame']=0
        with self.assertRaises(AssertionError):four.exact_graph(bad)

    def test_fixed_typed_worker_programs_syntax_only(self):
        compile(four.AUTHOR,'<synthetic eight-cut AAF author>','exec')
        compile(four.VERIFY,'<synthetic canonical AAF oracle>','exec')
        self.assertEqual(set(four.CASES),{'fifth','third-source','fade','channel','overrun','misaligned'})
        self.assertEqual(len(four.CASES),guard.FOUR_EXPECTED['lossCasesRefusedOnBothRoutes'])
        self.assertEqual(len({r[k] for r in four.REFERENCES.values() for k in ('masterId','sourceId')}),4)
        with patch('subprocess.run',side_effect=AssertionError('must not launch')):
            with self.assertRaises(AssertionError):four.author(Path('/private/tmp'), 'arbitrary')


if __name__=='__main__':unittest.main()

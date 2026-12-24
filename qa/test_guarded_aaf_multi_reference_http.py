"""Pure multi-reference guarded HTTP witness contract; never launches HTTP/worker."""
import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock,patch

from qa import aaf_http_fixture as base
from qa import aaf_multi_reference_http_fixture as multi
from qa import guarded_aaf_http as guard
from qa.test_aaf_multi_reference_binding import AUTHOR,VERIFY


def proof_log(value):
    return '\n'.join([guard.PREFIX+s for s in guard.STAGES]+[guard.PROOF+json.dumps(value)])


def report(raw,reordered=False):
    pictures=[(1,1,3,0),(6,2,3,1),(11,3,3,0),(16,4,3,1)]
    sound=[(0,1,3,0),(6,2,3,1),(12,3,3,0),(18,4,3,1)]
    def lane(kind,rate,unit,totals,rows):
        if reordered:
            a,b,*rest=rows
            rows=[(a[0],*b[1:]),(b[0],*a[1:]),*rest]
        order=[1,0] if reordered else [0,1]
        return dict(editRate=[rate,1],unit=unit,
                    sources=[dict(key=kind+'-'+str(i+1),sourceTotal=totals[idx]) for i,idx in enumerate(order)],
                    cuts=[dict(offset=at*unit,sourceStart=src*unit,length=span*unit,
                               sourceKey=kind+'-'+str(order.index(idx)+1)) for at,src,span,idx in rows])
    return dict(mode='offline-cuts',revision=base.digest(raw),fps=25,length=21,compositionStartFrame=500,
                tracks={'video':lane('video',25,1,[25,40],pictures),'audio':lane('audio',48000,1920,[48000,76800],sound)})


def graph():
    d=base.prior_project();d['assets']=[dict(id=aid) for aid in multi.MAP.values()]
    d['clips']=[dict(id=kind+str(i),kind=kind,trackId=kind[0],assetId=multi.MAP[kind+'-'+str(idx+1)],
                     start=at/25,sourceIn=src/25,duration=span/25)
                for kind in ('video','audio') for i,(at,src,span,idx) in enumerate(multi.geometry(kind))]
    d['aafTimecode']={'fps':25,'startFrame':500};d['aafReferenceBinding']=multi.binding_expected()
    return d


class GuardedAafMultiReferenceHttp(unittest.TestCase):
    def test_four_profiles_distinct_and_no_unapproved_launch(self):
        owned=Path('/private/tmp/aaf-http-owned-mock');cmd=guard.command(owned,multi=True)
        self.assertEqual(cmd[:6],guard.command(owned)[:6])
        self.assertEqual(cmd[-2:],guard.command(owned)[-2:])
        self.assertTrue(cmd[6].endswith('/qa/aaf_multi_reference_http_fixture.py'))
        with patch.object(guard,'configured_worker',return_value='/private/tmp/cut-aaf-qa.mock/venv/bin/python'):
            oldenv=guard.environment(owned);newenv=guard.environment(owned,multi=True)
        self.assertEqual(oldenv,{k:v for k,v in newenv.items() if k!=guard.MULTI_OPT})
        self.assertEqual(newenv[guard.MULTI_OPT],'1')
        for opt in (guard.DIRECT_OPT,guard.FOUR_OPT):self.assertNotIn(opt,newenv)
        for flags in ({'direct':True,'multi':True},{'four':True,'multi':True},{'multi':'arbitrary'}):
            with self.assertRaises(ValueError):guard.command(owned,**flags)
        # A different profile's opt-in is not permission for this profile.
        for opt in (guard.OPT,guard.DIRECT_OPT,guard.FOUR_OPT):
            with patch('sys.argv',['qa']),patch.dict('os.environ',{opt:'1'},clear=True):
                with self.assertRaises(SystemExit):guard.main(multi=True)

    def test_proofs_not_interchangeable_and_no_media_claim(self):
        log=proof_log(guard.MULTI_EXPECTED)
        self.assertEqual(guard.diagnostic(log,multi=True)['proof'],guard.MULTI_EXPECTED)
        for flags in ({},{'direct':True},{'four':True}):self.assertIsNone(guard.diagnostic(log,**flags)['proof'])
        for old in (guard.EXPECTED,guard.DIRECT_EXPECTED,guard.FOUR_EXPECTED):
            self.assertIsNone(guard.diagnostic(proof_log(old),multi=True)['proof'])
        for k in ('mediaRegistrationVerified','mediaDecodeVerified','renderVerified','adobeHostVerified','mcpVerified','browserVerified'):
            self.assertIs(guard.MULTI_EXPECTED[k],False)
            self.assertIsNone(guard.diagnostic(proof_log({**guard.MULTI_EXPECTED,k:True}),multi=True)['proof'])
        for bad in (log.replace(guard.PREFIX+'native\n',''),log.replace('"referenceSourcesPerLane": 2','"referenceSourcesPerLane": 1',1),
                    log+'\n'+guard.MATCH+json.dumps({'route':'plan','expected':200,'actual':422}),
                    log+'\n'+guard.PROOF+json.dumps(guard.MULTI_EXPECTED)):
            self.assertIsNone(guard.diagnostic(bad,multi=True)['proof'])

    def test_independent_report_checks_reordered_source_keys_and_clock(self):
        raw=b'synthetic report witness';good=report(raw)
        multi.exact_report(good,raw);multi.exact_report(report(raw,reordered=True),raw,reordered=True)
        with self.assertRaises(AssertionError):multi.exact_report(good,raw,reordered=True)
        for key,value in (('compositionStartFrame',0),('length',22),('referenceBindings',{})):
            with self.assertRaises(AssertionError):multi.exact_report({**good,key:value},raw)
        for key,value in (('sourceKey','audio-2'),('sourceStart',1921),('length',5761),('offset',1)):
            bad=copy.deepcopy(good);bad['tracks']['audio']['cuts'][0][key]=value
            with self.assertRaises(AssertionError):multi.exact_report(bad,raw)
        bad=copy.deepcopy(good);bad['tracks']['video']['sources'][0]['sourceTotal']=40
        with self.assertRaises(AssertionError):multi.exact_report(bad,raw)

    def test_graph_retains_binding_when_first_use_changes_and_refuses_loss(self):
        good=graph();before=copy.deepcopy(good);multi.exact_graph(good)
        changed=multi.reordered_copy(good);multi.exact_graph(changed,reordered=True)
        self.assertEqual(good,before);self.assertEqual(changed['id'],multi.EDIT_COPY)
        self.assertEqual(changed['aafReferenceBinding'],good['aafReferenceBinding'])
        for field,value in (('assetId',multi.VIDEO2),('sourceIn',2/25),('start',2/25),('duration',2/25)):
            bad=copy.deepcopy(good);bad['clips'][0][field]=value
            with self.assertRaises(AssertionError):multi.exact_graph(bad)
        for key,value in (('masterSlot',1),('sourceSlot',1),('assetId',multi.VIDEO2)):
            bad=copy.deepcopy(good);bad['aafReferenceBinding']['video'][0][key]=value
            with self.assertRaises(AssertionError):multi.exact_graph(bad)

    def test_fixed_manual_map_headers_allow_only_two_negative_variants(self):
        raw=b'x'*512
        for variant,expected in (('valid',200),('alias',422),('wrong-span',422)):
            with patch('http.client.HTTPConnection') as connection:
                conn=connection.return_value;response=Mock(status=expected)
                response.read.return_value=b'{}';response.getheader.return_value='application/json'
                conn.getresponse.return_value.__enter__.return_value=response
                multi.MultiApi(19872).plan(raw,variant)
                method,route=conn.request.call_args.args;headers=conn.request.call_args.kwargs['headers']
                self.assertEqual((method,route),('POST','/api/exchange/aaf/relink-plan'))
                self.assertEqual(headers['X-AAF-Revision'],base.digest(raw))
                self.assertNotIn('X-AAF-Video',headers);self.assertNotIn('X-AAF-Audio',headers)
                got=json.loads(headers['X-AAF-Sources']);expected_map=dict(multi.MAP)
                if variant=='alias':expected_map['video-2']=multi.VIDEO
                if variant=='wrong-span':expected_map['video-1'],expected_map['video-2']=multi.VIDEO2,multi.VIDEO
                self.assertEqual(got,expected_map)
                connection.assert_called_once_with('127.0.0.1',19872,timeout=12)
        with patch('http.client.HTTPConnection',side_effect=AssertionError('must not launch')) as conn:
            with self.assertRaises(AssertionError):multi.MultiApi(19872).plan(raw,'arbitrary')
            conn.assert_not_called()

    def test_extra_metadata_witnesses_and_no_media_or_worker_execution(self):
        compile(AUTHOR,'<independent author>','exec');compile(VERIFY,'<independent oracle>','exec')
        compile(multi.FRESH,'<independent fresh-ref oracle>','exec')
        with tempfile.TemporaryDirectory() as temp:
            media=Path(temp)/'media';media.mkdir(mode=0o700);base.stage_metadata(media)
            first=base.inventory(Path(temp));multi.stage_extra_metadata(media);after=base.inventory(Path(temp))
            self.assertEqual(len(list(media.iterdir())),8)
            self.assertTrue(all(after[k]==v for k,v in first.items()))
            self.assertEqual(json.loads((media/(multi.VIDEO2+'.json')).read_text())['rgbVideoSource'],{'fps':25,'frames':40})
            self.assertEqual(json.loads((media/(multi.AUDIO2+'.json')).read_text())['aafPcmSource'],{'samples':76800})
            self.assertIn(b'metadata-only',(media/(multi.AUDIO2+'.wav')).read_bytes())


if __name__=='__main__':unittest.main()

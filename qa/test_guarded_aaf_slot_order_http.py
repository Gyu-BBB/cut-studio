"""Pure proof contract, mock transport and author syntax; no worker/server."""
import copy
import json
from pathlib import Path
import unittest
from unittest.mock import Mock,patch

from qa import guarded_aaf_http as guard
from qa import aaf_slot_order_http_fixture as witness
from qa import aaf_http_fixture as base
from qa.test_guarded_aaf_multi_reference_http import report,proof_log


class GuardedSlotOrder(unittest.TestCase):
    def test_fixed_profile_keeps_existing_guard_and_requires_exact_opt_in(self):
        owned=Path('/private/tmp/aaf-http-owned-mock')
        cmd=guard.command(owned,slot_order=True)
        self.assertEqual(cmd[:6],guard.command(owned)[:6]);self.assertEqual(cmd[-2:],guard.command(owned)[-2:])
        self.assertTrue(cmd[6].endswith('/qa/aaf_slot_order_http_fixture.py'))
        with patch.object(guard,'configured_worker',return_value='/private/tmp/cut-aaf-qa.mock/venv/bin/python'):
            old,new=guard.environment(owned),guard.environment(owned,slot_order=True)
        self.assertEqual(old,{k:v for k,v in new.items() if k!=guard.SLOT_ORDER_OPT})
        self.assertEqual(new[guard.SLOT_ORDER_OPT],'1')
        for profile,opt in (('direct',guard.DIRECT_OPT),('four',guard.FOUR_OPT),('multi',guard.MULTI_OPT),('wrapped',guard.WRAPPED_OPT)):
            self.assertNotIn(opt,new)
            with self.assertRaises(ValueError):guard.command(owned,slot_order=True,**{profile:True})
            with patch('sys.argv',['qa']),patch.dict('os.environ',{opt:'1'},clear=True):
                with self.assertRaises(SystemExit):guard.main(slot_order=True)

    def test_fixed_proof_rejects_old_profiles_and_host_claims(self):
        log=proof_log(guard.SLOT_ORDER_EXPECTED)
        self.assertEqual(guard.diagnostic(log,slot_order=True)['proof'],guard.SLOT_ORDER_EXPECTED)
        for flags in ({},{'direct':True},{'four':True},{'multi':True},{'wrapped':True}):
            self.assertIsNone(guard.diagnostic(log,**flags)['proof'])
        for field in ('browserVerified','mcpVerified','mediaDecodeVerified','mediaRegistrationVerified','adobeHostVerified','renderVerified'):
            self.assertIsNone(guard.diagnostic(proof_log({**guard.SLOT_ORDER_EXPECTED,field:True}),slot_order=True)['proof'])
        self.assertIsNone(guard.diagnostic(log.replace(guard.PREFIX+'native\n',''),slot_order=True)['proof'])

    def test_declared_order_marker_and_canonical_report_exact(self):
        raw=b'metadata-only';canonical=report(raw);good={**canonical,'compositionSlotOrder':witness.MARKER[:]}
        witness.exact_report(good,raw,noncanonical=True);witness.exact_report(canonical,raw,noncanonical=False)
        for marker in (None,['picture','sound','timecode'],['sound','timecode'],['timecode','picture','sound']):
            bad={**canonical,'compositionSlotOrder':marker}
            with self.assertRaises(AssertionError):witness.exact_report(bad,raw,noncanonical=True)
        for field,value in (('compositionStartFrame',0),('referenceBindings',{})):
            with self.assertRaises(AssertionError):witness.exact_report({**good,field:value},raw,noncanonical=True)
        with self.assertRaises(AssertionError):witness.exact_report(good,raw,noncanonical=False)
        broken=copy.deepcopy(good);broken['tracks']['video']['cuts'][0]['sourceStart']=0
        with self.assertRaises(AssertionError):witness.exact_report(broken,raw,noncanonical=True)

    def test_old_narrow_mcp_scope_rejects_noncanonical_marker(self):
        import mcp_approved_aaf_import
        from mcp_read_store import ReadFault
        old={'mode':'offline-cuts','fps':25,'length':10,'tracks':{
            'video':dict(editRate=[25,1],unit=1,sourceTotal=25,sourceId='proof-v',offset=0,length=10,sourceStart=1),
            'audio':dict(editRate=[48000,1],unit=1920,sourceTotal=48000,sourceId='proof-a',offset=0,length=11520,sourceStart=3840)}}
        mcp_approved_aaf_import._scope(old)
        with self.assertRaisesRegex(ReadFault,'AAF_IMPORT_SCOPE'):
            mcp_approved_aaf_import._scope({**old,'compositionSlotOrder':witness.MARKER})

    def test_bound_mock_map_stale_and_malformed_only(self):
        raw=b'x'*512
        for variant,status in (('valid',200),('alias',422),('malformed',422),('stale',422)):
            with patch('http.client.HTTPConnection') as connection:
                conn=connection.return_value;response=Mock(status=status)
                response.read.return_value=b'{}';response.getheader.return_value='application/json'
                conn.getresponse.return_value.__enter__.return_value=response
                witness.MultiApi(19872).plan(raw,variant)
                method,route=conn.request.call_args.args;headers=conn.request.call_args.kwargs['headers']
                self.assertEqual((method,route),('POST','/api/exchange/aaf/relink-plan'))
                self.assertEqual(headers['X-AAF-Revision'],'0'*64 if variant=='stale' else base.digest(raw))
                expected=dict(witness.MAP)
                if variant=='alias':expected['video-2']=witness.VIDEO
                self.assertEqual(json.loads(headers['X-AAF-Sources']),expected)
                connection.assert_called_once_with('127.0.0.1',19872,timeout=12)
        with patch('http.client.HTTPConnection',side_effect=AssertionError('must not launch')) as conn:
            with self.assertRaises(AssertionError):witness.MultiApi(19872).plan(raw,'arbitrary')
            conn.assert_not_called()
        compile(witness.author_code(),'<independent slot-order author>','exec')


if __name__=='__main__':unittest.main()

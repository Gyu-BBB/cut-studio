"""Pure staged-pair and redacted-result tests; no Node worker, SDK or media."""
import ast
import base64
import json
from pathlib import Path
import subprocess
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import mcp_approved_premiere_preset as m
from mcp_read_store import ReadFault

ROOT=Path(__file__).resolve().parents[1]
RAW=b'<?xml version="1.0" encoding="UTF-8"?><PremiereData Version="3"><Test>private</Test></PremiereData>'
TOKEN='e'*32
EMPTY=dict.fromkeys(m._REFERENCE_COVERAGE,0)


def pack(before=RAW,after=RAW):
    return json.dumps({'schema':m.REFERENCE_SCHEMA,'beforeBase64':base64.b64encode(before).decode(),
                       'afterBase64':base64.b64encode(after).decode()}).encode()


def row(difference=0,opaque=0):
    return {'kind':'approved_premiere_preset_reference','status':'recorded-different' if difference else 'inconclusive' if opaque else 'recorded-match',
            'differenceCount':difference,'beforeCoverage':{**EMPTY,'opaqueEffects':opaque},'afterCoverage':EMPTY.copy(),
            'unrepresentedContent':bool(opaque),**m._REFERENCE_FLAGS}


class ReferencePair(unittest.TestCase):
    def test_pair_preserves_exact_xml_decoder_and_uses_fixed_finite_worker(self):
        before=RAW;after=RAW.replace(b'private',b'after-private')
        data=pack(before,after)
        self.assertEqual(m._reference_pair(data),[m._tree(before),m._tree(after)])
        for expected in (row(),row(3,1),row(0,1)):
            with patch.object(m.subprocess,'run',return_value=SimpleNamespace(stdout=json.dumps(expected).encode())) as run:
                self.assertEqual(m._reference(data),expected)
                args,kw=run.call_args
                self.assertEqual(args,([m.NODE,str(m.ADAPTER),'--reference'],))
                self.assertEqual(json.loads(kw.pop('input')),[m._tree(before),m._tree(after)])
                self.assertEqual(kw,dict(stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=5,check=True,
                                         env={'LANG':'en_US.UTF-8','PATH':'/usr/bin:/bin'}))
                self.assertNotIn('private',json.dumps(expected))

    def test_bad_pair_is_refused_before_worker(self):
        obj=json.loads(pack())
        bad=[b'{}',b'null',b'{"schema":"x","schema":"y"}',b'x'*(m.MAX_REFERENCE_PAIR+1),
             json.dumps({**obj,'path':'/private/unapproved'}).encode(),
             json.dumps({**obj,'beforeBase64':True}).encode(),json.dumps({**obj,'beforeBase64':'AB=='}).encode(),
             json.dumps({**obj,'afterBase64':obj['afterBase64']+'\n'}).encode(),pack(b'x'*(m.MAX_REFERENCE_XML+1)),
             pack(b''),pack(b'\xff'),pack(RAW.replace(b'<PremiereData',b'<!DOCTYPE PremiereData><PremiereData')),
             pack(RAW.replace(b'<PremiereData',b'<?other?> <PremiereData')),
             pack(RAW.replace(b'<Test>',b'<Test xmlns="">'))]
        with patch.object(m.subprocess,'run',side_effect=AssertionError('must not launch')) as run:
            for data in bad:
                with self.subTest(length=len(data)),self.assertRaisesRegex(ReadFault,'REFERENCE_INVALID_OR_UNAVAILABLE'):
                    m._reference(data)
            run.assert_not_called()

    def test_closed_result_refuses_leaks_and_inconsistent_partial_claims(self):
        self.assertEqual(m._reference_result(json.dumps(row(8192,1)).encode()),row(8192,1))
        bad=[{**row(),'status':'equivalent'},{**row(1),'differenceCount':True},{**row(),'differenceCount':8193},
             {**row(0,1),'status':'recorded-match'},{**row(0,1),'unrepresentedContent':False},
             {**row(),'beforeCoverage':{**EMPTY,'opaqueEffects':True}},
             {**row(),'beforeCoverage':{**EMPTY,'opaqueEffects':4097}},
             {**row(),'valuesReturned':True},{**row(),'pathsReturned':True},{**row(),'applied':True},
             {**row(),'actualHostVerified':True},{**row(),'wholePresetEquivalenceVerified':True},
             {**row(),'differences':[{'path':'PRIVATE'}]},{**row(),'beforeCoverage':{'label':'PRIVATE'}}]
        for value in bad:
            with self.subTest(keys=tuple(value)),self.assertRaises(ValueError):m._reference_result(json.dumps(value).encode())
        for raw in (b'',b'{}',b'x'*2049,json.dumps(row()).replace('"differenceCount": 0','"differenceCount": 1,"differenceCount": 0').encode()):
            with self.assertRaises(ValueError):m._reference_result(raw)
        with patch.object(m.subprocess,'run',side_effect=subprocess.TimeoutExpired('PRIVATE',5)):
            with self.assertRaisesRegex(ReadFault,'^PREMIERE_PRESET_REFERENCE_INVALID_OR_UNAVAILABLE$'):m._reference(pack())

    def test_store_requires_old_exact_staging_boundary(self):
        cls=m.ApprovedPremierePresetReferenceStore
        self.assertEqual(cls.__bases__,(m.ApprovedStagedReadStore,))
        self.assertEqual((cls.prefix,cls.suffix,cls.max_bytes),('PREMIERE_PRESET_REFERENCE','.json',m.MAX_REFERENCE_PAIR))
        with patch.object(cls,'__init__',return_value=None),patch.object(cls,'_approved_bytes',return_value=pack()) as get,patch.object(m,'_reference',return_value=row(2)) as compare:
            store=cls(None,None)
            self.assertEqual(store.get_approved_premiere_preset_reference(TOKEN),row(2))
            get.assert_called_once_with(TOKEN);compare.assert_called_once_with(pack())
        with patch.object(cls,'__init__',return_value=None),patch.object(cls,'_approved_bytes',side_effect=ReadFault('PREMIERE_PRESET_REFERENCE_NOT_APPROVED')),patch.object(m,'_reference') as compare:
            with self.assertRaisesRegex(ReadFault,'NOT_APPROVED'):cls(None,None).get_approved_premiere_preset_reference('a'*32)
            compare.assert_not_called()

    def test_source_route_is_separate_not_default(self):
        # Inspect source without importing or starting the MCP SDK.
        tree=ast.parse((ROOT/'cutstudio_mcp.py').read_text())
        cli=[n for n in ast.walk(tree) if isinstance(n,ast.Call) and ast.unparse(n.func)=='modes.add_argument' and n.args and isinstance(n.args[0],ast.Constant) and n.args[0].value=='--approve-premiere-preset-reference']
        self.assertEqual(len(cli),1)
        self.assertEqual({k.arg:ast.literal_eval(k.value) for k in cli[0].keywords}['nargs'],2)
        funcs=[n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name=='get_approved_premiere_preset_reference']
        self.assertEqual(len(funcs),1);self.assertEqual([a.arg for a in funcs[0].args.args],['approval_id'])
        owners=[n for n in ast.walk(tree) if isinstance(n,ast.If) and isinstance(n.test,ast.Name) and n.test.id=='allow_premiere_preset_reference']
        self.assertEqual(len(owners),1);self.assertIn(funcs[0],owners[0].body)
        self.assertIn('Explicit operator approval required',ast.unparse(owners[0]))
        route=(ROOT/'mcp_feature_routing.py').read_text()
        self.assertIn("'approve-premiere-preset-diagnostic approve-premiere-preset-reference',''",route)
        self.assertIn("('--approve-premiere-preset-reference',('get_approved_premiere_preset_reference',),'read_only',True,True,",(ROOT/'mcp_capability_report.py').read_text())

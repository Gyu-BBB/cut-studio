"""Pure exact native MLT parser plus staged store; no SDK or host execution."""
import ast
import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from mcp_mlt_elementary_plan import ApprovedMltElementaryPlanStore, assess
from mcp_read_store import ReadFault
from qa.test_mlt_elementary_import import fixture

TOKEN='a'*32
RAW=fixture()
DIGEST=hashlib.sha256(RAW).hexdigest()
ROOT=Path(__file__).resolve().parents[1]


def expected():
    # Independent literal original plan: inclusive source Out becomes exclusive.
    sources=[{'sourceOrdinal':1,'declaredFrames':12},{'sourceOrdinal':2,'declaredFrames':18}]
    cuts=[dict(zip(('sourceOrdinal','startFrame','endFrameExclusive','sourceInFrame','sourceOutFrameExclusive'),row))
          for row in ((1,3,7,2,6),(2,10,13,1,4),(1,13,15,7,9))]
    plan={'profile':'cut-studio-mlt-elementary-v1','projectSha256':DIGEST,
          'width':1280,'height':720,'fps':30,'sources':sources,'cuts':cuts,
          'gapCount':2,'frames':15,'gapTimingOnly':True,'originalPathsUsed':False,
          'sourceIdentityVerified':False,'hostVerified':False,'renderParityVerified':False}
    digest=hashlib.sha256(json.dumps(plan,sort_keys=True,separators=(',',':'),ensure_ascii=True).encode('ascii')).hexdigest()
    return dict(kind='mlt_elementary_declared_clock_plan',profile=plan['profile'],planSha256=digest,
                width=1280,height=720,fps=30,sourceCount=2,declaredSources=sources,
                cutCount=3,cutFrames=9,gapCount=2,gapFrames=6,totalFrames=15,declarationsOnly=True,
                originalPathsUsed=False,sourceIdentityVerified=False,selectedSourceClockVerified=False,
                hostVerified=False,renderParityVerified=False,projectWritten=False)


class MltMcpUnit(unittest.TestCase):
    def test_exact_aggregate_pure_no_source_or_path(self):
        with patch('mlt_elementary_import.preview',side_effect=AssertionError('native preview not allowed')), \
             patch('mlt_elementary_import.subprocess.run',side_effect=AssertionError('probe not allowed')):
            result=assess(RAW)
        self.assertEqual(result,expected())
        wire=json.dumps(result)
        for private in ('privateA.mp4','privateB.mov','originalA','originalB','timeline','sourceInFrame','cuts'):
            self.assertNotIn(private,wire)
        changed=assess(RAW.replace(b'in="2" out="5"',b'in="3" out="6"'))
        self.assertNotEqual(changed['planSha256'],result['planSha256'])
        self.assertEqual({k:v for k,v in changed.items() if k!='planSha256'},
                         {k:v for k,v in result.items() if k!='planSha256'})

    def test_reject_complete_grammar_unknown_and_external(self):
        for raw in (b'', b'x'*(128*1024+1), RAW.replace(b'<mlt>',b'<!DOCTYPE mlt><mlt>'),
                    RAW.replace(b'privateA.mp4',b'../private.mp4'), RAW.replace(b'privateA.mp4',b'https://private.mp4'),
                    RAW.replace(b'</playlist>',b'<filter/></playlist>'),
                    RAW.replace(b'</playlist>',b'<blank length="1"/></playlist>'),
                    RAW.replace(b'out="8"',b'out="12"'), RAW.replace(b'frame_rate_den="1"',b'frame_rate_den="1001"'),
                    RAW.replace(b'<property name="length">12</property>',b''),
                    RAW.replace(b'producer="originalB"',b'producer="originalA"')):
            with self.subTest(pin=hashlib.sha256(raw).hexdigest()), self.assertRaises(ValueError): assess(raw)

    def test_exact_approved_private_stage_and_stale_rejection(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            for label in ('projects','mcp-media-import'):(root/label).mkdir(mode=0o700)
            stage=root/'mcp-media-import'/(TOKEN+'.mlt');stage.write_bytes(RAW);stage.chmod(0o600)
            prior=root/'projects'/'untouched';prior.write_bytes(b'synthetic prior')
            store=ApprovedMltElementaryPlanStore(root,(TOKEN,DIGEST))
            try:
                with patch.object(store,'list_projects',side_effect=AssertionError('project not allowed')), \
                     patch.object(store,'_read',side_effect=AssertionError('project not allowed')):
                    self.assertEqual(store.get_approved_mlt_elementary_plan(TOKEN),expected())
                with self.assertRaisesRegex(ReadFault,'MLT_ELEMENTARY_PLAN_NOT_APPROVED'):
                    store.get_approved_mlt_elementary_plan('b'*32)
                stage.write_bytes(RAW+b' ')
                with self.assertRaisesRegex(ReadFault,'MLT_ELEMENTARY_PLAN_DIGEST_MISMATCH'):
                    store.get_approved_mlt_elementary_plan(TOKEN)
                stage.write_bytes(RAW);stage.chmod(0o644)
                with self.assertRaisesRegex(ReadFault,'MLT_ELEMENTARY_PLAN_SOURCE_UNAVAILABLE'):
                    store.get_approved_mlt_elementary_plan(TOKEN)
                stage.chmod(0o600)
                self.assertEqual(store.get_approved_mlt_elementary_plan(TOKEN),expected())
            finally:store.close()
            self.assertEqual(stage.read_bytes(),RAW);self.assertEqual(prior.read_bytes(),b'synthetic prior')
            self.assertEqual(set(root.iterdir()),{root/'projects',root/'mcp-media-import'})
            self.assertEqual(list(stage.parent.iterdir()),[stage])
            for token,digest in (('../private',DIGEST),(TOKEN,'0'*63)):
                with self.assertRaisesRegex(ReadFault,'INVALID_MLT_ELEMENTARY_PLAN_APPROVAL'):
                    ApprovedMltElementaryPlanStore(root,(token,digest))
            bad=RAW.replace(b'</mlt>',b'<tractor/></mlt>')
            stage.write_bytes(bad)
            with self.assertRaisesRegex(ReadFault,'MLT_ELEMENTARY_PLAN_UNSUPPORTED'):
                store=ApprovedMltElementaryPlanStore(root,(TOKEN,hashlib.sha256(bad).hexdigest()))
                try:store.get_approved_mlt_elementary_plan(TOKEN)
                finally:store.close()

    def test_exact_source_wiring_exclusive(self):
        source=(ROOT/'cutstudio_mcp.py').read_text()
        tree=ast.parse(source)
        block=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='create_mlt_elementary_plan_server')
        self.assertEqual([n.name for n in block.body if isinstance(n,ast.FunctionDef)],['get_approved_mlt_elementary_plan'])
        self.assertIsInstance(block.body[-1],ast.Return)
        self.assertIn("readOnlyHint=True,destructiveHint=False,idempotentHint=True,openWorldHint=False",ast.get_source_segment(source,block))
        main=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='main')
        gate=next(n for n in main.body if isinstance(n,ast.If) and 'approve_mlt_elementary_plan' in ast.unparse(n.test))
        self.assertIsInstance(gate.body[-1],ast.Return)
        self.assertIn('store.close()',ast.unparse(gate))
        self.assertIn("modes.add_argument('--approve-mlt-elementary-plan'",source)
        self.assertIn("'INVALID_MLT_ELEMENTARY_PLAN_ARGUMENTS'",source)
        report=(ROOT/'mcp_capability_report.py').read_text()
        self.assertIn("('--approve-mlt-elementary-plan',('get_approved_mlt_elementary_plan',),'read_only',True,False",report)
        self.assertNotIn('get_approved_mlt_elementary_plan',report.split('DEFAULT_TOOLS=',1)[1].split('class CapabilityMode',1)[0])

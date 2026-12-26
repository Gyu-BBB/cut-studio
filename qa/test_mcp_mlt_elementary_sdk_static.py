"""Pure independent witness oracle and immutable CI boundary; no SDK execution."""
import ast
import hashlib
import json
from pathlib import Path
import unittest

from mcp_mlt_elementary_plan import assess

ROOT=Path(__file__).resolve().parents[1]


class MltSdkStatic(unittest.TestCase):
    def test_oracle_and_distinct_fixture_exact(self):
        file=ROOT/'qa/test_mcp_mlt_elementary_plan_sdk.py';tree=ast.parse(file.read_text())
        selected=[]
        for n in tree.body:
            if isinstance(n,ast.Assign) and all(isinstance(t,ast.Name) and t.id=='SECRET' for t in n.targets):selected.append(n)
            if isinstance(n,ast.FunctionDef) and n.name in ('authored','sha','expected'):selected.append(n)
        env={'hashlib':hashlib,'json':json};exec(compile(ast.Module(body=selected,type_ignores=[]),str(file),'exec'),env)
        raw=env['authored']();self.assertEqual(assess(raw),env['expected'](raw))
        self.assertEqual(assess(raw)['declaredSources'],[{'sourceOrdinal':1,'declaredFrames':9},{'sourceOrdinal':2,'declaredFrames':14}])
        for modified in (raw.replace(b'</playlist>',b'<filter/></playlist>'),
                         raw.replace((env['SECRET']+'_one.mp4').encode(),b'https://never-open.invalid/private.mp4')):
            with self.assertRaises(ValueError):assess(modified)
        self.assertNotEqual(assess(raw)['planSha256'],assess(raw.replace(b'out="7"',b'out="6"'))['planSha256'])

    def test_exact_workflow_lock_and_protocol_contract(self):
        lock=(ROOT/'qa/mcp-sdk-arm64-ci-lock.txt').read_bytes()
        self.assertEqual(hashlib.sha256(lock).hexdigest(),'d46dd07ad9d0490b0078b962909e4377955929d0aee788b6c49a00660c3c4c72')
        self.assertEqual(len(lock.splitlines()),28)
        workflow=(ROOT/'.github/workflows/mcp-mlt-elementary-proof.yml').read_text()
        for token in ("branches: ['feature/mcp-mlt-elementary-sdk-206']","github.ref == 'refs/heads/feature/mcp-mlt-elementary-sdk-206'",
                      'a1240d825e2536f382e365b9af8536ef2aa547df','runs-on: macos-26','Python/3.13.17/arm64/bin/python3',
                      '--only-binary=:all:','--require-hashes','--no-index','(deny network*)','persist-credentials: false'):
            self.assertIn(token,workflow)
        self.assertNotIn('upload-artifact',workflow);self.assertNotIn('secrets.',workflow)
        code=(ROOT/'qa/test_mcp_mlt_elementary_plan_sdk.py').read_text();tree=ast.parse(code)
        child=next(ast.literal_eval(n.value) for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='CHILD' for t in n.targets))
        ast.parse(child);self.assertIn("s.bind(('127.0.0.1',0))",child);self.assertIn('errno.EPERM,errno.EACCES',child)
        self.assertIn("args=['-I','-B','-c',CHILD",code)
        self.assertIn("init.protocol_version,'2025-11-25'",code);self.assertNotIn('init.protocolVersion',code)
        harness=(ROOT/'qa/mcp_mlt_elementary_sdk_ci_proof.py').read_text();self.assertIn('and not result.skipped',harness)
        self.assertIn("'test_mcp_mlt_elementary_plan_sdk.MltProtocol.test_real_sdk_exclusive_plan_and_rejections'",harness)
        for claim in ("'sourceMediaTested': False","'nativeImportTested': False","'renderTested': False","'externalHostTested': False","'allFeatureCoverage': False"):
            self.assertIn(claim,harness)

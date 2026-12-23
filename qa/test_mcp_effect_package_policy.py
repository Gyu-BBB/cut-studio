"""PLG-05: bounded native data-only package policy preflight (no runtime)."""
import asyncio
import copy
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import effect_packages as native
from cutstudio_mcp import NativeEffectPackagePolicy
from pydantic import TypeAdapter
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession, stdio_client

FLAG='--approve-effect-package-policy'
TOOL='get_approved_effect_package_policy'
TOKEN='f'*32
BASE=json.loads((Path(__file__).resolve().parent.parent/'examples/soft-mono.cutfx.json').read_text())
BAD_FILTER=copy.deepcopy(BASE);BAD_FILTER['filters'][0]['type']='MissingSyntheticFilter'
SAMPLES=[(BASE|{'permissions':{'network':['private.invalid']}},'permission-declaration'),
         (BASE|{'script':'never-run-this-synthetic-script'},'execution-declaration'),
         (BASE|{'path':'/synthetic/private-asset'},'external-reference-declaration'),
         (BAD_FILTER,'missing-builtin'),(BASE|{'version':2},'invalid-manifest'),
         (BASE,'accepted')]
def encode(sample):return json.dumps(sample).encode('utf-8')


def seed(root,raw):
    for name in ('projects','mcp-media-import'):(root/name).mkdir(mode=0o700,exist_ok=True)
    f=root/'mcp-media-import'/(TOKEN+'.cutfx.json');f.write_bytes(raw);f.chmod(0o600)
    return f


async def get_reports(root,negative=False):
    results=[]
    for sample,reason in SAMPLES:
        raw=encode(sample);path=seed(root,raw)
        async with stdio_client(parameters(root,FLAG,TOKEN,hashlib.sha256(raw).hexdigest())) as (r,w):
            async with ClientSession(r,w,read_timeout_seconds=10) as c:
                await c.initialize()
                tools={t.name:t for t in (await c.list_tools()).tools}
                assert tools[TOOL].annotations.read_only_hint and not tools[TOOL].annotations.open_world_hint
                if negative:
                    for args,err in (({'approval_id':'a'*32},'EFFECT_PACKAGE_POLICY_NOT_APPROVED'),
                                     ({'approval_id':TOKEN,'path':'private.json'},'INVALID_EFFECT_PACKAGE_POLICY_ARGUMENTS')):
                        out=await c.call_tool(TOOL,args);assert out.is_error and err in out.model_dump_json(),out
                        assert 'private.json' not in out.model_dump_json()
                    path.write_bytes(raw+b' ')
                    out=await c.call_tool(TOOL,{'approval_id':TOKEN})
                    assert out.is_error and 'EFFECT_PACKAGE_POLICY_DIGEST_MISMATCH' in out.model_dump_json(),out
                    path.write_bytes(raw)
                out=await c.call_tool(TOOL,{'approval_id':TOKEN})
                assert not out.is_error,out
                data=TypeAdapter(NativeEffectPackagePolicy).validate_python(out.structured_content)
                assert data['reason']==reason and data['accepted']==(reason=='accepted'),data
                assert data['requiresExplicitInstallApproval']
                assert not any(data[k] for k in ('grantsPermissions','supportsExecutablePlugins','installsPackage',
                                                'executesCode','checksSandboxEnforcement'))
                for secret in ('private.invalid','never-run-this','private-asset','MissingSyntheticFilter',
                               BASE['name'],BASE['id'],str(root)):
                    assert secret not in out.model_dump_json(),out
                results.append(data)
        assert path.read_bytes()==raw
    return results


class EffectPackagePolicyQA(unittest.TestCase):
    def test_native_classifies_exact_declaration_presence_without_registry(self):
        with patch.object(native,'_registry',side_effect=AssertionError('must not read registry')):
            for sample,reason in SAMPLES:
                body=native.handle({'action':'preflight','manifest':encode(sample).decode()},None,None,None)['report']
                self.assertEqual(body['reason'],reason)
                self.assertEqual(body['accepted'],reason=='accepted')
            for text in ('{','{"version":1,"version":1}',chr(0xd800),'x'*(native.LIMIT+1)):
                self.assertEqual(native.permission_preflight(text)['reason'],'invalid-manifest')
            # Unexpected nested fields are still native rejection, even if they
            # are not one of the recognized top-level diagnostic categories.
            bad=copy.deepcopy(BASE);bad['filters'][0]['settings']['permissions']=True
            self.assertEqual(native.permission_preflight(json.dumps(bad))['reason'],'invalid-manifest')

    def test_official_staged_scope_and_typed_policy_recovery(self):
        async def run():
            with tempfile.TemporaryDirectory() as temp:
                root=Path(temp);(root/'projects').mkdir(mode=0o700)
                async with stdio_client(parameters(root)) as (r,w):
                    async with ClientSession(r,w,read_timeout_seconds=10) as c:
                        await c.initialize()
                        self.assertNotIn(TOOL,{t.name for t in (await c.list_tools()).tools})
                rows=await get_reports(root,True)
                self.assertFalse(rows[0]['accepted']);self.assertTrue(rows[-1]['accepted'])
                self.assertEqual({p.name for p in root.iterdir()},{'projects','mcp-media-import'})
        asyncio.run(run())


if __name__=='__main__':
    if len(sys.argv)==3 and sys.argv[1]=='--browser-bridge':
        print(json.dumps(asyncio.run(get_reports(Path(sys.argv[2])))))
    else:unittest.main()

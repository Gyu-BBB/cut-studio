"""PLG-01: exact installed native declaration through the official SDK."""
import asyncio,json,sys,tempfile,unittest
from pathlib import Path
from pydantic import TypeAdapter
import effect_packages as native
from mcp_capability_report import CapabilityReport,capability_report
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,stdio_client

FLAG='--approve-effect-package-manifest'
TOOL='get_approved_effect_package_manifest'
PKG='qa.private-effect'
SOURCE=Path(__file__).resolve().parents[1]/'examples'/'soft-mono.cutfx.json'


def fixture():
    doc=json.loads(SOURCE.read_bytes())
    doc.update(id=PKG,name='Private synthetic Effect',release=3)
    doc['controls'][0]['label']='Private slider Label'
    return doc


def req(doc,revision=None):
    return {'package_id':doc['id'],'expected_revision':revision or native._revision(doc)}


def scoped(root,request):
    return parameters(root,FLAG,request['package_id'],request['expected_revision'])


async def bridge(root,pkg):
    reg=root/'effect-packages-v1.json';before=reg.read_bytes()
    doc=json.loads(before)[pkg]['manifest'];request=req(doc)
    async with stdio_client(scoped(root,request)) as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=10) as c:
            await c.initialize()
            result=await c.call_tool(TOOL,request)
            if result.is_error:raise RuntimeError(result)
            assert reg.read_bytes()==before
            return result.structured_content


class PackageManifestQA(unittest.TestCase):
    def test_official_scope_stale_and_enable_status(self):
        async def run():
            root=Path(self.enterContext(tempfile.TemporaryDirectory()));(root/'projects').mkdir()
            doc=fixture();request=req(doc)
            reg=root/'effect-packages-v1.json'
            async with stdio_client(parameters(root)) as (r,w):
                async with ClientSession(r,w,read_timeout_seconds=10) as c:
                    await c.initialize();default={t.name for t in (await c.list_tools()).tools}
                    self.assertNotIn(TOOL,default)
            async with stdio_client(scoped(root,request)) as (r,w):
                async with ClientSession(r,w,read_timeout_seconds=10) as c:
                    await c.initialize()
                    tools={t.name:t for t in (await c.list_tools()).tools}
                    self.assertEqual(set(tools),default|{TOOL})
                    self.assertTrue(tools[TOOL].annotations.read_only_hint);self.assertFalse(tools[TOOL].annotations.open_world_hint)
                    for patch,code in (({'package_id':'qa.other-id'},'EFFECT_PACKAGE_NOT_APPROVED'),
                       ({'path':'private.json'},'INVALID_EFFECT_PACKAGE_MANIFEST_ARGUMENTS')):
                        bad=await c.call_tool(TOOL,request|patch)
                        self.assertTrue(bad.is_error,bad);self.assertIn(code,bad.model_dump_json())
                    reg.write_text(json.dumps({PKG:{'manifest':doc|{'release':4},'enabled':False}}))
                    bad=await c.call_tool(TOOL,request);self.assertTrue(bad.is_error,bad)
                    self.assertIn('EFFECT_PACKAGE_REVISION_MISMATCH',bad.model_dump_json())
                    for enabled in (False,True):
                        reg.write_text(json.dumps({PKG:{'manifest':doc,'enabled':enabled}}))
                        before=reg.read_bytes()
                        out=await c.call_tool(TOOL,request)
                        self.assertFalse(out.is_error,out)
                        self.assertEqual(out.structured_content,{'kind':'approved_native_effect_package_manifest',
                            'schemaVersion':1,'contract':'visual-clip','release':3,'enabled':enabled,
                            'filters':['photoGray','gaussianBlur'],'integerControls':[{'slot':1,'min':1,'max':20,'default':4}],
                            'builtinOnly':True,'signatureVerified':False,'executed':False})
                        for secret in (PKG,'Private','softness',str(root)):
                            self.assertNotIn(secret,out.model_dump_json())
                        self.assertEqual(reg.read_bytes(),before)
        asyncio.run(run())

    def test_reject_unknown_filters_and_check_catalog(self):
        row=next(x for x in TypeAdapter(CapabilityReport).validate_python(capability_report())['availableModes']
                 if x['startupFlag']==FLAG)
        self.assertEqual(row['additionalTools'],[TOOL]);self.assertFalse(row['opensMedia'])
        async def run():
            root=Path(self.enterContext(tempfile.TemporaryDirectory()));(root/'projects').mkdir()
            doc=fixture();doc['filters'][0]['type']='notRegisteredNode'
            reg=root/'effect-packages-v1.json'
            reg.write_text(json.dumps({PKG:{'manifest':doc,'enabled':False}}))
            request=req(doc)
            async with stdio_client(scoped(root,request)) as (r,w):
                async with ClientSession(r,w,read_timeout_seconds=10) as c:
                    await c.initialize()
                    bad=await c.call_tool(TOOL,request);self.assertTrue(bad.is_error,bad)
                    self.assertIn('EFFECT_PACKAGE_MANIFEST_UNSUPPORTED',bad.model_dump_json())
                    self.assertNotIn('notRegisteredNode',bad.model_dump_json())
        asyncio.run(run())


if __name__=='__main__':
    if len(sys.argv)==4 and sys.argv[1]=='--browser-bridge':
        print(json.dumps(asyncio.run(bridge(Path(sys.argv[2]),sys.argv[3]))))
    else:unittest.main()

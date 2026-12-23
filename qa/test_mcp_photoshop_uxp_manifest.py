"""PLG-03 synthetic manifest-only compatibility scope over official SDK."""
import asyncio,hashlib,json,sys,tempfile,unittest
from pathlib import Path
from pydantic import TypeAdapter
from mcp_capability_report import CapabilityReport,capability_report
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,stdio_client

TOKEN='b'*32
FLAG='--approve-photoshop-uxp-manifest'
TOOL='get_approved_photoshop_uxp_manifest'
MANIFEST={'manifestVersion':5,'id':'private.manifest.example','name':'Private plugin label','version':'1.2.3',
          'main':'never-load-fixture.html','host':{'app':'PS','minVersion':'23.3.0','data':{'apiVersion':2}},
          'entrypoints':[{'type':'panel','id':'privatePanel','label':{'default':'Private panel label'}},
                         {'type':'command','id':'privateCommand','label':'Private command label'}],
          'requiredPermissions':{'localFileSystem':'request','network':{'domains':['https://private-fixture.invalid']}}}
RAW=json.dumps(MANIFEST).encode()


def seed(root,data=RAW):
    for name in ('projects','mcp-media-import'):(root/name).mkdir(mode=0o700,exist_ok=True)
    path=root/'mcp-media-import'/(TOKEN+'.ps-uxp-manifest.json')
    path.write_bytes(data);path.chmod(0o600)
    return path


def scoped(root,data=RAW):
    return parameters(root,FLAG,TOKEN,hashlib.sha256(data).hexdigest())


async def bridge(root):
    path=seed(root);before=path.read_bytes()
    async with stdio_client(scoped(root)) as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=10) as c:
            await c.initialize()
            result=await c.call_tool(TOOL,{'approval_id':TOKEN})
            if result.is_error:raise RuntimeError(result)
            assert path.read_bytes()==before
            return result.structured_content


class PhotoshopUXPManifestQA(unittest.TestCase):
    def test_exact_readonly_scope_and_redacted_declarations(self):
        async def run():
            root=Path(self.enterContext(tempfile.TemporaryDirectory()));path=seed(root)
            async with stdio_client(parameters(root)) as (r,w):
                async with ClientSession(r,w,read_timeout_seconds=10) as c:
                    await c.initialize();default={t.name for t in (await c.list_tools()).tools}
                    self.assertNotIn(TOOL,default)
            async with stdio_client(scoped(root)) as (r,w):
                async with ClientSession(r,w,read_timeout_seconds=10) as c:
                    await c.initialize()
                    tools={t.name:t for t in (await c.list_tools()).tools}
                    self.assertEqual(set(tools),default|{TOOL});self.assertTrue(tools[TOOL].annotations.read_only_hint)
                    self.assertFalse(tools[TOOL].annotations.open_world_hint)
                    for patch,error in (({'approval_id':'d'*32},'PHOTOSHOP_UXP_MANIFEST_NOT_APPROVED'),
                                         ({'approval_id':TOKEN,'path':'private.json'},'INVALID_PHOTOSHOP_UXP_MANIFEST_ARGUMENTS')):
                        bad=await c.call_tool(TOOL,patch);self.assertTrue(bad.is_error,bad)
                        self.assertIn(error,bad.model_dump_json())
                    path.write_bytes(RAW+b' ')
                    bad=await c.call_tool(TOOL,{'approval_id':TOKEN});self.assertTrue(bad.is_error,bad)
                    self.assertIn('PHOTOSHOP_UXP_MANIFEST_DIGEST_MISMATCH',bad.model_dump_json())
                    path.write_bytes(RAW)
                    result=await c.call_tool(TOOL,{'approval_id':TOKEN})
                    self.assertFalse(result.is_error,result)
                    self.assertEqual(result.structured_content,{'kind':'photoshop_uxp_manifest_assessment',
                        'host':'PS','manifestVersion':5,'apiVersionDeclared':'2','directCompatibility':'unsupported',
                        'minimumHostVersion':'23.3.0','panelCount':1,'commandCount':1,'localFilesDeclared':'request',
                        'networkDeclared':'listed','listedDomainCount':1,'alternative':'native_track_layers_manual',
                        'executionAttempted':False,'permissionsGranted':False})
                    for private in ('Private','private.manifest','never-load','private-fixture',str(root)):
                        self.assertNotIn(private,result.model_dump_json())
            self.assertEqual(path.read_bytes(),RAW);self.assertEqual(list(path.parent.iterdir()),[path])
        asyncio.run(run())

    def test_foreign_and_bad_shapes_fail_closed(self):
        async def run():
            root=Path(self.enterContext(tempfile.TemporaryDirectory()))
            for variant in (MANIFEST|{'host':{'app':'premierepro','minVersion':'25.6.0'}}, MANIFEST|{'addon':{}},
                            MANIFEST|{'requiredPermissions':{'enableAddon':True}},
                            MANIFEST|{'host':{'app':'PS','minVersion':'23.3.0','data':{'apiVersion':True}}},
                            MANIFEST|{'manifestVersion':4}):
                data=json.dumps(variant).encode();seed(root,data)
                async with stdio_client(scoped(root,data)) as (r,w):
                    async with ClientSession(r,w,read_timeout_seconds=10) as c:
                        await c.initialize()
                        result=await c.call_tool(TOOL,{'approval_id':TOKEN})
                        self.assertTrue(result.is_error,result);self.assertIn('PHOTOSHOP_UXP_MANIFEST_UNSUPPORTED',result.model_dump_json())
        asyncio.run(run())

    def test_v4_historical_shape_and_no_guessed_api_default(self):
        import photoshop_uxp_manifest as native
        legacy={k:v for k,v in MANIFEST.items() if k!='requiredPermissions'}|{'manifestVersion':4}
        legacy['host']={'app':'PS','minVersion':'23.0.0','data':{'apiVersion':2}}
        report=native.assess(json.dumps(legacy).encode())
        self.assertEqual((report['manifestVersion'],report['apiVersionDeclared'],report['localFilesDeclared']),(4,'2','not_declared'))
        legacy['host'].pop('data')
        self.assertEqual(native.assess(json.dumps(legacy).encode())['apiVersionDeclared'],'not_declared')
        self.assertFalse(report['permissionsGranted'])
        self.assertFalse(report['executionAttempted'])

    def test_catalog_schema(self):
        row=next(x for x in TypeAdapter(CapabilityReport).validate_python(capability_report())['availableModes']
                 if x['startupFlag']==FLAG)
        self.assertEqual(row['additionalTools'],[TOOL]);self.assertTrue(row['opensMedia'])


if __name__=='__main__':
    if len(sys.argv)==3 and sys.argv[1]=='--browser-bridge':
        print(json.dumps(asyncio.run(bridge(Path(sys.argv[2])))))
    else:unittest.main()

"""PRJ-07 exact redacted project effect recovery diagnostic."""
import asyncio,json,sys,tempfile,unittest
from pathlib import Path
from mcp_read_store import SUFFIX,snapshot_revision
from mcp_project_effect_review import effect_summary
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,project,stdio_client,write

TOOL='inspect_project_effect_recovery'
SECRET='PRIVATE_RECOVERY_SENTINEL'


def doc_fixture(doc):
    clip=doc['clips'][0]
    doc['clips']=[
        clip|{'effects':[{'type':'sharpen','amount':33},{'type':'unknown-type-'+SECRET,'name':'Unknown '+SECRET},
                         'malformed',{'type':43,'name':'Broken '+SECRET}],'pluginId':'Plugin '+SECRET},
        clip|{'id':'other','start':.5,'effects':{'name':'Broken stack '+SECRET}},
        clip|{'id':'ordinary','start':1,'effects':[{'type':'privacyMosaic'},{'type':'mirrorVertical'}]}]
    return doc


def request(doc):
    return {'project_id':doc['id'],'expected_revision':snapshot_revision(doc)}


def cli(root,req):
    return parameters(root,'--scope-project-effect-review',req['project_id'],req['expected_revision'])


async def native_scope(root,req):
    async with stdio_client(cli(root,req)) as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=10) as c:
            await c.initialize()
            out=await c.call_tool(TOOL,req)
            if out.is_error:raise RuntimeError(out)
            return out.structured_content


class RecoveryEffectReviewQA(unittest.TestCase):
    def setUp(self):
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.projects=self.root/'projects';self.projects.mkdir(mode=0o700)
        self.doc=doc_fixture(project('fixture'))
        self.file=write(self.projects,'fixture',self.doc);self.before=self.file.read_bytes()

    def test_official_sdk_only_approved_revision_no_content_or_files(self):
        async def run():
            req=request(self.doc)
            async with stdio_client(parameters(self.root)) as (r,w):
                async with ClientSession(r,w,read_timeout_seconds=10) as c:
                    await c.initialize()
                    self.assertNotIn(TOOL,{t.name for t in (await c.list_tools()).tools})
            async with stdio_client(cli(self.root,req)) as (r,w):
                async with ClientSession(r,w,read_timeout_seconds=10) as c:
                    await c.initialize()
                    tools={t.name:t for t in (await c.list_tools()).tools}
                    self.assertTrue(all(t.annotations.read_only_hint for t in tools.values()))
                    self.assertFalse(tools[TOOL].annotations.open_world_hint)
                    async def reject(patch,code):
                        out=await c.call_tool(TOOL,req|patch)
                        self.assertTrue(out.is_error,out);self.assertIn(code,out.model_dump_json())
                        self.assertNotIn(SECRET,out.model_dump_json())
                    await reject({'project_id':'another'},'PROJECT_EFFECT_REVIEW_OUTSIDE_SCOPE')
                    await reject({'expected_revision':snapshot_revision(self.doc|{'name':'other'})},'PROJECT_EFFECT_REVIEW_OUTSIDE_SCOPE')
                    await reject({'path':'private-path'},'INVALID_PROJECT_EFFECT_REVIEW_ARGUMENTS')
                    self.file.write_text(json.dumps(self.doc|{'name':'changed'}))
                    await reject({},'REVISION_MISMATCH')
                    self.file.write_bytes(self.before)
                    out=await c.call_tool(TOOL,req)
                    self.assertFalse(out.is_error,out)
                    for token in (SECRET,'synthetic-asset','clip-video','malformed"',str(self.root)):
                        self.assertNotIn(token,out.model_dump_json())
                    data=out.structured_content
                    self.assertFalse(data['resourceAvailabilityChecked'])
                    self.assertEqual(data['scope'],'native_open_effect_findings')
                    self.assertEqual(data['effectFindingCount'],5)
                    self.assertEqual(data['affectedClipCount'],2)
                    self.assertEqual(data['examinedClipCount'],3)
                    self.assertEqual(data['counts'],{'unsupported_effect_type':1,'malformed_effect_entry':2,
                                   'malformed_effect_stack':1,'unavailable_plugin_reference':1})
        asyncio.run(run())
        self.assertEqual(self.file.read_bytes(),self.before)
        self.assertEqual(list(self.root.iterdir()),[self.projects])

    def test_typed_catalog_has_exact_readonly_scope(self):
        from pydantic import TypeAdapter
        from mcp_capability_report import CapabilityReport,capability_report
        report=TypeAdapter(CapabilityReport).validate_python(capability_report())
        [mode]=[row for row in report['availableModes'] if row['startupFlag']=='--scope-project-effect-review']
        self.assertEqual((mode['access'],mode['requiresExactOperatorApproval'],mode['opensMedia']),
                         ('read_only',True,False))
        self.assertEqual(mode['additionalTools'],[TOOL])

    def test_bounds_no_partial_report(self):
        doc=json.loads(self.before)
        doc['clips'][0]['effects']=[{'type':'sharpen'}]*2049
        self.file.write_text(json.dumps(doc))
        async def run():
            req=request(doc)
            async with stdio_client(cli(self.root,req)) as (r,w):
                async with ClientSession(r,w,read_timeout_seconds=10) as c:
                    await c.initialize()
                    out=await c.call_tool(TOOL,req)
                    self.assertTrue(out.is_error,out);self.assertIn('PROJECT_EFFECT_REVIEW_LIMIT',out.model_dump_json())
                    self.assertIsNone(out.structured_content)
        asyncio.run(run())
        ordinary=project('pure')
        self.assertEqual(effect_summary(ordinary)['effectFindingCount'],0)


if __name__=='__main__':
    if len(sys.argv)==4 and sys.argv[1]=='--browser-bridge':
        root,ident=Path(sys.argv[2]),sys.argv[3]
        doc=json.loads((root/'projects'/(ident+SUFFIX)).read_bytes())
        print(json.dumps(asyncio.run(native_scope(root,request(doc)))))
    else:unittest.main()

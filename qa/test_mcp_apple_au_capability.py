"""AUD-10 fixed Apple AU metadata and exact project readiness, no native worker execution."""
import asyncio,json,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from pydantic import TypeAdapter
from mcp_capability_report import CapabilityReport,capability_report
from mcp_read_store import snapshot_revision
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,project,stdio_client,write
import apple_au_capability as native

TOOL='get_approved_apple_au_capability'
FLAG='--scope-apple-au-capability'
SECRET='PRIVATE_AU_FIXTURE'

def fixture():
    base=project('fixture')
    asset={'id':'source-one','name':SECRET,'type':'audio','duration':.5,'filename':'private.wav',
           'appleEqPcmSource':{'bits':16,'frames':24000},'sourceMetadata':{'audio':[{'channels':2}]}}
    base['assets']=[asset,asset|{'id':'mono','sourceMetadata':{'audio':[{'channels':1}]}},
                    asset|{'id':'derived','appleHighpass':{'sourceId':'source-one'}},
                    asset|{'id':'too-long','appleEqPcmSource':{'bits':16,'frames':480001}}]
    base['clips']=[]
    return base

def req(doc,effect):
    return {'project_id':doc['id'],'expected_revision':snapshot_revision(doc),'effect':effect}

def scoped(root,q):
    return parameters(root,FLAG,q['project_id'],q['expected_revision'],q['effect'])

async def bridge(root,project_id):
    path=root/'projects'/(project_id+'.cutstudio.json')
    before=path.read_bytes();doc=json.loads(before)
    responses={}
    for effect in native.MODES:
        q=req(doc,effect)
        async with stdio_client(scoped(root,q)) as (r,w):
            async with ClientSession(r,w,read_timeout_seconds=10) as c:
                await c.initialize()
                result=await c.call_tool(TOOL,q)
                if result.is_error:raise RuntimeError(result)
                responses[effect]=result.structured_content
    assert path.read_bytes()==before
    return responses

class AppleAUCapabilityQA(unittest.TestCase):
    def test_exact_sdk_scope_and_redaction(self):
        async def run():
            root=Path(self.enterContext(tempfile.TemporaryDirectory()));(root/'projects').mkdir(mode=0o700)
            doc=fixture();path=write(root/'projects','fixture',doc);before=path.read_bytes()
            q=req(doc,'eq')
            async with stdio_client(parameters(root)) as (r,w):
                async with ClientSession(r,w,read_timeout_seconds=10) as c:
                    await c.initialize();default={t.name for t in (await c.list_tools()).tools}
                    self.assertNotIn(TOOL,default)
            async with stdio_client(scoped(root,q)) as (r,w):
                async with ClientSession(r,w,read_timeout_seconds=10) as c:
                    await c.initialize()
                    tools={t.name:t for t in (await c.list_tools()).tools}
                    self.assertEqual(set(tools),default|{TOOL});self.assertTrue(tools[TOOL].annotations.read_only_hint)
                    for args,err in ((q|{'effect':'highpass'},'APPLE_AU_CAPABILITY_OUTSIDE_SCOPE'),
                                     (q|{'project_id':'other'},'APPLE_AU_CAPABILITY_OUTSIDE_SCOPE'),
                                     (q|{'path':'private.wav'},'INVALID_APPLE_AU_CAPABILITY_ARGUMENTS')):
                        result=await c.call_tool(TOOL,args);self.assertTrue(result.is_error);self.assertIn(err,result.model_dump_json())
                    path.write_text(json.dumps(doc|{'name':'changed'}))
                    result=await c.call_tool(TOOL,q);self.assertTrue(result.is_error)
                    self.assertIn('REVISION_MISMATCH',result.model_dump_json())
                    path.write_bytes(before)
                    result=await c.call_tool(TOOL,q);self.assertFalse(result.is_error,result)
                    self.assertEqual(result.structured_content,{'kind':'approved_apple_au_capability','eligibleSourceCount':1,
                        'mediaInspected':False,'projectWritten':False,**native.report('eq')})
                    for private in (SECRET,'source-one','private.wav',str(root)):
                        self.assertNotIn(private,result.model_dump_json())
            self.assertEqual(path.read_bytes(),before)
        asyncio.run(run())

    def test_static_policy_refusal_no_worker_launch(self):
        with patch('apple_au_capability.os.lstat',side_effect=FileNotFoundError):
            for effect in native.MODES:
                data=native.report(effect);self.assertEqual(data['registration'],'missing');self.assertFalse(data['available'])
                self.assertFalse(data['workerExecuted'])
        with patch('apple_au_capability.apple_au_seatbelt.required',side_effect=ValueError):
            self.assertEqual(native.report('eq')['isolationPolicy'],'invalid')
            self.assertFalse(native.report('eq')['available'])
        self.assertEqual(sum(native.eligible_source(a) for a in fixture()['assets']),1)

    def test_catalog(self):
        row=next(x for x in TypeAdapter(CapabilityReport).validate_python(capability_report())['availableModes'] if x['startupFlag']==FLAG)
        self.assertEqual(row['additionalTools'],[TOOL]);self.assertFalse(row['opensMedia'])

if __name__=='__main__':
    if len(sys.argv)==4 and sys.argv[1]=='--browser-bridge':print(json.dumps(asyncio.run(bridge(Path(sys.argv[2]),sys.argv[3]))))
    else:unittest.main()

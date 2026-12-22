"""Official MCP SDK verifies exact one-shot private CMX3600 output."""
import asyncio,hashlib,json,stat,sys,tempfile,unittest
from pathlib import Path
from pydantic import TypeAdapter
from edit_preflight import snapshot_revision
from mcp_capability_report import CapabilityReport,capability_report
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,stdio_client,write

FLAG='--approve-edl-export'
TOOL='apply_approved_edl_export'
ID='private-edl-project'


def fixture(root):
    for folder in ('projects','media','mcp-package-output'):(root/folder).mkdir(mode=0o700)
    media=root/'media';assets=[]
    for slot in ('red','blue'):
        row={'id':slot,'type':'video','hasAudio':False,'width':320,'height':180,
             'name':'PRIVATE SOURCE '+slot,'duration':1,'reverseSource':{'fps':25,'frames':25}}
        (media/(slot+'.json')).write_text(json.dumps(row|{'filename':slot+'.mp4'}))
        (media/(slot+'.mp4')).write_bytes(b'not real video; this workflow must not probe it')
        assets.append(row)
    p={'id':ID,'version':1,'name':'PRIVATE PROJECT LABEL','width':1280,'height':720,'fps':25,
       'tracks':[{'id':'v','name':'PRIVATE TRACK','type':'visual'}],'assets':assets,
       'clips':[{'id':'c1','kind':'video','assetId':'red','trackId':'v','start':0,'duration':12/25,'sourceIn':2/25},
                {'id':'c2','kind':'video','assetId':'blue','trackId':'v','start':14/25,'duration':8/25,'sourceIn':3/25}]}
    file=write(root/'projects',ID,p)
    return p,file


async def bridge(root,identifier):
    path=root/'projects'/(identifier+'.cutstudio.json')
    rev=snapshot_revision(json.loads(path.read_bytes()))
    async with stdio_client(parameters(root,FLAG,identifier,rev)) as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=10) as c:
            await c.initialize()
            result=await c.call_tool(TOOL,{'project_id':identifier,'expected_revision':rev})
            if result.is_error:raise RuntimeError(result)
            return result.structured_content


class ApprovedEDLQA(unittest.TestCase):
    def test_official_approval_private_parsing_and_no_media_reads(self):
        async def run():
            root=Path(self.enterContext(tempfile.TemporaryDirectory()))
            doc,file=fixture(root);before=file.read_bytes();rev=snapshot_revision(doc)
            req={'project_id':ID,'expected_revision':rev}
            async with stdio_client(parameters(root)) as (r,w):
                async with ClientSession(r,w,read_timeout_seconds=10) as c:
                    await c.initialize();self.assertNotIn(TOOL,{x.name for x in (await c.list_tools()).tools})
            async with stdio_client(parameters(root,FLAG,ID,rev)) as (r,w):
                async with ClientSession(r,w,read_timeout_seconds=10) as c:
                    await c.initialize()
                    tools={x.name:x for x in (await c.list_tools()).tools}
                    self.assertFalse(tools[TOOL].annotations.read_only_hint)
                    self.assertFalse(tools[TOOL].annotations.open_world_hint)
                    dst=root/'mcp-package-output'
                    for patch,code in (({'path':'example.edl'},'INVALID_EDL_ARGUMENTS'),
                                       ({'project_id':'wrong'},'EDL_NOT_APPROVED')):
                        result=await c.call_tool(TOOL,req|patch)
                        self.assertTrue(result.is_error,result);self.assertIn(code,result.model_dump_json())
                    file.write_text(json.dumps(doc|{'name':'saved different'}))
                    stale=await c.call_tool(TOOL,req)
                    self.assertTrue(stale.is_error,stale);self.assertIn('REVISION_MISMATCH',stale.model_dump_json())
                    self.assertEqual(list(dst.iterdir()),[])
                    file.write_bytes(before)
                    result=await c.call_tool(TOOL,req);self.assertFalse(result.is_error,result)
                    output=result.structured_content
                    art=dst/(output['artifactId']+'.edl')
                    data=art.read_bytes()
                    self.assertEqual(hashlib.sha256(data).hexdigest(),output['sha256'])
                    self.assertEqual(stat.S_IMODE(art.stat().st_mode),0o600)
                    self.assertEqual(output['cutCount'],2)
                    self.assertIn(b'R0000002 V     C        00:00:00:03 00:00:00:11 00:00:00:14 00:00:00:22',data)
                    self.assertIn(b'FROM CLIP NAME: SOURCE_002',data)
                    self.assertNotIn(b'PRIVATE',data)
                    self.assertEqual(file.read_bytes(),before)
                    again=await c.call_tool(TOOL,req)
                    self.assertTrue(again.is_error);self.assertIn('APPROVAL_ALREADY_USED',again.model_dump_json())
                    self.assertEqual(list(dst.iterdir()),[art])
        asyncio.run(run())

    def test_unsupported_audio_or_overlap_refused(self):
        async def run():
            root=Path(self.enterContext(tempfile.TemporaryDirectory()))
            doc,file=fixture(root)
            for update in ({'start':11/25},{'audioFadeIn':1/25},{'futureEffect':{}}):
                doc['clips'][1].update(update)
                file.write_text(json.dumps(doc));rev=snapshot_revision(doc)
                async with stdio_client(parameters(root,FLAG,ID,rev)) as (r,w):
                    async with ClientSession(r,w,read_timeout_seconds=10) as c:
                        await c.initialize()
                        result=await c.call_tool(TOOL,{'project_id':ID,'expected_revision':rev})
                        self.assertTrue(result.is_error,result);self.assertIn('EDL_PLAIN_PROGRAM_REQUIRED',result.model_dump_json())
                doc['clips'][1].update({'start':14/25,'audioFadeIn':0})
            self.assertFalse(list((root/'mcp-package-output').iterdir()))
        asyncio.run(run())

    def test_catalog(self):
        report=TypeAdapter(CapabilityReport).validate_python(capability_report())
        row=next(x for x in report['availableModes'] if x['startupFlag']==FLAG)
        self.assertEqual(row['additionalTools'],[TOOL])
        self.assertFalse(row['opensMedia'])


if __name__=='__main__':
    if len(sys.argv)==4 and sys.argv[1]=='--browser-bridge':
        print(json.dumps(asyncio.run(bridge(Path(sys.argv[2]),sys.argv[3]))))
    else:unittest.main()

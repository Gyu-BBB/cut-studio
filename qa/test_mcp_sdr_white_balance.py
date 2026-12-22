"""Official MCP verification for exact paired relative COL-06 white balance."""
import asyncio
import json
from pathlib import Path
import tempfile
import unittest

from mcp_read_store import SUFFIX,snapshot_revision
from mcp_sdr_white_balance import preview_white_balance,white_balance_copy
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,PRIVATE_PATH,SECRET,project,stdio_client,write

PREVIEW='preview_sdr_white_balance'
APPLY='apply_approved_sdr_white_balance_copy'
PREVIEW_FLAG='--enable-sdr-white-balance-preview'
APPROVAL='--approve-sdr-white-balance-copy'


def arguments(doc,clip='clip-video',temperature=48,tint=-32):
    return dict(project_id=doc['id'],clip_id=clip,track_id='v1',temperature=temperature,tint=tint,
                expected_revision=snapshot_revision(doc))


def request(doc,temperature=48,tint=-32):
    r=arguments(doc,temperature=temperature,tint=tint)
    return dict(projectId=r['project_id'],clipId=r['clip_id'],trackId=r['track_id'],
                temperature=r['temperature'],tint=r['tint'],expectedRevision=r['expected_revision'])


def flags(r):
    return (APPROVAL,r['project_id'],r['clip_id'],r['track_id'],str(r['temperature']),str(r['tint']),r['expected_revision'])


class WhiteBalanceTest(unittest.TestCase):
    def setUp(self):
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.folder=self.root/'projects';self.folder.mkdir(mode=0o700)
        self.source=project('white-balance-fixture')
        self.source['tracks'][0]['locked']=False
        self.source['clips'][0].update(brightness=.15,contrast=1.1,saturation=.92,effects=[
            {'type':'sdrGrade','enabled':True,'exposure':.7,'temperature':11,'tint':-8,'highlights':20}])
        self.file=write(self.folder,self.source['id'],self.source)
        self.original=self.file.read_bytes()

    def test_pair_and_shared_strict_sdr_guard(self):
        for t,i in ((-100,100),(100,-100),(0,0),(11,0),(0,-8)):
            doc=json.loads(self.original)
            result=white_balance_copy(doc,request(doc,t,i),new_project_id='new')
            self.assertTrue(result['ok'],result)
            expected=json.loads(self.original);expected['id']='new'
            expected['clips'][0]['effects'][0].update(temperature=t,tint=i)
            self.assertEqual(result['project'],expected)
            self.assertEqual(result['revision'],snapshot_revision(expected))
        for what,code in (('empty','SDR_WHITE_BALANCE_STACK_UNSUPPORTED'),
                           ('disabled','SDR_WHITE_BALANCE_STACK_UNSUPPORTED'),
                           ('mixed','SDR_WHITE_BALANCE_STACK_UNSUPPORTED'),
                           ('malformed','SDR_WHITE_BALANCE_STACK_UNSUPPORTED'),
                           ('hdr','SDR_WHITE_BALANCE_SOURCE_UNSUPPORTED'),
                           ('mask','SDR_WHITE_BALANCE_COMPOSITE_UNSUPPORTED')):
            doc=json.loads(self.original);clip=doc['clips'][0];grade=clip['effects'][0]
            if what=='empty':clip['effects']=[]
            if what=='disabled':grade['enabled']=False
            if what=='mixed':clip['effects'].append({'type':'photoGray','enabled':True})
            if what=='malformed':grade['temperature']=1.4
            if what=='hdr':doc['assets'][0]['sourceColor']={'color_transfer':'arib-std-b67'}
            if what=='mask':clip['maskShape']='rectangle'
            self.assertEqual(preview_white_balance(doc,request(doc))['error']['code'],code)

    def test_official_preview_and_one_shot_copy(self):
        r=arguments(self.source)
        async def verify():
            async with stdio_client(parameters(self.root,PREVIEW_FLAG)) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=8) as c:
                    await c.initialize()
                    tools={t.name:t for t in (await c.list_tools()).tools}
                    self.assertTrue(tools[PREVIEW].annotations.read_only_hint)
                    self.assertNotIn(APPLY,tools)
                    response=await c.call_tool(PREVIEW,r)
                    self.assertFalse(response.is_error,response)
                    self.assertEqual(response.structured_content,{'ok':True,'kind':'sdr_white_balance_preview',
                        'projectId':self.source['id'],'revision':r['expected_revision'],'clipId':'clip-video','trackId':'v1',
                        'beforeTemperature':11,'beforeTint':-8,'targetTemperature':48,'targetTint':-32,'filesVerified':False})
                    for word in (SECRET,PRIVATE_PATH,str(self.root)):
                        self.assertNotIn(word,response.model_dump_json())
                    for extra,code in (({'temperature':11,'tint':-8},'SDR_WHITE_BALANCE_NO_CHANGE'),
                         ({'temperature':True},'INVALID_SDR_WHITE_BALANCE_PREVIEW_ARGUMENTS'),
                         ({'tint':-2.5},'INVALID_SDR_WHITE_BALANCE_PREVIEW_ARGUMENTS'),
                         ({'tint':101},'INVALID_SDR_WHITE_BALANCE_PREVIEW_ARGUMENTS'),
                         ({'temperature':-101},'INVALID_SDR_WHITE_BALANCE_PREVIEW_ARGUMENTS'),
                         ({'path':PRIVATE_PATH},'INVALID_SDR_WHITE_BALANCE_PREVIEW_ARGUMENTS')):
                        response=await c.call_tool(PREVIEW,r|extra)
                        self.assertTrue(response.is_error,response)
                        self.assertIn(code,response.model_dump_json())
                        self.assertNotIn(PRIVATE_PATH,response.model_dump_json())
            self.assertEqual(list(self.folder.iterdir()),[self.file])
            async with stdio_client(parameters(self.root,*flags(r))) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=8) as c:
                    await c.initialize()
                    async def reject(extra,code):
                        response=await c.call_tool(APPLY,r|extra)
                        self.assertTrue(response.is_error,response)
                        self.assertIn(code,response.model_dump_json())
                        self.assertNotIn(PRIVATE_PATH,response.model_dump_json())
                    for extra in ({'temperature':47},{'tint':-31},{'clip_id':'clip-title'},
                                  {'track_id':'a1'},{'expected_revision':'sha256:'+'0'*64}):
                        await reject(extra,'SDR_WHITE_BALANCE_NOT_APPROVED')
                    stale=json.loads(self.original);stale['clips'][0]['effects'][0]['exposure']=1.5
                    self.file.write_text(json.dumps(stale))
                    await reject({},'REVISION_MISMATCH')
                    self.file.write_bytes(self.original)
                    self.assertEqual(list(self.folder.iterdir()),[self.file])
                    response=await c.call_tool(APPLY,r)
                    self.assertFalse(response.is_error,response)
                    for word in (SECRET,PRIVATE_PATH,str(self.root)):
                        self.assertNotIn(word,response.model_dump_json())
                    result=response.structured_content
                    self.assertEqual(result['sourceRevision'],r['expected_revision'])
                    dest=self.folder/(result['projectId']+SUFFIX)
                    expected=json.loads(self.original);expected['id']=result['projectId']
                    expected['clips'][0]['effects'][0].update(temperature=48,tint=-32)
                    self.assertEqual(json.loads(dest.read_bytes()),expected)
                    self.assertEqual(result['revision'],snapshot_revision(expected))
                    await reject({},'APPROVAL_ALREADY_USED')
            self.assertCountEqual(self.folder.iterdir(),[self.file,dest])
        asyncio.run(verify())
        self.assertEqual(self.file.read_bytes(),self.original)


if __name__=='__main__':
    import sys
    if len(sys.argv)==3 and sys.argv[1]=='--browser-copy':
        root=Path(sys.argv[2])
        doc=json.loads((root/'projects'/'sdr-white-balance-source.cutstudio.json').read_text())
        r=arguments(doc,'target')
        async def publish():
            async with stdio_client(parameters(root,*flags(r))) as (inp,out):
                async with ClientSession(inp,out,read_timeout_seconds=8) as client:
                    await client.initialize()
                    reply=await client.call_tool(APPLY,r)
                    assert not reply.is_error,reply
                    print(json.dumps(reply.structured_content))
        asyncio.run(publish())
    else:unittest.main()

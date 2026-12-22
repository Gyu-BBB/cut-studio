"""Official MCP SDK verification for COL-03 exact native LUT detach."""
import asyncio
import json
from pathlib import Path
import tempfile
import unittest

from mcp_read_store import SUFFIX,snapshot_revision
from mcp_lut_detach import detach_copy,preview_detach
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession, PRIVATE_PATH, SECRET, project, stdio_client, write

PREVIEW='preview_lut_detach'
APPLY='apply_approved_lut_detach_copy'
PREVIEW_FLAG='--enable-lut-detach-preview'
APPROVAL='--approve-lut-detach-copy'


def arguments(doc,clip='clip-video',lut_id="a"*64):
    return dict(project_id=doc['id'],clip_id=clip,track_id='v1',expected_lut_id=lut_id,
                expected_revision=snapshot_revision(doc))


def request(doc,lut_id="a"*64):
    r=arguments(doc,lut_id=lut_id)
    return dict(projectId=r['project_id'],clipId=r['clip_id'],trackId=r['track_id'],
                expectedLutId=r['expected_lut_id'],expectedRevision=r['expected_revision'])


def flags(r):
    return (APPROVAL,r['project_id'],r['clip_id'],r['track_id'],r['expected_lut_id'],r['expected_revision'])


class LutDetachTest(unittest.TestCase):
    def setUp(self):
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.folder=self.root/'projects'
        self.folder.mkdir(mode=0o700)
        self.source=project('sharpen-fixture')
        self.source['tracks'][0]['locked']=False
        self.source['clips'][0].update(brightness=.15,contrast=1.1,saturation=.92,effects=[
            {'type':'mirrorHorizontal','enabled':True}],lutId='a'*64,lutName=SECRET)
        self.file=write(self.folder,self.source['id'],self.source)
        self.original=self.file.read_bytes()

    def test_exact_copy_preserves_every_other_field_and_rejects_noncanonical(self):
        for lut_id in ('a'*64,'1'*64):
            original=json.loads(self.original)
            original['clips'][0]['lutId']=lut_id
            result=detach_copy(original,request(original,lut_id),new_project_id='new')
            self.assertTrue(result['ok'],result)
            expect=json.loads(self.original)
            expect['id']='new'
            del expect['clips'][0]['lutId'],expect['clips'][0]['lutName']
            self.assertEqual(result['project'],expect)
            self.assertEqual(result['revision'],snapshot_revision(expect))
            self.assertFalse(result['filesVerified'])
        for what,code in (
            ('missing','LUT_DETACH_REFERENCE_MISMATCH'),('bad_name','BAD_SNAPSHOT'),
            ('unknown','LUT_DETACH_STACK_UNSUPPORTED'),('hdr','LUT_DETACH_SOURCE_UNSUPPORTED'),
            ('recoded','RETIME_UNSUPPORTED'),('mask','LUT_DETACH_COMPOSITE_UNSUPPORTED'),('locked','TRACK_LOCKED')):
            data=json.loads(self.original)
            clip=data['clips'][0]
            if what=='missing':del clip['lutId']
            if what=='bad_name':clip['lutName']=None
            if what=='unknown':clip['effects'].append({'type':'privacyMosaic','enabled':True})
            if what=='hdr':data['assets'][0]['sourceColor']={'color_transfer':'smpte2084'}
            if what=='recoded':clip['ratePercent']=150
            if what=='mask':clip['maskShape']='ellipse'
            if what=='locked':data['tracks'][0]['locked']=True
            self.assertEqual(preview_detach(data,request(data))['error']['code'],code)

    def test_official_preview_and_single_use_approved_copy(self):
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
                    self.assertEqual(response.structured_content,{'ok':True,'kind':'lut_detach_preview',
                        'projectId':self.source['id'],'revision':r['expected_revision'],'clipId':'clip-video','trackId':'v1',
                        'operation':'detach','filesVerified':False})
                    for word in (SECRET,PRIVATE_PATH,str(self.root)):
                        self.assertNotIn(word,response.model_dump_json())
                    for extra,code in (({'expected_lut_id':'b'*64},'LUT_DETACH_REFERENCE_MISMATCH'),
                         ({'expected_lut_id':True},'INVALID_LUT_DETACH_PREVIEW_ARGUMENTS'),
                         ({'expected_lut_id':PRIVATE_PATH},'INVALID_LUT_DETACH_PREVIEW_ARGUMENTS'),
                         ({'expected_lut_id':'A'*64},'INVALID_LUT_DETACH_PREVIEW_ARGUMENTS'),
                         ({'file':PRIVATE_PATH},'INVALID_LUT_DETACH_PREVIEW_ARGUMENTS')):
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
                    for extra in ({'expected_lut_id':'b'*64},{'clip_id':'clip-title'},{'track_id':'a1'},
                                  {'expected_revision':'sha256:'+'0'*64}):
                        await reject(extra,'LUT_DETACH_NOT_APPROVED')
                    stale=json.loads(self.original);stale['clips'][0]['brightness']=.2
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
                    path=self.folder/(result['projectId']+SUFFIX)
                    expected=json.loads(self.original)
                    expected['id']=result['projectId'];del expected['clips'][0]['lutId'],expected['clips'][0]['lutName']
                    self.assertEqual(json.loads(path.read_bytes()),expected)
                    self.assertEqual(result['revision'],snapshot_revision(expected))
                    await reject({},'APPROVAL_ALREADY_USED')
            self.assertCountEqual(self.folder.iterdir(),[self.file,path])
        asyncio.run(verify())
        self.assertEqual(self.file.read_bytes(),self.original)


if __name__=='__main__':
    import sys
    if len(sys.argv)==3 and sys.argv[1]=='--browser-copy':
        root=Path(sys.argv[2])
        doc=json.loads((root/'projects'/'lut-detach-source.cutstudio.json').read_text())
        r=arguments(doc,'target',doc['clips'][0]['lutId'])
        async def publish():
            async with stdio_client(parameters(root,*flags(r))) as (inp,out):
                async with ClientSession(inp,out,read_timeout_seconds=8) as client:
                    await client.initialize()
                    reply=await client.call_tool(APPLY,r)
                    assert not reply.is_error,reply
                    print(json.dumps(reply.structured_content))
        asyncio.run(publish())
    else:unittest.main()

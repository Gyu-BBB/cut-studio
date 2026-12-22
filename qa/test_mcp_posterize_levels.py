"""Official MCP SDK verification for FX-21 exact native posterize levels."""
import asyncio
import json
from pathlib import Path
import tempfile
import unittest

from mcp_read_store import SUFFIX,snapshot_revision
from mcp_posterize_levels import amount_copy,preview_amount
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession, PRIVATE_PATH, SECRET, project, stdio_client, write

PREVIEW='preview_posterize_levels'
APPLY='apply_approved_posterize_levels_copy'
PREVIEW_FLAG='--enable-posterize-levels-preview'
APPROVAL='--approve-posterize-levels-copy'


def arguments(doc,clip='clip-video',ev=5):
    return dict(project_id=doc['id'],clip_id=clip,track_id='v1',levels=ev,
                expected_revision=snapshot_revision(doc))


def request(doc,ev=5):
    r=arguments(doc,ev=ev)
    return dict(projectId=r['project_id'],clipId=r['clip_id'],trackId=r['track_id'],
                levels=r['levels'],expectedRevision=r['expected_revision'])


def flags(r):
    return (APPROVAL,r['project_id'],r['clip_id'],r['track_id'],str(r['levels']),r['expected_revision'])


class PosterizeLevelsTest(unittest.TestCase):
    def setUp(self):
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.folder=self.root/'projects'
        self.folder.mkdir(mode=0o700)
        self.source=project('sharpen-fixture')
        self.source['tracks'][0]['locked']=False
        self.source['clips'][0].update(brightness=.15,contrast=1.1,saturation=.92,effects=[
            {'type':'mirrorHorizontal','enabled':True},
            {'type':'posterize','enabled':True,'levels':32}])
        self.file=write(self.folder,self.source['id'],self.source)
        self.original=self.file.read_bytes()

    def test_exact_copy_preserves_every_other_field_and_rejects_noncanonical(self):
        for ev in (2,5,12,31):
            original=json.loads(self.original)
            result=amount_copy(original,request(original,ev),new_project_id='new')
            self.assertTrue(result['ok'],result)
            expect=json.loads(self.original)
            expect['id']='new'
            expect['clips'][0]['effects'][1]['levels']=ev
            self.assertEqual(result['project'],expect)
            self.assertEqual(result['revision'],snapshot_revision(expect))
            self.assertFalse(result['filesVerified'])
        for what,code in (
            ('empty','POSTERIZE_LEVELS_STACK_UNSUPPORTED'),('disabled','POSTERIZE_LEVELS_STACK_UNSUPPORTED'),
            ('multiple','POSTERIZE_LEVELS_STACK_UNSUPPORTED'),('unknown','POSTERIZE_LEVELS_STACK_UNSUPPORTED'),('invalid_value','POSTERIZE_LEVELS_STACK_UNSUPPORTED'),
            ('hdr','POSTERIZE_LEVELS_SOURCE_UNSUPPORTED'),('recoded','RETIME_UNSUPPORTED'),
            ('mask','POSTERIZE_LEVELS_COMPOSITE_UNSUPPORTED'),('locked','TRACK_LOCKED')):
            data=json.loads(self.original)
            clip=data['clips'][0];grade=clip['effects'][1]
            if what=='empty':clip['effects']=[]
            if what=='disabled':grade['enabled']=False
            if what=='multiple':clip['effects'].append(dict(grade))
            if what=='unknown':clip['effects'].append({'type':'lensWarp','enabled':True})
            if what=='invalid_value':grade['levels']=5.75
            if what=='hdr':data['assets'][0]['sourceColor']={'color_transfer':'smpte2084'}
            if what=='recoded':clip['ratePercent']=150
            if what=='mask':clip['maskShape']='ellipse'
            if what=='locked':data['tracks'][0]['locked']=True
            self.assertEqual(preview_amount(data,request(data))['error']['code'],code)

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
                    self.assertEqual(response.structured_content,{'ok':True,'kind':'posterize_levels_preview',
                        'projectId':self.source['id'],'revision':r['expected_revision'],'clipId':'clip-video','trackId':'v1',
                        'effectIndex':1,'beforeLevels':32,'targetLevels':5,'filesVerified':False})
                    for word in (SECRET,PRIVATE_PATH,str(self.root)):
                        self.assertNotIn(word,response.model_dump_json())
                    for extra,code in (({'levels':32},'POSTERIZE_LEVELS_NO_CHANGE'),
                         ({'levels':True},'INVALID_POSTERIZE_LEVELS_PREVIEW_ARGUMENTS'),
                         ({'levels':5.4},'INVALID_POSTERIZE_LEVELS_PREVIEW_ARGUMENTS'),
                         ({'levels':33},'INVALID_POSTERIZE_LEVELS_PREVIEW_ARGUMENTS'),
                         ({'file':PRIVATE_PATH},'INVALID_POSTERIZE_LEVELS_PREVIEW_ARGUMENTS')):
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
                    for extra in ({'levels':6},{'clip_id':'clip-title'},{'track_id':'a1'},
                                  {'expected_revision':'sha256:'+'0'*64}):
                        await reject(extra,'POSTERIZE_LEVELS_NOT_APPROVED')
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
                    expected['id']=result['projectId'];expected['clips'][0]['effects'][1]['levels']=5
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
        doc=json.loads((root/'projects'/'posterize-levels-source.cutstudio.json').read_text())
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

"""Official MCP SDK verification for COL-02 exact native contrast and saturation pair."""
import asyncio
import json
from pathlib import Path
import tempfile
import unittest

from mcp_read_store import SUFFIX,snapshot_revision
from mcp_color_controls import controls_copy,preview_controls
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession, PRIVATE_PATH, SECRET, project, stdio_client, write

PREVIEW='preview_color_controls'
APPLY='apply_approved_color_controls_copy'
PREVIEW_FLAG='--enable-color-controls-preview'
APPROVAL='--approve-color-controls-copy'


def arguments(doc,clip='clip-video',contrast_percent=120,saturation_percent=0):
    return dict(project_id=doc['id'],clip_id=clip,track_id='v1',contrast_percent=contrast_percent,saturation_percent=saturation_percent,
                expected_revision=snapshot_revision(doc))


def request(doc,contrast_percent=120,saturation_percent=0):
    r=arguments(doc,contrast_percent=contrast_percent,saturation_percent=saturation_percent)
    return dict(projectId=r['project_id'],clipId=r['clip_id'],trackId=r['track_id'],
                contrastPercent=r['contrast_percent'],saturationPercent=r['saturation_percent'],expectedRevision=r['expected_revision'])


def flags(r):
    return (APPROVAL,r['project_id'],r['clip_id'],r['track_id'],str(r['contrast_percent']),str(r['saturation_percent']),r['expected_revision'])


class ColorControlsTest(unittest.TestCase):
    def setUp(self):
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.folder=self.root/'projects'
        self.folder.mkdir(mode=0o700)
        self.source=project('sharpen-fixture')
        self.source['tracks'][0]['locked']=False
        self.source['clips'][0].update(brightness=.15,contrast=1.1,saturation=.92,effects=[
            {'type':'mirrorHorizontal','enabled':True},
            {'type':'posterize','enabled':True,'levels':19}])
        self.file=write(self.folder,self.source['id'],self.source)
        self.original=self.file.read_bytes()

    def test_exact_copy_preserves_every_other_field_and_rejects_noncanonical(self):
        for contrast_percent,saturation_percent in ((50,0),(51,200),(150,1),(100,42),(120,0)):
            original=json.loads(self.original)
            result=controls_copy(original,request(original,contrast_percent,saturation_percent),new_project_id='new')
            self.assertTrue(result['ok'],result)
            expect=json.loads(self.original)
            expect['id']='new'
            expect['clips'][0].update(contrast=contrast_percent/100,saturation=saturation_percent/100)
            self.assertEqual(result['project'],expect)
            self.assertEqual(result['revision'],snapshot_revision(expect))
            self.assertFalse(result['filesVerified'])
        for what,code in (
            ('malformed','COLOR_CONTROLS_STACK_UNSUPPORTED'),('unknown','COLOR_CONTROLS_STACK_UNSUPPORTED'),
            ('invalid_value','BAD_SNAPSHOT'),('hdr','COLOR_CONTROLS_SOURCE_UNSUPPORTED'),
            ('recoded','RETIME_UNSUPPORTED'),('mask','COLOR_CONTROLS_COMPOSITE_UNSUPPORTED'),('locked','TRACK_LOCKED')):
            data=json.loads(self.original)
            clip=data['clips'][0]
            if what=='malformed':clip['effects'][1]['levels']=19.2
            if what=='unknown':clip['effects'].append({'type':'lensWarp','enabled':True})
            if what=='invalid_value':clip['saturation']=False
            if what=='hdr':data['assets'][0]['sourceColor']={'color_transfer':'smpte2084'}
            if what=='recoded':clip['ratePercent']=150
            if what=='mask':clip['maskShape']='ellipse'
            if what=='locked':data['tracks'][0]['locked']=True
            self.assertEqual(preview_controls(data,request(data))['error']['code'],code)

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
                    self.assertEqual(response.structured_content,{'ok':True,'kind':'color_controls_preview',
                        'projectId':self.source['id'],'revision':r['expected_revision'],'clipId':'clip-video','trackId':'v1',
                        'beforeScalars':{'contrast':1.1,'saturation':.92},'targetPercent':{'contrast':120,'saturation':0},'filesVerified':False})
                    for word in (SECRET,PRIVATE_PATH,str(self.root)):
                        self.assertNotIn(word,response.model_dump_json())
                    for extra,code in (({'contrast_percent':110,'saturation_percent':92},'COLOR_CONTROLS_NO_CHANGE'),
                         ({'contrast_percent':True},'INVALID_COLOR_CONTROLS_PREVIEW_ARGUMENTS'),
                         ({'saturation_percent':0.4},'INVALID_COLOR_CONTROLS_PREVIEW_ARGUMENTS'),
                         ({'contrast_percent':151},'INVALID_COLOR_CONTROLS_PREVIEW_ARGUMENTS'),
                         ({'file':PRIVATE_PATH},'INVALID_COLOR_CONTROLS_PREVIEW_ARGUMENTS')):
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
                    for extra in ({'contrast_percent':121},{'saturation_percent':1},{'clip_id':'clip-title'},{'track_id':'a1'},
                                  {'expected_revision':'sha256:'+'0'*64}):
                        await reject(extra,'COLOR_CONTROLS_NOT_APPROVED')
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
                    expected['id']=result['projectId'];expected['clips'][0].update(contrast=1.2,saturation=0.0)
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
        doc=json.loads((root/'projects'/'color-controls-source.cutstudio.json').read_text())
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

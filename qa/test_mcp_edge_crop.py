"""Official MCP SDK verification for MSK-01 exact native static mask geometry."""
import asyncio
import json
from pathlib import Path
import tempfile
import unittest

from mcp_read_store import SUFFIX,snapshot_revision
from mcp_edge_crop import crop_copy,preview_crop
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession, PRIVATE_PATH, SECRET, project, stdio_client, write

PREVIEW='preview_edge_crop'
APPLY='apply_approved_edge_crop_copy'
PREVIEW_FLAG='--enable-edge-crop-preview'
APPROVAL='--approve-edge-crop-copy'


BASE={'left':2,'right':4,'top':3,'bottom':5}
TARGET={'left':10,'right':20,'top':15,'bottom':25}


def arguments(doc,clip='clip-video',settings=TARGET):
    return {'project_id':doc['id'],'clip_id':clip,'track_id':'v1','left':settings['left'],
            'right':settings['right'],'top':settings['top'],'bottom':settings['bottom'],
            'expected_revision':snapshot_revision(doc)}


def request(doc,settings=TARGET):
    r=arguments(doc,settings=settings)
    return {'projectId':r['project_id'],'clipId':r['clip_id'],'trackId':r['track_id'],
            **settings,'expectedRevision':r['expected_revision']}


def flags(r):
    return (APPROVAL,r['project_id'],r['clip_id'],r['track_id'],
            *(str(r[k]) for k in ('left','right','top','bottom')),r['expected_revision'])


def mutate(doc,settings):
    for k,n in zip(('left','right','top','bottom'),('cropLeft','cropRight','cropTop','cropBottom')):
        doc['clips'][0][n]=settings[k]/100


class EdgeCropTest(unittest.TestCase):
    def setUp(self):
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.folder=self.root/'projects'
        self.folder.mkdir(mode=0o700)
        self.source=project('sharpen-fixture')
        self.source['tracks'][0]['locked']=False
        self.source['assets'][0]['type']='image'
        self.source['clips'][0].update(kind='image',sourceIn=0,brightness=.15,contrast=1.1,saturation=.92,
            cropLeft=.02,cropRight=.04,cropTop=.03,cropBottom=.05,scale=.95,rotation=12,
            effects=[{'type':'photoGray','enabled':True}])
        self.file=write(self.folder,self.source['id'],self.source)
        self.original=self.file.read_bytes()

    def test_exact_copy_preserves_every_other_field_and_rejects_noncanonical(self):
        for settings in (TARGET,BASE|{"top":0,"left":0},BASE|{"bottom":45,"right":45}):
            original=json.loads(self.original)
            result=crop_copy(original,request(original,settings),new_project_id='new')
            self.assertTrue(result['ok'],result)
            expect=json.loads(self.original)
            expect['id']='new'
            mutate(expect,settings)
            self.assertEqual(result['project'],expect)
            self.assertEqual(result['revision'],snapshot_revision(expect))
            self.assertFalse(result['filesVerified'])
        for what,code in (
            ('mask','EDGE_CROP_COMPOSITE_UNSUPPORTED'),('linked','LINKED_MEDIA'),
            ('unknown','EDGE_CROP_STACK_UNSUPPORTED'),('invalid_value','BAD_SNAPSHOT'),
            ('hdr','EDGE_CROP_SOURCE_UNSUPPORTED'),('recoded','RETIME_UNSUPPORTED'),
            ('complex','EDGE_CROP_COMPOSITE_UNSUPPORTED'),('locked','TRACK_LOCKED')):
            data=json.loads(self.original)
            clip=data['clips'][0]
            if what=='mask':clip['maskShape']='rectangle'
            if what=='linked':clip['avPeerId']='clip-audio'
            if what=='unknown':clip['effects']=[{'type':'privacyMosaic','enabled':True}]
            if what=='invalid_value':clip['cropTop']=1.25
            if what=='hdr':data['assets'][0]['sourceColor']={'color_transfer':'smpte2084'}
            if what=='recoded':clip['ratePercent']=150
            if what=='complex':clip['maskKeys']=[{'x':.5}]
            if what=='locked':data['tracks'][0]['locked']=True
            self.assertEqual(preview_crop(data,request(data))['error']['code'],code)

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
                    self.assertEqual(response.structured_content,{'ok':True,'kind':'edge_crop_preview',
                        'projectId':self.source['id'],'revision':r['expected_revision'],'clipId':'clip-video','trackId':'v1',
                        'beforeScalars':{'left':.02,'right':.04,'top':.03,'bottom':.05},'targetPercent':TARGET,'filesVerified':False})
                    for word in (SECRET,PRIVATE_PATH,str(self.root)):
                        self.assertNotIn(word,response.model_dump_json())
                    for extra,code in (({'left':2,'right':4,'top':3,'bottom':5},'EDGE_CROP_NO_CHANGE'),
                         ({'right':True},'INVALID_EDGE_CROP_PREVIEW_ARGUMENTS'),
                         ({'top':50.4},'INVALID_EDGE_CROP_PREVIEW_ARGUMENTS'),
                         ({'bottom':46},'INVALID_EDGE_CROP_PREVIEW_ARGUMENTS'),
                         ({'file':PRIVATE_PATH},'INVALID_EDGE_CROP_PREVIEW_ARGUMENTS')):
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
                    for extra in ({'left':11},{'right':21},{'top':16},{'bottom':26},{'clip_id':'clip-title'},{'track_id':'a1'},
                                  {'expected_revision':'sha256:'+'0'*64}):
                        await reject(extra,'EDGE_CROP_NOT_APPROVED')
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
                    expected['id']=result['projectId'];mutate(expected,TARGET)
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
        doc=json.loads((root/'projects'/'edge-crop-source.cutstudio.json').read_text())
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

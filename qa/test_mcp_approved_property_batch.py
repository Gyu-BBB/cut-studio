"""Official SDK proof for mixed transform/audio atomic property copies."""
import asyncio
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from mcp_read_store import ReadFault, SUFFIX, snapshot_revision
from mcp_split_copy_store import ApprovedPropertyBatchStore
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession, PRIVATE_PATH, SECRET, project, stdio_client, write

PREVIEW='preview_property_batch'
APPLY='apply_approved_property_batch_copy'

def cli(root,project_id,edits,revision):
    return parameters(root,'--approve-property-batch-copy',project_id,revision,json.dumps(edits))


async def preview_apply(root,project_id,edits,revision):
    async with stdio_client(cli(root,project_id,edits,revision)) as (recv,send):
        async with ClientSession(recv,send,read_timeout_seconds=10) as client:
            await client.initialize()
            req={'project_id':project_id,'edits':edits,'expected_revision':revision}
            plan=await client.call_tool(PREVIEW,req)
            saved=await client.call_tool(APPLY,req)
            if plan.is_error or saved.is_error:raise RuntimeError(f'{plan} {saved}')
            assert plan.structured_content['changes']==saved.structured_content['changes']
            return saved.structured_content


class PropertyBatchQA(unittest.TestCase):
    def setUp(self):
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.folder=self.root/'projects';self.folder.mkdir(mode=0o700)
        self.doc=project('fixture')
        self.doc['tracks'][0]['locked']=False
        # The existing text row is preserved but not exposed; keep it off the
        # edited clip's interval so the native ordinary-visual planner accepts.
        self.doc['clips'][1]|={'start':8}
        self.doc['tracks'].append({'id':'a2','type':'audio'})
        a=self.doc['assets'][0]
        self.doc['assets'].append(a|{'id':'tone','type':'audio','hasAudio':True,'width':0,'height':0})
        self.doc['clips'].append({'id':'clip-tone','assetId':'tone','trackId':'a2','kind':'audio',
                                  'duration':1,'sourceIn':0,'start':0})
        self.file=write(self.folder,'fixture',self.doc);self.orig=self.file.read_bytes()
        self.rev=snapshot_revision(self.doc)
        v={'clip_id':'clip-video','track_id':'v1'}
        a={'clip_id':'clip-tone','track_id':'a2'}
        self.edits=[v|{'op':'scale','scale_percent':50},
                    a|{'op':'audio_fades','fade_in_frames':9,'fade_out_frames':6},
                    v|{'op':'position','x_percent':25,'y_percent':50},
                    v|{'op':'rotation','rotation_degrees':20},
                    a|{'op':'volume','volume_percent':60},
                    v|{'op':'opacity','opacity_percent':55}]

    def test_official_sdk_matches_preview_and_atomically_applies_independent_edits(self):
        async def run():
            req={'project_id':'fixture','edits':self.edits,'expected_revision':self.rev}
            async with stdio_client(parameters(self.root,'--enable-property-batch-preview')) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=10) as c:
                    await c.initialize()
                    tools={tool.name:tool for tool in (await c.list_tools()).tools}
                    self.assertTrue(tools[PREVIEW].annotations.read_only_hint)
                    self.assertNotIn(APPLY,tools)
                    reply=await c.call_tool(PREVIEW,req)
                    self.assertFalse(reply.is_error,reply)
                    for secret in (PRIVATE_PATH,SECRET,str(self.root)):
                        self.assertNotIn(secret,reply.model_dump_json())
                    reviewed=reply.structured_content
                    dup=await c.call_tool(PREVIEW,req|{'edits':self.edits+[self.edits[0]]})
                    self.assertTrue(dup.is_error,dup)
                    self.assertIn('PROPERTY_BATCH_ITEM_REJECTED:7:DUPLICATE_FIELD',dup.model_dump_json())
            self.assertEqual(list(self.folder.iterdir()),[self.file])
            async with stdio_client(cli(self.root,'fixture',self.edits,self.rev)) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=10) as c:
                    await c.initialize()
                    async def reject(alt,code):
                        reply=await c.call_tool(APPLY,req|alt)
                        self.assertTrue(reply.is_error,reply)
                        self.assertIn(code,reply.model_dump_json())
                        self.assertNotIn(PRIVATE_PATH,reply.model_dump_json())
                    await reject({'edits':list(reversed(self.edits))},'PROPERTY_BATCH_NOT_APPROVED')
                    await reject({'edits':[self.edits[0]|{'scale_percent':True}]},'INVALID_PROPERTY_BATCH_COPY_ARGUMENTS')
                    await reject({'edits':[self.edits[0]|{'path':PRIVATE_PATH}]},'INVALID_PROPERTY_BATCH_COPY_ARGUMENTS')
                    self.file.write_text(json.dumps(self.doc|{'name':'changed synthetic model'}))
                    await reject({},'REVISION_MISMATCH')
                    self.file.write_bytes(self.orig)
                    ok=await c.call_tool(APPLY,req)
                    self.assertFalse(ok.is_error,ok)
                    for secret in (PRIVATE_PATH,SECRET,str(self.root)):
                        self.assertNotIn(secret,ok.model_dump_json())
                    result=ok.structured_content
                    self.assertEqual(result['affectedClipCount'],2)
                    self.assertEqual(result['changes'],reviewed['changes'])
                    expected=json.loads(self.orig)
                    expected['id']=result['projectId']
                    expected['clips'][0].update(scale=.5,x=.25,y=.5,rotation=20,opacity=.55)
                    expected['clips'][-1].update(audioFadeIn=.3,audioFadeOut=.2,volume=.6)
                    dest=self.folder/(result['projectId']+SUFFIX)
                    self.assertEqual(json.loads(dest.read_bytes()),expected)
                    self.assertEqual(result['revision'],snapshot_revision(expected))
                    await reject({},'APPROVAL_ALREADY_USED')
            self.assertCountEqual(self.folder.iterdir(),[self.file,dest])
        asyncio.run(run())
        self.assertEqual(self.file.read_bytes(),self.orig)

    def test_title_batch_coalesces_exact_native_fields(self):
        self.doc['clips'][1]|={'textAlign':'center','color':'#ffffff'}
        write(self.folder,'fixture',self.doc)
        original=self.file.read_bytes()
        rev=snapshot_revision(self.doc)
        title={'clip_id':'clip-title','track_id':'v1'}
        steps=[title|{'op':'title_alignment','text_align':'left'},title|{'op':'title_color','color_hex':'#aabbcc'}]
        result=asyncio.run(preview_apply(self.root,'fixture',steps,rev))
        self.assertEqual(result['affectedClipCount'],1)
        self.assertEqual([c['target'] for c in result['changes']],[{'textAlign':'left'},{'color':'#aabbcc'}])
        expected=json.loads(original)
        expected['id']=result['projectId']
        expected['clips'][1].update(textAlign='left',color='#aabbcc')
        self.assertEqual(json.loads((self.folder/(result['projectId']+SUFFIX)).read_bytes()),expected)
        self.assertEqual(self.file.read_bytes(),original)

    def test_fail_second_step_or_collision_never_creates_partial_result(self):
        edits=self.edits[:2]
        edits[1]=edits[1]|{'fade_out_frames':16}
        store=ApprovedPropertyBatchStore(self.root,'fixture',edits,self.rev)
        self.addCleanup(store.close)
        with self.assertRaisesRegex(ReadFault,'^PROPERTY_BATCH_ITEM_REJECTED:2:AUDIO_FADE_TOO_LONG$'):
            store.apply_approved_property_batch_copy('fixture',edits,self.rev)
        self.assertEqual(list(self.folder.iterdir()),[self.file])
        store=ApprovedPropertyBatchStore(self.root,'fixture',self.edits,self.rev)
        self.addCleanup(store.close)
        prior=self.folder/('a'*32+SUFFIX);prior.write_bytes(b'prior private copy')
        with patch('mcp_split_copy_store.uuid4',side_effect=[SimpleNamespace(hex=ch*32) for ch in 'ab']):
            with self.assertRaisesRegex(ReadFault,'^COPY_NAME_CONFLICT$'):
                store.apply_approved_property_batch_copy('fixture',self.edits,self.rev)
        self.assertCountEqual(self.folder.iterdir(),[self.file,prior])
        self.assertEqual(prior.read_bytes(),b'prior private copy')
        self.assertEqual(self.file.read_bytes(),self.orig)


if __name__=='__main__':
    if len(sys.argv)==5 and sys.argv[1]=='--browser-bridge':
        root,ident,edits=Path(sys.argv[2]),sys.argv[3],json.loads(sys.argv[4])
        p=json.loads((root/'projects'/(ident+SUFFIX)).read_bytes())
        print(json.dumps(asyncio.run(preview_apply(root,ident,edits,snapshot_revision(p)))))
    else:
        unittest.main()

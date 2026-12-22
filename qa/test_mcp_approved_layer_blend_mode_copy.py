"""Official MCP image blend mode without disclosing synthetic asset metadata."""
import asyncio
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from mcp_read_store import ReadFault, SUFFIX, snapshot_revision
from mcp_layer_blend_mode import ApprovedLayerBlendModeCopyStore,layer_blend_mode_copy
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ROOT, ClientSession, PRIVATE_PATH, SECRET, project, stdio_client, write

PREVIEW='preview_layer_blend_mode'
APPLY='apply_approved_layer_blend_mode_copy'


class LayerBlendModeQA(unittest.TestCase):
    def setUp(self):
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.folder=self.root/'projects'
        self.folder.mkdir(mode=0o700)
        self.source=project('fixture')
        self.source['tracks'][0]['locked']=False
        self.source['clips'][1].update(kind='image',assetId='still-png',
            blendMode='screen')
        self.source['assets'].append(dict(id='still-png',type='image',name=f'Protected synthetic {SECRET} {PRIVATE_PATH}',width=320,height=180))
        self.file=write(self.folder,'fixture',self.source)
        self.original=self.file.read_bytes()
        self.r=dict(project_id='fixture',clip_id='clip-title',track_id='v1',blend_mode='multiply',
                    expected_revision=snapshot_revision(self.source))

    def test_exact_values_preserve_every_other_field(self):
        model=json.loads(self.original)
        for i,align in enumerate(['multiply','overlay','normal','screen']):
            dest=f'case{i}'
            result=layer_blend_mode_copy(model,dict(projectId=model['id'],clipId='clip-title',trackId='v1',
                              blendMode=align,expectedRevision=snapshot_revision(model)),new_project_id=dest)
            self.assertTrue(result['ok'],result)
            expected=json.loads(json.dumps(model))
            expected['id']=dest
            if align=='normal':expected['clips'][1].pop('blendMode',None)
            else:expected['clips'][1]['blendMode']=align
            self.assertEqual(result['project'],expected)
            model=result['project']

    def test_official_sdk_exact_approval_without_text_or_original_changes(self):
        async def run():
            async with stdio_client(parameters(self.root,'--enable-layer-blend-mode-preview')) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=8) as client:
                    await client.initialize()
                    tools={t.name:t for t in (await client.list_tools()).tools}
                    self.assertTrue(tools[PREVIEW].annotations.read_only_hint)
                    self.assertNotIn(APPLY,tools)
                    reply=await client.call_tool(PREVIEW,self.r)
                    self.assertFalse(reply.is_error,reply)
                    proof=reply.structured_content
                    self.assertEqual((proof['beforeBlendMode'],proof['targetBlendMode']),('screen','multiply'))
                    for word in (SECRET,PRIVATE_PATH,'Protected synthetic',str(self.root)):
                        self.assertNotIn(word,reply.model_dump_json())
                    for extra,code in (({'clip_id':'clip-video'},'UNSUPPORTED_KIND'),
                         ({'blend_mode':'screen'},'LAYER_BLEND_MODE_NO_CHANGE'),
                         ({'blend_mode':'unknown'},'INVALID_LAYER_BLEND_MODE_PREVIEW_ARGUMENTS'),
                         ({'blend_mode':'Multiply'},'INVALID_LAYER_BLEND_MODE_PREVIEW_ARGUMENTS'),
                         ({'text':PRIVATE_PATH},'INVALID_LAYER_BLEND_MODE_PREVIEW_ARGUMENTS')):
                        reply=await client.call_tool(PREVIEW,self.r|extra)
                        self.assertTrue(reply.is_error,reply)
                        self.assertIn(code,reply.model_dump_json())
                        self.assertNotIn(PRIVATE_PATH,reply.model_dump_json())
            flags=('--approve-layer-blend-mode-copy','fixture','clip-title','v1','multiply',self.r['expected_revision'])
            async with stdio_client(parameters(self.root,*flags)) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=8) as client:
                    await client.initialize()
                    async def reject(extra,code):
                        reply=await client.call_tool(APPLY,self.r|extra)
                        self.assertTrue(reply.is_error,reply)
                        self.assertIn(code,reply.model_dump_json())
                        self.assertNotIn(PRIVATE_PATH,reply.model_dump_json())
                    for extra in ({'clip_id':'clip-video'},{'blend_mode':'overlay'},{'track_id':'a1'},
                                  {'expected_revision':'sha256:'+'0'*64}):
                        await reject(extra,'LAYER_BLEND_MODE_NOT_APPROVED')
                    for extra in ({'blend_mode':True},{'blend_mode':12},{'text':PRIVATE_PATH}):
                        await reject(extra,'INVALID_LAYER_BLEND_MODE_COPY_ARGUMENTS')
                    stale=json.loads(self.original)
                    stale['clips'][1]['opacity']=.67
                    self.file.write_text(json.dumps(stale))
                    await reject({},'REVISION_MISMATCH')
                    self.file.write_bytes(self.original)
                    reply=await client.call_tool(APPLY,self.r)
                    self.assertFalse(reply.is_error,reply)
                    for word in (SECRET,PRIVATE_PATH,'Protected synthetic',str(self.root)):
                        self.assertNotIn(word,reply.model_dump_json())
                    result=reply.structured_content
                    for key in ('clipId','trackId','beforeBlendMode','targetBlendMode'):
                        self.assertEqual(result[key],proof[key])
                    dest=self.folder/(result['projectId']+SUFFIX)
                    expected=json.loads(self.original)
                    expected['id']=result['projectId']
                    expected['clips'][1]['blendMode']='multiply'
                    saved=json.loads(dest.read_bytes())
                    self.assertEqual(saved,expected)
                    self.assertEqual(result['revision'],snapshot_revision(saved))
                    await reject({},'APPROVAL_ALREADY_USED')
            self.assertCountEqual(self.folder.iterdir(),[self.file,dest])
        asyncio.run(run())
        self.assertEqual(self.file.read_bytes(),self.original)

    def test_caption_dynamic_missing_blend_mode_and_collision(self):
        store=ApprovedLayerBlendModeCopyStore(self.root,tuple(self.r.values()))
        self.addCleanup(store.close)
        sentinel=self.root/'guard'
        sentinel.write_bytes(b'untouched')
        dest=self.folder/('a'*32+SUFFIX)
        dest.symlink_to(sentinel)
        with patch('mcp_layer_blend_mode.uuid4',side_effect=[SimpleNamespace(hex=ch*32) for ch in 'ab']):
            with self.assertRaisesRegex(ReadFault,'^COPY_NAME_CONFLICT$'):
                store.apply(**self.r)
        self.assertTrue(dest.is_symlink())
        self.assertEqual(sentinel.read_bytes(),b'untouched')
        self.assertEqual(self.file.read_bytes(),self.original)
        for restricted,code in (('locked','TRACK_LOCKED'),('caption','UNSUPPORTED_KIND'),
                                ('animated','LAYER_BLEND_COMPOSITE_UNSUPPORTED'),('missing','LAYER_BLEND_MODE_UNAVAILABLE')):
            model=json.loads(self.original)
            clip=model['clips'][1]
            if restricted=='locked':model['tracks'][0]['locked']=True
            if restricted=='caption':model['tracks'][0]['role']='caption'
            if restricted=='animated':clip['transformKeys']={'opacity':[{'t':0,'v':1}]}
            if restricted=='missing':clip['blendMode']='unknown'
            self.file.write_text(json.dumps(model))
            req=self.r|{'expected_revision':snapshot_revision(model)}
            store=ApprovedLayerBlendModeCopyStore(self.root,tuple(req.values()))
            self.addCleanup(store.close)
            with self.assertRaisesRegex(ReadFault,'^'+code+'$'):
                store.apply(**req)
        self.assertCountEqual(self.folder.iterdir(),[self.file,dest])



if __name__=='__main__':
    import sys
    if len(sys.argv)==3 and sys.argv[1]=='--browser-copy':
        root=Path(sys.argv[2])
        src=json.loads((root/'projects'/'layer-blend-source.cutstudio.json').read_bytes())
        rev=snapshot_revision(src)
        async def publish():
            approval=('--approve-layer-blend-mode-copy','layer-blend-source','target','v1','multiply',rev)
            async with stdio_client(parameters(root,*approval)) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=8) as client:
                    await client.initialize()
                    reply=await client.call_tool(APPLY,dict(project_id='layer-blend-source',clip_id='target',track_id='v1',
                                                 blend_mode='multiply',expected_revision=rev))
                    assert not reply.is_error,reply
                    print(json.dumps(reply.structured_content))
        asyncio.run(publish())
    else:
        unittest.main()

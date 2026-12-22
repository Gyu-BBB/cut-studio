"""Targeted official SDK and atomic native visual preset export tests."""
import asyncio
import json
from pathlib import Path
import stat
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from mcp_native_visual_preset import NAME,SUFFIX,ApprovedNativeVisualPresetStore
from mcp_read_store import ReadFault,snapshot_revision
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,PRIVATE_PATH,SECRET,project,stdio_client,write

PREVIEW='preview_native_visual_preset'
APPLY='apply_approved_native_visual_preset'


def request(doc,clip_id='clip-video',track='v1'):
    return dict(project_id=doc['id'],clip_id=clip_id,track_id=track,expected_revision=snapshot_revision(doc))


class NativeVisualPresetQA(unittest.TestCase):
    def setUp(self):
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.projects=self.root/'projects';self.out=self.root/'mcp-render-output'
        for d in (self.projects,self.out):d.mkdir(mode=0o700)
        self.doc=project('fixture');self.doc['tracks'][0]['locked']=False
        self.doc['clips'][0].update(effects=[{'type':'posterize','levels':7,'enabled':True},
            {'type':'mirrorHorizontal','enabled':True},{'type':'photoGray','enabled':False}],contrast=1.04)
        self.source=write(self.projects,'fixture',self.doc);self.raw=self.source.read_bytes()

    def test_sdk_scoped_exact_native_export(self):
        async def run():
            args=request(self.doc)
            async with stdio_client(parameters(self.root,'--enable-native-visual-preset-preview')) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=8) as client:
                    await client.initialize()
                    tools={t.name for t in (await client.list_tools()).tools}
                    self.assertNotIn(APPLY,tools)
                    reply=await client.call_tool(PREVIEW,args)
                    self.assertFalse(reply.is_error,reply)
                    self.assertEqual(reply.structured_content['effectCount'],3)
                    self.assertEqual(list(self.out.iterdir()),[])
                    for key in (PRIVATE_PATH,SECRET,'posterize','mirrorHorizontal',str(self.root)):
                        self.assertNotIn(key,reply.model_dump_json())
            async with stdio_client(parameters(self.root,'--approve-native-visual-preset',*args.values())) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=8) as client:
                    await client.initialize()
                    async def reject(patch_,code):
                        reply=await client.call_tool(APPLY,args|patch_)
                        self.assertTrue(reply.is_error,reply)
                        self.assertIn(code,reply.model_dump_json())
                    await reject({'clip_id':'clip-title'},'VISUAL_PRESET_EXPORT_NOT_APPROVED')
                    await reject({'path':PRIVATE_PATH},'INVALID_VISUAL_PRESET_EXPORT_ARGUMENTS')
                    self.source.write_text(json.dumps(self.doc|{'name':'changed'}))
                    await reject({},'REVISION_MISMATCH')
                    self.assertEqual(list(self.out.iterdir()),[])
                    self.source.write_bytes(self.raw)
                    reply=await client.call_tool(APPLY,args)
                    self.assertFalse(reply.is_error,reply)
                    for key in (PRIVATE_PATH,SECRET,'posterize','mirrorHorizontal',str(self.root),'.cutpreset.json'):
                        self.assertNotIn(key,reply.model_dump_json())
                    f=self.out/(reply.structured_content['exportId']+SUFFIX)
                    self.assertEqual(stat.S_IMODE(f.stat().st_mode),0o600)
                    p=json.loads(f.read_bytes())
                    self.assertEqual(p['name'],NAME)
                    self.assertEqual(p['schema'],'cut-studio.visual-preset')
                    self.assertEqual(p['settings']['effects'],self.doc['clips'][0]['effects'])
                    self.assertEqual(p['settings']['contrast'],1.04)
                    self.assertTrue(f.read_bytes().endswith(b'\n'))
                    await reject({},'APPROVAL_ALREADY_USED')
                    self.assertEqual(list(self.out.iterdir()),[f])
        asyncio.run(run())
        self.assertEqual(self.source.read_bytes(),self.raw)

    def test_unsupported_filter_and_atomic_output_collision(self):
        args=request(self.doc)
        store=ApprovedNativeVisualPresetStore(self.root,tuple(args.values()));self.addCleanup(store.close)
        target=self.out/('a'*32+SUFFIX);target.write_bytes(b'existing')
        with patch('mcp_native_visual_preset.uuid4',side_effect=[SimpleNamespace(hex=x*32) for x in 'ab']):
            with self.assertRaisesRegex(ReadFault,'^VISUAL_PRESET_OUTPUT_CONFLICT$'):
                store.apply(**args)
        self.assertEqual(target.read_bytes(),b'existing')
        self.assertEqual(list(self.out.iterdir()),[target])
        unsupported=json.loads(self.raw)
        unsupported['clips'][0]['effects'][0]={'type':'lensWarp','enabled':True}
        self.source.write_text(json.dumps(unsupported))
        other=ApprovedNativeVisualPresetStore(self.root,tuple(request(unsupported).values()));self.addCleanup(other.close)
        with self.assertRaisesRegex(ReadFault,'^VISUAL_PRESET_UNSUPPORTED_STACK$'):
            other.apply(**request(unsupported))
        self.assertEqual(list(self.out.iterdir()),[target])


if __name__=='__main__':
    import sys
    if len(sys.argv)==3 and sys.argv[1]=='--browser-export':
        root=Path(sys.argv[2])
        doc=json.loads((root/'projects'/'visual-preset-source.cutstudio.json').read_bytes())
        args=request(doc,doc['clips'][0]['id'],doc['clips'][0]['trackId'])
        async def publish():
            async with stdio_client(parameters(root,'--approve-native-visual-preset',*args.values())) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=8) as client:
                    await client.initialize()
                    reply=await client.call_tool(APPLY,args)
                    assert not reply.is_error,reply
                    print(json.dumps(reply.structured_content))
        asyncio.run(publish())
    else:unittest.main()

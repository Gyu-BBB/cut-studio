"""Exercise the dedicated range-plan MCP mode using synthetic native records."""
import asyncio
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from test_mcp_readonly import (ClientSession, StdioServerParameters, stdio_client,
                              MCPError, ROOT, SECRET, PRIVATE_PATH, project, write)
from mcp_range_plan_store import RangePlanStore
from mcp_read_store import ReadFault, snapshot_revision

TOOL = 'preview_range_render'
FLAG = '--enable-range-plan'


def args(project, start=0, end=1, preset='mp4'):
    return dict(project_id=project['id'],start_frame=start,end_frame_exclusive=end,preset=preset,
                expected_revision=snapshot_revision(project))


def parameters(root, *flags):
    return StdioServerParameters(command=sys.executable,
        args=['-B',str(ROOT/'cutstudio_mcp.py'),'--data-root',str(root),*flags],
        env={'PYTHONDONTWRITEBYTECODE':'1'})


async def bridge(root, input_args):
    async with stdio_client(parameters(root,FLAG)) as (recv,send):
        async with ClientSession(recv,send,read_timeout_seconds=8) as c:
            await c.initialize()
            out=await c.call_tool(TOOL,input_args)
            assert not out.is_error, out
            return out.structured_content


class RangePlanTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name)
        self.data=self.root/'data'
        self.projects=self.data/'projects'
        self.projects.mkdir(parents=True)
        self.media=self.data/'media'
        self.media.mkdir()
        self.asset={'id':'synthetic-asset','type':'video','duration':3.0,'name':SECRET,
                    'hasAudio':True,'width':640,'height':360,'url':PRIVATE_PATH}
        self.source=project('demo') | {'assets':[self.asset.copy()]}
        self.source['clips'].pop() # Fixture audio clip lacks an asset; keep timed video and text.
        self.file=write(self.projects,'demo',self.source)
        self.original=self.media/'synthetic-asset.mp4'
        # Deliberately NOT decodable: successful plans must not attest content.
        self.original.write_bytes(b'synthetic bytes not a codec stream')
        self.sidecar=self.media/'synthetic-asset.json'
        self.write_metadata()
        self.request=args(self.source)

    def tearDown(self):
        self.tmp.cleanup()

    def write_metadata(self, **change):
        self.sidecar.write_text(json.dumps(self.asset | {'filename':self.original.name} | change))

    def store(self):
        store=RangePlanStore(self.data)
        self.addCleanup(store.close)
        return store

    def test_actual_sdk_default_and_optional(self):
        before={p:p.read_bytes() for p in (self.file,self.sidecar,self.original)}
        async def run():
            for flags in ((),(FLAG,)):
                async with stdio_client(parameters(self.data,*flags)) as (recv,send):
                    async with ClientSession(recv,send,read_timeout_seconds=8) as c:
                        await c.initialize()
                        tools={t.name:t for t in (await c.list_tools()).tools}
                        baseline={'list_projects','get_timeline','get_timeline_guides','get_track_states','get_track_gaps','get_caption_export_diagnostics','get_clip_details','preview_split','preview_split_batch','preview_trim','preview_trim_batch','preview_reduce_edit_batch','preview_delete_clip','preview_move_clip','preview_duplicate_clip','preview_duplicate_clip_batch'}
                        self.assertEqual(set(tools),baseline|({TOOL} if flags else set()))
                        if not flags:
                            try:self.assertTrue((await c.call_tool(TOOL,self.request)).is_error)
                            except MCPError:pass
                            continue
                        hint=tools[TOOL].annotations
                        self.assertTrue(hint.read_only_hint)
                        self.assertFalse(hint.destructive_hint)
                        self.assertFalse(hint.open_world_hint)
                        self.assertTrue(hint.idempotent_hint)
                        async def call(req,code=None):
                            out=await c.call_tool(TOOL,req)
                            msg=out.model_dump_json()
                            for forbidden in (SECRET,PRIVATE_PATH,self.asset['id'],self.original.name,str(self.data)):
                                self.assertNotIn(forbidden,msg)
                            if code:
                                self.assertTrue(out.is_error,out)
                                self.assertIn(code,msg)
                            else:
                                self.assertFalse(out.is_error,out)
                            return out.structured_content
                        preview=await call(self.request)
                        self.assertEqual(preview['range'],{'startFrame':0,'endFrameExclusive':1,'frameCount':1,
                                          'duration':{'numerator':1,'denominator':30}})
                        self.assertEqual(preview['readiness'],'metadata_only')
                        self.assertIs(preview['createdJob'],False)
                        self.assertEqual(preview['potentialVisualClipCount'],1)
                        self.assertEqual(preview['potentialAudioClipCount'],1)
                        self.assertEqual(preview['output']['videoCodec'],'h264')
                        self.assertEqual(preview['output']['audioCodec'],'aac')
                        prores=await call(self.request | {'preset':'prores422'})
                        self.assertEqual(prores['output']['videoCodec'],'prores422')
                        self.assertEqual(prores['output']['audioCodec'],'pcm_s24le')
                        for extra in ('filename','path','verified_asset_ids','project','output'):
                            await call(self.request | {extra:PRIVATE_PATH},'INVALID_RANGE_PLAN_ARGUMENTS')
                        await call(self.request | {'project_id':PRIVATE_PATH},'INVALID_RANGE_PLAN_ARGUMENTS')
                        await call(self.request | {'preset':'hevc'},'INVALID_RANGE_PLAN_ARGUMENTS')
                        await call(self.request | {'start_frame':False},'INVALID_RANGE_PLAN_ARGUMENTS')
                        await call(self.request | {'end_frame_exclusive':0},'INVALID_RANGE')
                        await call(self.request | {'expected_revision':'sha256:'+'0'*64},'REVISION_MISMATCH')
                        self.original.unlink()
                        await call(self.request,'MISSING_SOURCE')
                        self.original.write_bytes(before[self.original])
                        os.replace(write(self.root,'demo',self.source|{'name':'later save'}),self.file)
                        await call(self.request,'REVISION_MISMATCH')
                        self.file.write_bytes(before[self.file])
        asyncio.run(run())
        self.assertEqual(before,{p:p.read_bytes() for p in before})
        self.assertFalse((self.data/'exports').exists())
        self.assertCountEqual(self.projects.iterdir(),[self.file])
        self.assertCountEqual(self.media.iterdir(),[self.sidecar,self.original])

    def test_original_and_sidecar_file_safety(self):
        store=self.store()
        private=self.root/'private.mp4';private.write_bytes(b'private')
        self.original.unlink();self.original.symlink_to(private)
        with self.assertRaisesRegex(ReadFault,'^MISSING_SOURCE$'):
            store.preview_range_render(**self.request)
        self.original.unlink();os.link(private,self.original)
        with self.assertRaisesRegex(ReadFault,'^MISSING_SOURCE$'):
            store.preview_range_render(**self.request)
        self.original.unlink();os.mkfifo(self.original)
        with self.assertRaisesRegex(ReadFault,'^MISSING_SOURCE$'):
            store.preview_range_render(**self.request)
        self.original.unlink();self.original.write_bytes(b'seed')
        for row,code in (({'filename':'../private.mp4'},'SOURCE_METADATA_INVALID'),
                         ({'filename':'private.mp4'},'SOURCE_METADATA_INVALID'),
                         ({'filename':PRIVATE_PATH},'SOURCE_METADATA_INVALID'),
                         ({'filename':self.asset['id']+'.proxy.mp4'},'SOURCE_METADATA_INVALID'),
                         ({'duration':2},'SOURCE_METADATA_MISMATCH')):
            self.write_metadata(**row)
            with self.assertRaisesRegex(ReadFault,'^'+code+'$'):
                store.preview_range_render(**self.request)
        self.sidecar.write_text(' '*(16*1024+1))
        with self.assertRaisesRegex(ReadFault,'^SOURCE_METADATA_INVALID$'):
            store.preview_range_render(**self.request)
        self.sidecar.unlink();self.sidecar.symlink_to(private)
        with self.assertRaisesRegex(ReadFault,'^SOURCE_METADATA_INVALID$'):
            store.preview_range_render(**self.request)
        self.assertEqual(private.read_bytes(),b'private')

    def test_pinned_roots_and_second_saved_revision(self):
        store=self.store()
        media_before=self.root/'media-original'
        self.media.rename(media_before)
        self.media.symlink_to(self.root)
        with self.assertRaisesRegex(ReadFault,'^PROJECT_ROOT_UNAVAILABLE$'):
            self.store()
        self.assertTrue(store.preview_range_render(**self.request)['ok'])
        original=store._verified_inventory
        def mutate_in_window(assets):
            result=original(assets)
            os.replace(write(self.root,'demo',self.source|{'name':'during inventory'}),self.file)
            return result
        with patch.object(store,'_verified_inventory',side_effect=mutate_in_window):
            with self.assertRaisesRegex(ReadFault,'^REVISION_MISMATCH$'):
                store.preview_range_render(**self.request)

    def test_media_read_forbidden_and_no_worker(self):
        store=self.store()
        real_open=os.open
        def sidecar_only(path, flags, *args, **kw):
            self.assertIn(path,('demo.cutstudio.json','synthetic-asset.json'))
            self.assertFalse(flags & (os.O_CREAT | os.O_TRUNC | os.O_APPEND | os.O_RDWR | os.O_WRONLY))
            return real_open(path,flags,*args,**kw)
        with patch('mcp_read_store.os.open',side_effect=sidecar_only):
            with patch('subprocess.Popen',side_effect=AssertionError('unexpected process')):
                self.assertTrue(store.preview_range_render(**self.request)['ok'])
        # No need for a caller attestation or sidecar for an actual text-only project.
        text=self.source|{'assets':[],'clips':[self.source['clips'][1]]}
        write(self.projects,'demo',text)
        self.assertTrue(store.preview_range_render(**args(text,start=15,end=16))['ok'])

    def test_cannot_mix_copy_launch_with_read_only_range_plan(self):
        p=parameters(self.data,FLAG,'--approve-split-copy','demo','clip-video','6',self.request['expected_revision'])
        run=subprocess.run([p.command,*p.args],capture_output=True,timeout=5)
        self.assertEqual(run.returncode,2)
        self.assertEqual(run.stdout,b'')
        self.assertIn(b'not allowed with argument',run.stderr)


if __name__=='__main__':
    if len(sys.argv)==4 and sys.argv[1]=='--browser-bridge':
        sys.stdout.write(json.dumps(asyncio.run(bridge(sys.argv[2],json.loads(sys.argv[3])))))
    else:
        unittest.main()

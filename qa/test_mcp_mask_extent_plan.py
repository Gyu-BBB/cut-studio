"""Actual native protected state and exclusive official SDK plan acceptance."""
import asyncio
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

import mask_extent_store as native
import mask_extent_workbench as core
from mask_extent_render import FFMPEG,FFPROBE
from native_tone import encode
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,stdio_client

TOOL='inspect_approved_mask_extent_plan'
TOKEN='a'*32
KEYS=[dict(t=0,x=.5,y=.5,width=.25,height=.75),dict(t=2,x=.5,y=.5,width=.75,height=.25)]

class ProtectedExtentPlanQA(unittest.TestCase):
    def test_exact_native_revision_no_source_or_ordinary_access(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            # Actual native protected source registration and append-only save.
            png=encode(32,24,b'\x00',bytes([33,100,220,255])*32*24)
            source=native.register_source(root,png,'png',FFMPEG,FFPROBE)
            p=native.new_project(root,dict(assetId=source['assetId'],sourceToken=source['sourceToken'],
                    sourceInFrame=0,durationFrames=3,shape='rectangle',keys=KEYS,approve=True))
            p=native.save_project(root,dict(projectId=p['id'],expectedRevision=1,shape='ellipse',keys=KEYS,approve=True))
            self.assertEqual(p,native.open_project(root,p['id']))
            record=root/native.ROOT/(p['id']+'.2.json')
            original=record.read_bytes();digest=hashlib.sha256(original).hexdigest()
            source_dir=root/native.SOURCE_ROOT
            source_bytes={q.name:q.read_bytes() for q in source_dir.iterdir()}
            hidden=root/'temporarily-unavailable-source'
            source_dir.rename(hidden)
            # No ordinary project directory, no media directory, no protected
            # source directory. Real SDK must still operate at exact approval.
            self.assertFalse((root/'projects').exists() or (root/'media').exists() or source_dir.exists())
            async def go():
                # Default host on a different empty fixture never advertises
                # this protected tool; protected host never exposes default tools.
                with tempfile.TemporaryDirectory() as ordinary:
                    ordinary=Path(ordinary);(ordinary/'projects').mkdir(mode=0o700)
                    async with stdio_client(parameters(ordinary)) as (r,w):
                        async with ClientSession(r,w,read_timeout_seconds=10) as c:
                            await c.initialize()
                            self.assertNotIn(TOOL,{t.name for t in (await c.list_tools()).tools})
                async with stdio_client(parameters(root,'--approve-mask-extent-plan',TOKEN,p['id'],'2',digest)) as (r,w):
                    async with ClientSession(r,w,read_timeout_seconds=10) as c:
                        await c.initialize()
                        tools={t.name:t for t in (await c.list_tools()).tools}
                        self.assertEqual(set(tools),{TOOL})
                        self.assertTrue(tools[TOOL].annotations.read_only_hint)
                        self.assertFalse(tools[TOOL].annotations.open_world_hint)
                        async def call(args,error=None):
                            result=await c.call_tool(TOOL,args)
                            wire=result.model_dump_json()
                            for private in (str(root),TOKEN,p['id'],source['assetId'],source['sourceToken'],digest,'DO_NOT_ECHO'):
                                self.assertNotIn(private,wire)
                            if error:self.assertTrue(result.is_error,result);self.assertIn(error,wire)
                            else:self.assertFalse(result.is_error,result)
                            return result.structured_content
                        await call({'approval_id':TOKEN,'path':'DO_NOT_ECHO'},'INVALID_EXTENT_PLAN_ARGUMENTS')
                        await call({'approval_id':'b'*32},'EXTENT_PLAN_NOT_APPROVED')
                        out=await call({'approval_id':TOKEN})
                        self.assertEqual(out,core.plan(p['document'])|{'revision':2,'geometryKeys':KEYS,'sourceBindingRechecked':False})
                        self.assertEqual(core.sample(p['document'],1),dict(x=.5,y=.5,width=.5,height=.5))
                        record.write_bytes(original+b' ')
                        await call({'approval_id':TOKEN},'EXTENT_PLAN_DOCUMENT_CHANGED')
                        record.write_bytes(original)
                        stash=record.with_suffix('.stash');record.rename(stash);record.symlink_to(stash.name)
                        try:await call({'approval_id':TOKEN},'EXTENT_PLAN_DOCUMENT_UNAVAILABLE')
                        finally:record.unlink();stash.rename(record)
                        record.chmod(0o644)
                        try:await call({'approval_id':TOKEN},'EXTENT_PLAN_DOCUMENT_UNAVAILABLE')
                        finally:record.chmod(0o600)
                        self.assertEqual(await call({'approval_id':TOKEN}),out)
                        # Save through actual native path after restoring source.
                        hidden.rename(source_dir)
                        new=native.save_project(root,dict(projectId=p['id'],expectedRevision=2,shape='rectangle',keys=KEYS,approve=True))
                        self.assertEqual(new['revision'],3)
                        source_dir.rename(hidden)
                        await call({'approval_id':TOKEN},'EXTENT_PLAN_REVISION_CHANGED')
                        return out
            asyncio.run(go())
            self.assertEqual(record.read_bytes(),original)
            self.assertEqual({q.name:q.read_bytes() for q in hidden.iterdir()},source_bytes)
            self.assertFalse((root/'projects').exists() or (root/'media').exists() or (root/'exports').exists())
            self.assertEqual(len(list((root/native.ROOT).iterdir())),3)
            print('Official SDK protected mode only; exact native revision 2 and independent geometry; tamper/link/mode/stale refusals; no media or ordinary project root.')

if __name__=='__main__':unittest.main()

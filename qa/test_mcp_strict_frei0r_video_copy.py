"""SDK bridge for fixed strict worker on explicitly disposable synthetic video."""
import asyncio
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import frei0r_video
from native_tone import ToneError
from mcp_read_store import snapshot_revision,SUFFIX
from test_mcp_readonly import ClientSession,stdio_client,PRIVATE_PATH
from test_mcp_approved_copy import parameters

FLAG='--approve-strict-frei0r-video-copy'
TOOL='apply_approved_strict_frei0r_video_copy'


async def sdk(root,pid,cid,tid,aid):
    p=root/'projects'/(pid+SUFFIX);original=p.read_bytes();rev=snapshot_revision(json.loads(original))
    m=root/'media'/(aid+'.mp4');raw=m.read_bytes();digest=hashlib.sha256(raw).hexdigest()
    base={'project_id':pid,'clip_id':cid,'track_id':tid,'expected_revision':rev}
    before=set((root/'projects').iterdir())
    def config(policy,sha=digest):
        cfg=parameters(root,FLAG,pid,cid,tid,aid,rev,sha)
        cfg.env={'PYTHONDONTWRITEBYTECODE':'1','CUT_STUDIO_FREI0R_REQUIRE_SEATBELT':policy}
        return cfg
    # MCP copy itself rejects unconfined policy before any worker can run.
    async with stdio_client(config('0')) as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=10) as c:
            await c.initialize()
            bad=await c.call_tool(TOOL,base)
            assert bad.is_error and 'FREI0R_STRICT_PROOF_UNAVAILABLE' in bad.model_dump_json(),bad
    assert set((root/'projects').iterdir())==before
    async with stdio_client(config('1','0'*64)) as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=10) as c:
            await c.initialize()
            bad=await c.call_tool(TOOL,base)
            assert bad.is_error and 'FREI0R_COPY_DIGEST_MISMATCH' in bad.model_dump_json(),bad
    assert set((root/'projects').iterdir())==before
    async with stdio_client(config('1')) as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=20) as c:
            await c.initialize()
            tools={t.name:t for t in (await c.list_tools()).tools}
            assert not tools[TOOL].annotations.read_only_hint and not tools[TOOL].annotations.open_world_hint
            for wrong in (base|{'path':PRIVATE_PATH},base|{'clip_id':'other'}):
                bad=await c.call_tool(TOOL,wrong)
                assert bad.is_error and PRIVATE_PATH not in bad.model_dump_json()
            result=await c.call_tool(TOOL,base)
            assert not result.is_error,result
            data=result.structured_content
            assert data['strictSeatbeltRequired'] and data['sourceDigestPinned'] and data['workerVerified']
            assert not data['createsDerivedMedia'] and digest not in result.model_dump_json()
            once=await c.call_tool(TOOL,base)
            assert once.is_error and 'APPROVAL_ALREADY_USED' in once.model_dump_json()
    assert p.read_bytes()==original and m.read_bytes()==raw
    assert (root/'projects'/(data['projectId']+SUFFIX)).exists()
    return data


class StrictFreiGuard(unittest.TestCase):
    def test_indivisible_guard_and_relink_refusal(self):
        import server
        import project_package
        record={'enabled':True,'requiredSourceSha256':'a'*64}
        clip={'kind':'video','assetId':'asset','frei0rVideoInvert':record}
        self.assertEqual(frei0r_video.normalize_inversion(clip),record)
        self.assertTrue(frei0r_video.inversion_active(clip))
        self.assertEqual(frei0r_video.strict_source_digest(clip),'a'*64)
        self.assertFalse(frei0r_video.inversion_active({'frei0rVideoInvert':record|{'enabled':False}}))
        self.assertEqual(frei0r_video.normalize_inversion({'frei0rVideoInvert':True,'frei0rSeatbeltSourceSha256':'a'*64}),record)
        self.assertIs(frei0r_video.normalize_inversion({'frei0rVideoInvert':True}),True)
        for invalid in ({'enabled':True},{'enabled':True,'requiredSourceSha256':'invalid'}):
            with self.assertRaises(ValueError):frei0r_video.normalize_inversion({'frei0rVideoInvert':invalid})
        for enabled in (True,False):
            guarded=clip|{'frei0rVideoInvert':record|{'enabled':enabled}}
            with self.assertRaisesRegex(ValueError,'Frei0r'):
                project_package.dependencies({'clips':[guarded]},'unused',[],[])
            p={'id':'project','assets':[{'id':'asset'}],'clips':[guarded]}
            with patch.object(server,'project_for_relink',return_value=p), \
                 patch.object(server,'inspect_project',return_value={'missing':[{'id':'asset'}],'issues':[]}), \
                 patch.object(server,'read_asset',side_effect=AssertionError('replacement not read')):
                with self.assertRaisesRegex(ValueError,'Frei0r'):
                    server.relink_copy({'id':'project','mapping':{'asset':'replacement'}})

    def test_persisted_guard_cannot_call_worker_without_required_policy(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);src=root/'source.mp4'
            src.write_bytes(b'synthetic fixture not a video')
            digest=hashlib.sha256(src.read_bytes()).hexdigest()
            with patch.dict(os.environ,{'CUT_STUDIO_FREI0R_REQUIRE_SEATBELT':'0'}),                  patch.object(frei0r_video,'checked',return_value=(b'no execution',b'no execution')),                  patch.object(frei0r_video,'derive',side_effect=AssertionError('worker must not start')):
                with self.assertRaises(ToneError):
                    frei0r_video.timeline_bytes('test',src,root,'not-used','not-used',30,required_digest=digest)
            with patch.dict(os.environ,{'CUT_STUDIO_FREI0R_REQUIRE_SEATBELT':'1'}),                  patch.object(frei0r_video.frei0r_seatbelt,'available',return_value=True),                  patch.object(frei0r_video,'checked',return_value=(b'no execution',b'no execution')),                  patch.object(frei0r_video,'derive',side_effect=AssertionError('worker must not start')):
                with self.assertRaises(ToneError):
                    frei0r_video.timeline_bytes('test',src,root,'not-used','not-used',30,required_digest='0'*64)


if __name__=='__main__':
    if len(sys.argv)==6:print(json.dumps(asyncio.run(sdk(Path(sys.argv[1]),*sys.argv[2:]))))
    else:unittest.main()

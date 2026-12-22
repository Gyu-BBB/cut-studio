"""SDK bridge for owner-private synthetic video import testing."""
import asyncio
import hashlib
import json
from pathlib import Path
import sys

from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession, stdio_client

TOOL='apply_approved_video_import'


async def run(root, token):
    source=root/'mcp-media-import'/(token+'.mp4')
    digest=hashlib.sha256(source.read_bytes()).hexdigest()
    args={'approval_id':token}
    if token=='1'*32:
        async with stdio_client(parameters(root)) as (r,w):
            async with ClientSession(r,w,read_timeout_seconds=15) as c:
                await c.initialize()
                assert TOOL not in {t.name for t in (await c.list_tools()).tools}
        async def refusal(code,approval):
            async with stdio_client(parameters(root,'--approve-video-import',token,approval)) as (r,w):
                async with ClientSession(r,w,read_timeout_seconds=20) as c:
                    await c.initialize()
                    bad=await c.call_tool(TOOL,args)
                    assert bad.is_error and code in bad.model_dump_json(),bad
        await refusal('VIDEO_IMPORT_DIGEST_MISMATCH','b'*64)
        moved=source.with_suffix('.original')
        source.rename(moved)
        try:
            for link in (source.symlink_to,source.hardlink_to):
                link(moved)
                try:await refusal('VIDEO_IMPORT_SOURCE_UNAVAILABLE',digest)
                finally:source.unlink()
        finally:moved.rename(source)
    async with stdio_client(parameters(root,'--approve-video-import',token,digest)) as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=30) as c:
            await c.initialize()
            for wrong,code in ((args|{'path':'private-noecho'},'INVALID_VIDEO_IMPORT_ARGUMENTS'),
                               ({'approval_id':'3'*32},'VIDEO_IMPORT_NOT_APPROVED')):
                bad=await c.call_tool(TOOL,wrong)
                assert bad.is_error and code in bad.model_dump_json() and 'private-noecho' not in bad.model_dump_json(),bad
            ok=await c.call_tool(TOOL,args)
            assert not ok.is_error,ok
            result=ok.structured_content
            assert set(result)=={'id','duration','width','height'} and token not in ok.model_dump_json()
            again=await c.call_tool(TOOL,args)
            assert again.is_error and 'APPROVAL_ALREADY_USED' in again.model_dump_json(),again
            return result


if __name__=='__main__':
    print(json.dumps(asyncio.run(run(Path(sys.argv[1]),sys.argv[2]))))

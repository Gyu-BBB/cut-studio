"""Official SDK bridge for synthetic original/proxy render fixtures."""
import asyncio
import hashlib
import json
from pathlib import Path
import sys

from mcp_read_store import SUFFIX,snapshot_revision
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,stdio_client

TOOL='render_approved_proxy_original'


async def sdk(root,pid,aid):
    media=root/'media'
    source=media/(aid+'.mp4')
    proxy=media/(aid+'.proxy.mp4')
    project=root/'projects'/(pid+SUFFIX)
    dest=root/'mcp-render-output'
    originals={file:file.read_bytes() for file in (source,proxy,project,media/(aid+'.json'))}
    rev=snapshot_revision(json.loads(originals[project]))
    h0,h1=(hashlib.sha256(originals[f]).hexdigest() for f in (source,proxy))
    args={'project_id':pid,'start_frame':0,'end_frame_exclusive':6,'expected_revision':rev}
    async with stdio_client(parameters(root)) as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=20) as c:
            await c.initialize()
            assert TOOL not in {tool.name for tool in (await c.list_tools()).tools}
    def approved(shader=h1):
        return stdio_client(parameters(root,'--approve-proxy-original-render',pid,aid,'0','6',rev,h0,shader))
    async with approved('1'*64) as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=20) as c:
            await c.initialize()
            bad=await c.call_tool(TOOL,args)
            assert bad.is_error and 'PROXY_ORIGINAL_PROXY_DIGEST_MISMATCH' in bad.model_dump_json(),bad
    assert not list(dest.iterdir())
    async with approved() as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=30) as c:
            await c.initialize()
            for wrong,code in ((args|{'destination':'private-noecho'},'INVALID_PROXY_ORIGINAL_ARGUMENTS'),
                               (args|{'start_frame':1},'RENDER_NOT_APPROVED')):
                bad=await c.call_tool(TOOL,wrong)
                assert bad.is_error and code in bad.model_dump_json() and 'private-noecho' not in bad.model_dump_json(),bad
            moved=source.with_suffix('.stash')
            source.rename(moved)
            try:
                failed=await c.call_tool(TOOL,args)
                assert failed.is_error and 'MISSING_SOURCE' in failed.model_dump_json(),failed
                assert proxy.is_file() and not list(dest.iterdir())
            finally:moved.rename(source)
            reply=await c.call_tool(TOOL,args)
            assert not reply.is_error,reply
            assert set(reply.structured_content)=={'ok','kind','sourceBasis','outputId','sizeBytes','frameCount'}
            assert h0 not in reply.model_dump_json() and h1 not in reply.model_dump_json()
            used=await c.call_tool(TOOL,args)
            assert used.is_error and 'APPROVAL_ALREADY_USED' in used.model_dump_json()
    for file,before in originals.items():
        assert file.read_bytes()==before
    return reply.structured_content


if __name__=='__main__':
    print(json.dumps(asyncio.run(sdk(Path(sys.argv[1]),*sys.argv[2:]))))

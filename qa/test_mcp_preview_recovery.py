"""Official stdio SDK bridge for an isolated operator-authorized missing browser preview."""
import asyncio
import hashlib
import json
from pathlib import Path
import sys

from mcp_read_store import SUFFIX,snapshot_revision
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,stdio_client

TOOL='apply_approved_preview_recovery'


async def run(root,pid,aid):
    project=root/'projects'/(pid+SUFFIX)
    source=root/'media'/(aid+'.mov')
    dst=root/'media'/(aid+'-preview.mp4')
    before=project.read_bytes()
    native=source.read_bytes()
    metadata=(root/'media'/(aid+'.json')).read_bytes()
    rev=snapshot_revision(json.loads(before))
    digest=hashlib.sha256(native).hexdigest()
    args={'project_id':pid,'asset_id':aid,'expected_revision':rev}
    async with stdio_client(parameters(root)) as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=20) as c:
            await c.initialize()
            assert TOOL not in {t.name for t in (await c.list_tools()).tools}
    def launch(sha):
        return stdio_client(parameters(root,'--approve-preview-recovery',pid,aid,rev,sha))
    async with launch('0'*64) as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=20) as c:
            await c.initialize()
            reply=await c.call_tool(TOOL,args)
            assert reply.is_error and 'PREVIEW_RECOVERY_DIGEST_MISMATCH' in reply.model_dump_json(),reply
    assert not dst.exists()
    async with launch(digest) as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=25) as c:
            await c.initialize()
            for wrong,code in ((args|{'output':'private-noecho'},'INVALID_PREVIEW_RECOVERY_ARGUMENTS'),
                               (args|{'expected_revision':'sha256:'+'1'*64},'PREVIEW_RECOVERY_NOT_APPROVED')):
                reply=await c.call_tool(TOOL,wrong)
                assert reply.is_error and code in reply.model_dump_json() and 'private-noecho' not in reply.model_dump_json(),reply
            reply=await c.call_tool(TOOL,args)
            assert not reply.is_error,reply
            result=reply.structured_content
            assert set(result)=={'ok','kind','assetId','width','height','frames','published'}
            again=await c.call_tool(TOOL,args)
            assert again.is_error and 'APPROVAL_ALREADY_USED' in again.model_dump_json(),again
    derivative=dst.read_bytes()
    async with launch(digest) as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=20) as c:
            await c.initialize()
            bad=await c.call_tool(TOOL,args)
            assert bad.is_error and 'PREVIEW_RECOVERY_ALREADY_EXISTS' in bad.model_dump_json(),bad
    assert source.read_bytes()==native and dst.read_bytes()==derivative and project.read_bytes()==before
    assert (root/'media'/(aid+'.json')).read_bytes()==metadata
    return result


if __name__=='__main__':
    print(json.dumps(asyncio.run(run(Path(sys.argv[1]),sys.argv[2],sys.argv[3]))))

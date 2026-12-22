"""SDK/browser bridge. Only explicit synthetic fixture IDs and bytes supplied by QA."""
import asyncio
import hashlib
import json
from pathlib import Path
import sys

from mcp_read_store import SUFFIX, snapshot_revision
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession, stdio_client

TOOL='apply_approved_project_package'


async def check(root, project_id):
    doc=json.loads((root/'projects'/(project_id+SUFFIX)).read_bytes())
    aid=doc['assets'][0]['id']
    source=root/'media'/(aid+'.mp4')
    rev=snapshot_revision(doc)
    digest=hashlib.sha256(source.read_bytes()).hexdigest()
    args={'project_id':project_id,'expected_revision':rev}
    output=root/'mcp-package-output'
    async with stdio_client(parameters(root)) as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=15) as c:
            await c.initialize()
            assert TOOL not in {t.name for t in (await c.list_tools()).tools}
    async with stdio_client(parameters(root,'--approve-project-package',project_id,rev,aid,'1'*64)) as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=15) as c:
            await c.initialize()
            failed=await c.call_tool(TOOL,args)
            assert failed.is_error and 'PACKAGE_SOURCE_DIGEST_MISMATCH' in failed.model_dump_json(), failed
    assert not list(output.iterdir())
    # An external hard link or symlink is not a standalone registered original.
    twin=source.with_suffix('.original')
    source.rename(twin)
    try:
        for link in (source.symlink_to, source.hardlink_to):
            link(twin)
            try:
                async with stdio_client(parameters(root,'--approve-project-package',project_id,rev,aid,digest)) as (r,w):
                    async with ClientSession(r,w,read_timeout_seconds=15) as c:
                        await c.initialize()
                        failed=await c.call_tool(TOOL,args)
                        assert failed.is_error and 'PACKAGE_SOURCE_UNAVAILABLE' in failed.model_dump_json(), failed
                assert not list(output.iterdir())
            finally:
                source.unlink()
    finally:
        twin.rename(source)
    async with stdio_client(parameters(root,'--approve-project-package',project_id,rev,aid,digest)) as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=15) as c:
            await c.initialize()
            for variant,code in ((args|{'destination':'private-noecho'},'INVALID_PACKAGE_ARGUMENTS'),
                                 (args|{'expected_revision':'sha256:'+'2'*64},'PACKAGE_NOT_APPROVED')):
                fail=await c.call_tool(TOOL,variant)
                assert fail.is_error and code in fail.model_dump_json() and 'private-noecho' not in fail.model_dump_json(), fail
            out=await c.call_tool(TOOL,args)
            assert not out.is_error, out
            result=out.structured_content
            assert set(result)=={'ok','kind','projectId','revision','packageVersion','originalCount','published'}
            assert aid not in out.model_dump_json() and digest not in out.model_dump_json()
            again=await c.call_tool(TOOL,args)
            assert again.is_error and 'APPROVAL_ALREADY_USED' in again.model_dump_json(), again
            return result


if __name__=='__main__':
    print(json.dumps(asyncio.run(check(Path(sys.argv[1]),sys.argv[2]))))

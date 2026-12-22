"""Run the official MCP SDK against bounded canonical XML and live registered source."""
import asyncio
import hashlib
import json
from pathlib import Path
import sys

from mcp_read_store import SUFFIX
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,stdio_client

TOOL='import_approved_fcp7_relink'


async def qa(root,aid):
    media=root/'media'
    root_in=root/'mcp-media-import'
    source=media/(aid+'.mp4')
    sidecar=source.with_suffix('.json')
    token='a'*32
    original=root_in/(token+'.xml')
    raw=original.read_bytes()
    before={p:p.read_bytes() for p in (source,sidecar,original)}
    created_before=set((root/'projects').iterdir())
    def sha(b):
        return hashlib.sha256(b).hexdigest()
    args={'approval_id':token}
    async with stdio_client(parameters(root)) as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=20) as c:
            await c.initialize()
            assert TOOL not in {tool.name for tool in (await c.list_tools()).tools}
    def approved(xml=sha(raw),src=sha(before[source])):
        return stdio_client(parameters(root,'--approve-fcp7-relink-import',token,aid,xml,src))
    for mode,code in (
        (approved('1'*64),'FCP7_IMPORT_XML_DIGEST_MISMATCH'),
        (approved(src='2'*64),'FCP7_IMPORT_SOURCE_DIGEST_MISMATCH'),
    ):
        async with mode as (r,w):
            async with ClientSession(r,w,read_timeout_seconds=20) as c:
                await c.initialize()
                fail=await c.call_tool(TOOL,args)
                assert fail.is_error and code in fail.model_dump_json(),fail
    changed=raw.replace(b'file:///Cut-Studio-Relink/source.mp4',b'file:///Not-Approved/source.mp4')
    assert changed!=raw
    original.write_bytes(changed)
    try:
        async with approved(sha(changed)) as (r,w):
            async with ClientSession(r,w,read_timeout_seconds=20) as c:
                await c.initialize()
                fail=await c.call_tool(TOOL,args)
                assert fail.is_error and 'FCP7_IMPORT_UNSUPPORTED_XML' in fail.model_dump_json(),fail
    finally:original.write_bytes(raw)
    async with approved() as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=20) as c:
            await c.initialize()
            for bad,code in (
                (args|{'path':'do-not-echo'},'INVALID_FCP7_IMPORT_ARGUMENTS'),
                ({'approval_id':'b'*32},'FCP7_IMPORT_NOT_APPROVED'),
            ):
                reply=await c.call_tool(TOOL,bad)
                assert reply.is_error and code in reply.model_dump_json() and 'do-not-echo' not in reply.model_dump_json()
            moved=source.with_suffix('.saved')
            source.rename(moved)
            try:
                source.symlink_to(moved.name)
                denied=await c.call_tool(TOOL,args)
                assert denied.is_error and 'FCP7_IMPORT_INPUT_UNAVAILABLE' in denied.model_dump_json(),denied
            finally:
                source.unlink()
                moved.rename(source)
            assert set((root/'projects').iterdir())==created_before
            result=await c.call_tool(TOOL,args)
            assert not result.is_error,result
            receipt=result.structured_content
            assert set(receipt)=={'ok','kind','projectId','revision','cutCount','linkedAudioCount'}
            assert receipt['cutCount']==receipt['linkedAudioCount']==2
            assert sha(raw) not in result.model_dump_json() and aid not in result.model_dump_json()
            denied=await c.call_tool(TOOL,args)
            assert denied.is_error and 'APPROVAL_ALREADY_USED' in denied.model_dump_json()
    assert all(p.read_bytes()==b for p,b in before.items())
    new=(root/'projects')/(receipt['projectId']+SUFFIX)
    assert set((root/'projects').iterdir())==created_before|{new}
    assert new.stat().st_mode&0o777==0o600
    print(json.dumps(receipt))


if __name__=='__main__':
    asyncio.run(qa(Path(sys.argv[1]),sys.argv[2]))

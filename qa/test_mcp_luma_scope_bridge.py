"""Official local stdio SDK test bridge for one synthetic RGB scope."""
import asyncio
import hashlib
import json
from pathlib import Path
import sys

from mcp_capability_report import FLAG, TOOL as CATALOG
from mcp_read_store import snapshot_revision
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession, stdio_client

TOOL='get_approved_luma_waveform'
MODE='--approve-frame-luma-waveform'


async def run(root,pid,aid):
    original=hashlib.sha256((root/'media'/(aid+'.mp4')).read_bytes()).hexdigest()
    rev=snapshot_revision(json.loads((root/'projects'/(pid+'.cutstudio.json')).read_bytes()))
    request=dict(project_id=pid,timeline_frame=0,expected_revision=rev)
    async with stdio_client(parameters(root)) as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=15) as c:
            await c.initialize()
            default={t.name for t in (await c.list_tools()).tools}
            assert TOOL not in default
    async with stdio_client(parameters(root,FLAG)) as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=15) as c:
            await c.initialize()
            answer=await c.call_tool(CATALOG,{})
            assert not answer.is_error,answer
            row=next(x for x in answer.structured_content['availableModes'] if x['startupFlag']==MODE)
            assert row['access']=='approved_luma_waveform_read_only' and row['opensMedia'] and row['requiresExactOperatorApproval']
            assert row['additionalTools']==[TOOL]
    async def session(digest):
        async with stdio_client(parameters(root,MODE,pid,'0',aid,rev,digest)) as (r,w):
            async with ClientSession(r,w,read_timeout_seconds=25) as c:
                await c.initialize()
                tools={t.name:t for t in (await c.list_tools()).tools}
                assert set(tools)==default|{TOOL}
                notes=tools[TOOL].annotations
                assert notes.read_only_hint and not notes.destructive_hint and not notes.open_world_hint
                async def call(properties,code=None):
                    result=await c.call_tool(TOOL,request|properties)
                    wire=result.model_dump_json()
                    for hidden in (str(root),aid,digest,'private-source','nonpublic-name'):
                        assert hidden not in wire,wire[:180]
                    if code:
                        assert result.is_error and code in wire,result
                        return None
                    assert not result.is_error,result
                    return result.structured_content
                await call({'timeline_frame':1},'LUMA_SCOPE_NOT_APPROVED')
                await call({'expected_revision':rev[:-1]+('0' if rev[-1]!='0' else '1')},'LUMA_SCOPE_NOT_APPROVED')
                await call({'source_path':'private-source'},'INVALID_LUMA_SCOPE_ARGUMENTS')
                await call({'timeline_frame':True},'INVALID_LUMA_SCOPE_ARGUMENTS')
                data=await call({},None if digest==original else 'LUMA_SCOPE_DIGEST_MISMATCH')
                await call({},'APPROVAL_ALREADY_USED')
                return data
    await session('0'*64 if original!='0'*64 else '1'*64)
    return await session(original)


if __name__=='__main__':
    print(json.dumps(asyncio.run(run(Path(sys.argv[1]),sys.argv[2],sys.argv[3]))))

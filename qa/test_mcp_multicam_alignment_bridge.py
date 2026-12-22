"""Official local MCP SDK bridge for a browser-generated multicam group."""
import asyncio
import json
from pathlib import Path
import sys

from mcp_capability_report import FLAG, TOOL as CATALOG
from mcp_read_store import snapshot_revision
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession, stdio_client

TOOL='get_approved_multicam_alignment'
MODE='--approve-multicam-alignment'


async def run(root,pid,group):
    path=root/'projects'/(pid+'.cutstudio.json')
    doc=json.loads(path.read_bytes())
    revision=snapshot_revision(doc)
    request=dict(project_id=pid,group_id=group,expected_revision=revision)
    async with stdio_client(parameters(root)) as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=15) as c:
            await c.initialize()
            default={x.name for x in (await c.list_tools()).tools}
            assert TOOL not in default
    async with stdio_client(parameters(root,FLAG)) as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=15) as c:
            await c.initialize()
            report=await c.call_tool(CATALOG,{})
            assert not report.is_error,report
            row=next(x for x in report.structured_content['availableModes'] if x['startupFlag']==MODE)
            assert row['access']=='read_only' and row['requiresExactOperatorApproval'] and not row['opensMedia']
            assert row['additionalTools']==[TOOL]

    async def approved(allowed_revision,expected_error=None):
        async with stdio_client(parameters(root,MODE,pid,group,allowed_revision)) as (r,w):
            async with ClientSession(r,w,read_timeout_seconds=15) as c:
                await c.initialize()
                tools={x.name:x for x in (await c.list_tools()).tools}
                assert set(tools)==default|{TOOL}
                notes=tools[TOOL].annotations
                assert notes.read_only_hint and notes.idempotent_hint and not notes.destructive_hint and not notes.open_world_hint
                async def call(fields,code=None):
                    result=await c.call_tool(TOOL,fields)
                    wire=result.model_dump_json()
                    for private in (str(root), 'nonpublic-path', *[a['id'] for a in doc['assets']],
                                    *[a['name'] for a in doc['assets']]):
                        assert private not in wire,wire[:180]
                    if code:
                        assert result.is_error and code in wire,result
                        return None
                    assert not result.is_error,result
                    return result.structured_content
                proposed=request|{'expected_revision':allowed_revision}
                await call(proposed|{'group_id':'other-group'},'MULTICAM_ALIGNMENT_NOT_APPROVED')
                await call(proposed|{'path':'nonpublic-path'},'INVALID_MULTICAM_ALIGNMENT_ARGUMENTS')
                reply=await call(proposed,expected_error)
                assert reply==await call(proposed,expected_error)
                return reply

    stale=revision[:-1]+('0' if revision[-1]!='0' else '1')
    await approved(stale,'REVISION_MISMATCH')
    return await approved(revision,'MULTICAM_ALIGNMENT_INCONSISTENT' if '--inconsistent' in sys.argv[4:] else None)


if __name__=='__main__':
    print(json.dumps(asyncio.run(run(Path(sys.argv[1]),sys.argv[2],sys.argv[3]))))

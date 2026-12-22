"""Official SDK bridge for native fixed-audio multicam angle switching."""
import asyncio
import json
from pathlib import Path
import sys

from mcp_capability_report import FLAG, TOOL as CATALOG
from mcp_read_store import snapshot_revision
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession, stdio_client

PREVIEW='preview_multicam_angle'
APPLY='apply_approved_multicam_angle_copy'
FLAG_PREVIEW='--enable-multicam-angle-preview'
FLAG_COPY='--approve-multicam-angle-copy'


async def run(root,pid,cid,error=None):
    doc=json.loads((root/'projects'/(pid+'.cutstudio.json')).read_bytes())
    clip=next(c for c in doc['clips'] if c['id']==cid)
    rev=snapshot_revision(doc)
    request=dict(project_id=pid,clip_id=cid,track_id=clip['trackId'],angle=1,expected_revision=rev)
    async def call(client,name,patch=None,code=None):
        result=await client.call_tool(name,request|(patch or {}))
        wire=result.model_dump_json()
        for hidden in (str(root),'unapproved-path',*[a['id'] for a in doc['assets']],
                       *[a['name'] for a in doc['assets']]):
            assert hidden not in wire,wire[:240]
        if code:
            assert result.is_error and code in wire,result
            return None
        assert not result.is_error,result
        return result.structured_content
    if not error:
        async with stdio_client(parameters(root)) as (r,w):
            async with ClientSession(r,w,read_timeout_seconds=15) as c:
                await c.initialize()
                default={t.name for t in (await c.list_tools()).tools}
                assert not default & {PREVIEW,APPLY}
        async with stdio_client(parameters(root,FLAG)) as (r,w):
            async with ClientSession(r,w,read_timeout_seconds=15) as c:
                await c.initialize()
                answer=await c.call_tool(CATALOG,{})
                assert not answer.is_error,answer
                modes={row['startupFlag']:row for row in answer.structured_content['availableModes']}
                for flag,tools,required in ((FLAG_PREVIEW,[PREVIEW],False),(FLAG_COPY,[PREVIEW,APPLY],True)):
                    row=modes[flag]
                    assert row['additionalTools']==tools and row['requiresExactOperatorApproval'] is required
                    assert not row['opensMedia']
    async with stdio_client(parameters(root,FLAG_PREVIEW)) as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=15) as c:
            await c.initialize()
            tools={t.name:t for t in (await c.list_tools()).tools}
            assert tools[PREVIEW].annotations.read_only_hint and APPLY not in tools
            planned=await call(c,PREVIEW,code=error)
            if not error:
                await call(c,PREVIEW,{'angle':2},'MULTICAM_ANGLE_NO_CHANGE')
                await call(c,PREVIEW,{'angle':3},'MULTICAM_ANGLE_UNKNOWN')
    if error:return None
    async with stdio_client(parameters(root,FLAG_COPY,pid,cid,clip['trackId'],'1',rev)) as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=15) as c:
            await c.initialize()
            tools={t.name:t for t in (await c.list_tools()).tools}
            assert set(tools)==default|{PREVIEW,APPLY}
            assert tools[PREVIEW].annotations.read_only_hint and not tools[APPLY].annotations.read_only_hint
            assert not tools[APPLY].annotations.destructive_hint and not tools[APPLY].annotations.open_world_hint
            assert await call(c,PREVIEW)==planned
            for patch,code in (({'angle':True},'INVALID_MULTICAM_ANGLE_ARGUMENTS'),
                ({'angle':2},'MULTICAM_ANGLE_NOT_APPROVED'),
                ({'track_id':'other-track'},'MULTICAM_ANGLE_NOT_APPROVED'),
                ({'path':'unapproved-path'},'INVALID_MULTICAM_ANGLE_ARGUMENTS'),
                ({'expected_revision':rev[:-1]+('0' if rev[-1]!='0' else '1')},'MULTICAM_ANGLE_NOT_APPROVED')):
                await call(c,APPLY,patch,code)
            result=await call(c,APPLY)
            await call(c,APPLY,code='APPROVAL_ALREADY_USED')
            return {'preview':planned,'copy':result}


if __name__=='__main__':
    print(json.dumps(asyncio.run(run(Path(sys.argv[1]),sys.argv[2],sys.argv[3],next(iter(sys.argv[4:]),None)))))

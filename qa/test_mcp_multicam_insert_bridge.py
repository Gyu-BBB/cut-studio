"""Official stdio SDK bridge for native initial multicam placement QA."""
import asyncio
import json
from pathlib import Path
import sys

from mcp_capability_report import FLAG, TOOL
from mcp_read_store import snapshot_revision
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession, stdio_client

PREVIEW='preview_multicam_insert'
APPLY='apply_approved_multicam_insert_copy'
PREVIEW_MODE='--enable-multicam-insert-preview'
COPY_MODE='--approve-multicam-insert-copy'


async def run(root,pid,tid,aid,bid,error=None):
    doc=json.loads((root/'projects'/(pid+'.cutstudio.json')).read_bytes())
    rev=snapshot_revision(doc)
    plan={'startFrame':6,'durationFrames':27,'angles':[{'assetId':aid,'offsetFrame':3},{'assetId':bid,'offsetFrame':9}],
          'switches':[{'frame':0,'angle':1},{'frame':9,'angle':2},{'frame':18,'angle':1}]}
    req=dict(project_id=pid,track_id=tid,plan=plan,expected_revision=rev)
    async def call(c,tool,patch=None,code=None):
        response=await c.call_tool(tool,req|(patch or {}))
        wire=response.model_dump_json()
        for private in (str(root),aid,bid,'unapproved-path',*[a['name'] for a in doc['assets']]):
            assert private not in wire,wire[:200]
        if code:
            assert response.is_error and code in wire,response
            return None
        assert not response.is_error,response
        return response.structured_content
    if not error:
        async with stdio_client(parameters(root)) as (r,w):
            async with ClientSession(r,w,read_timeout_seconds=15) as c:
                await c.initialize()
                default={t.name for t in (await c.list_tools()).tools}
                assert not default & {PREVIEW,APPLY}
        async with stdio_client(parameters(root,FLAG)) as (r,w):
            async with ClientSession(r,w,read_timeout_seconds=15) as c:
                await c.initialize()
                result=await c.call_tool(TOOL,{})
                assert not result.is_error,result
                modes={m['startupFlag']:m for m in result.structured_content['availableModes']}
                for k,n,approved in ((PREVIEW_MODE,[PREVIEW],False),(COPY_MODE,[PREVIEW,APPLY],True)):
                    row=modes[k]
                    assert row['additionalTools']==n and row['requiresExactOperatorApproval'] is approved and not row['opensMedia']
    async with stdio_client(parameters(root,PREVIEW_MODE)) as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=15) as c:
            await c.initialize()
            assert APPLY not in {t.name for t in (await c.list_tools()).tools}
            planned=await call(c,PREVIEW,code=error)
            if not error:
                await call(c,PREVIEW,{'plan':plan|{'switches':[{'frame':0,'angle':1},{'frame':9,'angle':1}]}},
                           'INVALID_MULTICAM_INSERT_PLAN')
                await call(c,PREVIEW,{'plan':plan|{'angles':[plan['angles'][0],plan['angles'][0]]}},'INVALID_MULTICAM_INSERT_PLAN')
                await call(c,PREVIEW,{'plan':plan|{'durationFrames':120}},'MULTICAM_INSERT_SOURCE_RANGE')
    if error:return None
    async with stdio_client(parameters(root,COPY_MODE,pid,tid,json.dumps(plan),rev)) as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=15) as c:
            await c.initialize()
            tools={t.name:t for t in (await c.list_tools()).tools}
            assert set(tools)==default|{PREVIEW,APPLY}
            assert tools[PREVIEW].annotations.read_only_hint and not tools[APPLY].annotations.read_only_hint
            assert not tools[APPLY].annotations.open_world_hint and not tools[APPLY].annotations.destructive_hint
            assert await call(c,PREVIEW)==planned
            for patch,code in (({'plan':plan|{'startFrame':7}},'MULTICAM_INSERT_NOT_APPROVED'),
                ({'plan':plan|{'switches':[{'frame':0,'angle':True},{'frame':9,'angle':2}]}},'INVALID_MULTICAM_INSERT_ARGUMENTS'),
                ({'track_id':'another-track'},'MULTICAM_INSERT_NOT_APPROVED'),
                ({'expected_revision':rev[:-1]+('0' if rev[-1]!='0' else '1')},'MULTICAM_INSERT_NOT_APPROVED'),
                ({'path':'unapproved-path'},'INVALID_MULTICAM_INSERT_ARGUMENTS')):
                await call(c,APPLY,patch,code)
            result=await call(c,APPLY)
            await call(c,APPLY,code='APPROVAL_ALREADY_USED')
            return {'preview':planned,'copy':result}


if __name__=='__main__':
    print(json.dumps(asyncio.run(run(Path(sys.argv[1]),*sys.argv[2:]))))

"""Official SDK proof of native short recorded-audio alignment."""
import asyncio
import hashlib
import json
from pathlib import Path
import sys

from mcp_capability_report import FLAG, TOOL
from mcp_read_store import snapshot_revision
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession, stdio_client

MODE='--approve-multicam-audio-sync'
SYNC='get_approved_multicam_audio_sync'


async def run(root,pid,a,b,expected_failure=None):
    doc=json.loads((root/'projects'/(pid+'.cutstudio.json')).read_bytes())
    revision=snapshot_revision(doc)
    hashes=[hashlib.sha256((root/'media'/(aid+'.mp4')).read_bytes()).hexdigest() for aid in (a,b)]
    req=dict(project_id=pid,expected_revision=revision)
    if not expected_failure:
        async with stdio_client(parameters(root)) as (r,w):
            async with ClientSession(r,w,read_timeout_seconds=15) as c:
                await c.initialize()
                default={t.name for t in (await c.list_tools()).tools}
                assert SYNC not in default
        async with stdio_client(parameters(root,FLAG)) as (r,w):
            async with ClientSession(r,w,read_timeout_seconds=15) as c:
                await c.initialize()
                report=await c.call_tool(TOOL,{})
                assert not report.is_error,report
                row=next(x for x in report.structured_content['availableModes'] if x['startupFlag']==MODE)
                assert row['access']=='read_only' and row['opensMedia'] and row['requiresExactOperatorApproval']
                assert row['additionalTools']==[SYNC]

    async def execute(digest,error=None):
        async with stdio_client(parameters(root,MODE,pid,a,hashes[0],b,digest,revision)) as (r,w):
            async with ClientSession(r,w,read_timeout_seconds=15) as c:
                await c.initialize()
                tools={t.name:t for t in (await c.list_tools()).tools}
                if not expected_failure:assert set(tools)==default|{SYNC}
                notes=tools[SYNC].annotations
                assert notes.read_only_hint and not notes.destructive_hint and not notes.open_world_hint
                async def get(fields,code=None):
                    result=await c.call_tool(SYNC,req|fields)
                    wire=result.model_dump_json()
                    for hidden in (str(root),a,b,*hashes,digest,'unapproved-path',*[x['name'] for x in doc['assets']]):
                        assert hidden not in wire,wire[:200]
                    if code:
                        assert result.is_error and code in wire,result
                        return None
                    assert not result.is_error,result
                    return result.structured_content
                await get({'source_path':'unapproved-path'},'INVALID_MULTICAM_AUDIO_SYNC_ARGUMENTS')
                await get({'asset_ids':[b,a]},'INVALID_MULTICAM_AUDIO_SYNC_ARGUMENTS')
                await get({'expected_revision':revision[:-1]+('0' if revision[-1]!='0' else '1')},'MULTICAM_AUDIO_SYNC_NOT_APPROVED')
                result=await get({},error)
                await get({},'APPROVAL_ALREADY_USED')
                return result
    if not expected_failure:
        await execute('0'*64 if hashes[1]!='0'*64 else '1'*64,'MULTICAM_AUDIO_SYNC_DIGEST_MISMATCH')
    return await execute(hashes[1],expected_failure)

if __name__=='__main__':
    print(json.dumps(asyncio.run(run(Path(sys.argv[1]),*sys.argv[2:]))))

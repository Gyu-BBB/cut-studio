"""Official MCP SDK bridge for the synthetic native waveform test."""
import asyncio
import hashlib
import json
from pathlib import Path
import sys

from mcp_capability_report import FLAG, TOOL as CATALOG
from mcp_read_store import snapshot_revision
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession, stdio_client

TOOL='get_approved_clip_waveform'
MODE='--approve-clip-waveform'


async def run(root,pid,aid):
    doc=json.loads((root/'projects'/(pid+'.cutstudio.json')).read_bytes())
    revision=snapshot_revision(doc)
    media=root/'media'/(aid+'.wav')
    digest=hashlib.sha256(media.read_bytes()).hexdigest()
    request=dict(project_id=pid,clip_id='wave-clip',start_frame=6,end_frame_exclusive=30,expected_revision=revision)
    async with stdio_client(parameters(root)) as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=15) as c:
            await c.initialize()
            defaults={t.name for t in (await c.list_tools()).tools}
            assert TOOL not in defaults
    async with stdio_client(parameters(root,FLAG)) as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=15) as c:
            await c.initialize()
            data=await c.call_tool(CATALOG,{})
            assert not data.is_error,data
            row=next(x for x in data.structured_content['availableModes'] if x['startupFlag']==MODE)
            assert row['access']=='approved_waveform_read_only' and row['opensMedia'] and row['requiresExactOperatorApproval']
            assert row['additionalTools']==[TOOL]
    wrong_revision=revision[:-1]+('0' if revision[-1]!='0' else '1')
    async def authorized(digest):
        async with stdio_client(parameters(root,MODE,pid,'wave-clip',aid,'6','30',revision,digest)) as (r,w):
            async with ClientSession(r,w,read_timeout_seconds=15) as c:
                await c.initialize()
                tools={t.name:t for t in (await c.list_tools()).tools}
                assert set(tools)==defaults|{TOOL}
                notes=tools[TOOL].annotations
                assert notes.read_only_hint and not notes.destructive_hint and not notes.open_world_hint
                async def call(properties,code=None):
                    answer=await c.call_tool(TOOL,properties)
                    wire=answer.model_dump_json()
                    for hidden in (str(root),aid,digest,'unapproved-path','fixture-name-hidden'):
                        assert hidden not in wire,wire[:240]
                    if code:
                        assert answer.is_error and code in wire,answer
                        return None
                    assert not answer.is_error,answer
                    return answer.structured_content
                for props,code in (({'clip_id':'another'},'WAVEFORM_NOT_APPROVED'),
                                   ({'end_frame_exclusive':29},'WAVEFORM_NOT_APPROVED'),
                                   ({'expected_revision':wrong_revision},'WAVEFORM_NOT_APPROVED'),
                                   ({'start_frame':True},'INVALID_WAVEFORM_ARGUMENTS'),
                                   ({'source_path':'unapproved-path'},'INVALID_WAVEFORM_ARGUMENTS')):
                    await call(request|props,code)
                data=await call(request,'WAVEFORM_DIGEST_MISMATCH' if digest!=original_digest else None)
                await call(request,'APPROVAL_ALREADY_USED')
                return data
    original_digest=digest
    other='0'*64 if digest!='0'*64 else '1'*64
    await authorized(other)
    return await authorized(digest)

if __name__=='__main__':
    print(json.dumps(asyncio.run(run(Path(sys.argv[1]),sys.argv[2],sys.argv[3]))))

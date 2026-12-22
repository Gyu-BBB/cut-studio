"""SDK bridge for owner-private synthetic audio import testing."""
import asyncio
import hashlib
import json
from pathlib import Path
import sys

from test_mcp_approved_copy import parameters
import mcp_capability_report
from test_mcp_readonly import ClientSession, stdio_client

TOOL='apply_approved_audio_import'


async def run(root, token, refusal_only=None):
    source=root/'mcp-media-import'/(token+'.wav')
    digest=hashlib.sha256(source.read_bytes()).hexdigest()
    args={'approval_id':token}
    async def refusal(code,approval):
        async with stdio_client(parameters(root,'--approve-audio-import',token,approval)) as (r,w):
            async with ClientSession(r,w,read_timeout_seconds=20) as c:
                await c.initialize()
                bad=await c.call_tool(TOOL,args)
                assert bad.is_error and code in bad.model_dump_json(),bad
    if refusal_only:
        await refusal(refusal_only,digest)
        return None
    if token=='1'*32:
        async with stdio_client(parameters(root)) as (r,w):
            async with ClientSession(r,w,read_timeout_seconds=15) as c:
                await c.initialize()
                default={t.name for t in (await c.list_tools()).tools}
                assert TOOL not in default
        async with stdio_client(parameters(root,mcp_capability_report.FLAG)) as (r,w):
            async with ClientSession(r,w,read_timeout_seconds=15) as c:
                await c.initialize()
                inventory=(await c.call_tool(mcp_capability_report.TOOL,{})).structured_content
                row=next(x for x in inventory['availableModes'] if x['startupFlag']=='--approve-audio-import')
                assert row['additionalTools']==[TOOL] and row['requiresExactOperatorApproval'] and row['opensMedia']
        await refusal('AUDIO_IMPORT_DIGEST_MISMATCH','b'*64)
        moved=source.with_suffix('.original')
        source.rename(moved)
        try:
            for link in (source.symlink_to,source.hardlink_to):
                link(moved)
                try:await refusal('AUDIO_IMPORT_SOURCE_UNAVAILABLE',digest)
                finally:source.unlink()
        finally:moved.rename(source)
    async with stdio_client(parameters(root,'--approve-audio-import',token,digest)) as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=30) as c:
            await c.initialize()
            if token=='1'*32:
                tools={t.name:t for t in (await c.list_tools()).tools}
                assert set(tools)==default|{TOOL}
                assert not tools[TOOL].annotations.open_world_hint
            for wrong,code in ((args|{'path':'private-noecho'},'INVALID_AUDIO_IMPORT_ARGUMENTS'),
                               ({'approval_id':'3'*32},'AUDIO_IMPORT_NOT_APPROVED')):
                bad=await c.call_tool(TOOL,wrong)
                assert bad.is_error and code in bad.model_dump_json() and 'private-noecho' not in bad.model_dump_json(),bad
            ok=await c.call_tool(TOOL,args)
            assert not ok.is_error,ok
            result=ok.structured_content
            assert set(result)=={'id','duration','channels','sampleRate','bitsPerSample'} and token not in ok.model_dump_json()
            again=await c.call_tool(TOOL,args)
            assert again.is_error and 'APPROVAL_ALREADY_USED' in again.model_dump_json(),again
            return result


if __name__=='__main__':
    print(json.dumps(asyncio.run(run(Path(sys.argv[1]),sys.argv[2],next(iter(sys.argv[3:]),None)))))

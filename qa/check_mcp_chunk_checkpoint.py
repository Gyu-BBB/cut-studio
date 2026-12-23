"""Actual official SDK against the browser-created private synthetic 720p job."""
import asyncio
import hashlib
import json
from pathlib import Path
import sys
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,stdio_client

TOKEN='a'*32
STATUS='inspect_approved_chunk_checkpoint'
ACTION='apply_approved_chunk_checkpoint_action'

async def run(root,job,binding,mode):
    state=root/'chunk-export-jobs-v1'/job/'state.json'
    original=state.read_bytes();old=hashlib.sha256(original).hexdigest()
    async def one(action,expected,bound=binding,err=None,negative=False):
        tool=STATUS if action=='status' else ACTION
        flag='--approve-chunk-checkpoint-status' if action=='status' else '--approve-chunk-checkpoint-action'
        args=(flag,TOKEN,job,bound,expected)+(() if action=='status' else (action,))
        async with stdio_client(parameters(root,*args)) as (r,w):
            async with ClientSession(r,w,read_timeout_seconds=40) as client:
                await client.initialize()
                tools={t.name:t for t in (await client.list_tools()).tools}
                assert set(tools)=={tool},tools
                assert tools[tool].annotations.read_only_hint==(action=='status')
                assert not tools[tool].annotations.open_world_hint
                async def call(payload,error=None):
                    result=await client.call_tool(tool,payload)
                    wire=result.model_dump_json()
                    for private in (str(root),job,binding,bound,expected,TOKEN,'DO_NOT_ECHO'):
                        assert private not in wire
                    if error:assert result.is_error and error in wire,result
                    else:assert not result.is_error,result
                    return result.structured_content
                if negative:
                    await call({'approval_id':TOKEN,'action':'DO_NOT_ECHO'},'INVALID_CHUNK_CHECKPOINT_ARGUMENTS')
                    await call({'approval_id':'b'*32},'CHUNK_CHECKPOINT_NOT_APPROVED')
                receipt=await call({'approval_id':TOKEN},err)
                await call({'approval_id':TOKEN},'CHUNK_CHECKPOINT_APPROVAL_CONSUMED')
                return receipt
    if mode=='step':
        status=await one('status',old,negative=True)
        assert status['completedSegments']==0 and state.read_bytes()==original
        await one('step',old,bound='0'*64,err='CHUNK_CHECKPOINT_REFUSED')
        assert state.read_bytes()==original
        receipt=await one('step',old,negative=True)
        assert receipt['completedSegments']==1 and receipt['state']=='paused'
        changed=state.read_bytes();assert changed!=original
        await one('step',old,err='CHUNK_CHECKPOINT_STATE_CHANGED')
        assert state.read_bytes()==changed
        now=hashlib.sha256(changed).hexdigest()
        part=state.parent/'part0.mp4';body=part.read_bytes()
        part.write_bytes(body+b'x')
        try:await one('step',now,err='CHUNK_CHECKPOINT_REFUSED')
        finally:part.write_bytes(body)
        assert state.read_bytes()==changed
        return receipt
    assert mode=='finalize'
    status=await one('status',old)
    assert status['state']=='ready' and status['completedSegments']==3 and state.read_bytes()==original
    receipt=await one('finalize',old,negative=True)
    assert receipt['state']=='complete' and receipt['downloadReady']
    changed=state.read_bytes()
    await one('finalize',old,err='CHUNK_CHECKPOINT_STATE_CHANGED')
    assert state.read_bytes()==changed
    return receipt

if __name__=='__main__':
    root,job,binding,mode=sys.argv[1:]
    print(json.dumps(asyncio.run(run(Path(root),job,binding,mode))))

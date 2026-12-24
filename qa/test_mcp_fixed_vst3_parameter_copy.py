"""Real SDK bridge; only own tiny disposable native selectable VST3 fixtures."""
import asyncio
import hashlib
import json
import os
from pathlib import Path
import sys

from test_mcp_readonly import ClientSession,stdio_client,PRIVATE_PATH
from test_mcp_approved_copy import parameters

FLAG='--approve-fixed-vst3-parameter-copy'
TOOL='apply_approved_fixed_vst3_parameter_copy'


async def sdk(root,aid,step,previous=None):
    assert type(step) is int and 0<=step<=3
    media=root/'media';src=media/(aid+'.wav')
    raw=src.read_bytes();digest=hashlib.sha256(raw).hexdigest()
    prior=media/(previous+'.wav') if previous else None
    prior_digest=hashlib.sha256(prior.read_bytes()).hexdigest() if prior else '-'
    request={'source_id':aid,'step_index':step,'previous_id':previous}
    originals={x:x.read_bytes() for x in (root/'projects').glob('*.cutstudio.json')}
    originals.update({src:raw,media/(aid+'.json'):(media/(aid+'.json')).read_bytes()})
    if prior:
        originals[prior]=prior.read_bytes()
        originals[media/(previous+'.json')]=(media/(previous+'.json')).read_bytes()
    before=set(media.iterdir())
    def config(*,enabled='1',source_digest=digest,previous_digest=prior_digest,failure=''):
        cfg=parameters(root,FLAG,aid,source_digest,str(step),previous or '-',previous_digest)
        cfg.env={'PYTHONDONTWRITEBYTECODE':'1','CUT_STUDIO_FIXED_VST3_PARAMETER_ENABLE':enabled,
                 'CUT_STUDIO_QA_DISPOSABLE_VST3_PARAMETER':'1','CUT_STUDIO_QA_LOOPBACK_ONLY':'1',
                 'CUT_STUDIO_QA_VST3_PARAMETER_FAILURE':failure,'PATH':os.environ['PATH']}
        return cfg
    async with stdio_client(parameters(root)) as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=15) as c:
            await c.initialize()
            assert TOOL not in {tool.name for tool in (await c.list_tools()).tools}
    for settings,code in [({'enabled':'0'},'FIXED_VST3_PARAMETER_PROOF_UNAVAILABLE'),
        ({'source_digest':'0'*64},'FIXED_VST3_PARAMETER_DIGEST_MISMATCH'),
        ({'failure':'exit'},'FIXED_VST3_PARAMETER_PROOF_UNAVAILABLE'),
        ({'failure':'timeout'},'FIXED_VST3_PARAMETER_PROOF_UNAVAILABLE')]+(
        [({'previous_digest':'0'*64},'FIXED_VST3_PARAMETER_DIGEST_MISMATCH')] if prior else []):
        async with stdio_client(config(**settings)) as (r,w):
            async with ClientSession(r,w,read_timeout_seconds=15) as c:
                await c.initialize()
                bad=await c.call_tool(TOOL,request)
                assert bad.is_error and code in bad.model_dump_json(),bad
        assert set(media.iterdir())==before
        assert all(path.read_bytes()==raw for path,raw in originals.items())
    async with stdio_client(config()) as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=15) as c:
            await c.initialize()
            tools={t.name:t for t in (await c.list_tools()).tools}
            assert set(tools)=={TOOL},tools.keys()
            assert not tools[TOOL].annotations.read_only_hint and not tools[TOOL].annotations.open_world_hint
            for wrong in (request|{'path':PRIVATE_PATH},request|{'source_id':'0'*32},
                          request|{'previous_id':aid}, request|{'step_index':(step+1)%4}, request|{'step_index':True},
                          request|{'step_index':float(step)}):
                bad=await c.call_tool(TOOL,wrong)
                assert bad.is_error and PRIVATE_PATH not in bad.model_dump_json()
            reply=await c.call_tool(TOOL,request)
            assert not reply.is_error,reply
            data=reply.structured_content
            assert data['strictSeatbeltRequired'] and data['stateVerified'] and data['replay']==bool(previous)
            assert digest not in reply.model_dump_json() and str(root) not in reply.model_dump_json()
            if prior:assert prior_digest not in reply.model_dump_json()
            assert data['sourceId']==aid and data['stepIndex']==step
            once=await c.call_tool(TOOL,request)
            assert once.is_error and 'APPROVAL_ALREADY_USED' in once.model_dump_json()
    assert set(media.iterdir())-before=={media/(data['id']+'.wav'),media/(data['id']+'.json')}
    assert all(path.read_bytes()==raw for path,raw in originals.items())
    return data


if __name__=='__main__':
    assert Path(__file__).resolve().is_relative_to(Path('/private/tmp'))
    assert os.environ.get('CUT_STUDIO_QA_DISPOSABLE_VST3_PARAMETER')=='1'
    print(json.dumps(asyncio.run(sdk(Path(sys.argv[1]),sys.argv[2],int(sys.argv[3]),sys.argv[4] if len(sys.argv)>4 else None))))

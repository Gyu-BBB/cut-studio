"""Actual stdio client for the synthetic native normalized export parity test."""
import asyncio
import json
from pathlib import Path
import sys

from mcp_read_store import snapshot_revision
from test_mcp_approved_render_job import CANCEL, START, STATUS, args
from test_mcp_readonly import ClientSession, stdio_client


async def check(root, pid, failure=None):
    path=root/'projects'/(pid+'.cutstudio.json')
    doc=json.loads(path.read_bytes())
    request=dict(project_id=pid,start_frame=15,end_frame_exclusive=135,preset='mp4',
                 expected_revision=snapshot_revision(doc))
    options=args(root,request)
    options.args=options.args[:-6]+[
        '--approve-loudness-range-render-job',pid,'15','135',request['expected_revision'],'-16','-3']
    async with stdio_client(options) as (recv,send):
        async with ClientSession(recv,send,read_timeout_seconds=10) as client:
            initialized=await client.initialize()
            assert '-16 LUFS and -3 dBTP' in initialized.instructions
            async def call(name, props, error=None):
                result=await client.call_tool(name,props)
                raw=result.model_dump_json()
                assert str(root) not in raw
                if error:
                    assert result.is_error and error in raw, result
                    return None
                assert not result.is_error, result
                report=result.structured_content
                assert (report['loudnessTargetLUFS'],report['maximumTruePeakDBTP'])==(-16,-3)
                return report
            revision=request['expected_revision']
            wrong_revision=revision[:-1]+('0' if revision[-1]!='0' else '1')
            for changes,error in (({'preset':'wavPcm24'},'RENDER_NOT_APPROVED'),
                                  ({'start_frame':16},'RENDER_NOT_APPROVED'),
                                  ({'expected_revision':wrong_revision},'RENDER_NOT_APPROVED'),
                                  ({'loudness_target':-23},'INVALID_RENDER_JOB_ARGUMENTS')):
                await call(START,request|changes,error)
            got=await call(START,request)
            await call(START,request,'APPROVAL_ALREADY_USED')
            query=request|{'job_id':got['jobId']}
            deadline=asyncio.get_running_loop().time()+40
            while asyncio.get_running_loop().time()<deadline:
                result=await call(STATUS,query)
                if result['state'] in ('published','failed','cancelled'):
                    assert result['state']==('failed' if failure else 'published'), result
                    if failure:
                        assert result['failureCode']==failure and result['receipt'] is None, result
                    assert await call(CANCEL,query)==result
                    return result
                await asyncio.sleep(.05)
            raise AssertionError('No terminal native render receipt')


if __name__=='__main__':
    print(json.dumps(asyncio.run(check(Path(sys.argv[1]),sys.argv[2],next(iter(sys.argv[3:]),None)))))

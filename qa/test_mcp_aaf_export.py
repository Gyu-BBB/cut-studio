"""Official SDK approval/negative tests and anonymous native AAF export."""
import asyncio,hashlib,json,os,sys
from pathlib import Path
from mcp_read_store import SUFFIX,snapshot_revision
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,stdio_client

TOOL='export_approved_aaf_offline'
TOKEN='d'*32

async def qa(root,pid,vid,aid):
    media=root/'media'; projects=root/'projects'; output=root/'mcp-render-output'
    p=projects/(pid+SUFFIX); v=media/(vid+'.mp4'); a=media/(aid+'.wav')
    preserved={x:x.read_bytes() for x in (p,v,a,v.with_suffix('.json'),a.with_suffix('.json'))}
    rev=snapshot_revision(json.loads(preserved[p]))
    digest=lambda b:hashlib.sha256(b).hexdigest()
    args={'approval_id':TOKEN}
    before=set(output.iterdir())
    def session(*flags):
        config=parameters(root,*flags);config.env['CUT_STUDIO_AAF_PYTHON']=os.environ['CUT_STUDIO_AAF_PYTHON']
        return stdio_client(config)
    def approved(revision=rev,audio_hash=digest(preserved[a])):
        return session('--approve-aaf-offline-export',TOKEN,pid,revision,vid,digest(preserved[v]),aid,audio_hash)
    async with session() as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=20) as c:
            await c.initialize();assert TOOL not in {t.name for t in (await c.list_tools()).tools}
    for mode,code in ((approved('sha256:'+'1'*64),'REVISION_MISMATCH'),(approved(audio_hash='2'*64),'AAF_EXPORT_SOURCE_DIGEST_MISMATCH')):
        async with mode as (r,w):
            async with ClientSession(r,w,read_timeout_seconds=20) as c:
                await c.initialize();bad=await c.call_tool(TOOL,args)
                assert bad.is_error and code in bad.model_dump_json(),bad
    async with approved() as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=20) as c:
            await c.initialize()
            tools={t.name:t for t in (await c.list_tools()).tools}
            assert tools[TOOL].annotations.read_only_hint is False
            for bad,code in ((args|{'path':'non-echo-private'},'INVALID_AAF_EXPORT_ARGUMENTS'),({'approval_id':'a'*32},'AAF_EXPORT_NOT_APPROVED')):
                result=await c.call_tool(TOOL,bad)
                assert result.is_error and code in result.model_dump_json() and 'non-echo-private' not in result.model_dump_json(),result
            stash=v.with_suffix('.backup');v.rename(stash)
            try:
                v.symlink_to(stash.name);bad=await c.call_tool(TOOL,args)
                assert bad.is_error and 'AAF_EXPORT_INPUT_UNAVAILABLE' in bad.model_dump_json(),bad
            finally:v.unlink();stash.rename(v)
            assert set(output.iterdir())==before
            result=await c.call_tool(TOOL,args);assert not result.is_error,result
            receipt=result.structured_content
            assert set(receipt)=={'ok','kind','outputId','pictureCuts','audioCuts','fps','manualRelink'}
            assert (receipt['pictureCuts'],receipt['audioCuts'],receipt['fps'])==(1,1,25)
            assert not any(x in result.model_dump_json() for x in (str(root),pid,vid,aid,digest(preserved[v]),digest(preserved[a]),rev))
            bad=await c.call_tool(TOOL,args);assert bad.is_error and 'APPROVAL_ALREADY_USED' in bad.model_dump_json(),bad
    out=output/(receipt['outputId']+'.aaf')
    assert set(output.iterdir())==before|{out}
    assert out.stat().st_mode&0o777==0o600 and all(x.read_bytes()==b for x,b in preserved.items())
    print(json.dumps(receipt))

if __name__=='__main__':asyncio.run(qa(Path(sys.argv[1]),*sys.argv[2:]))

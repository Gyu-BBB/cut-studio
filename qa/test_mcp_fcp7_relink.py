"""Real SDK + native browser XCH-01 comparison and relink geometry oracle."""
import asyncio
import hashlib
import json
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

from mcp_read_store import SUFFIX,snapshot_revision
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,stdio_client

TOOL='export_approved_fcp7_relink'


async def qa(root,pid,aid,native):
    source=root/'media'/(aid+'.mp4')
    proj=root/'projects'/(pid+SUFFIX)
    met=source.with_suffix('.json')
    paths=[source,proj,met]
    old=[p.read_bytes() for p in paths]
    rev=snapshot_revision(json.loads(old[1]))
    h=hashlib.sha256(old[0]).hexdigest()
    dest=root/'mcp-render-output'
    args={'project_id':pid,'asset_id':aid,'expected_revision':rev}
    async with stdio_client(parameters(root)) as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=20) as c:
            await c.initialize()
            assert TOOL not in {tool.name for tool in (await c.list_tools()).tools}
    def approved(checksum=h, revision=rev):
        return stdio_client(parameters(root,'--approve-fcp7-relink-export',pid,aid,revision,checksum))
    async with approved('1'*64) as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=20) as c:
            await c.initialize()
            fail=await c.call_tool(TOOL,args)
            assert fail.is_error and 'FCP7_SOURCE_DIGEST_MISMATCH' in fail.model_dump_json(),fail
    assert not list(dest.iterdir())
    async with approved('1'*64,'sha256:'+'2'*64) as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=20) as c:
            await c.initialize()
            fail=await c.call_tool(TOOL,args|{'expected_revision':'sha256:'+'2'*64})
            assert fail.is_error and 'REVISION_MISMATCH' in fail.model_dump_json(),fail
    async with approved() as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=20) as c:
            await c.initialize()
            for wrong,code in ((args|{'path':'must-not-echo'},'INVALID_FCP7_ARGUMENTS'),
                               (args|{'asset_id':'other'},'FCP7_NOT_APPROVED')):
                fail=await c.call_tool(TOOL,wrong)
                assert fail.is_error and code in fail.model_dump_json() and 'must-not-echo' not in fail.model_dump_json(),fail
            stash=source.with_suffix('.bak')
            source.rename(stash)
            try:
                source.symlink_to(stash.name)
                fail=await c.call_tool(TOOL,args)
                assert fail.is_error and 'FCP7_INPUT_UNAVAILABLE' in fail.model_dump_json(),fail
                assert not list(dest.iterdir())
            finally:
                source.unlink()
                stash.rename(source)
            result=await c.call_tool(TOOL,args)
            assert not result.is_error,result
            receipt=result.structured_content
            assert set(receipt)=={'ok','kind','outputId','cutCount','format','manualRelink'}
            assert receipt['cutCount']==2 and receipt['manualRelink'] is True
            fail=await c.call_tool(TOOL,args)
            assert fail.is_error and 'APPROVAL_ALREADY_USED' in fail.model_dump_json(),fail
    assert [p.read_bytes() for p in paths]==old
    output=dest/(receipt['outputId']+'.xml')
    assert output.stat().st_mode&0o777==0o600
    raw=output.read_text()
    assert str(root) not in raw and 'privately' not in raw and 'original-id' not in raw and aid not in raw
    nr=ET.fromstring(native.read_text()); mr=ET.fromstring(raw)
    assert [n.text for n in mr.iter('pathurl')]==['file:///Cut-Studio-Relink/source.mp4']
    assert list(nr.iter('pathurl'))[0].text==source.resolve().as_uri()
    for doc in (nr,mr):
        for n in doc.iter():
            if n.tag in ('name','pathurl'):
                n.text='explicit-relink-normalized'
            for key,value in n.attrib.items():
                n.set(key,value.replace('original-id-one','clip-1').replace('original-id-two','clip-2').replace(aid,'source'))
            if n.tag=='linkclipref':
                n.text=n.text.replace('original-id-one','clip-1').replace('original-id-two','clip-2')
    assert ET.tostring(nr)==ET.tostring(mr)
    verified=ET.fromstring(raw)
    assert verified.findtext('sequence/rate/timebase')=='30' and verified.findtext('sequence/rate/ntsc')=='FALSE'
    for lane in ('video','audio'):
        nodes=verified.findall(f'./sequence/media/{lane}/track/clipitem')
        assert [[int(c.findtext(k)) for k in ('start','end','in','out')] for c in nodes]==[[0,2,1,3],[2,4,4,6]]
        assert all(len(n.findall('link'))==2 for n in nodes)
    print(receipt['outputId'])


if __name__=='__main__':
    asyncio.run(qa(Path(sys.argv[1]),sys.argv[2],sys.argv[3],Path(sys.argv[4])))

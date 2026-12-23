"""Official SDK title/gain fixture guard plus native XML semantic comparison."""
import asyncio
import hashlib
import json
from pathlib import Path
import sys
import unittest
import xml.etree.ElementTree as ET

from mcp_approved_fcp7_title_audio import TITLE_SHA,TITLE,_projection
from mcp_read_store import SUFFIX,snapshot_revision
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,stdio_client

TOOL='export_approved_fcp7_title_gain'
TOKEN='6'*32


async def qa(root,pid,aid,ordinary):
    media=root/'media'; proj=root/'projects'/(pid+SUFFIX)
    source=media/(aid+'.wav');meta=source.with_suffix('.json');dest=root/'mcp-render-output'
    before={f:f.read_bytes() for f in (source,meta,proj)}
    def sha(data):return hashlib.sha256(data).hexdigest()
    rev=snapshot_revision(json.loads(before[proj]))
    args={'approval_id':TOKEN}
    async with stdio_client(parameters(root)) as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=20) as c:
            await c.initialize()
            assert TOOL not in {t.name for t in (await c.list_tools()).tools}
    def approved(digest=sha(before[source]),revision=rev):
        return stdio_client(parameters(root,'--approve-fcp7-title-gain',TOKEN,pid,aid,revision,digest,TITLE_SHA))
    for mode,code in ((approved('1'*64),'FCP7_TITLE_GAIN_SOURCE_DIGEST_MISMATCH'),
                      (approved(revision='sha256:'+'2'*64),'REVISION_MISMATCH')):
        async with mode as (r,w):
            async with ClientSession(r,w,read_timeout_seconds=20) as c:
                await c.initialize()
                fail=await c.call_tool(TOOL,args)
                assert fail.is_error and code in fail.model_dump_json(),fail
    alt=json.loads(before[proj])
    alt['clips'][0]['text']='non-fixture synthetic negative'
    proj.write_text(json.dumps(alt))
    try:
        async with approved(revision=snapshot_revision(alt)) as (r,w):
            async with ClientSession(r,w,read_timeout_seconds=20) as c:
                await c.initialize()
                fail=await c.call_tool(TOOL,args)
                assert fail.is_error and 'FCP7_TITLE_GAIN_SCOPE' in fail.model_dump_json(),fail
                assert 'non-fixture synthetic negative' not in fail.model_dump_json()
    finally:proj.write_bytes(before[proj])
    assert not list(dest.iterdir())
    async with approved() as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=20) as c:
            await c.initialize()
            tools={t.name:t for t in (await c.list_tools()).tools}
            assert TOOL in tools and not tools[TOOL].annotations.read_only_hint
            assert not tools[TOOL].annotations.open_world_hint
            for wrong,code in ((args|{'title':'do-not-echo'},'INVALID_FCP7_TITLE_GAIN_ARGUMENTS'),
                               ({'approval_id':'b'*32},'FCP7_TITLE_GAIN_NOT_APPROVED')):
                fail=await c.call_tool(TOOL,wrong)
                assert fail.is_error and code in fail.model_dump_json() and 'do-not-echo' not in fail.model_dump_json()
            held=source.with_suffix('.held')
            source.rename(held)
            try:
                source.symlink_to(held.name)
                fail=await c.call_tool(TOOL,args)
                assert fail.is_error and 'FCP7_TITLE_GAIN_INPUT_UNAVAILABLE' in fail.model_dump_json(),fail
            finally:
                source.unlink();held.rename(source)
            result=await c.call_tool(TOOL,args)
            assert not result.is_error,result
            receipt=result.structured_content
            assert set(receipt)=={'ok','kind','format','outputId','titleCount','audioGainCount','manualRelink'}
            assert receipt['titleCount']==receipt['audioGainCount']==1 and receipt['manualRelink']
            assert TITLE not in result.model_dump_json() and str(root) not in result.model_dump_json() and aid not in result.model_dump_json()
            fail=await c.call_tool(TOOL,args)
            assert fail.is_error and 'APPROVAL_ALREADY_USED' in fail.model_dump_json(),fail
    assert all(f.read_bytes()==data for f,data in before.items())
    output=dest/(receipt['outputId']+'.xml')
    assert list(dest.iterdir())==[output] and output.stat().st_mode&0o777==0o600
    x=ET.parse(ordinary).getroot()
    y=ET.parse(output).getroot()
    assert [n.text for n in y.iter('pathurl')]==['file:///Cut-Studio-Relink/source.wav']
    assert [n.text for n in x.iter('pathurl')]==[source.resolve().as_uri()]
    assert y.findtext('.//channelcount')=='1'
    content=output.read_text()
    assert str(root) not in content and aid not in content and 'private' not in content
    for dom in (x,y):
        for el in dom.iter():
            if el.tag in ('name','pathurl'):el.text='known normalized alias'
            for name,value in el.attrib.items():
                el.set(name,value.replace('fixture-title-slot','title').replace('fixture-gain-slot','gain-audio').replace(aid,'source'))
    assert ET.tostring(x)==ET.tostring(y)
    print(json.dumps(receipt))


class TitleGainProjectionQA(unittest.TestCase):
    def test_exact_fixture_or_refusal(self):
        def fixture():
            return dict(width=1280,height=720,fps=30,
                        assets=[{'id':'asset'}],tracks=[{'id':'v','type':'visual'},{'id':'a','type':'audio'}],
                        clips=[dict(id='title',kind='text',trackId='v',start=1/30,duration=5/30,sourceIn=0,
                                    text=TITLE,fontFamily='Georgia',fontSize=52,color='#2266ee',textAlign='right'),
                               dict(id='audio',kind='audio',trackId='a',assetId='asset',start=0,duration=8/30,
                                    sourceIn=2/30,volume=.42)])
        projected,end=_projection(fixture(),'asset')
        self.assertEqual(end,10)
        self.assertEqual(projected['clips'][0]['text'],TITLE)
        self.assertEqual(projected['clips'][1]['volume'],.42)
        for i,k,v in ((0,'text','other title'),(0,'lineSpacing',10),(1,'volume',1),(1,'duration',1.0),(1,'fadeIn',.1)):
            with self.subTest(field=k):
                doc=fixture();doc['clips'][i][k]=v
                from mcp_read_store import ReadFault
                with self.assertRaises(ReadFault):
                    _projection(doc,'asset')

if __name__=='__main__':
    asyncio.run(qa(Path(sys.argv[1]),sys.argv[2],sys.argv[3],Path(sys.argv[4])))

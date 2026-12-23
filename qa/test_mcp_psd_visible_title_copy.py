"""Official SDK scope, staged source tamper/hidden rejection, private publication."""
import asyncio,hashlib,json,sys,tempfile,unittest
from pathlib import Path
from pydantic import TypeAdapter
from mcp_capability_report import CapabilityReport,capability_report
from mcp_approved_psd_visible_title_copy import ApprovedPSDVisibleTitleCopyStore
from mcp_read_store import SUFFIX,ReadFault,snapshot_revision
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,stdio_client
from qa.test_psd_visible_title_copy import fixture

TOKEN='c'*32
FLAG='--approve-psd-visible-title-copy'
TOOL='apply_approved_psd_visible_title_copy'


def seed(root):
    for name in ('projects','media','mcp-media-import'):
        path=root/name;path.mkdir(mode=0o700,exist_ok=True);path.chmod(0o700)
    source=root/'mcp-media-import'/(TOKEN+'.psd')
    raw=fixture();source.write_bytes(raw);source.chmod(0o600)
    return source,raw


def params(root,raw):
    return parameters(root,FLAG,TOKEN,hashlib.sha256(raw).hexdigest())


async def bridge(root):
    source,raw=seed(root)
    async with stdio_client(params(root,raw)) as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=20) as c:
            await c.initialize()
            result=await c.call_tool(TOOL,{'approval_id':TOKEN})
            if result.is_error:raise RuntimeError(result)
            receipt=result.structured_content
    assert source.read_bytes()==raw
    return receipt


class VisibleTitleCopySDKQA(unittest.TestCase):
    def test_exact_sdk_scope_digest_hidden_and_new_private_copy(self):
        async def run():
            root=Path(self.enterContext(tempfile.TemporaryDirectory()));source,raw=seed(root)
            keep=root/'projects'/'unrelated.cutstudio.json';keep.write_bytes(b'untouched unrelated')
            before=keep.read_bytes()
            async with stdio_client(parameters(root)) as (r,w):
                async with ClientSession(r,w,read_timeout_seconds=10) as c:
                    await c.initialize();default={t.name for t in (await c.list_tools()).tools}
                    self.assertNotIn(TOOL,default)
            hidden=fixture(hidden=True);source.write_bytes(hidden)
            async with stdio_client(params(root,hidden)) as (r,w):
                async with ClientSession(r,w,read_timeout_seconds=10) as c:
                    await c.initialize()
                    result=await c.call_tool(TOOL,{'approval_id':TOKEN})
                    self.assertTrue(result.is_error);self.assertIn('PSD_VISIBLE_TITLE_COPY_UNSUPPORTED_OR_UNAVAILABLE',result.model_dump_json())
            source.write_bytes(raw)
            async with stdio_client(params(root,raw)) as (r,w):
                async with ClientSession(r,w,read_timeout_seconds=20) as c:
                    await c.initialize()
                    tools={t.name:t for t in (await c.list_tools()).tools}
                    self.assertEqual(set(tools),default|{TOOL});self.assertFalse(tools[TOOL].annotations.read_only_hint)
                    for args,code in (({'approval_id':'a'*32},'PSD_VISIBLE_TITLE_COPY_NOT_APPROVED'),
                                      ({'approval_id':TOKEN,'path':'private.psd'},'INVALID_PSD_VISIBLE_TITLE_COPY_ARGUMENTS')):
                        result=await c.call_tool(TOOL,args)
                        self.assertTrue(result.is_error);self.assertIn(code,result.model_dump_json())
                    source.write_bytes(raw+b'tamper')
                    result=await c.call_tool(TOOL,{'approval_id':TOKEN})
                    self.assertTrue(result.is_error);self.assertIn('PSD_VISIBLE_TITLE_COPY_DIGEST_MISMATCH',result.model_dump_json())
                    source.write_bytes(raw)
                    stash=source.with_suffix('.stash');source.rename(stash)
                    source.symlink_to(stash.name)
                    try:
                        result=await c.call_tool(TOOL,{'approval_id':TOKEN});self.assertTrue(result.is_error)
                        self.assertIn('PSD_VISIBLE_TITLE_COPY_SOURCE_UNAVAILABLE',result.model_dump_json())
                    finally:source.unlink();stash.rename(source)
                    self.assertEqual(list((root/'media').iterdir()),[])
                    self.assertEqual(list((root/'projects').iterdir()),[keep])
                    result=await c.call_tool(TOOL,{'approval_id':TOKEN});self.assertFalse(result.is_error,result)
                    receipt=result.structured_content
                    self.assertTrue(receipt['titleInitiallyMuted'])
                    self.assertFalse(receipt['originalTypographyRetained'])
                    self.assertNotIn('CUT',result.model_dump_json())
                    new=root/'projects'/(receipt['projectId']+SUFFIX)
                    project=json.loads(new.read_bytes());self.assertEqual(snapshot_revision(project),receipt['revision'])
                    self.assertEqual([t['muted'] for t in project['tracks']],[False,True])
                    self.assertEqual([c['kind'] for c in project['clips']],['image','text'])
                    self.assertEqual(project['clips'][1]['text'],'CUT')
                    self.assertEqual(len(list((root/'media').iterdir())),2)
                    self.assertTrue(all(p.stat().st_mode&0o777==0o600 for p in [new,*((root/'media').iterdir())]))
                    self.assertNotIn(str(root),result.model_dump_json())
                    fail=await c.call_tool(TOOL,{'approval_id':TOKEN})
                    self.assertTrue(fail.is_error);self.assertIn('APPROVAL_ALREADY_USED',fail.model_dump_json())
            self.assertEqual(keep.read_bytes(),before);self.assertEqual(source.read_bytes(),raw)
        asyncio.run(run())

    def test_project_publication_conflict_rolls_back_media(self):
        root=Path(self.enterContext(tempfile.TemporaryDirectory()));source,raw=seed(root)
        payload=root/'payload';payload.write_bytes(b'dummy')
        conflicted=root/'projects'/'unrelated.cutstudio.json';conflicted.write_bytes(b'preserve')
        store=ApprovedPSDVisibleTitleCopyStore(root,(TOKEN,hashlib.sha256(raw).hexdigest()))
        try:
            entries=[(payload,store._media_fd,'one.png',100),(payload,store._media_fd,'one.json',100),(payload,store._fd,conflicted.name,100)]
            with self.assertRaisesRegex(ReadFault,'PSD_VISIBLE_TITLE_COPY_OUTPUT_CONFLICT'):
                store._publish_group(entries,lambda:None)
            self.assertEqual(list((root/'media').iterdir()),[]);self.assertEqual(conflicted.read_bytes(),b'preserve')
            self.assertFalse(store._used)
        finally:store.close()

    def test_source_changed_before_project_commit_rolls_back_media(self):
        root=Path(self.enterContext(tempfile.TemporaryDirectory()));source,raw=seed(root)
        payload=root/'payload';payload.write_bytes(b'dummy')
        store=ApprovedPSDVisibleTitleCopyStore(root,(TOKEN,hashlib.sha256(raw).hexdigest()))
        try:
            calls=[]
            def check_inputs():
                calls.append(1)
                if len(calls)==2:raise ReadFault('PSD_VISIBLE_TITLE_COPY_SOURCE_CHANGED')
            entries=[(payload,store._media_fd,'one.png',100),(payload,store._media_fd,'one.json',100),(payload,store._fd,'new.cutstudio.json',100)]
            with self.assertRaisesRegex(ReadFault,'PSD_VISIBLE_TITLE_COPY_SOURCE_CHANGED'):
                store._publish_group(entries,check_inputs)
            self.assertEqual(len(calls),2)
            self.assertEqual(list((root/'media').iterdir()),[])
            self.assertEqual(list((root/'projects').iterdir()),[])
            self.assertFalse(store._used)
        finally:store.close()

    def test_catalog(self):
        row=next(x for x in TypeAdapter(CapabilityReport).validate_python(capability_report())['availableModes'] if x['startupFlag']==FLAG)
        self.assertEqual(row['additionalTools'],[TOOL]);self.assertTrue(row['opensMedia'])


if __name__=='__main__':
    if len(sys.argv)==3 and sys.argv[1]=='--browser-bridge':
        print(json.dumps(asyncio.run(bridge(Path(sys.argv[2])))))
    else:unittest.main()

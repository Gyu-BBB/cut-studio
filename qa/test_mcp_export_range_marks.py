"""Pinned official SDK proof for exact native In/Out range marks."""
import asyncio,json,sys,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from mcp_export_range_marks import ApprovedExportRangeMarksStore,ExportRangeMarksStore
from mcp_read_store import ReadFault,SUFFIX,snapshot_revision
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,PRIVATE_PATH,SECRET,project,stdio_client,write

PRE='preview_export_range_marks'
APPLY='apply_approved_export_range_marks_copy'
FLAG='--enable-export-range-marks-preview'


def cli(root,req):
    return parameters(root,'--approve-export-range-marks-copy',req['project_id'],str(req['start_frame']),
                      str(req['end_frame_exclusive']),req['expected_revision'])


async def native_copy(root,req):
    async with stdio_client(cli(root,req)) as (recv,send):
        async with ClientSession(recv,send,read_timeout_seconds=10) as c:
            await c.initialize()
            a=await c.call_tool(PRE,req);b=await c.call_tool(APPLY,req)
            if a.is_error or b.is_error:raise RuntimeError(f'{a} {b}')
            assert a.structured_content['targetRange']==b.structured_content['targetRange']
            new=b.structured_content
            guides=await c.call_tool('get_timeline_guides',{'project_id':new['projectId'],'expected_revision':new['revision']})
            if guides.is_error:raise RuntimeError(str(guides))
            assert guides.structured_content['exportRange']==new['targetRange']
            return new


class ExportMarksQA(unittest.TestCase):
    def setUp(self):
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.projects=self.root/'projects';self.projects.mkdir(mode=0o700)
        self.doc=project('fixture')
        self.doc['exportRange']={'in':.1}
        self.doc['markers'].append({'id':'guard-end','name':SECRET+PRIVATE_PATH,'time':.4})
        self.file=write(self.projects,'fixture',self.doc);self.original=self.file.read_bytes()
        self.req={'project_id':'fixture','start_frame':4,'end_frame_exclusive':20,
                  'expected_revision':snapshot_revision(self.doc)}

    def test_sdk_exact_mark_copy_matches_readonly_guide_without_names(self):
        async def go():
            async with stdio_client(parameters(self.root,FLAG)) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=10) as c:
                    await c.initialize()
                    self.assertNotIn(APPLY,{tool.name for tool in (await c.list_tools()).tools})
                    good=await c.call_tool(PRE,self.req);self.assertFalse(good.is_error,good)
                    self.assertEqual(good.structured_content['previousRange'],
                      {'startFrame':3,'endFrameExclusive':None,'status':'incomplete'})
                    self.assertEqual(good.structured_content['targetRange'],
                      {'startFrame':4,'endFrameExclusive':20,'status':'ready'})
                    for change,code in (({'end_frame_exclusive':41},'EXPORT_RANGE_OUTSIDE_PROGRAM'),
                        ({'end_frame_exclusive':4},'INVALID_EXPORT_RANGE_MARKS'),
                        ({'start_frame':True},'INVALID_EXPORT_RANGE_MARKS_ARGUMENTS')):
                        rejected=await c.call_tool(PRE,self.req|change)
                        self.assertTrue(rejected.is_error,rejected);self.assertIn(code,rejected.model_dump_json())
            self.assertEqual(list(self.projects.iterdir()),[self.file])
            async with stdio_client(cli(self.root,self.req)) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=10) as c:
                    await c.initialize()
                    async def reject(alt,code):
                        rejected=await c.call_tool(APPLY,self.req|alt)
                        self.assertTrue(rejected.is_error,rejected);self.assertIn(code,rejected.model_dump_json())
                    await reject({'start_frame':5},'EXPORT_RANGE_MARKS_NOT_APPROVED')
                    await reject({'path':PRIVATE_PATH},'INVALID_EXPORT_RANGE_MARKS_ARGUMENTS')
                    self.file.write_text(json.dumps(self.doc|{'name':'new revision'}))
                    await reject({},'REVISION_MISMATCH')
                    self.file.write_bytes(self.original)
                    done=await c.call_tool(APPLY,self.req);self.assertFalse(done.is_error,done)
                    for value in (PRIVATE_PATH,SECRET,str(self.root),'guard-end','secret-marker'):
                        self.assertNotIn(value,done.model_dump_json())
                    copy=done.structured_content
                    expected=json.loads(self.original);expected['id']=copy['projectId']
                    expected['exportRange']={'in':4/30,'out':20/30}
                    dest=self.projects/(copy['projectId']+SUFFIX)
                    self.assertEqual(json.loads(dest.read_bytes()),expected)
                    self.assertEqual(copy['revision'],snapshot_revision(expected))
                    await reject({},'APPROVAL_ALREADY_USED')
            self.assertCountEqual(self.projects.iterdir(),[self.file,dest])
        asyncio.run(go())
        self.assertEqual(self.file.read_bytes(),self.original)

    def test_native_renderable_bound_excludes_longer_matte_and_no_overwrite(self):
        self.doc['tracks'].append({'id':'source-matte','type':'visual'})
        self.doc['clips'][0]['trackMatte']={'track':'source-matte'}
        self.doc['clips'].append({'id':'longer','kind':'image','trackId':'source-matte','start':0,'duration':4})
        self.file.write_text(json.dumps(self.doc))
        req=self.req|{'expected_revision':snapshot_revision(self.doc)}
        store=ExportRangeMarksStore(self.root)
        self.addCleanup(store.close)
        self.assertEqual(store.get_timeline_guides('fixture',req['expected_revision'])['durationFrames'],120)
        self.assertEqual(store.preview_export_range_marks(**req)['programDurationFrames'],30)
        with self.assertRaisesRegex(ReadFault,'^EXPORT_RANGE_OUTSIDE_PROGRAM$'):
            store.preview_export_range_marks(**(req|{'end_frame_exclusive':31}))
        self.doc['exportRange']={'in':4/30,'out':20/30}
        self.file.write_text(json.dumps(self.doc))
        with self.assertRaisesRegex(ReadFault,'^EXPORT_RANGE_NO_CHANGE$'):
            store.preview_export_range_marks(**(req|{'expected_revision':snapshot_revision(self.doc)}))
        self.file.write_bytes(self.original)
        approved=ApprovedExportRangeMarksStore(self.root,tuple(self.req.values()))
        self.addCleanup(approved.close)
        occupied=self.projects/('a'*32+SUFFIX);occupied.write_bytes(b'previous unrelated copy')
        with patch('mcp_export_range_marks.uuid4',return_value=SimpleNamespace(hex='a'*32)), \
             patch('mcp_split_copy_store.uuid4',return_value=SimpleNamespace(hex='b'*32)):
            with self.assertRaisesRegex(ReadFault,'^COPY_NAME_CONFLICT$'):
                approved.apply_approved_export_range_marks_copy(**self.req)
        self.assertCountEqual(self.projects.iterdir(),[self.file,occupied])
        self.assertEqual(occupied.read_bytes(),b'previous unrelated copy')


if __name__=='__main__':
    if len(sys.argv)==6 and sys.argv[1]=='--browser-bridge':
        root,ident,start,end=Path(sys.argv[2]),sys.argv[3],int(sys.argv[4]),int(sys.argv[5])
        p=json.loads((root/'projects'/(ident+SUFFIX)).read_bytes())
        req={'project_id':ident,'start_frame':start,'end_frame_exclusive':end,'expected_revision':snapshot_revision(p)}
        print(json.dumps(asyncio.run(native_copy(root,req))))
    else:unittest.main()

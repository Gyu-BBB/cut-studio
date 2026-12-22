"""SDK and pure verification for explicit native media bin assignments."""
import asyncio
import json
from pathlib import Path
import sys
import tempfile
import unittest

from mcp_media_bin_assign import ApprovedMediaBinAssignStore
from mcp_read_store import ReadFault, SUFFIX, snapshot_revision
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession, project, stdio_client, write

TOOL='apply_approved_media_bin_assign_copy'


async def assigned(root, pid, aid, fid):
    file=root/'projects'/(pid+SUFFIX)
    before=file.read_bytes()
    original=json.loads(before)
    rev=snapshot_revision(original)
    args={'project_id':pid,'asset_id':aid,'folder_id':fid,'expected_revision':rev}
    async with stdio_client(parameters(root)) as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=15) as c:
            await c.initialize()
            assert TOOL not in {t.name for t in (await c.list_tools()).tools}
    async with stdio_client(parameters(root,'--approve-media-bin-assign-copy',pid,aid,fid,rev)) as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=15) as c:
            await c.initialize()
            for wrong,code in ((args|{'label':'private-noecho'},'INVALID_MEDIA_BIN_ASSIGN_ARGUMENTS'),
                               (args|{'folder_id':'unfiled'},'MEDIA_BIN_ASSIGN_NOT_APPROVED')):
                denied=await c.call_tool(TOOL,wrong)
                assert denied.is_error and code in denied.model_dump_json() and 'private-noecho' not in denied.model_dump_json()
            file.write_text(json.dumps(original|{'name':'stale synthetic revision'}),encoding='utf8')
            try:
                denied=await c.call_tool(TOOL,args)
                assert denied.is_error and 'REVISION_MISMATCH' in denied.model_dump_json()
            finally:file.write_bytes(before)
            out=await c.call_tool(TOOL,args)
            assert not out.is_error,out
            for item in original['mediaBin']['folders']:
                assert item['name'] not in out.model_dump_json()
            assert 'private-original-media-name' not in out.model_dump_json()
            again=await c.call_tool(TOOL,args)
            assert again.is_error and 'APPROVAL_ALREADY_USED' in again.model_dump_json()
            assert file.read_bytes()==before
            copy=json.loads((root/'projects'/(out.structured_content['projectId']+SUFFIX)).read_bytes())
            original['id']=copy['id'];original['mediaBin']['assignments'][aid]=fid
            assert original==copy
            return out.structured_content


class MediaBinApprovalQA(unittest.TestCase):
    def test_exact_metadata_only_in_absent_media_directory(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); folder=root/'projects';folder.mkdir(mode=0o700)
            p=project('fixture')
            p['assets']=[{'id':'img','name':'private-original-media-name'}]
            p['mediaBin']={'folders':[{'id':'old','name':'private-existing-folder'},
                                      {'id':'new','name':'private-destination-folder'}],
                           'assignments':{'img':'old'}}
            write(folder,'fixture',p)
            out=asyncio.run(assigned(root,'fixture','img','new'))
            self.assertEqual(out['assetId'],'img')
            self.assertFalse((root/'media').exists())

    def test_uncanonical_missing_and_noop_leave_only_source(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); folder=root/'projects';folder.mkdir(mode=0o700)
            p=project('fixture');p['assets']=[{'id':'img'}]
            p['mediaBin']={'folders':[{'id':'h','name':'Private Folder'}],'assignments':{'img':'h'}}
            for case,asset,target,extra in (
                ('MEDIA_BIN_ASSIGN_NO_CHANGE','img','h',{}),
                ('MEDIA_BIN_ASSET_UNAVAILABLE','missing','h',{}),
                ('MEDIA_BIN_FOLDER_UNAVAILABLE','img','missing',{}),
                ('MEDIA_BIN_STATE_NOT_CANONICAL','img','h',{'assignments':{'img':'nowhere'}}),
            ):
                saved=p|{'mediaBin':p['mediaBin']|extra};source=write(folder,'fixture',saved)
                rev=snapshot_revision(saved);store=ApprovedMediaBinAssignStore(root,('fixture',asset,target,rev))
                try:
                    with self.assertRaisesRegex(ReadFault,case):
                        store.apply_approved_media_bin_assign_copy('fixture',asset,target,rev)
                    self.assertEqual(list(folder.iterdir()),[source])
                finally:store.close()


if __name__=='__main__':
    if sys.argv[1:2]==['--browser-bridge']:
        print(json.dumps(asyncio.run(assigned(Path(sys.argv[2]),*sys.argv[3:]))))
    else:unittest.main()

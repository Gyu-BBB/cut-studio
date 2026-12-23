"""Actual official SDK saved trim history pair; no native media opened by MCP."""
import asyncio,json,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from edit_split_copy import trim_copy
from mcp_read_store import ReadFault,SUFFIX,snapshot_revision
from mcp_trim_history import ApprovedTrimHistoryStore
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,PRIVATE_PATH,SECRET,project,stdio_client,write

FLAG='--approve-trim-history-copy'
PREVIEW='preview_trim_history'
APPLY='apply_approved_trim_history_copy'

async def check(root,before,after,clip,track,direction):
    folder=root/'projects'
    original=lambda ident:folder/(ident+SUFFIX)
    raw_before,raw_after=original(before).read_bytes(),original(after).read_bytes()
    rev_before,rev_after=(snapshot_revision(json.loads(raw)) for raw in (raw_before,raw_after))
    cli=parameters(root,FLAG,before,after,clip,track,rev_before,rev_after,direction)
    request=dict(before_project_id=before,after_project_id=after,clip_id=clip,track_id=track,
                 before_revision=rev_before,after_revision=rev_after,direction=direction)
    inventory=sorted(folder.iterdir())
    async with stdio_client(cli) as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=10) as c:
            await c.initialize()
            tools={t.name:t for t in (await c.list_tools()).tools}
            assert tools[PREVIEW].annotations.read_only_hint and not tools[APPLY].annotations.read_only_hint
            for override,code in (({'direction':'redo' if direction=='undo' else 'undo'},'TRIM_HISTORY_NOT_APPROVED'),
                                  ({'before_revision':rev_after},'TRIM_HISTORY_NOT_APPROVED'),
                                  ({'clip_id':'wrong'},'TRIM_HISTORY_NOT_APPROVED'),
                                  ({'path':'private'},'INVALID_TRIM_HISTORY_ARGUMENTS')):
                bad=await c.call_tool(APPLY,request|override)
                assert bad.is_error and code in bad.model_dump_json(),bad
            preview=await c.call_tool(PREVIEW,request)
            assert not preview.is_error,preview
            assert sorted(folder.iterdir())==inventory
            result=await c.call_tool(APPLY,request)
            assert not result.is_error,result
            out=result.structured_content
            assert out['createdProject'] and not preview.structured_content['createdProject']
            assert not out['nativeBrowserHistoryAccessed'] and not out['filesVerified']
            assert out['before']==preview.structured_content['before'] and out['after']==preview.structured_content['after']
            assert not any(x in result.model_dump_json()+preview.model_dump_json() for x in (SECRET,PRIVATE_PATH,str(root)))
            copied=json.loads(original(out['projectId']).read_bytes())
            source=json.loads(raw_before if direction=='undo' else raw_after)
            assert copied==source|{'id':out['projectId']}
            assert len(list(folder.iterdir()))==len(inventory)+1
            assert original(before).read_bytes()==raw_before and original(after).read_bytes()==raw_after
            again=await c.call_tool(APPLY,request)
            assert again.is_error and 'APPROVAL_ALREADY_USED' in again.model_dump_json()
            return out


class TrimHistoryQA(unittest.TestCase):
    def setUp(self):
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.folder=self.root/'projects';self.folder.mkdir(mode=0o700)
        first=project('before')
        first['tracks']=[first['tracks'][0]|{'locked':False}]
        first['clips']=[first['clips'][0]|{'start':0,'duration':1,'sourceIn':0}]
        self.before=first
        self.rev_before=snapshot_revision(first)
        checked=trim_copy(first,{'projectId':'before','clipId':'clip-video','startFrame':0,
                  'endFrameExclusive':20,'expectedRevision':self.rev_before},new_project_id='after')
        self.assertTrue(checked['ok'],checked)
        self.after=checked['project'];self.rev_after=checked['revision']
        self.before_path=write(self.folder,'before',self.before);self.after_path=write(self.folder,'after',self.after)
        self.approval=('before','after','clip-video','v1',self.rev_before,self.rev_after,'undo')

    def test_sdk_undo_redo(self):
        for direction in ('undo','redo'):
            report=asyncio.run(check(self.root,'before','after','clip-video','v1',direction))
            self.assertEqual(report['before']['sequenceOutFrame'],30)
            self.assertEqual(report['after']['sequenceOutFrame'],20)

    def test_relationship_and_witness_fail_closed(self):
        # Exact digest approval cannot bypass relationship validation.
        unrelated=self.after|{'name':'different'}
        write(self.folder,'after',unrelated)
        args=self.approval[:5]+(snapshot_revision(unrelated),'undo')
        store=ApprovedTrimHistoryStore(self.root,args)
        try:
            with self.assertRaisesRegex(ReadFault,'TRIM_HISTORY_RELATION_MISMATCH'):store.apply(*args)
        finally:store.close()
        write(self.folder,'after',self.after)
        store=ApprovedTrimHistoryStore(self.root,self.approval)
        try:
            original=store._publish
            def stale(payload,newid,source_id,revision,**kwargs):
                write(self.folder,'after',unrelated)
                return original(payload,newid,source_id,revision,**kwargs)
            with patch.object(store,'_publish',side_effect=stale):
                with self.assertRaisesRegex(ReadFault,'REVISION_MISMATCH'):store.apply(*self.approval)
            self.assertEqual(set(self.folder.iterdir()),{self.before_path,self.after_path})
            write(self.folder,'after',self.after)
            with patch('mcp_split_copy_store.os.link',side_effect=OSError):
                with self.assertRaisesRegex(ReadFault,'COPY_WRITE_FAILED'):store.apply(*self.approval)
            self.assertEqual(set(self.folder.iterdir()),{self.before_path,self.after_path})
            self.assertTrue(store.apply(*self.approval)['createdProject'])
        finally:store.close()

    def test_mask_refused(self):
        masked=self.before|{'clips':[self.before['clips'][0]|{'maskShape':'rectangle'}]}
        write(self.folder,'before',masked)
        args=self.approval[:4]+(snapshot_revision(masked),self.rev_after,'undo')
        store=ApprovedTrimHistoryStore(self.root,args)
        try:
            with self.assertRaisesRegex(ReadFault,'OPACITY_COMPOSITE_UNSUPPORTED'):store.apply(*args)
        finally:store.close()

if __name__=='__main__':
    if len(sys.argv)==7 and sys.argv[1]=='--browser-bridge':
        _,_,root,before,after,clip,track=sys.argv
        print(json.dumps([asyncio.run(check(Path(root),before,after,clip,track,d)) for d in ('undo','redo')]))
    else:unittest.main()

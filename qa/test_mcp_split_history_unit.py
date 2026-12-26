"""Only synthetic saved snapshots and the shared publisher; no SDK import."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from edit_split_copy import split_copy
from mcp_read_store import ReadFault,snapshot_revision
from mcp_split_history import ApprovedSplitHistoryStore

class SplitHistoryUnit(unittest.TestCase):
    def setUp(self):
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.folder=self.root/'projects'; self.folder.mkdir(mode=0o700)
        self.before={'version':1,'id':'before','name':'synthetic',
            'fps':30,'width':1280,'height':720,
            'tracks':[{'id':'v1','type':'visual','locked':False}],
            'assets':[{'id':'asset','type':'video','duration':3.0,'path':'/private/never/open.mov'}],
            'clips':[{'id':'clip','trackId':'v1','kind':'video','start':0,'duration':1,'sourceIn':0,'assetId':'asset'}]}
        self.rev_before=snapshot_revision(self.before)
        check=split_copy(self.before,{'projectId':'before','clipId':'clip','atFrame':12,
                        'expectedRevision':self.rev_before},new_project_id='after',right_clip_id='right')
        self.assertTrue(check['ok'],check)
        self.after=check['project']; self.rev_after=check['revision']
        self.write(self.before);self.write(self.after)
        self.approval=('before','after','clip','right','v1',12,self.rev_before,self.rev_after,'undo')
    def write(self,p):
        (self.folder/(p['id']+'.cutstudio.json')).write_text(json.dumps(p))
    def entries(self):return {p.name:p.read_bytes() for p in self.folder.iterdir()}
    def test_undo_redo_and_one_shot(self):
        original=self.entries()
        for direction,source in [('undo',self.before),('redo',self.after)]:
            args=self.approval[:-1]+(direction,)
            store=ApprovedSplitHistoryStore(self.root,args)
            try:
                before=self.entries()
                preview=store.preview(*args)
                self.assertEqual(self.entries(),before)
                self.assertEqual([x['sequenceInFrame'] for x in preview['after']],[0,12])
                self.assertFalse(preview['createdProject'])
                self.assertNotIn('/private/',json.dumps(preview))
                out=store.apply(*args)
                copied=json.loads((self.folder/(out['projectId']+'.cutstudio.json')).read_bytes())
                self.assertEqual(copied,source|{'id':out['projectId']})
                self.assertEqual(snapshot_revision(copied),out['revision'])
                self.assertEqual({k:self.entries()[k] for k in before},before)
                self.assertEqual(len(self.entries()),len(before)+1)
                with self.assertRaisesRegex(ReadFault,'APPROVAL_ALREADY_USED'):store.apply(*args)
            finally:store.close()
        self.assertEqual({k:self.entries()[k] for k in original},original)
    def test_approval_and_relation(self):
        args=self.approval
        store=ApprovedSplitHistoryStore(self.root,args)
        try:
            before=self.entries()
            for wrong in (args[:5]+(True,)+args[6:],args[:3]+('different',)+args[4:],args[:-1]+('redo',)):
                with self.assertRaisesRegex(ReadFault,'SPLIT_HISTORY_NOT_APPROVED'):store.apply(*wrong)
            self.assertEqual(self.entries(),before)
        finally:store.close()
        modified=self.after|{'name':'different'};self.write(modified)
        args=args[:7]+(snapshot_revision(modified),'undo')
        store=ApprovedSplitHistoryStore(self.root,args)
        try:
            before=self.entries()
            with self.assertRaisesRegex(ReadFault,'SPLIT_HISTORY_RELATION_MISMATCH'):store.apply(*args)
            self.assertEqual(self.entries(),before)
        finally:store.close()
    def test_two_witnesses_and_failed_link(self):
        args=self.approval;store=ApprovedSplitHistoryStore(self.root,args)
        try:
            original=store._publish
            def stale(payload,newid,source_id,revision,**kwargs):
                self.write(self.after|{'name':'changed'})
                return original(payload,newid,source_id,revision,**kwargs)
            with patch.object(store,'_publish',side_effect=stale):
                with self.assertRaisesRegex(ReadFault,'REVISION_MISMATCH'):store.apply(*args)
            self.assertEqual(len(self.entries()),2)
            self.write(self.after)
            before=self.entries()
            with patch('mcp_split_copy_store.os.link',side_effect=OSError):
                with self.assertRaisesRegex(ReadFault,'COPY_WRITE_FAILED'):store.apply(*args)
            self.assertEqual(self.entries(),before)
            self.assertTrue(store.apply(*args)['createdProject'])
        finally:store.close()

if __name__=='__main__':unittest.main()

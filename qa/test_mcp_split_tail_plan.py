"""Targeted real MCP SDK coverage for one dependent split/trim plan."""
import asyncio
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from mcp_read_store import ReadFault, SUFFIX, snapshot_revision
from mcp_split_tail_plan import ApprovedSplitTailPlanStore
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession, PRIVATE_PATH, SECRET, project, stdio_client, write

FLAG = '--approve-split-tail-copy'
PREVIEW = 'preview_split_tail_plan'
APPLY = 'apply_approved_split_tail_copy'


async def check(root, ident, clip, split, end, rev):
    cli = parameters(root, FLAG, ident, clip, str(split), str(end), rev)
    doc = root/'projects'/(ident+SUFFIX)
    old = doc.read_bytes()
    names = sorted(doc.parent.iterdir())
    async with stdio_client(cli) as (recv, send):
        async with ClientSession(recv, send, read_timeout_seconds=12) as c:
            await c.initialize()
            tools = {t.name: t for t in (await c.list_tools()).tools}
            assert tools[PREVIEW].annotations.read_only_hint
            assert not tools[APPLY].annotations.read_only_hint
            req = dict(project_id=ident, clip_id=clip, split_frame=split,
                       end_frame_exclusive=end, expected_revision=rev)
            for name in (PREVIEW, APPLY):
                for change, code in (({'end_frame_exclusive': end+1}, 'SPLIT_TAIL_NOT_APPROVED'),
                                     ({'split_frame': True}, 'INVALID_SPLIT_TAIL_ARGUMENTS'),
                                     ({'steps': ['arbitrary']}, 'INVALID_SPLIT_TAIL_ARGUMENTS')):
                    bad = await c.call_tool(name, req|change)
                    assert bad.is_error and code in bad.model_dump_json(), bad
            preview = await c.call_tool(PREVIEW, req)
            assert not preview.is_error, preview
            assert sorted(doc.parent.iterdir()) == names
            out = await c.call_tool(APPLY, req)
            assert not out.is_error, out
            assert out.structured_content['steps'] == preview.structured_content['steps']
            assert [s['operation'] for s in out.structured_content['steps']] == ['split', 'shorten_right']
            assert out.structured_content['createdProject'] and not preview.structured_content['createdProject']
            assert len(list(doc.parent.iterdir())) == len(names)+1 and doc.read_bytes() == old
            assert not any(any(x in result.model_dump_json() for x in (SECRET,PRIVATE_PATH,str(root)))
                           for result in (preview,out))
            again = await c.call_tool(APPLY,req)
            assert again.is_error and 'APPROVAL_ALREADY_USED' in again.model_dump_json()
            return out.structured_content


class SplitTailQA(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.folder = self.root/'projects'; self.folder.mkdir(mode=0o700)
        self.doc = project('fixture')
        self.doc['tracks'][0]['locked'] = False
        self.doc['clips'] = [self.doc['clips'][0]|{'start':0,'duration':1,'sourceIn':0}]
        self.file = write(self.folder,'fixture',self.doc)
        self.rev = snapshot_revision(self.doc)
        self.args = ('fixture',self.doc['clips'][0]['id'],8,19,self.rev)

    def test_sdk(self):
        report = asyncio.run(check(self.root, *self.args))
        out = json.loads((self.folder/(report['projectId']+SUFFIX)).read_text())
        self.assertEqual([(c['start'], c['duration'], c['sourceIn']) for c in out['clips']],
                         [(0,8/30,0),(8/30,11/30,8/30)])

    def test_refusal_of_second_step_and_failed_publication(self):
        for args, code in ((self.args[:3]+(31,self.rev),'SPLIT_TAIL_MUST_SHORTEN'),
                           (self.args[:3]+(30,self.rev),'SPLIT_TAIL_MUST_SHORTEN'),
                           (self.args[:-1]+('sha256:'+'0'*64,), 'REVISION_MISMATCH')):
            store = ApprovedSplitTailPlanStore(self.root,args)
            try:
                with self.assertRaisesRegex(ReadFault,code): store.apply(*args)
            finally: store.close()
        store = ApprovedSplitTailPlanStore(self.root,self.args)
        try:
            with patch('mcp_split_copy_store.os.link',side_effect=OSError):
                with self.assertRaisesRegex(ReadFault,'COPY_WRITE_FAILED'): store.apply(*self.args)
            self.assertEqual(list(self.folder.iterdir()),[self.file])
            self.assertEqual(store.preview(*self.args)['steps'][-1]['after'][0]['sequenceOutFrame'],19)
            self.assertTrue(store.apply(*self.args)['createdProject'])
        finally: store.close()


if __name__ == '__main__':
    if len(sys.argv) == 7 and sys.argv[1] == '--browser-bridge':
        _, _, root, ident, clip, cut, end = sys.argv
        root = Path(root)
        data = json.loads((root/'projects'/(ident+SUFFIX)).read_text())
        print(json.dumps(asyncio.run(check(root,ident,clip,int(cut),int(end),snapshot_revision(data)))))
    else:
        unittest.main()

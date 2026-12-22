"""Real local MCP stdio contract for a new private native project."""
import asyncio
import json
from pathlib import Path
import stat
import sys
import tempfile
import unittest
from unittest.mock import patch

from mcp_new_project import ApprovedNewProjectStore
from mcp_read_store import ReadFault, SUFFIX, snapshot_revision
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession, stdio_client

TOOL = 'apply_approved_new_project'


async def create(root):
    async with stdio_client(parameters(root, '--approve-new-project', '720p30')) as (recv, send):
        async with ClientSession(recv, send, read_timeout_seconds=15) as c:
            await c.initialize()
            tools = {t.name:t for t in (await c.list_tools()).tools}
            assert not tools[TOOL].annotations.read_only_hint
            for args, code in (({}, 'INVALID_NEW_PROJECT_ARGUMENTS'),
                               ({'profile':'1080p30'}, 'NEW_PROJECT_NOT_APPROVED'),
                               ({'profile':'720p30','destination':'private-noecho'},'INVALID_NEW_PROJECT_ARGUMENTS')):
                r = await c.call_tool(TOOL, args)
                assert r.is_error and code in r.model_dump_json() and 'private-noecho' not in r.model_dump_json(), r
            r = await c.call_tool(TOOL, {'profile':'720p30'})
            assert not r.is_error, r
            reused = await c.call_tool(TOOL, {'profile':'720p30'})
            assert reused.is_error and 'APPROVAL_ALREADY_USED' in reused.model_dump_json(), reused
            return r.structured_content


class NewProjectQA(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.projects = self.root / 'projects'
        self.projects.mkdir(mode=0o700)
        self.control = self.projects / ('existing' + SUFFIX)
        self.control.write_bytes(b'unchanged')

    def test_sdk_scope_saved_native_schema(self):
        async def default():
            async with stdio_client(parameters(self.root)) as (recv, send):
                async with ClientSession(recv, send, read_timeout_seconds=15) as c:
                    await c.initialize()
                    self.assertNotIn(TOOL, [t.name for t in (await c.list_tools()).tools])
        asyncio.run(default())
        r = asyncio.run(create(self.root))
        self.assertNotIn(str(self.root), json.dumps(r))
        new = self.projects / (r['projectId'] + SUFFIX)
        self.assertEqual(set(self.projects.iterdir()), {new, self.control})
        self.assertEqual(stat.S_IMODE(new.stat().st_mode), 0o600)
        self.assertEqual(self.control.read_bytes(), b'unchanged')
        doc = json.loads(new.read_bytes())
        self.assertEqual(r['revision'], snapshot_revision(doc))
        self.assertEqual((doc['name'], doc['version'], doc['assets'], doc['clips']), ('새 프로젝트',1,[],[]))
        self.assertEqual([t['id'] for t in doc['tracks']], ['a1','v1','v2'])

    def test_private_directory_and_no_overwrite(self):
        self.projects.chmod(0o755)
        with self.assertRaisesRegex(ReadFault, 'COPY_ROOT_NOT_PRIVATE'):
            ApprovedNewProjectStore(self.root, '720p30')
        self.projects.chmod(0o700)
        store = ApprovedNewProjectStore(self.root, '720p30')
        try:
            with patch('mcp_new_project.uuid4') as host_uuid:
                host_uuid.return_value.hex = 'existing'
                with self.assertRaisesRegex(ReadFault, 'NEW_PROJECT_NAME_CONFLICT'):
                    store.apply_approved_new_project('720p30')
            self.assertEqual(list(self.projects.iterdir()), [self.control])
            self.assertEqual(self.control.read_bytes(), b'unchanged')
        finally:
            store.close()


if __name__ == '__main__':
    if len(sys.argv) == 3 and sys.argv[1] == '--browser-bridge':
        print(json.dumps(asyncio.run(create(Path(sys.argv[2])))))
    else:
        unittest.main()

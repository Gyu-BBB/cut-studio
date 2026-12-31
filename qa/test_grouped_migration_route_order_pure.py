"""Extracted real migration route ordering, pure mocked request/publish, no HTTP."""
import copy,hashlib,types,unittest,textwrap
from pathlib import Path
from unittest.mock import patch
import clip_groups as groups
import project_migration as m
from qa.test_grouped_migration_pure import fixture,raw,inspect,validator

def route_function(namespace):
    src=(Path(__file__).resolve().parents[1]/'server.py').read_text()
    start="            if self.path in ('/api/project-migration/check','/api/project-migration/copy'):"
    stop="            if self.path in ('/api/package/used-preview','/api/package/export-used'):"
    assert src.count(start)==src.count(stop)==1
    block=textwrap.dedent(src[src.index(start):src.index(stop)])
    exec(compile('def route(self):\n'+textwrap.indent(block,'    '),'<actual-migration-route>','exec'),namespace)
    return namespace['route']

class RouteOrder(unittest.TestCase):
    def test_take_before_stale_body_binding_publication_and_replay(self):
        source=fixture();source_raw=raw(source);counter=iter(range(1,50))
        permits=m.GroupMigrationPermits(clock=lambda:0,token_factory=lambda:f'{next(counter):032x}')
        root_stamp=('mock',1,2,501,0o40700);calls=[];fail_publish=[False]
        def validate(p,*,allow_clip_groups=False):
            if p.get('version')==2:
                self.assertTrue(allow_clip_groups);return validator(p)
            return copy.deepcopy(p)
        def group_publish(ready,root,binding):
            calls.append(('group',binding))
            if fail_publish[0]:raise ValueError(m.GROUP_COPY_UNCERTAIN)
            out,_,token=m.grouped_payload(ready,'f'*32);return {'project':out,'groupRevision':token}
        def ordinary_publish(ready,*_):
            calls.append(('ordinary',));return {**ready,'id':'ordinary-copy'}
        ns={'project_migration':m,'clip_groups':groups,'inspect_project':inspect,'validate':validate,'PROJECTS':'root','write_json':lambda *_:self.fail('real writer called')}
        route=route_function(ns)
        class Request:
            def __init__(self,path,body,headers,expect_taken=None,fail_read=False):
                self.path=path;self.body=body;self.headers=headers;self.expect_taken=expect_taken;self.fail_read=fail_read;self.reads=0
            def data(self,limit):
                assert limit==m.MAX_BYTES
                if self.expect_taken is not None:assert self.expect_taken not in permits.rows
                self.reads+=1
                if self.fail_read:raise ValueError('bad request body')
                return self.body
            def payload(self,status,value):return status,value
        pcheck='/api/project-migration/check';pcopy='/api/project-migration/copy'
        def issue():
            status,r=route(Request(pcheck,source_raw,{'X-Cut-Group-Migration':'preserve-v2'}))
            self.assertEqual(status,200);self.assertEqual(r['targetVersion'],2);return r
        def copy_request(check,body=source_raw,expected=None,mode='preserve-v2',fail_read=False):
            token=check['groupMigrationPermit']
            return Request(pcopy,body,{'X-Cut-Group-Migration':mode,'X-Cut-Group-Permit':token,
                 'X-Cut-Revision':hashlib.sha256(body).hexdigest() if expected is None else expected},token,fail_read)
        def replay(check):
            replay_req=copy_request(check)
            with self.assertRaisesRegex(ValueError,m.GROUP_PERMIT_REFUSED):route(replay_req)
            self.assertEqual(replay_req.reads,0)
        with patch.object(m,'GROUP_PERMITS',permits),patch.object(m,'group_root_stamp',return_value=root_stamp),patch.object(m,'make_group_copy',side_effect=group_publish),patch.object(m,'make_copy',side_effect=ordinary_publish):
            check=issue();req=copy_request(check,expected='0'*64)
            self.assertEqual(route(req),(409,{'error':m.STALE}));replay(check);self.assertEqual(calls,[])
            check=issue()
            with self.assertRaisesRegex(ValueError,'bad request body'):route(copy_request(check,fail_read=True))
            replay(check)
            check=issue()
            with self.assertRaises(ValueError):route(copy_request(check,b'{invalid'))
            replay(check)
            check=issue();bad=copy.deepcopy(source);bad['clipGroups'][0]['members'][1]['offsetFrames']=14
            self.assertEqual(route(copy_request(check,raw(bad))),(409,{'error':m.BLOCKED}));replay(check)
            check=issue();changed=copy.deepcopy(source);changed['name']='changed bytes'
            with self.assertRaisesRegex(ValueError,m.GROUP_PERMIT_REFUSED):route(copy_request(check,raw(changed)))
            replay(check)
            check=issue();v1=copy.deepcopy(source);v1['version']=1;v1.pop('clipGroups')
            with self.assertRaisesRegex(ValueError,m.INVALID):route(copy_request(check,raw(v1)))
            replay(check);self.assertEqual(calls,[])
            check=issue();badmode=copy_request(check,mode='foreign')
            with self.assertRaisesRegex(ValueError,m.INVALID):route(badmode)
            self.assertEqual(badmode.reads,0);self.assertIn(check['groupMigrationPermit'],permits.rows)
            status,reply=route(copy_request(check));self.assertEqual(status,201);self.assertEqual(reply['groupRevision'],groups.revision(reply['project']))
            replay(check);self.assertEqual(len(calls),1)
            check=issue();fail_publish[0]=True
            with self.assertRaisesRegex(ValueError,m.GROUP_COPY_UNCERTAIN):route(copy_request(check))
            replay(check);self.assertEqual(len(calls),2)
            ordinary=raw(v1);status,reply=route(Request(pcopy,ordinary,{'X-Cut-Revision':hashlib.sha256(ordinary).hexdigest()}))
            self.assertEqual(status,201);self.assertEqual(reply['project']['version'],1);self.assertEqual(calls[-1],('ordinary',))
            malformed=Request(pcopy,source_raw,{'X-Cut-Group-Migration':'preserve-v2','X-Cut-Group-Permit':'bad'})
            with self.assertRaisesRegex(ValueError,m.GROUP_PERMIT_REFUSED):route(malformed)
            self.assertEqual(malformed.reads,0)
        self.assertEqual(source,fixture());self.assertEqual(source_raw,raw(fixture()))

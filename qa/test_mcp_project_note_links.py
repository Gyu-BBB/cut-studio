"""Prepared data-only tests for exclusive note anchors; no SDK or media."""
import ast
import copy
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from mcp_read_store import ReadFault,snapshot_revision
from mcp_approved_project_note_links import ApprovedProjectNoteLinksStore

ROOT=Path(__file__).resolve().parents[1]
PID='a'*32
OTHER='b'*32

def fixture():
    return {'version':1,'id':PID,'name':'PRIVATE PROJECT','width':720,'height':720,'fps':30,
            'assets':[],'tracks':[{'id':'t1','type':'visual','name':'PRIVATE TRACK'}],
            'clips':[{'id':'t100','trackId':'t1','kind':'text','start':0,'duration':2,'text':'PRIVATE TITLE'}],
            'projectNotes':[{'id':'private-first','frame':12,'text':'PRIVATE NOTE A'},
                            {'id':'private-second','frame':12,'text':'PRIVATE NOTE B'},
                            {'id':'private-third','frame':79,'text':'PRIVATE NOTE C'}]}

class NoteLinkScope(unittest.TestCase):
    def setUp(self):
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.projects=self.root/'projects';self.projects.mkdir(mode=0o700)
        self.file=self.projects/(PID+'.cutstudio.json')

    def write(self,project):
        self.file.write_bytes(json.dumps(project,ensure_ascii=False).encode())
        self.file.chmod(0o600)

    def open(self,project):
        self.write(project)
        rev=snapshot_revision(project)
        store=ApprovedProjectNoteLinksStore(self.root,(PID,rev))
        self.addCleanup(store.close)
        return store,rev

    def test_anonymous_exact_anchors_and_no_writes(self):
        s,rev=self.open(fixture());before=self.file.read_bytes()
        self.assertEqual(s.get_approved_project_note_links(PID,rev),{
            'kind':'approved_project_note_links','fps':30,'lastClipEndFrameExclusive':60,'noteCount':3,
            'links':[{'ordinal':1,'frame':12,'afterLastClipEnd':False},
                     {'ordinal':2,'frame':12,'afterLastClipEnd':False},
                     {'ordinal':3,'frame':79,'afterLastClipEnd':True}],
            'noteTextReturned':False,'mediaRead':False,'projectWritten':False})
        result=s.get_approved_project_note_links(PID,rev)
        self.assertEqual(self.file.read_bytes(),before)
        self.assertEqual(set(self.projects.iterdir()),{self.file})
        for private in ('PRIVATE','private-first','private-second','private-third',PID,rev,str(self.root)):
            self.assertNotIn(private,json.dumps(result))
        self.assertIsNone(s._media_fd);self.assertIsNone(s._render_output_fd)
        self.assertIsNone(s._package_output_fd);self.assertIsNone(s._media_import_fd)

    def test_tagged_note_anchors_are_anonymous_and_raw_gate_refuses(self):
        from mcp_read_store import _snapshot
        p=fixture();p['assets']=[{'id':'asset-one','name':'PRIVATE MEDIA'}]
        p['assetTags']={'tags':[{'id':'private-tag','name':'PRIVATE TAG','color':'blue'}],
                        'assignments':{'asset-one':['private-tag']}}
        s,rev=self.open(p);raw=self.file.read_bytes()
        with self.assertRaisesRegex(ReadFault,'UNSUPPORTED_ASSET_TAG_METADATA'):
            _snapshot(raw,PID,include_project=True)
        result=s.get_approved_project_note_links(PID,rev)
        self.assertEqual(result['links'],[{'ordinal':1,'frame':12,'afterLastClipEnd':False},
            {'ordinal':2,'frame':12,'afterLastClipEnd':False},{'ordinal':3,'frame':79,'afterLastClipEnd':True}])
        self.assertNotIn('PRIVATE',json.dumps(result));self.assertNotIn('asset-one',json.dumps(result));self.assertNotIn('private-tag',json.dumps(result))
        self.assertEqual(self.file.read_bytes(),raw)
        changed=copy.deepcopy(p);changed['assetTags']['tags'][0]['color']='red';self.write(changed)
        with self.assertRaisesRegex(ReadFault,'REVISION_MISMATCH'):s.get_approved_project_note_links(PID,rev)
        for invalid in ({'tags':[],'assignments':{}},{'tags':p['assetTags']['tags'],'assignments':{'unknown':['private-tag']}},
                        {'tags':[{'id':'x','name':'bad','color':'unknown'}],'assignments':{}}):
            bad=dict(p,assetTags=invalid);bad_store,bad_rev=self.open(bad)
            with self.assertRaisesRegex(ReadFault,'INVALID_PROJECT_NOTE_LINKS'):
                bad_store.get_approved_project_note_links(PID,bad_rev)

    def test_absent_and_empty_notes_same_empty_projection(self):
        a=fixture();del a['projectNotes']
        for p in (a,dict(a,projectNotes=[])):
            s,r=self.open(p);result=s.get_approved_project_note_links(PID,r)
            self.assertEqual(result['links'],[]);self.assertEqual(result['noteCount'],0)
            self.assertEqual(result['lastClipEndFrameExclusive'],60)

    def test_stale_wrong_scope_and_invalid_refused(self):
        p=fixture();s,r=self.open(p)
        with patch.object(s,'_approved_snapshot',side_effect=AssertionError('must not read')):
            for ident,revision,code in ((OTHER,r,'NOT_APPROVED'),(PID,'sha256:'+'0'*64,'NOT_APPROVED'),
                                        ('../x',r,'INVALID_PROJECT_NOTE_LINKS_ARGUMENTS'),(PID,True,'INVALID_PROJECT_NOTE_LINKS_ARGUMENTS')):
                with self.subTest(code=code),self.assertRaisesRegex(ReadFault,code):
                    s.get_approved_project_note_links(ident,revision)
        changed=copy.deepcopy(p);changed['projectNotes'][0]['frame']=13;self.write(changed)
        with self.assertRaisesRegex(ReadFault,'REVISION_MISMATCH'):
            s.get_approved_project_note_links(PID,r)
        for notes in (None,{},[{'id':'a','frame':True,'text':'x'}],
                      [{'id':'a','frame':54001,'text':'x'}],
                      [{'id':'a','frame':1,'text':'x','unknown':1}],
                      [{'id':'a','frame':1,'text':'x'}]*2,
                      [{'id':'a','frame':1,'text':'x'*501}]):
            p=dict(fixture(),projectNotes=notes);s,r=self.open(p)
            with self.assertRaisesRegex(ReadFault,'^INVALID_PROJECT_NOTE_LINKS$'):
                s.get_approved_project_note_links(PID,r)

    def test_unsupported_project_and_unsafe_entry_refuse(self):
        p=dict(fixture(),nestedTimeline={});s,r=self.open(p)
        with self.assertRaises(ReadFault):s.get_approved_project_note_links(PID,r)
        s,r=self.open(fixture());self.file.chmod(0o666)
        with self.assertRaisesRegex(ReadFault,'UNAVAILABLE'):s.get_approved_project_note_links(PID,r)
        self.file.chmod(0o600);other=self.projects/'alias'
        os.link(self.file,other)
        with self.assertRaisesRegex(ReadFault,'UNAVAILABLE'):s.get_approved_project_note_links(PID,r)
        other.unlink();self.file.unlink();other.write_text('{}');self.file.symlink_to(other)
        with self.assertRaisesRegex(ReadFault,'UNAVAILABLE'):s.get_approved_project_note_links(PID,r)
        self.file.unlink();os.mkfifo(self.file,0o600)
        with self.assertRaisesRegex(ReadFault,'UNAVAILABLE'):s.get_approved_project_note_links(PID,r)
        self.file.unlink();self.projects.chmod(0o777)
        with self.assertRaisesRegex(ReadFault,'ROOT_NOT_OWNED'):
            ApprovedProjectNoteLinksStore(self.root,(PID,r))

    def test_factory_isolated_contract_and_cli_early_return(self):
        tree=ast.parse((ROOT/'cutstudio_mcp.py').read_text())
        f=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='create_project_note_links_server')
        self.assertEqual([n.name for n in ast.walk(f) if isinstance(n,ast.FunctionDef) and n is not f],['get_approved_project_note_links'])
        self.assertEqual(ast.unparse(f.body[-1]),'return server')
        mode=next(n for n in ast.walk(tree) if isinstance(n,ast.If) and ast.unparse(n.test)=='args.approve_project_note_links is not None')
        self.assertEqual(ast.unparse(mode.body[-1]),'return 0')
        main=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='main')
        self.assertTrue(any('create_server(' in ast.unparse(n) for n in main.body[main.body.index(mode)+1:]))
        cli=[n for n in ast.walk(tree) if isinstance(n,ast.Call) and ast.unparse(n.func)=='modes.add_argument' and n.args and isinstance(n.args[0],ast.Constant) and n.args[0].value=='--approve-project-note-links']
        self.assertEqual(len(cli),1)
        self.assertEqual({k.arg:ast.literal_eval(k.value) for k in cli[0].keywords}['metavar'],('PROJECT_ID','REVISION'))
        self.assertIn("'get_approved_project_note_links': (TypeAdapter(TimelineGuidesArguments)",(ROOT/'cutstudio_mcp.py').read_text())
        self.assertIn("('--approve-project-note-links',('get_approved_project_note_links',),'read_only',True,False,",(ROOT/'mcp_capability_report.py').read_text())
        # Execute only the factory under a fake recorder in this prepared test.
        # No SDK or transport is required for this scoped unit.
        unit=ast.Module(body=[ast.parse('from __future__ import annotations').body[0],f],type_ignores=[])
        class Recorder:
            def __init__(self,name,instructions):self.instructions=instructions;self.tools={}
            def tool(self,annotations):
                def add(fn):self.tools[fn.__name__]=(fn,annotations);return fn
                return add
        class ToolError(Exception):pass
        env={'ScopedToolServer':Recorder,'ToolAnnotations':lambda **kw:kw,'ReadFault':ReadFault,'ToolError':ToolError}
        exec(compile(ast.fix_missing_locations(unit),'<synthetic-factory>','exec'),env)
        factory=env['create_project_note_links_server']
        with self.assertRaisesRegex(TypeError,'Explicit operator approval'):factory(object())
        store,rev=self.open(fixture());server=factory(store)
        self.assertEqual(set(server.tools),{'get_approved_project_note_links'})
        fn,flags=server.tools['get_approved_project_note_links']
        self.assertEqual(flags,{'readOnlyHint':True,'destructiveHint':False,'idempotentHint':True,'openWorldHint':False})
        self.assertEqual(fn(PID,rev),store.get_approved_project_note_links(PID,rev))
        with self.assertRaisesRegex(ToolError,'NOT_APPROVED'):fn(OTHER,rev)

if __name__=='__main__':unittest.main()

"""Pure exact native note contract; no app, media, SDK or subprocess."""
import copy
import json
import re
import unittest
from pathlib import Path
import ast
import project_notes as n

def native_slug(value):
    # Test oracle models the existing native server marker label contract.
    return re.sub(r'[\x00-\x1f\x7f/\:]', '_', value.strip()[:80]).strip(' .') or '마커'

class ProjectNotes(unittest.TestCase):
    def setUp(self):
        self.notes=[{'id':'one','frame':75,'text':'첫 장면\nTake 1'},
                    {'id':'two','frame':149,'text':'둘째 장면'},
                    {'id':'three','frame':250,'text':'<literal> 대사'}]
        self.snapshot={'fps':25,'notes':self.notes,'markerIds':['prior']}
    def plan(self,edit,**kw):
        request=dict(self.snapshot,edit=edit,**kw);old=copy.deepcopy(request)
        result=n.plan(request,marker_name=native_slug)
        self.assertEqual(request,old)
        return result
    def test_three_time_links_roundtrip(self):
        encoded=json.dumps(self.notes,ensure_ascii=False)
        self.assertEqual(n.normalize(json.loads(encoded),25),self.notes)
        self.assertEqual([x['frame'] for x in n.normalize(self.notes,25)],[75,149,250])
        self.assertEqual(n.normalize([],25),[])
    def test_marker_from_time_link_in_text(self):
        text='00:03:00 도입\n00:05:24 본론 00:10:00 결론'
        self.assertEqual(n.links(text+' 00:03:25 00:61:00 31:00:00 1:00:00:00',25),[75,149,250])
        [first,*rest]=self.notes;self.snapshot['notes']=self.notes=[{**first,'frame':0,'text':text},*rest]
        edit={'action':'marker','noteId':'one','markerId':'new','label':'본론','frame':149}
        self.assertEqual(self.plan(edit)['marker'],{'id':'new','name':'본론','time':149/25})
        self.assertEqual(self.plan({k:v for k,v in edit.items() if k!='frame'})['marker']['time'],0)
        for frame in (148,-1,'149',149.0,True,None):
            with self.assertRaises(ValueError):self.plan({**edit,'frame':frame})
    def test_crud_order_preserved_and_noop(self):
        fourth={'id':'four','frame':0,'text':'New note'}
        self.assertEqual(self.plan({'action':'add','note':fourth}),{'notes':self.notes+[fourth],'changed':True})
        changed=dict(self.notes[1],frame=351,text='Revised')
        self.assertEqual(self.plan({'action':'update','note':changed}),{'notes':[self.notes[0],changed,self.notes[2]],'changed':True})
        self.assertEqual(self.plan({'action':'update','note':self.notes[1]}),{'notes':self.notes,'changed':False})
        self.assertEqual(self.plan({'action':'remove','noteId':'two'}),{'notes':[self.notes[0],self.notes[2]],'changed':True})
    def test_markers_exact_selected_text_and_frame(self):
        choice=self.plan({'action':'marker','noteId':'one','markerId':'new-marker','label':'Take 1'})
        self.assertEqual(choice,{'notes':self.notes,'changed':True,'marker':{'id':'new-marker','name':'Take 1','time':3.0}})
        self.assertEqual(self.snapshot['markerIds'],['prior'])
        for fps in n.FPS:
            self.assertEqual(n.normalize([{'id':'end','frame':1800*fps,'text':'End'}],fps)[0]['frame'],1800*fps)
    def test_strict_fields_types_bounds_and_no_silent_drop(self):
        invalid=[None,{},[{}],[self.notes[0],self.notes[0]],
                 [dict(self.notes[0],frame=True)],[dict(self.notes[0],frame=-1)],[dict(self.notes[0],frame=45001)],
                 [dict(self.notes[0],id='../outside')],[dict(self.notes[0],text='  ')],[dict(self.notes[0],text='x'*501)],
                 [dict(self.notes[0],text='a\x00b')],[dict(self.notes[0],text='a\ud800b')],[dict(self.notes[0],unknown=1)]]
        for raw in invalid:
            with self.subTest(raw=repr(raw)[:100]),self.assertRaises(ValueError):n.normalize(raw,25)
        for fps in (True,24.0,29,0):
            with self.assertRaises(ValueError):n.normalize(self.notes,fps)
        with self.assertRaises(ValueError):self.plan({'action':'add','note':self.notes[0]})
        with self.assertRaises(ValueError):self.plan({'action':'update','note':{'id':'missing','frame':0,'text':'x'}})
        with self.assertRaises(ValueError):self.plan({'action':'remove','noteId':'missing'})
        with self.assertRaises(ValueError):self.plan({'action':'unknown'})
    def test_note_and_marker_caps_label_mismatch(self):
        many=[{'id':f'n{i}','frame':i,'text':'x'} for i in range(50)]
        with self.assertRaisesRegex(ValueError,n.LIMIT):self.plan({'action':'add','note':{'id':'over','frame':5,'text':'x'}},notes=many)
        mark={'action':'marker','noteId':'one','markerId':'new','label':'Take 1'}
        with self.assertRaisesRegex(ValueError,n.MARKER_LIMIT):self.plan(mark,markerIds=[f'm{i}' for i in range(100)])
        for invalid in (dict(mark,markerId='prior'),dict(mark,label='invented'),dict(mark,label='첫 장면\nTake 1'),dict(mark,noteId='absent')):
            with self.assertRaises(ValueError):self.plan(invalid)
        with self.assertRaisesRegex(ValueError,n.LABEL_ERROR):
            self.plan(dict(mark,label='a/b'),notes=[{'id':'one','frame':1,'text':'a/b'}])
    def test_decode_request_strict_duplicate_and_size(self):
        self.assertEqual(n.decode_request(b'{"fps":25}'),{'fps':25})
        for raw in (b'',b'\xff',b'{"a":1,"a":2}',b'{"a":{"b":1,"b":2}}',b' '* (n.MAX_BODY+1)):
            with self.assertRaisesRegex(ValueError,n.ERROR):n.decode_request(raw)
    def test_editor_and_server_binding_static(self):
        root=Path(__file__).resolve().parents[1]
        tree=ast.parse((root/'server.py').read_text())
        validate=next(x for x in tree.body if isinstance(x,ast.FunctionDef) and x.name=='validate')
        source=ast.unparse(validate)
        self.assertIn("project_notes.normalize(d['projectNotes'], fps)",source)
        self.assertIn("result['projectNotes'] = notes",source)
        server=(root/'server.py').read_text()
        self.assertIn('project_notes.plan(request,marker_name=slug)',server)
        asset_set=next(node.value for node in tree.body if isinstance(node,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='UI_ASSETS' for t in node.targets))
        self.assertIn('project-notes.js',ast.literal_eval(asset_set))
        self.assertIn('if route[1:] in UI_ASSETS:return self.file(STATIC/route[1:])',server)
        self.assertTrue((root/'static/project-notes.js').is_file())
        index=(root/'static/index.html').read_text()
        self.assertLess(index.index('/project-notes.js'),index.index('/editor.js'))
        editor=(root/'static/editor.js').read_text()
        self.assertIn("result.notes.length)project.projectNotes=result.notes",editor)
        self.assertIn("if(result.marker)(project.markers??=[]).push(result.marker)",editor)
        self.assertIn("window.CutStudioProjectNotes.extent(project)",editor)
        self.assertIn("plan:request=>json('/api/project-notes/plan',request)",editor)
        ui=(root/'static/project-notes.js').read_text()
        self.assertNotIn('innerHTML',ui)
        self.assertIn('getRevision()!==rev',ui)
        self.assertIn('owner!==p',ui)
        self.assertIn('warningRequired:()=>needsCloseWarning(dialog.open,pending,dialog.open&&dirty())',ui)
        self.assertIn('const projectNotesUi=window.CutStudioProjectNotes.mount',editor)
        self.assertIn('if(!unsaved&&!projectNotesUi?.warningRequired()&&!renderQueue.jobs.some(window.CutStudioRenderQueue.active))return;if(unsaved)flushDraft()',editor)

if __name__=='__main__':unittest.main()

"""Prepared native-schema and read-only MCP cross-feature checks, not actual HTTP."""
import ast,copy,json,tempfile,unittest
from pathlib import Path
import clip_groups as groups
from mcp_read_store import ReadFault,_snapshot,snapshot_revision
from mcp_approved_project_note_links import ApprovedProjectNoteLinksStore

ROOT=Path(__file__).resolve().parents[1]
PID='a'*32
META={'author':'고정 작성자','description':'First\n둘째','copyright':'© Fixed','includeInExport':True}
NOTES=[{'id':'note1','frame':2,'text':'첫째\nSecond'},{'id':'note2','frame':15,'text':'그룹 외부'}]

def base():
    return {'version':1,'id':PID,'name':'Fixed combined','width':720,'height':720,'fps':30,'assets':[],
            'tracks':[{'id':'picture','name':'Picture','type':'visual'}],
            'clips':[{'id':'first','kind':'text','trackId':'picture','start':2/30,'duration':4/30,'sourceIn':0,'text':'A'},
                     {'id':'second','kind':'text','trackId':'picture','start':10/30,'duration':4/30,'sourceIn':0,'text':'B'}],
            'markers':[{'id':'keep','name':'보존','time':3/30}], 'exportRange':{'in':0,'out':14/30},
            'projectMetadata':copy.deepcopy(META),'projectNotes':copy.deepcopy(NOTES)}

def group_record():
    return [{'id':'fixed-group','members':[{'clipId':c,'trackId':'picture','kind':'text','assetId':None,'offsetFrames':f,'durationFrames':4,'sourceInFrame':0,'avPeerId':None} for c,f in [('first',0),('second',8)]]}]

def canonical(p):return json.dumps(p,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False)

class Combined(unittest.TestCase):
    def test_same_normalizer_both_versions_and_copy_boundary(self):
        import server
        v1=server.validate(base(),isolated_assets={})
        self.assertEqual(v1['projectMetadata'],META);self.assertEqual(v1['projectNotes'],NOTES)
        native={**v1,'version':2,'clipGroups':group_record()}
        with self.assertRaisesRegex(ValueError,groups.UNSUPPORTED):server.validate(native,isolated_assets={})
        saved=server.validate(native,isolated_assets={},allow_clip_groups=True)
        self.assertEqual(saved,{**v1,'version':2,'clipGroups':group_record()})
        self.assertEqual(canonical(server.validate(json.loads(canonical(saved)),isolated_assets={},allow_clip_groups=True)),canonical(saved))
        moved=copy.deepcopy(saved)
        for c,f in zip(moved['clips'],(8,16),strict=True):c['start']=f/30
        again=server.validate(moved,isolated_assets={},allow_clip_groups=True)
        self.assertEqual(canonical(again),canonical(moved));self.assertNotEqual(groups.revision(again),groups.revision(saved))
        # Native recovery uses same validator and a separate new ID.
        recovered={**again,'id':'b'*32};self.assertEqual(canonical(server.validate(recovered,isolated_assets={},allow_clip_groups=True)),canonical(recovered))
        empty={**again,'clipGroups':[]};self.assertEqual(canonical(server.validate(empty,isolated_assets={},allow_clip_groups=True)),canonical(empty))
        ordinary=dict(empty,version=1);del ordinary['clipGroups']
        self.assertEqual(canonical(server.validate(ordinary,isolated_assets={})),canonical(ordinary))
        self.assertEqual(ordinary['projectMetadata'],META);self.assertEqual(ordinary['projectNotes'],NOTES)
        # Absent fields remain valid ordinary; explicit malformed/unrepresented
        # declarations never silently disappear from a v2 graph.
        for change in (lambda p:p.update(projectMetadata={}),lambda p:p.update(projectNotes=[]),lambda p:p['projectNotes'][0].update(frame=True),lambda p:p['projectMetadata'].update(extra='x')):
            bad=copy.deepcopy(saved);change(bad)
            with self.assertRaises(ValueError):server.validate(bad,isolated_assets={},allow_clip_groups=True)
        self.assertIn('flacPcm24',server.EXPORT_PROFILES)
        for p in (saved,empty):
            for fmt in ('flacPcm24','wavTrackStems','rec709Copy'):
                with self.assertRaisesRegex(ValueError,groups.UNSUPPORTED):groups.render_project({**p,'exportFormat':fmt})
            with self.assertRaisesRegex(ValueError,groups.UNSUPPORTED):groups.render_project({**p,'exportFormat':'wavPcm24','measureProgramLoudness':True})
            self.assertEqual(groups.render_project({**p,'exportFormat':'mp4'}),p)
        self.assertEqual(server.project_authored_metadata.selected(saved),{k:v for k,v in META.items() if k!='includeInExport'})
    def test_ordinary_approved_note_query_and_group_refusal(self):
        p=base();raw=canonical(p).encode();summary,*_=_snapshot(raw,PID,include_project=True)
        self.assertEqual(summary['fps'],30)
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);projects=root/'projects';projects.mkdir(mode=0o700);path=projects/(PID+'.cutstudio.json')
            for data,grouped in ((p,False),({**p,'version':2,'clipGroups':group_record()},True),({**p,'version':2,'clipGroups':[]},True),({**p,'clipGroups':[]},True)):
                raw=canonical(data).encode();path.write_bytes(raw);path.chmod(0o600);rev=snapshot_revision(data)
                store=ApprovedProjectNoteLinksStore(root,(PID,rev))
                try:
                    if grouped:
                        for include in (True,False):
                            with self.assertRaisesRegex(ReadFault,'^INVALID_PROJECT$'):_snapshot(raw,PID,include_project=include)
                        with self.assertRaisesRegex(ReadFault,'^INVALID_PROJECT$'):store.get_approved_project_note_links(PID,rev)
                    else:
                        result=store.get_approved_project_note_links(PID,rev)
                        self.assertEqual(result['links'],[{'ordinal':1,'frame':2,'afterLastClipEnd':False},{'ordinal':2,'frame':15,'afterLastClipEnd':True}])
                        self.assertFalse(result['noteTextReturned']);self.assertFalse(result['projectWritten'])
                        self.assertNotIn('Second',canonical(result))
                    self.assertEqual(path.read_bytes(),raw)
                finally:store.close()
    def test_static_normalization_and_ordinary_copy_gate(self):
        s=(ROOT/'server.py').read_text();tree=ast.parse(s);v=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='validate');v=ast.unparse(v)
        self.assertLess(v.index('project_authored_metadata.normalize'),v.index('clip_groups.authored_safe'))
        self.assertLess(v.index('project_notes.normalize'),v.index('clip_groups.authored_safe'))
        self.assertIn("ordinary_request={**d,'version':1};del ordinary_request[clip_groups.KEY]",s)
        self.assertIn("json.dumps(ordinary_request,sort_keys=True,ensure_ascii=False,separators=(',',':'),allow_nan=False)",s)
        self.assertIn('allow_clip_groups=True',s);self.assertIn("self.headers.get('X-Cut-Group-Revision')",s)

if __name__=='__main__':unittest.main()

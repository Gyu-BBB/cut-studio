"""Prepared explicit v2 used-package refusal source contract, no runtime."""
import ast,unittest
from pathlib import Path
import timeline_used_package as used
from clip_groups import UNSUPPORTED
ROOT=Path(__file__).resolve().parents[1]

class Boundary(unittest.TestCase):
    def test_closed_existing_used_graph(self):
        # Strict used graph refuses v2, including the empty group envelope,
        # and stray group key in ordinary v1 before any media acquisition.
        bare={'version':1,'id':'a'*32,'name':'Fixed','width':720,'height':720,'fps':30,
              'assets':[{'id':'one'},{'id':'two'}],'tracks':[{'id':'track','type':'visual'}],
              'clips':[{'id':'clip','trackId':'track','kind':'image','assetId':'one','start':0,'duration':1,'sourceIn':0}]}
        self.assertEqual(used.graph(bare),(['one','two'],{'one'}))
        for p in ({**bare,'version':2,'clipGroups':[{}]},{**bare,'version':2,'clipGroups':[]},{**bare,'clipGroups':[]}):
            with self.assertRaisesRegex(ValueError,used.ERROR):used.graph(p)
    def test_guard_precedes_used_media_capture_and_stage(self):
        s=(ROOT/'server.py').read_text();ast.parse(s)
        block=s[s.index("if self.path in ('/api/package/used-preview','/api/package/export-used'):"):s.index("if self.path in ('/api/package/export','/api/package/export-rgb16'")]
        self.assertLess(block.index('raw=used_package.decode'),block.index('candidate=raw'))
        self.assertLess(block.index('raise ValueError(clip_groups.UNSUPPORTED)'),block.index('used_package.preview'))
        self.assertLess(block.index('raise ValueError(clip_groups.UNSUPPORTED)'),block.index('tempfile.TemporaryDirectory'))
        self.assertIn('finally:PACKAGE_LOCK.release()',block)
        editor=(ROOT/'static/editor.js').read_text()
        for section,call in (('async function exportPackage(extras){','commitFocusedInlineEdit()'),("button('project-package-export-used',async()=>{",'commitFocusedInlineEdit()')):
            block=editor[editor.index(section):];self.assertLess(block.index("project.version===2||Object.hasOwn(project,'clipGroups')"),block.index(call))
        profile=(ROOT/'static/source-profile-suggestion.js').read_text();self.assertIn('p.version===1',profile)
        self.assertIn("UI_ASSETS = {'render-queue.js'",s)

if __name__=='__main__':unittest.main()

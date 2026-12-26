import unittest
import asset_tags as a

class AssetTagsTests(unittest.TestCase):
    ids=['a','b','c','d','e','f']
    def plan(self,d,e):return a.plan({'metadata':d,'assetIds':self.ids,'edit':e})['metadata']
    def test_three_colors_six_assets_and_multi_assignment(self):
        d={'tags':[],'assignments':{}}
        for i,c in zip(('x','y','z'),('red','blue','green')):
            d=self.plan(d,{'action':'create','tag':{'id':i,'name':c,'color':c}})
        d=self.plan(d,{'action':'add','tagId':'x','assetIds':self.ids})
        d=self.plan(d,{'action':'add','tagId':'y','assetIds':['a','c','e']})
        d=self.plan(d,{'action':'add','tagId':'z','assetIds':['b','c']})
        self.assertEqual(d['assignments']['c'],['x','y','z'])
        self.assertEqual(a.normalize(d,self.ids),d)
        self.assertEqual(self.plan(d,{'action':'delete','tagId':'y'})['assignments']['c'],['x','z'])
        self.assertEqual(self.plan(d,{'action':'remove','tagId':'z','assetIds':['c']})['assignments']['c'],['x','y'])
        self.assertEqual(a.remap(d,{'a':'new'})['assignments']['new'],['x','y'])
        with self.assertRaises(ValueError):a.remap(d,{'a':'b'})
    def test_refuse_invalid_and_duplicate(self):
        for v in (None,{}, {'tags':[],'assignments':{'a':['missing']}}, {'tags':[{'id':'x','name':'A','color':'bad'}],'assignments':{}}, {'tags':[{'id':'x','name':'A','color':'red'},{'id':'y','name':'a','color':'blue'}],'assignments':{}}):
            with self.assertRaises(ValueError):a.normalize(v,self.ids)
        with self.assertRaises(ValueError):a.decode(b'{"tags":[],"tags":[]}')
        with self.assertRaises(ValueError):self.plan({'tags':[],'assignments':{}},{'action':'add','tagId':'missing','assetIds':['a']})

    def test_source_bindings(self):
        from pathlib import Path
        root=Path(__file__).resolve().parents[1]
        server=(root/'server.py').read_text();editor=(root/'static/editor.js').read_text();html=(root/'static/index.html').read_text()
        self.assertIn("'asset-tags.js'",server)
        self.assertIn("asset_tags.normalize(d['assetTags'],assets)",server)
        self.assertIn("asset_tags.remap(p['assetTags'],mapping)",server)
        self.assertIn("asset_tags.remap(project['assetTags'],replacements)",(root/'project_package.py').read_text())
        self.assertIn("if include_project and 'assetTags' in project", (root/'mcp_read_store.py').read_text())
        self.assertIn("raise ValueError(asset_tags.EXCHANGE)",server)
        self.assertLess(html.index('/asset-tags.js'),html.index('/editor.js'))
        self.assertEqual(editor.count("window.CutStudioAssetTags.transfer(project,old,asset.id)"),5)

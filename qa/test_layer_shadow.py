import unittest
import layer_shadow

class LayerShadowTests(unittest.TestCase):
    def setUp(self):
        self.doc=dict(version=1,enabled=True,color='#AA33FF',opacity=50,x=48,y=-24)
        self.clip=dict(trackId='v',start=1.,duration=2.,layerShadow=self.doc)
        self.proj=dict(fps=30,tracks=[dict(id='v',muted=False)],clips=[self.clip])

    def test_validate_closed_native_shape(self):
        self.assertEqual(layer_shadow.normalize(self.doc),{**self.doc,'color':'#aa33ff'})
        for patch in (dict(opacity=True),dict(opacity=101),dict(x=-257),dict(y=.2),dict(color='#123'),dict(enabled=1),dict(filter='arbitrary')):
            with self.subTest(patch=patch),self.assertRaises(ValueError):
                layer_shadow.normalize(dict(self.doc,**patch))

    def test_video_guard_for_visible_overlap_only(self):
        for region in (None,(31,35),(1,31)):
            with self.subTest(region=region),self.assertRaises(ValueError):
                layer_shadow.require_video_supported(self.proj,region)
        layer_shadow.require_video_supported(self.proj,(0,30))
        layer_shadow.require_video_supported(self.proj,(90,100))
        self.proj['tracks'][0]['muted']=True
        layer_shadow.require_video_supported(self.proj)
        self.proj['tracks'][0]['muted']=False
        self.doc['enabled']=False
        layer_shadow.require_video_supported(self.proj)

    def test_outline_independent_schema_and_export_guard(self):
        outline=dict(version=1,enabled=True,color='#00FF66',opacity=75,width=12)
        self.assertEqual(layer_shadow.normalize_outline(outline),dict(outline,color='#00ff66'))
        for patch in ({'width':False},{'width':17},{'width':0},{'opacity':101},{'x':1},{'color':'url(/foo)'}):
            with self.subTest(patch=patch),self.assertRaises(ValueError):
                layer_shadow.normalize_outline(dict(outline,**patch))
        self.doc['enabled']=False
        self.clip['layerOutline']=outline
        with self.assertRaisesRegex(ValueError,'외곽선'):
            layer_shadow.require_video_supported(self.proj,(31,35))
        layer_shadow.require_video_supported(self.proj,(0,30))
        outline['enabled']=False
        layer_shadow.require_video_supported(self.proj)

    def test_gloss_schema_and_independent_output_guard(self):
        gloss=dict(version=1,enabled=True,opacity=50,position=46,width=56,angle=-20)
        normalized=layer_shadow.normalize_gloss(gloss)
        self.assertEqual(normalized,gloss)
        self.assertIsNot(normalized,gloss)
        for patch in ({'opacity':False},{'width':4},{'position':101},{'angle':-91},{'color':'#fff'}):
            with self.subTest(patch=patch),self.assertRaises(ValueError):
                layer_shadow.normalize_gloss(dict(gloss,**patch))
        self.doc['enabled']=False
        self.clip['layerGloss']=gloss
        with self.assertRaisesRegex(ValueError,'광택'):
            layer_shadow.require_video_supported(self.proj,(31,35))
        layer_shadow.require_video_supported(self.proj,(0,30))
        gloss['enabled']=False
        layer_shadow.require_video_supported(self.proj)

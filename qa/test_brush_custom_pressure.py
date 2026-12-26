"""Pure native editable brush schema/save-normalization tests; no tablet/browser."""
import json,unittest
from pathlib import Path
import brush_strokes

class CustomCurve(unittest.TestCase):
    def setUp(self):
        self.asset={'type':'image','width':1280,'height':720}
        self.old={'erase':False,'width':40,'color':'#ffffff','points':[[10,10,.25],[40,20,1]],'tip':{'curve':'firm','hardness':1,'texture':'smooth','spacing':.15}}
        self.custom={**self.old,'tip':{**self.old['tip'],'curve':'custom','curvePoints':[10,60,90]}}
    def doc(self,*strokes):return {'version':1,'width':1280,'height':720,'strokes':list(strokes)}
    def test_old_and_custom_exact_json_replay_and_no_alias(self):
        source=self.doc(self.old,self.custom)
        result=brush_strokes.normalize(source,self.asset)
        self.assertEqual(result,source)
        self.assertEqual(brush_strokes.normalize(json.loads(json.dumps(result)),self.asset),source)
        result['strokes'][1]['tip']['curvePoints'][0]=99
        self.assertEqual(self.custom['tip']['curvePoints'],[10,60,90])
        self.assertEqual(result['strokes'][0],self.old)
    def test_fail_closed_field_and_curve_bounds(self):
        bads=[None,[],[0,1],[0,1,2,3],[0,-1,100],[1,102,103],[10,9,80],[0,1.5,90],[False,1,90],[0,1,float('nan')],{'a':1},'0,50,100']
        for b in bads:
            with self.subTest(b=b),self.assertRaises(ValueError):
                brush_strokes.normalize(self.doc({**self.custom,'tip':{**self.custom['tip'],'curvePoints':b}}),self.asset)
        for b in ({**self.old['tip'],'curvePoints':[10,20,30]},{**self.old['tip'],'curve':'custom'},
                  {**self.custom['tip'],'unknown':True}):
            with self.assertRaises(ValueError):brush_strokes.normalize(self.doc({**self.custom,'tip':b}),self.asset)
        for points in ([0,0,0],[100,100,100],[0,50,100]):
            s={**self.custom,'tip':{**self.custom['tip'],'curvePoints':points}}
            self.assertEqual(brush_strokes.normalize(self.doc(s),self.asset),self.doc(s))
    def test_bitmap_and_native_project_roundtrip(self):
        import server
        bitmap={'width':1,'height':1,'alpha':'/w=='}
        custom={**self.custom,'tip':{**self.custom['tip'],'bitmap':bitmap}}
        doc=self.doc(self.old,custom)
        # The actual native project validator sees a synthetic isolated asset.
        a={**self.asset,'id':'paint','name':'paint.png','duration':1,'hasAudio':False,'url':'/media/paint'}
        p={'id':'synthetic','version':1,'name':'Curve','width':1280,'height':720,'fps':30,
           'tracks':[{'id':'v1','type':'visual'}],'assets':[{'id':'paint'}],
           'clips':[{'id':'still','kind':'image','assetId':'paint','trackId':'v1','start':0,'duration':1,'brushDocument':doc}]}
        scope={'paint':(a,Path('/not-opened-synthetic/paint.png'))}
        saved=server.validate(p,isolated_assets=scope)
        self.assertEqual(saved['clips'][0]['brushDocument'],doc)
        self.assertEqual(server.validate(json.loads(json.dumps(saved)),isolated_assets=scope),saved)
if __name__=='__main__':unittest.main()

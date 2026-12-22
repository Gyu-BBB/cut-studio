import io
import unittest

import psb_export
import psb_layers
import psd_icc


@unittest.skipUnless(psd_icc.srgb(),'native sRGB profile required')
class PSBExport(unittest.TestCase):
    def test_up_to_three_layers_with_separate_opacity(self):
        base=bytes((255,0,0,255))*6
        upper=bytes((0,255,0,128))*6
        blue=bytes((0,0,255,128))*6
        stack=[('lower',base,255),('위 레이어',upper,191),('blue',blue,255)]
        for n in range(1,4):
            rows=stack[:n]
            out=io.BytesIO()
            psb_export.encode(out,3,2,rows,psd_icc.srgb())
            w,h,profile,layers=psb_layers.read(out.getvalue(),3)
            self.assertEqual((w,h,profile),(3,2,psd_icc.srgb()))
            self.assertEqual([r['name'] for r in layers],[r[0] for r in rows])
            self.assertEqual([r['opacity'] for r in layers],[r[2] for r in rows])
            for rec,(_,raw,_) in zip(layers,rows):
                self.assertEqual([bytes(rec['channels'][k]) for k in (0,1,2,-1)],[raw[k::4] for k in range(4)])

    def test_full_hd_exact_sparse_plan_only(self):
        base=dict(id='base',trackId='under',assetId='a',kind='image',start=0,duration=2,
                  x=.5,y=.5,scale=1,opacity=1)
        overlay=dict(base,id='over',trackId='above',assetId='b',
                     x=160/1920,y=160/1080,scale=160/1080,opacity=191/255)
        project=dict(width=1920,height=1080,fps=30,
                     tracks=[dict(id='under',name='Lower',muted=False),dict(id='above',name='위',muted=False)],
                     assets=[dict(id='a',width=1920,height=1080),dict(id='b',width=160,height=160)])
        _,_,plan=psb_export.plan(dict(project,clips=[base,overlay]),0)
        self.assertEqual(plan,[('Lower','a',255,(0,0,1920,1080)),('위','b',191,(80,80,160,160))])
        for change in ({'x':160.5/1920},{'x':161/1920},{'scale':.9},{'maskShape':'ellipse'},
                       {'rotation':.1},{'opacity':.1},{'effects':[{'type':'photoGray'}]}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                psb_export.plan(dict(project,clips=[base,dict(overlay,**change)]),0)

    def test_translucent_base_refused(self):
        with self.assertRaises(ValueError):
            psb_export.encode(io.BytesIO(),1,1,[('base',bytes((1,2,3,254)),255)],psd_icc.srgb())


if __name__=='__main__':
    unittest.main()

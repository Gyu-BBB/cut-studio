"""Prepared pure registry/filter contract and independent expected pixel values."""
import ast,math,types
from pathlib import Path
from fractions import Fraction
import unittest

ROOT=Path(__file__).resolve().parents[1]

def functions():
    # Source-only extraction of the actual two pure filter functions, not
    # server initialization or media/runtime execution.
    tree=ast.parse((ROOT/'server.py').read_text())
    names={'vignette_active','vignette_filter','vignette_eligible','vignette_cost','vignette_project_scope'}
    body=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in names]
    assert len(body)==5
    ns={'VIGNETTE':'centeredVignette','VIGNETTE_SCOPE':'scope','Path':Path,'math':math,
        'hdr_color':types.SimpleNamespace(COLOR_KEYS=('color_primaries','color_transfer','color_space','color_range','pix_fmt'),SDR=('bt709','bt709','bt709','tv','yuv420p')),
        'noise_grain':types.SimpleNamespace(animated=lambda f:False,active=lambda f:False)}
    exec(compile(ast.Module(body=body,type_ignores=[]),'<selected-pure-source>','exec'),ns)
    return ns

def independent_pixel(rgba,x,y,w,h,s):
    # Exact rational gain and round-half-up for authored pixel-center geometry.
    radius=(Fraction(2*x+1-w,w)**2+Fraction(2*y+1-h,h)**2)/2
    gain=1-Fraction(s,100)*radius
    return tuple(int(v*gain+Fraction(1,2)) for v in rgba[:3])+(rgba[3],)

class VignetteContract(unittest.TestCase):
    def test_independent_center_edges_corners_alpha(self):
        ref=(200,100,50,127);w=h=5
        self.assertEqual(independent_pixel(ref,2,2,w,h,100),ref)
        self.assertEqual(independent_pixel(ref,0,2,w,h,100),(136,68,34,127))
        self.assertEqual(independent_pixel(ref,0,0,w,h,100),(72,36,18,127))
        self.assertEqual(independent_pixel(ref,4,4,w,h,60),(123,62,31,127))
        self.assertEqual(independent_pixel((0,0,0,0),0,0,w,h,100),(0,0,0,0))
        for x in range(5):
            for y in range(5):self.assertEqual(independent_pixel(ref,x,y,w,h,0),ref)
    def test_actual_pure_filter_contract_and_disabled(self):
        f=functions();active=f['vignette_active'];render=f['vignette_filter']
        self.assertFalse(active({'type':'centeredVignette','enabled':False,'vignetteStrength':100}))
        self.assertFalse(active({'type':'centeredVignette','enabled':True,'vignetteStrength':0}))
        self.assertTrue(active({'type':'centeredVignette','enabled':True,'vignetteStrength':60}))
        self.assertFalse(active({'type':'other','enabled':True,'vignetteStrength':60}))
        expression="1-60/200*(pow((2*X+1-W)/W,2)+pow((2*Y+1-H)/H,2))"
        self.assertEqual(render({'vignetteStrength':60}), 'geq='+':'.join(f"{k}='floor({k}(X,Y)*({expression})+0.5)'" for k in 'rgb')+":a='alpha(X,Y)':interpolation=nearest")
        for s in (True,-1,101,50.5,'60'):
            with self.assertRaises(ValueError):render({'vignetteStrength':s})
    def test_scope_and_pre_filter_frame_budget(self):
        f=functions();eligible=f['vignette_eligible'];cost=f['vignette_cost'];scope=f['vignette_project_scope']
        c={'kind':'image','sourceIn':0,'duration':6,'assetId':'p','effects':[{'type':'centeredVignette','enabled':True,'vignetteStrength':60}]}
        a={'id':'p','type':'image','name':'fixture.png'}
        self.assertTrue(eligible(c,a,30,None));self.assertTrue(eligible({**c,'transformKeys':{'softFocus':[{'v':1}]}},a,30,None))
        self.assertEqual(cost(c,a,30,6,1280,720,True),921600)
        self.assertEqual(cost(c,a,30,6,1280,720,False),167731200)
        self.assertGreater(cost(c,a,30,6,1280,720,False),150000000)
        for bad in ({**a,'nativeHdr10':{}},{**a,'colorConversion':{}},{**a,'sourceColor':{'pix_fmt':'rgb48le'}},{**a,'name':'fixture.webp'}):self.assertFalse(eligible(c,bad,30,None))
        self.assertFalse(eligible(c,a,30,'srgb-linear-16'))
        with self.assertRaises(ValueError):scope({'assets':[a],'clips':[c],'fps':30,'stillWorkingColor':'srgb-linear-16'})
        for fps in (30,120):
            v={**c,'kind':'video','duration':1};clock={'fps':fps,'frames':120}
            video={'id':'p','name':'fixture.mp4','type':'video','rgbVideoSource':clock,'reverseSource':clock}
            self.assertFalse(eligible(v,video,30,None))
            with self.assertRaises(ValueError):cost(v,video,30,1,320,180,False)
        self.assertFalse(eligible(c,{**a,'name':'fixture.jpg'},30,None))
        self.assertFalse(eligible(c,{**a,'sourceColor':{'pix_fmt':'yuv420p'}},30,None))
    def test_registry_preview_native_path_kept_in_order(self):
        server=(ROOT/'server.py').read_text();js=(ROOT/'static/fx-stack.js').read_text()
        registry=(ROOT/'native_project_effects.py').read_text()
        self.assertIn("VIGNETTE='centeredVignette'",registry);self.assertIn('BINARY_THRESHOLD,RGB_ROUTE,VIGNETTE',registry)
        self.assertIn("if t==VIGNETTE:e['vignetteStrength']",server)
        self.assertIn('vignette_pixels>VIGNETTE_PIXEL_BUDGET',server)
        self.assertIn('vignette_source.capture(path,a,temp',server)
        self.assertIn('vignette_cost(c,a,fps,d,cw,ch,static_effect or static_refined_mask)',server)
        self.assertIn("static_effect=kind=='image' and any(vignette_active(fx)",server)
        self.assertIn('alphaextract[{tag}_alpha]',server)
        self.assertIn("[{tag}_rgb][{tag}_alpha]alphamerge,format=rgba",server)
        self.assertIn('centeredVignette:{vignetteStrength:[0,100,60]}',js)
        self.assertIn('float gain=1.-levels*.5*dot(d,d)',js)
        self.assertIn('floor(p.rgb*255.*gain+.5)/255.,p.a',js)
        self.assertIn('pass(24,0,0,(f.vignetteStrength??60)/100',js)

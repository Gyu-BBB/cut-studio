"""Source-only new and old module identity and distinct route integration."""
import ast
import hashlib
from pathlib import Path
import unittest

ROOT=Path(__file__).resolve().parents[1]
PINS={
    'psb_ordinary_exact.py':'59ca414d448be97a206b0e20696ff93ab80cfee3332d2a9954040ae3e13224dc',
    'static/psd-report.js':'3106345b2d4fc145bf1e539d97da2fb2b07c114ca5893717c416d3296c3bc43b',
    'static/psd_export_layers.js':'40b3f937f7b5350316d5cfd8af93ab2032283bda31e0edb9e616120b815eab39',
    'static/psd_layers.js':'bed943795d86437498a572f766ec2381d68e7c19eabc591fd51e9aac306fbe51',
    'psb_layers.py':'b0c671b9c6a0cd53b84b65e6dd930ff94dd16d6375b28b1dcf4ef0c9ba18e8f7',
    'psb_export.py':'f8b258743ae5aa6236bfef0146cb842983c5ca06796b7b031d5d1eef4ab91257',
    'psd_ordinary_exact.py':'da91bd607f3a35686d465601647165d8c947943b8d0a1bacac20997b3bc73a96',
    'psd_nested_folders.py':'1e74d7ff4d9c2c7f9e3da41cdeb0b444a9dd99a2a2419ec0088c315a9899d3a5',
    'psd_bottom_first_stack.py':'0e8db2236207d4e8bf7656a09b0709344156c8f67c098efc0207385eeabd09b2',
    'psd_bottom_first_stack_opacity.py':'c66214152c5e5e06e34f7ebf79e30837fade24dd3ea1b93d2ccdcf0ce65f6d28',
    'mlt_elementary_import.py':'ac647917b08cdc5283f7edc51a30317c751174b645edac639eb4e983e521d8af',
    'mlt_elementary_export.py':'619ae7b381465bedd811d3783a3682a28f22de049cdc5d530be23137aa008132',
    'mcp_mlt_elementary_plan.py':'804b9ee69d44bd58a7ed195c41161dce5bdd42aca0e01cc89590d7e2b79773db',
    'cutstudio_mcp.py':'c9104671467d4c47f025d26ff30be7e5bde42c10767150cb73fb502b103766b3',
}


class PsbOrdinaryIntegration(unittest.TestCase):
    def test_exact_new_and_preserved_old_modules(self):
        for name,pin in PINS.items():
            self.assertEqual(hashlib.sha256((ROOT/name).read_bytes()).hexdigest(),pin,name)

    def test_distinct_native_psb_psd_and_prior_routes(self):
        source=(ROOT/'server.py').read_text();tree=ast.parse(source)
        paths={path for path in ('/api/psb/ordinary-exact','/api/psb/export-ordinary-exact','/api/psb/ordinary-bottom-first','/api/psb/export-ordinary-bottom-first','/api/psd/ordinary-exact',
            '/api/psb/nested-folders','/api/psb/export-nested-folders','/api/psb/editable-layers','/api/psb/export-layers',
            '/api/psd/export-bottom-first-raster-stack-opacity','/api/exchange/mlt-elementary/export')}
        for path in paths:self.assertEqual(source.count("if self.path=='"+path+"':"),1,path)
        for path,call in (('/api/psb/ordinary-exact','psb_ordinary_exact.dispatch_import(self, store_media, MEDIA)'),
                          ('/api/psb/export-ordinary-exact','psb_ordinary_exact.dispatch_export(self, validate, read_relink_asset_metadata, MEDIA)'),
                          ('/api/psb/ordinary-bottom-first','psb_ordinary_exact.dispatch_import(self, store_media, MEDIA, bottom_first=True)'),
                          ('/api/psb/export-ordinary-bottom-first','psb_ordinary_exact.dispatch_export(self, validate, read_relink_asset_metadata, MEDIA, bottom_first=True)')):
            n=next(n for n in ast.walk(tree) if isinstance(n,ast.If) and ast.unparse(n.test)=="self.path == '"+path+"'")
            self.assertIn(call,ast.unparse(n))
        ui=(ROOT/'static/psd-report.js').read_text()
        for h in ('X-PSB-Ordinary-Exact-Digest','X-PSB-Ordinary-Bottom-First-Digest','X-PSD-Ordinary-Exact-Digest','X-PSB-Nested-Folder-Digest'):
            self.assertIn(h,ui)

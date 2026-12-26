"""Pure source and independent geometry checks, never SDK or hosted Node preflight."""
import ast,hashlib,json,unittest
from pathlib import Path
from fractions import Fraction
from qa import brush_custom_geometry_oracle as fixture
from brush_strokes import normalize

ROOT=Path(__file__).resolve().parents[1]
class Held(unittest.TestCase):
    def test_independent_exact_geometry_and_schema(self):
        p=fixture.doc();stroke=p['clips'][0]['brushDocument']['strokes'][0];want=fixture.expected()
        radii=[50*(Fraction(15,100)+Fraction(85,100)*v) for v in map(Fraction,('0.1','0.35','0.6','0.75','0.9'))]
        self.assertEqual((float(min(radii)),float(max(radii))),(want['minRadiusPx'],want['maxRadiusPx']))
        x=[150,200,250,300,350]
        self.assertEqual([float(min(v-r for v,r in zip(x,radii))),float(150-max(radii)),
                           float(max(v+r for v,r in zip(x,radii))),float(150+max(radii))],want['boundsPx'])
        self.assertEqual(normalize(p['clips'][0]['brushDocument'],p['assets'][0])['strokes'][0],stroke)
        for invalid,code in fixture.invalid_cases():
            d=invalid['clips'][0]['brushDocument']
            if code=='BRUSH_PRESSURE_DOCUMENT_INVALID':
                with self.assertRaises(ValueError):normalize(d,invalid['assets'][0])
            else:self.assertEqual(normalize(d,invalid['assets'][0]),d)
        legacy=fixture.legacy_expected();self.assertNotIn('curvePoints',legacy)
        self.assertEqual(legacy['maxRadiusPx'],31.406)
    def test_exact_lock_and_hosted_node_scope(self):
        lock=(ROOT/'qa/mcp-sdk-arm64-ci-lock.txt').read_bytes()
        self.assertEqual(hashlib.sha256(lock).hexdigest(),'d46dd07ad9d0490b0078b962909e4377955929d0aee788b6c49a00660c3c4c72');self.assertEqual(len(lock.splitlines()),28)
        workflow=(ROOT/'.github/workflows/mcp-brush-custom-geometry-proof.yml').read_text()
        for needle in ("feature/gfx16-custom-pressure-sdk-214","runs-on: macos-26","0faa09cbf1a004ad9c0fd4cbdd735d2d3f2755a4",
                       "RUNNER_ENVIRONMENT:-","github-hosted","RUNNER_OS:-","RUNNER_ARCH:-","test -x /opt/homebrew/bin/node",
                       "Python/3.13.17/arm64/bin/python3","--only-binary=:all:","--require-hashes","--no-index","(deny network*)","persist-credentials: false"):
            self.assertIn(needle,workflow)
        for prohibited in ('setup-node','brew install','npm install','upload-artifact','secrets.'):self.assertNotIn(prohibited,workflow)
        proof=(ROOT/'qa/mcp_brush_custom_geometry_ci.py').read_text();ast.parse(proof)
        for token in ("NODE=Path('/opt/homebrew/bin/node')","stat.S_ISLNK","private_owner","O_NONBLOCK|os.O_NOFOLLOW","0x0100000c","identity[2]","resolvedPathSha256","ident==ident2 and node==node2","'nodePreknownPin':False","'nodeInstalledByProof':False","NODE_PROBE","'physicalTabletVerified':False","and not result.skipped"):
            self.assertIn(token,proof)
        self.assertIn("NODE='/opt/homebrew/bin/node'",(ROOT/'mcp_command_catalog.py').read_text())
        casefile=(ROOT/'qa/test_mcp_brush_custom_geometry_sdk.py').read_text();tree=ast.parse(casefile)
        child=next(ast.literal_eval(n.value) for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='CHILD' for t in n.targets))
        ast.parse(child);self.assertIn("s.bind(('127.0.0.1',0))",child);self.assertIn('errno.EPERM,errno.EACCES',child)
        for needle in ('BRUSH_PRESSURE_NOT_APPROVED','REVISION_MISMATCH','curvePoints','geometry_schema(tool.output_schema)','inventory(root),before','legacy_expected()'):
            self.assertIn(needle,casefile)
if __name__=='__main__':unittest.main()

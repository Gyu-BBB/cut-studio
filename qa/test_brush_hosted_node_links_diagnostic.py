import io,sys,tarfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import brush_hosted_node_links_diagnostic as d
import brush_private_node_admission as parser
def fixture(*rows):
    out=io.BytesIO()
    with tarfile.open(fileobj=out,mode='w:') as t:
        for n,target,mode in rows:
            item=tarfile.TarInfo(n);item.type=tarfile.SYMTYPE;item.linkname=target;item.mode=mode
            t.addfile(item)
    return out.getvalue()
class Diagnostic(unittest.TestCase):
    def test_each_property_stays_separate(self):
        n,v=next(iter(parser.INERT_LINKS.items()))
        good=(n,v,0o777)
        changed=(n,v,0o755)
        found=d.first_mismatch(fixture(good,changed),parser)
        self.assertEqual(found['firstMismatchEntryIndex'],2)
        self.assertEqual(found['properties'],{'wireSymlinkType':True,'zeroSize':True,'mode0777':False,'nameAllowlisted':True,'targetExact':True})
        other=d.first_mismatch(fixture((n,'different',0o777)),parser)
        self.assertTrue(other['properties']['nameAllowlisted'])
        self.assertFalse(other['properties']['targetExact'])
        unknown=d.first_mismatch(fixture(('other','target',0o777)),parser)
        self.assertFalse(unknown['properties']['nameAllowlisted'])
        self.assertIsNone(unknown['expectedTargetIfKnown'])
    def test_no_mismatch_cannot_be_success(self):
        with self.assertRaises(RuntimeError):
            d.first_mismatch(fixture(*( (n,v,0o777) for n,v in parser.INERT_LINKS.items())),parser)
    def test_public_field_bound_and_redaction(self):
        self.assertEqual(d.public_field('../lib/node.js'),'../lib/node.js')
        self.assertEqual(set(d.public_field('x\ny')),{'sha256'})
        self.assertEqual(set(d.public_field('x'*257)),{'sha256'})
        with self.assertRaises(RuntimeError):d.public_field('x'*1025)
if __name__=='__main__':unittest.main()

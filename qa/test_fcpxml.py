import pathlib, sys, unittest
from fractions import Fraction
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
import fcpxml_import as f

SOURCE=(pathlib.Path(__file__).parent/'fixtures'/'fcpxml-basic.xml').read_text()
FILES={
 'main':({'id':'main','type':'video','name':'Source A.mp4','duration':3.,'hasAudio':True},pathlib.Path('/only-authorized/main.mp4')),
 'dupe':({'id':'dupe','type':'video','name':'SOURCE A.MP4','duration':3.,'hasAudio':True},pathlib.Path('/only-authorized/dupe.mp4')),
 'other':({'id':'other','type':'video','name':'Alternate.mp4','duration':3.,'hasAudio':False},pathlib.Path('/only-authorized/other.mp4')),
}

def parse(xml=SOURCE, ids=('main','other'), validate=lambda p:p):
    reads=[]
    def read(aid):
        assert aid in ids
        reads.append(aid)
        return FILES[aid]
    info=f.import_fcpxml({'xml':xml,'assetIds':list(ids)},read,validate)
    return info,reads

class FCPXMLTest(unittest.TestCase):
    def test_frame_fraction_offsets(self):
        data,reads=parse()
        p=data['project']
        self.assertEqual((p['width'],p['height'],p['fps']),(1280,720,25))
        self.assertEqual(data['version'],'1.14')
        self.assertEqual([(x['start'],x['duration'],x['sourceIn'],x['assetId'],x['volume']) for x in p['clips']],
                         [(.08,.52,.48,'main',0),(.8,.4,1.56,'main',0)])
        self.assertEqual(data['warnings'],{'mutedAudio':1,'omittedRoles':1,'omittedMetadata':1,'explicitGaps':1})
        self.assertEqual(set(reads),{'main','other'})
    def test_older_and_current_versions(self):
        for release in range(9,15):
            with self.subTest(release=release):
                data,_=parse(SOURCE.replace('version="1.14"',f'version="1.{release}"'))
                self.assertEqual(data['version'],f'1.{release}')
    def test_exact_arithmetic_not_rounded(self):
        self.assertEqual(f.rational('13/25s','test'),Fraction(13,25))
        self.assertEqual(f.frame_exact(Fraction(26,50),25,'test'),13)
        with self.assertRaisesRegex(ValueError,'프레임 사이'):
            parse(SOURCE.replace('13/25s','109/200s'))
        with self.assertRaisesRegex(ValueError,'23.976'):
            parse(SOURCE.replace('frameDuration="1/25s"','frameDuration="1001/24000s"'))
        with self.assertRaises(ValueError):f.rational('1/4294967295s','test')
        with self.assertRaises(ValueError):f.rational('9223372036854775808s','test')
    def test_media_ambiguity_missing_bounds(self):
        with self.assertRaisesRegex(ValueError,'여럿'):
            parse(ids=('main','dupe','other'))
        with self.assertRaisesRegex(ValueError,'먼저'):
            parse(ids=('other',))
        with self.assertRaisesRegex(ValueError,'길이'):
            parse(SOURCE.replace('239/25s','269/25s'))
        with self.assertRaisesRegex(ValueError,'프록시'):
            parse(SOURCE.replace('original-media','proxy-media'))
    def test_no_dtd_entities_or_future_schema(self):
        for malformed in (SOURCE.replace('1.14','1.15'),SOURCE.replace('1.14','1.8'),
                          SOURCE.replace('<!DOCTYPE fcpxml>','<!DOCTYPE fcpxml SYSTEM "file:///private/nowhere">'),
                          SOURCE.replace('<!DOCTYPE fcpxml>','<!DOCTYPE fcpxml [<!ENTITY x SYSTEM "https://never-contact.invalid/">]>'),
                          '<xmeml version="5"/>','X'*(f.MAX_BYTES+1)):
            with self.subTest(xml=malformed[:160]):
                with self.assertRaises(ValueError):parse(malformed)
    def test_no_silent_structural_changes(self):
        bads=[
            SOURCE.replace('<gap','<transition',1),
            SOURCE.replace('<asset-clip name="First"','<ref-clip name="First"',1).replace('</asset-clip>','</ref-clip>',1),
            SOURCE.replace('<marker ','<filter-video '),
            SOURCE.replace('<marker ','<timeMap '),
            SOURCE.replace('<gap name=','<gap lane="1" name='),
            SOURCE.replace('<asset-clip name="First"','<asset-clip name="First" enabled="0"'),
            SOURCE.replace('srcEnable="video"','srcEnable="audio"'),
            SOURCE.replace('90020/25s','90013/25s'),
            SOURCE.replace('duration="6/5s"','duration="2s"'),
            SOURCE.replace('sequence format="r1"','sequence format="unknown"'),
        ]
        for bad in bads:
            with self.subTest(line=next((x for x in bad.splitlines() if x not in SOURCE.splitlines()),None)):
                with self.assertRaises(ValueError):parse(bad)
    def test_validator_boundary_no_truncate(self):
        def bad_validator(p):
            a=dict(p)
            a['clips']=[c.copy() for c in p['clips']]
            a['clips'][0]['duration']-=1/25
            return a
        with self.assertRaisesRegex(ValueError,'보존'):
            parse(validate=bad_validator)
    def test_exact_explicit_start_for_nonzero_origin(self):
        with self.assertRaisesRegex(ValueError,'offset'):
            parse(SOURCE.replace(' offset="90002/25s"',''))
        with self.assertRaisesRegex(ValueError,'타임코드'):
            parse(SOURCE.replace(' start="212/25s" duration="13/25s" audioRole',' duration="13/25s" audioRole'))
    def test_document_depth_rejection(self):
        with self.assertRaisesRegex(ValueError,'깊어요'):
            parse(SOURCE.replace('<library>',('<node>'*38)+'<library>').replace('</library>','</library>'+('</node>'*38)))

if __name__=='__main__':unittest.main()

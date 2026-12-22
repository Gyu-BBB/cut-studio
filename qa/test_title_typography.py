import sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import title_typography as title

class TitleTypographyTests(unittest.TestCase):
    def test_defaults_and_untrusted_values(self):
        self.assertEqual(title.normalize({}), {'fontFamily':'Apple SD Gothic Neo','textAlign':'center','lineSpacing':8})
        self.assertEqual(title.normalize({'fontFamily':'/tmp/private.woff','lineSpacing':10**1000,'textAlign':[]}),title.normalize({}))
        with patch.object(title,'available_fonts',return_value=['AppleGothic']):
            self.assertIsNone(title.resolve_font('/private/font'))
            self.assertIsNone(title.resolve_font('Missing Studio Serif'))
            self.assertEqual(title.normalize({'fontFamily':'Missing Studio Serif'})['fontFamily'],'Missing Studio Serif')
            self.assertEqual(title.resolve_font('AppleGothic'),title.FONTS['AppleGothic'])
        with patch.object(title,'available_fonts',return_value=[]):
            self.assertIsNone(title.resolve_font('AppleGothic'))

    def test_literal_text_and_layout(self):
        with tempfile.TemporaryDirectory() as root, patch.object(title,'available_fonts',return_value=['AppleMyungjo']):
            p=Path(root)
            clip={'fontFamily':'AppleMyungjo','textAlign':'right','lineSpacing':22,'text':'Title: %{pts}\n\n한글\t%','color':'#ffffff'}
            f=list(title.filters(clip,p,1,70,str))
            self.assertEqual(len(f),2)
            self.assertEqual((p/'title-1-0.txt').read_text(),'Title: %{pts}')
            self.assertEqual((p/'title-1-2.txt').read_text(),'한글    %')
            self.assertTrue(all('expansion=none' in x and ':x=w/2-tw:' in x for x in f))
            self.assertTrue(all('%{pts}' not in x and '한글' not in x for x in f))
            self.assertIn('y=h/2+(-69.600000)',f[0])
            self.assertIn('y=h/2+(114.400000)',f[1])
            self.assertEqual(len(title.lines('x\n'*50)),16)

if __name__=='__main__':
    unittest.main()
